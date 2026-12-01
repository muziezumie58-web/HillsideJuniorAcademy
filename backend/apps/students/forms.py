"""Forms for Student records, Guardians, Classes, Rollover, and Parent-Child Link Codes."""

from pathlib import Path

from django import forms
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.school.models import AcademicYear, GradeLevel, SchoolClass, SubjectAssignment

from .models import Guardian, Student


class StudentForm(forms.ModelForm):
    birth_certificate_number = forms.CharField(
        required=False,
        max_length=80,
        label="Birth Certificate / Entry Number (Encrypted at Rest)",
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. 63-2016-11420"}),
    )
    medical_conditions = forms.CharField(
        required=False,
        label="Allergies & Medical Conditions (Encrypted at Rest)",
        widget=forms.Textarea(
            attrs={
                "class": "form-textarea",
                "rows": 3,
                "placeholder": "e.g. Peanut allergy (carry EpiPen) or None reported",
            }
        ),
    )
    doctor_contact = forms.CharField(
        required=False,
        max_length=160,
        label="Family Doctor & Clinic (Encrypted at Rest)",
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. Dr. Mukarati, +263 24 270 1100"}),
    )
    emergency_notes = forms.CharField(
        required=False,
        label="Emergency Pastoral / Medication Notes (Encrypted at Rest)",
        widget=forms.Textarea(attrs={"class": "form-textarea", "rows": 2}),
    )

    class Meta:
        model = Student
        fields = (
            "first_name",
            "middle_name",
            "last_name",
            "preferred_name",
            "admission_number",
            "year_of_admission",
            "previous_school",
            "emergency_contact_name",
            "emergency_contact_phone",
            "date_of_birth",
            "gender",
            "current_class",
            "enrollment_status",
            "admission_date",
            "home_address",
            "photo_consent",
        )
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "middle_name": forms.TextInput(attrs={"class": "form-input"}),
            "last_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "preferred_name": forms.TextInput(attrs={"class": "form-input"}),
            "admission_number": forms.TextInput(attrs={"class": "form-input"}),
            "year_of_admission": forms.NumberInput(attrs={"class": "form-input", "min": 1900, "max": 2100}),
            "previous_school": forms.TextInput(attrs={"class": "form-input"}),
            "emergency_contact_name": forms.TextInput(attrs={"class": "form-input"}),
            "emergency_contact_phone": forms.TextInput(attrs={"class": "form-input"}),
            "date_of_birth": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date", "required": True}),
            "gender": forms.Select(attrs={"class": "form-select"}),
            "current_class": forms.Select(attrs={"class": "form-select"}),
            "enrollment_status": forms.Select(attrs={"class": "form-select"}),
            "admission_date": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date", "required": True}),
            "home_address": forms.TextInput(attrs={"class": "form-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["current_class"].queryset = SchoolClass.objects.filter(is_active=True).select_related(
            "grade_level", "academic_year"
        )
        if self.instance and self.instance.pk:
            self.fields["birth_certificate_number"].initial = self.instance.birth_certificate_number
            self.fields["medical_conditions"].initial = self.instance.medical_conditions
            self.fields["doctor_contact"].initial = self.instance.doctor_contact
            self.fields["emergency_notes"].initial = self.instance.emergency_notes

    def save(self, commit=True):
        student: Student = super().save(commit=False)
        student.birth_certificate_number = self.cleaned_data.get("birth_certificate_number", "")
        student.medical_conditions = self.cleaned_data.get("medical_conditions", "")
        student.doctor_contact = self.cleaned_data.get("doctor_contact", "")
        student.emergency_notes = self.cleaned_data.get("emergency_notes", "")
        if commit:
            student.save()
        return student


class GuardianForm(forms.ModelForm):
    class Meta:
        model = Guardian
        fields = (
            "full_name",
            "relationship",
            "phone",
            "alternate_phone",
            "email",
            "address",
            "is_primary",
            "is_emergency_contact",
            "pickup_authorized",
        )
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "relationship": forms.TextInput(attrs={"class": "form-input", "placeholder": "Mother / Father / Aunt"}),
            "phone": forms.TextInput(attrs={"class": "form-input", "placeholder": "+263 77 000 0000", "required": True}),
            "alternate_phone": forms.TextInput(attrs={"class": "form-input"}),
            "email": forms.EmailInput(attrs={"class": "form-input"}),
            "address": forms.TextInput(attrs={"class": "form-input"}),
        }


class StudentExcelImportForm(forms.Form):
    workbook = forms.FileField(
        label="Student Excel workbook (.xlsx)",
        widget=forms.ClearableFileInput(attrs={"class": "form-input", "accept": ".xlsx"}),
    )

    def clean_workbook(self):
        workbook = self.cleaned_data["workbook"]
        if Path(workbook.name).suffix.lower() != ".xlsx":
            raise ValidationError("Upload an Excel .xlsx workbook.")
        if workbook.size > 5 * 1024 * 1024:
            raise ValidationError("The workbook must be 5 MB or smaller.")
        return workbook

    def clean(self):
        cleaned = super().clean()
        grade = cleaned.get("grade")
        selected_class = cleaned.get("school_class")
        if not grade:
            return cleaned

        grade_classes = self.fields["school_class"].queryset.filter(grade_level=grade)
        if selected_class and selected_class.grade_level_id != grade.pk:
            self.add_error("school_class", "Choose a class belonging to the selected grade.")
        elif not selected_class:
            if grade_classes.count() == 1:
                cleaned["school_class"] = grade_classes.first()
            elif not grade_classes.exists():
                self.add_error("school_class", "There are no active classes for this grade.")
            else:
                self.add_error("school_class", "Choose a class / stream for this grade.")
        return cleaned


class LinkCodeCreateForm(forms.Form):
    relationship = forms.CharField(
        max_length=60,
        initial="Parent / Guardian",
        widget=forms.TextInput(attrs={"class": "form-input", "required": True}),
    )
    intended_email = forms.EmailField(
        required=False,
        label="Parent Email (Optional — sends code automatically if provided)",
        widget=forms.EmailInput(attrs={"class": "form-input", "placeholder": "parent@example.co.zw"}),
    )
    valid_days = forms.IntegerField(
        initial=14,
        min_value=1,
        max_value=60,
        label="Valid for (Days)",
        widget=forms.NumberInput(attrs={"class": "form-input"}),
    )


class ParentLinkCodeRedeemForm(forms.Form):
    link_code = forms.CharField(
        max_length=24,
        label="One-Time School Link Code",
        widget=forms.TextInput(
            attrs={
                "class": "form-input font-mono",
                "placeholder": "HJA-XXXX-XXXX",
                "autocomplete": "off",
                "required": True,
            }
        ),
    )


class SchoolClassForm(forms.ModelForm):
    class Meta:
        model = SchoolClass
        fields = ("academic_year", "grade_level", "name", "stream_code", "class_teacher", "room_name", "capacity", "is_active")
        widgets = {
            "academic_year": forms.Select(attrs={"class": "form-select"}),
            "grade_level": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. Grade 4 Jacaranda", "required": True}),
            "stream_code": forms.TextInput(attrs={"class": "form-input", "placeholder": "A / Msasa"}),
            "class_teacher": forms.Select(attrs={"class": "form-select"}),
            "room_name": forms.TextInput(attrs={"class": "form-input", "placeholder": "Room 4"}),
            "capacity": forms.NumberInput(attrs={"class": "form-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["class_teacher"].queryset = User.objects.filter(role=User.Role.TEACHER, is_active=True)
        self.fields["grade_level"].queryset = GradeLevel.objects.filter(is_active=True)


class SubjectAssignmentForm(forms.ModelForm):
    class Meta:
        model = SubjectAssignment
        fields = ("school_class", "subject", "teacher")
        widgets = {
            "school_class": forms.Select(attrs={"class": "form-select"}),
            "subject": forms.Select(attrs={"class": "form-select"}),
            "teacher": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["school_class"].queryset = SchoolClass.objects.filter(is_active=True)
        self.fields["teacher"].queryset = User.objects.filter(role=User.Role.TEACHER, is_active=True)


class RolloverForm(forms.Form):
    source_class = forms.ModelChoiceField(
        queryset=SchoolClass.objects.filter(is_active=True).select_related("grade_level", "academic_year"),
        label="From Class",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    destination_class = forms.ModelChoiceField(
        queryset=SchoolClass.objects.filter(is_active=True).select_related("grade_level", "academic_year"),
        required=False,
        label="Promote To Class (leave blank if graduating)",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    mark_graduated = forms.BooleanField(
        required=False,
        label="Mark learners as Graduated instead of moving to a new class",
    )

    def clean(self):
        cleaned = super().clean()
        src = cleaned.get("source_class")
        dst = cleaned.get("destination_class")
        grad = cleaned.get("mark_graduated")
        if not grad and not dst:
            raise forms.ValidationError("Select a destination class or check 'Mark learners as Graduated'.")
        if src and dst and src.pk == dst.pk:
            raise forms.ValidationError("Source and destination classes must be different.")
        return cleaned
