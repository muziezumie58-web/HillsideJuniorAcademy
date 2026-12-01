"""Validation and template helpers for bulk student Excel imports."""

import re
import zipfile
from datetime import date, datetime
from io import BytesIO
from xml.etree.ElementTree import ParseError

from django.core.exceptions import ValidationError
from django.db.models import Q
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils.exceptions import InvalidFileException

from apps.school.models import GradeLevel, SchoolClass

from .forms import GuardianForm, StudentForm
from .models import Student

MAX_IMPORT_ROWS = 500
REQUIRED_COLUMNS = (
    "admission_number",
    "first_name",
    "last_name",
    "date_of_birth",
    "gender",
    "grade",
    "year_of_admission",
    "status",
    "guardian1_name",
    "guardian1_relationship",
    "guardian1_phone",
    "emergency_contact_name",
    "emergency_contact_phone",
)
IMPORT_COLUMNS = (
    "admission_number",
    "first_name",
    "middle_name",
    "last_name",
    "preferred_name",
    "date_of_birth",
    "gender",
    "grade",
    "year_of_admission",
    "status",
    "previous_school",
    "guardian1_name",
    "guardian1_relationship",
    "guardian1_phone",
    "guardian1_email",
    "guardian1_address",
    "guardian2_name",
    "guardian2_relationship",
    "guardian2_phone",
    "guardian2_email",
    "emergency_contact_name",
    "emergency_contact_phone",
    "medical_notes",
)
GUARDIAN_COLUMNS = {
    1: (
        "guardian1_name",
        "guardian1_relationship",
        "guardian1_phone",
        "guardian1_email",
        "guardian1_address",
    ),
    2: (
        "guardian2_name",
        "guardian2_relationship",
        "guardian2_phone",
        "guardian2_email",
    ),
}


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _parse_birth_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(_cell_text(value), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Use YYYY-MM-DD.") from exc


def _parse_year(value):
    text = _cell_text(value)
    if not re.fullmatch(r"\d{4}", text):
        raise ValueError("Use a four-digit year.")
    year = int(text)
    if not 1900 <= year <= 2100:
        raise ValueError("Year must be between 1900 and 2100.")
    return year


def _read_rows(upload):
    try:
        workbook = load_workbook(upload, read_only=True, data_only=True)
    except (
        InvalidFileException,
        zipfile.BadZipFile,
        OSError,
        ValueError,
        KeyError,
        EOFError,
        ParseError,
    ) as exc:
        raise ValidationError("The uploaded file is not a readable .xlsx workbook.") from exc

    try:
        rows = workbook.active.iter_rows(values_only=True)
        header_row = next(rows, None)
        if not header_row:
            raise ValidationError("The workbook is empty. Download the blank template and add student rows.")

        headers = [_cell_text(value).lower() for value in header_row]
        if len(set(header for header in headers if header)) != len([header for header in headers if header]):
            raise ValidationError("The workbook contains duplicate column headings.")
        missing = [column for column in REQUIRED_COLUMNS if column not in headers]
        if missing:
            raise ValidationError("Missing required columns: " + ", ".join(missing))
        unknown = [header for header in headers if header and header not in IMPORT_COLUMNS]
        if unknown:
            raise ValidationError("Unrecognized column headings: " + ", ".join(unknown))

        imported_rows = []
        for row_number, values in enumerate(rows, start=2):
            if row_number > MAX_IMPORT_ROWS + 1:
                raise ValidationError(
                    f"The workbook must not contain more than {MAX_IMPORT_ROWS} data rows."
                )
            if not any(value is not None and _cell_text(value) for value in values):
                continue
            imported_rows.append(
                (
                    row_number,
                    {
                        header: values[index] if index < len(values) else None
                        for index, header in enumerate(headers)
                        if header
                    },
                )
            )
        if not imported_rows:
            raise ValidationError("The workbook has headings but no student rows.")
        epoch = workbook.epoch
    except ValidationError:
        workbook.close()
        raise
    except (
        InvalidFileException,
        zipfile.BadZipFile,
        OSError,
        ValueError,
        KeyError,
        EOFError,
        ParseError,
    ) as exc:
        workbook.close()
        raise ValidationError(
            "The uploaded workbook could not be read. Use the supplied .xlsx template."
        ) from exc
    workbook.close()
    return epoch, imported_rows


def _class_for_grade(value):
    grade_name = _cell_text(value)
    if not grade_name:
        return None, "Grade is required."
    grade = GradeLevel.objects.filter(
        is_active=True,
        stage=GradeLevel.Stage.PRIMARY,
    ).filter(Q(name__iexact=grade_name) | Q(code__iexact=grade_name)).first()
    if not grade:
        return None, f"Grade '{grade_name}' does not match an active grade."

    classes = SchoolClass.objects.filter(
        is_active=True,
        academic_year__is_current=True,
        grade_level=grade,
    ).order_by("name")
    matching_classes = list(classes)
    if not matching_classes:
        return None, f"No active class is available for {grade.name} in the current academic year."
    if len(matching_classes) == 1:
        return matching_classes[0], ""

    exact_name_matches = [school_class for school_class in matching_classes if school_class.name.casefold() == grade.name.casefold()]
    if len(exact_name_matches) == 1:
        return exact_name_matches[0], ""
    return None, f"{grade.name} has multiple active classes; resolve the class assignment before importing."


def _status_value(value):
    normalized = _cell_text(value).lower()
    for code, label in Student.Status.choices:
        if normalized in {code.lower(), label.lower()}:
            return code
    return normalized


def _guardian_form(values, number):
    name_key, relationship_key, phone_key, email_key, *address_keys = GUARDIAN_COLUMNS[number]
    guardian_data = {
        "full_name": _cell_text(values.get(name_key)),
        "relationship": _cell_text(values.get(relationship_key)),
        "phone": _cell_text(values.get(phone_key)),
        "email": _cell_text(values.get(email_key)),
        "address": _cell_text(values.get(address_keys[0])) if address_keys else "",
        "is_primary": number == 1,
        "is_emergency_contact": False,
        "pickup_authorized": True,
    }
    entered = any(_cell_text(values.get(key)) for key in GUARDIAN_COLUMNS[number])
    if not entered:
        return None, []
    form = GuardianForm(data=guardian_data)
    if form.is_valid():
        return form, []
    messages = []
    for field, errors in form.errors.items():
        messages.extend(f"Guardian {number} {field.replace('_', ' ')}: {error}" for error in errors)
    return form, messages


def validate_student_workbook(upload):
    _, imported_rows = _read_rows(upload)
    validated = []
    errors = []
    previews = []
    seen_admission_numbers = set()

    for row_number, values in imported_rows:
        row_errors = []
        admission_number = _cell_text(values.get("admission_number"))
        first_name = _cell_text(values.get("first_name"))
        last_name = _cell_text(values.get("last_name"))
        raw_grade = _cell_text(values.get("grade"))
        school_class, class_error = _class_for_grade(raw_grade)
        if class_error:
            row_errors.append(f"Grade: {class_error}")

        try:
            birth_date = _parse_birth_date(values.get("date_of_birth"))
        except ValueError:
            birth_date = None
            row_errors.append("Date of birth: enter a valid YYYY-MM-DD date.")
        try:
            admission_year = _parse_year(values.get("year_of_admission"))
        except ValueError:
            admission_year = None
            row_errors.append("Year of admission: enter a valid four-digit year.")

        status = _status_value(values.get("status"))
        gender_value = _cell_text(values.get("gender")).lower()
        gender_aliases = {
            "female": Student.Gender.FEMALE,
            "f": Student.Gender.FEMALE,
            "male": Student.Gender.MALE,
            "m": Student.Gender.MALE,
            "other": Student.Gender.OTHER,
            "o": Student.Gender.OTHER,
        }
        gender = gender_aliases.get(gender_value, _cell_text(values.get("gender")))

        student_data = {
            "admission_number": admission_number,
            "first_name": first_name,
            "middle_name": _cell_text(values.get("middle_name")),
            "last_name": last_name,
            "preferred_name": _cell_text(values.get("preferred_name")),
            "date_of_birth": birth_date.isoformat() if birth_date else "",
            "gender": gender,
            "current_class": str(school_class.pk) if school_class else "",
            "enrollment_status": status,
            "admission_date": f"{admission_year}-01-01" if admission_year else "",
            "year_of_admission": admission_year or "",
            "previous_school": _cell_text(values.get("previous_school")),
            "emergency_contact_name": _cell_text(values.get("emergency_contact_name")),
            "emergency_contact_phone": _cell_text(values.get("emergency_contact_phone")),
            "medical_conditions": _cell_text(values.get("medical_notes")),
        }

        if not admission_number:
            row_errors.append("Admission number is required.")
        if len(admission_number) > 50:
            row_errors.append("Admission number must be 50 characters or fewer.")
        normalized_admission_number = admission_number.casefold()
        if normalized_admission_number in seen_admission_numbers:
            row_errors.append("Duplicate admission number in this workbook.")
        if admission_number:
            seen_admission_numbers.add(normalized_admission_number)
            if Student.objects.filter(admission_number__iexact=admission_number).exists():
                row_errors.append("Admission number already exists.")
        if not _cell_text(values.get("emergency_contact_name")):
            row_errors.append("Emergency contact name is required.")
        if not _cell_text(values.get("emergency_contact_phone")):
            row_errors.append("Emergency contact phone is required.")

        student_form = StudentForm(data=student_data)
        if not student_form.is_valid():
            for field, field_errors in student_form.errors.items():
                row_errors.extend(
                    f"{field.replace('_', ' ').title()}: {error}"
                    for error in field_errors
                )
        if birth_date and first_name and last_name and Student.objects.filter(
            first_name__iexact=first_name,
            last_name__iexact=last_name,
            date_of_birth=birth_date,
        ).exists():
            row_errors.append("A student with this name and date of birth already exists.")

        guardian_forms = []
        for guardian_number in (1, 2):
            guardian_form, guardian_errors = _guardian_form(values, guardian_number)
            guardian_forms.append(guardian_form)
            row_errors.extend(guardian_errors)
        for required_key, label in (
            ("guardian1_name", "Guardian 1 name"),
            ("guardian1_relationship", "Guardian 1 relationship"),
            ("guardian1_phone", "Guardian 1 phone"),
        ):
            if not _cell_text(values.get(required_key)):
                row_errors.append(f"{label} is required.")
        if any(
            _cell_text(values.get(key))
            for key in GUARDIAN_COLUMNS[2]
        ):
            for key, label in (
                ("guardian2_name", "Guardian 2 name"),
                ("guardian2_relationship", "Guardian 2 relationship"),
                ("guardian2_phone", "Guardian 2 phone"),
            ):
                if not _cell_text(values.get(key)):
                    row_errors.append(f"{label} is required when Guardian 2 details are provided.")

        previews.append(
            {
                "row": row_number,
                "admission_number": admission_number,
                "name": " ".join(part for part in (first_name, _cell_text(values.get("middle_name")), last_name) if part),
                "grade": raw_grade,
                "class_name": school_class.name if school_class else "",
                "status": _cell_text(values.get("status")),
                "guardian1": _cell_text(values.get("guardian1_name")),
                "guardian2": _cell_text(values.get("guardian2_name")),
                "errors": row_errors,
            }
        )

        if row_errors:
            errors.append({"row": row_number, "messages": row_errors})
        else:
            validated.append(
                {
                    "student_form": student_form,
                    "guardian_forms": guardian_forms,
                    "school_class": school_class,
                }
            )

    return validated, errors, previews


def student_import_template_bytes():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Students"
    sheet.append(IMPORT_COLUMNS)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{sheet.cell(row=1, column=len(IMPORT_COLUMNS)).coordinate}"
    for cell in sheet[1]:
        cell.font = Font(bold=True)

    instructions = workbook.create_sheet("Instructions")
    instructions.append(["Column", "Required", "Notes"])
    required = set(REQUIRED_COLUMNS)
    for header in IMPORT_COLUMNS:
        note = ""
        if header == "date_of_birth":
            note = "Use YYYY-MM-DD."
        elif header == "grade":
            note = "Use an active grade name such as Grade 2; the matching current class is assigned."
        elif header == "status":
            note = "Active, Graduated, Transferred, or Withdrawn."
        elif header == "medical_notes":
            note = "Encrypted when saved."
        instructions.append([header, "Yes" if header in required else "No", note])
    for cell in instructions[1]:
        cell.font = Font(bold=True)
    instructions.column_dimensions["A"].width = 38
    instructions.column_dimensions["B"].width = 18
    instructions.column_dimensions["C"].width = 90

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
