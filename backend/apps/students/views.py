"""
Phase 2 Student Records, Classes, Teacher Rosters, and Parent-Child Linking views.

All routes enforce role_required, object-level ownership/assignment checks
(blocking IDOR), UUID public_id lookups, CSV injection neutralization,
and immutable AuditLog tracking.
"""

import base64
import csv
import json
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.decorators import role_required
from apps.accounts.crypto import decrypt_value, encrypt_value
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.cms.utils import check_rate_limit
from apps.school.models import SchoolClass, SubjectAssignment

from .forms import (
    GuardianForm,
    LinkCodeCreateForm,
    ParentLinkCodeRedeemForm,
    RolloverForm,
    SchoolClassForm,
    StudentExcelImportForm,
    StudentForm,
    SubjectAssignmentForm,
)
from .excel_import import student_import_template_bytes, validate_student_workbook
from .models import Guardian, ParentChildLink, Student, StudentImportPreview, StudentLinkCode
from .utils import csv_safe_cell, generate_link_code, hash_link_code


def _teacher_assigned_classes_qs(user: User):
    """Return active SchoolClasses where the user is homeroom teacher or subject teacher."""
    if user.is_superuser or user.role in (User.Role.ADMIN, User.Role.HEADMISTRESS):
        return SchoolClass.objects.filter(is_active=True).select_related(
            "academic_year", "grade_level", "class_teacher"
        )
    return (
        SchoolClass.objects.filter(is_active=True)
        .filter(Q(class_teacher=user) | Q(subject_assignments__teacher=user))
        .distinct()
        .select_related("academic_year", "grade_level", "class_teacher")
    )


def _verify_teacher_class_access(request, school_class: SchoolClass | None) -> None:
    """Block IDOR by verifying teacher is assigned to the target class."""
    user = request.user
    if user.is_superuser:
        return
    if school_class is None:
        log_audit_event(
            action=AuditLog.Action.PERMISSION_DENIED,
            summary=f"Teacher attempted unassigned student access on {request.path}",
            actor=user,
            request=request,
            target_model="school.SchoolClass",
            target_id="none",
        )
        raise PermissionDenied("You are not assigned to this learner's class.")

    has_access = _teacher_assigned_classes_qs(user).filter(pk=school_class.pk).exists()
    if not has_access:
        log_audit_event(
            action=AuditLog.Action.PERMISSION_DENIED,
            summary=f"Teacher IDOR blocked for class {school_class.name}",
            actor=user,
            request=request,
            target_model="school.SchoolClass",
            target_id=str(school_class.public_id),
        )
        raise PermissionDenied("You do not have access to classes you are not assigned to.")


def _verify_parent_student_link(request, student: Student) -> ParentChildLink:
    """Block IDOR by verifying an active ParentChildLink for the logged-in parent."""
    link = (
        ParentChildLink.objects.filter(parent=request.user, student=student)
        .select_related("student__current_class__grade_level", "student__current_class__class_teacher")
        .first()
    )
    if link is None:
        log_audit_event(
            action=AuditLog.Action.PERMISSION_DENIED,
            summary=f"Parent attempted unlinked child access ({student.student_number})",
            actor=request.user,
            request=request,
            target_model="students.Student",
            target_id=str(student.public_id),
        )
        raise PermissionDenied("This child is not linked to your parent account.")
    return link


def _filtered_students_queryset(request):
    """Apply shared directory & CSV export search/filter parameters safely."""
    qs = Student.objects.select_related(
        "current_class",
        "current_class__grade_level",
        "current_class__academic_year",
    ).prefetch_related("guardians")

    q = (request.GET.get("q") or "").strip()
    class_id = (request.GET.get("class_id") or "").strip()
    status = (request.GET.get("status") or "").strip()

    if q:
        qs = qs.filter(
            Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(preferred_name__icontains=q)
            | Q(student_number__icontains=q)
        )
    if class_id:
        qs = qs.filter(current_class__public_id=class_id)
    if status:
        qs = qs.filter(enrollment_status=status)

    return qs, {"q": q, "class_id": class_id, "status": status}


# ---------------------------------------------------------------------------
# Admin & Headmistress Student Directory, Enrollment, Classes & Rollover
# ---------------------------------------------------------------------------


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def student_directory_view(request):
    qs, filters = _filtered_students_queryset(request)
    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    classes = SchoolClass.objects.filter(is_active=True).select_related("grade_level", "academic_year")
    can_edit = request.user.role == User.Role.ADMIN or request.user.is_superuser

    return render(
        request,
        "portals/students/admin_student_list.html",
        {
            "portal_title": "Student Directory",
            "page_obj": page_obj,
            "classes": classes,
            "status_choices": Student.Status.choices,
            "filters": filters,
            "can_edit": can_edit,
            "total_matching": paginator.count,
        },
    )


@role_required(User.Role.ADMIN)
def student_create_view(request):
    student_form = StudentForm(request.POST or None)
    guardian_form = GuardianForm(request.POST or None, prefix="guardian")

    if request.method == "POST":
        guardian_entered = any(
            (request.POST.get(f"guardian-{field}") or "").strip()
            for field in ("full_name", "phone", "email")
        )
        student_valid = student_form.is_valid()
        guardian_valid = guardian_form.is_valid() if guardian_entered else True

        if student_valid and guardian_valid:
            with transaction.atomic():
                student = student_form.save()
                if guardian_entered:
                    guardian = guardian_form.save(commit=False)
                    guardian.student = student
                    guardian.save()

            log_audit_event(
                action=AuditLog.Action.RECORD_CREATED,
                summary=f"Created student record {student.full_name} ({student.student_number})",
                actor=request.user,
                request=request,
                target_model="students.Student",
                target_id=str(student.public_id),
                after_data={
                    "student_number": student.student_number,
                    "class": student.current_class.name if student.current_class else None,
                    "status": student.enrollment_status,
                },
            )
            messages.success(
                request,
                f"Student {student.full_name} ({student.student_number}) has been enrolled.",
            )
            return redirect("students:admin_student_detail", public_id=student.public_id)

    return render(
        request,
        "portals/students/admin_student_create.html",
        {
            "portal_title": "Enroll New Student",
            "student_form": student_form,
            "guardian_form": guardian_form,
        },
    )


@role_required(User.Role.ADMIN)
def student_excel_template_view(request):
    response = HttpResponse(
        student_import_template_bytes(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="hillside_student_import_template.xlsx"'
    return response


@role_required(User.Role.ADMIN)
def student_excel_import_view(request):
    form = StudentExcelImportForm(request.POST or None, request.FILES or None)
    import_errors = []
    preview_rows = []
    StudentImportPreview.objects.filter(expires_at__lt=timezone.now()).delete()

    if request.method == "POST" and form.is_valid():
        uploaded_file = form.cleaned_data["workbook"]
        workbook_bytes = uploaded_file.read()
        try:
            validated_rows, import_errors, preview_rows = validate_student_workbook(
                ContentFile(workbook_bytes, name=uploaded_file.name)
            )
        except ValidationError as exc:
            form.add_error("workbook", exc)
        else:
            if not import_errors:
                preview = StudentImportPreview.objects.create(
                    created_by=request.user,
                    workbook_encrypted=encrypt_value(
                        base64.b64encode(workbook_bytes).decode("ascii")
                    ),
                    preview_encrypted=encrypt_value(json.dumps(preview_rows)),
                    expires_at=timezone.now() + timedelta(minutes=30),
                )
                return redirect(
                    "students:admin_student_import_preview",
                    public_id=preview.public_id,
                )

    return render(
        request,
        "portals/students/admin_student_import.html",
        {
            "portal_title": "Import Students from Excel",
            "form": form,
            "import_errors": import_errors,
            "preview_rows": preview_rows,
        },
    )


@role_required(User.Role.ADMIN)
def student_excel_import_preview_view(request, public_id):
    preview = get_object_or_404(
        StudentImportPreview,
        public_id=public_id,
        created_by=request.user,
        imported_at__isnull=True,
        expires_at__gt=timezone.now(),
    )
    try:
        preview_rows = json.loads(decrypt_value(preview.preview_encrypted))
    except (TypeError, ValueError):
        raise ValidationError("The import preview is no longer readable. Upload the workbook again.")

    return render(
        request,
        "portals/students/admin_student_import_preview.html",
        {
            "portal_title": "Review Student Import",
            "preview": preview,
            "preview_rows": preview_rows,
        },
    )


@role_required(User.Role.ADMIN)
def student_excel_import_confirm_view(request, public_id):
    if request.method != "POST":
        raise PermissionDenied("Student imports must be confirmed with a POST request.")

    import_errors = []
    preview_rows = []
    imported_count = 0
    with transaction.atomic():
        preview = get_object_or_404(
            StudentImportPreview.objects.select_for_update(),
            public_id=public_id,
            created_by=request.user,
            imported_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        try:
            encoded_workbook = decrypt_value(preview.workbook_encrypted)
            workbook_bytes = base64.b64decode(encoded_workbook, validate=True)
            validated_rows, import_errors, preview_rows = validate_student_workbook(
                ContentFile(workbook_bytes, name="student-import.xlsx")
            )
        except (ValidationError, ValueError) as exc:
            import_errors = [{"row": "-", "messages": [str(exc)]}]
            validated_rows = []

        if not import_errors:
            for row in validated_rows:
                student = row["student_form"].save(commit=False)
                student.save()
                for guardian_form in row["guardian_forms"]:
                    if guardian_form is None:
                        continue
                    guardian = guardian_form.save(commit=False)
                    guardian.student = student
                    guardian.save()
                imported_count += 1

            preview.imported_at = timezone.now()
            preview.save(update_fields=["imported_at"])
            log_audit_event(
                action=AuditLog.Action.RECORD_CREATED,
                summary=f"Imported {imported_count} students from an Excel workbook",
                actor=request.user,
                request=request,
                target_model="students.Student",
                target_id="bulk-import",
                after_data={"student_count": imported_count},
            )

    if import_errors:
        return render(
            request,
            "portals/students/admin_student_import_preview.html",
            {
                "portal_title": "Review Student Import",
                "preview": preview,
                "preview_rows": preview_rows,
                "import_errors": import_errors,
            },
        )

    preview.delete()
    messages.success(request, f"Successfully imported {imported_count} student records.")
    return redirect("students:admin_student_list")


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def student_detail_view(request, public_id):
    student = get_object_or_404(
        Student.objects.select_related("current_class__grade_level", "current_class__class_teacher"),
        public_id=public_id,
    )
    can_edit = request.user.role == User.Role.ADMIN or request.user.is_superuser
    generated_raw_code = None

    student_form = StudentForm(instance=student)
    guardian_form = GuardianForm(prefix="guardian")
    link_code_form = LinkCodeCreateForm(prefix="linkcode")

    if request.method == "POST":
        if not can_edit:
            log_audit_event(
                action=AuditLog.Action.PERMISSION_DENIED,
                summary=f"Read-only user attempted mutation on student {student.student_number}",
                actor=request.user,
                request=request,
                target_model="students.Student",
                target_id=str(student.public_id),
            )
            raise PermissionDenied("Only School Office Administrators can modify student records.")

        action = request.POST.get("action", "")

        if action == "update_student":
            student_form = StudentForm(request.POST, instance=student)
            if student_form.is_valid():
                old_class = student.current_class.name if student.current_class else None
                old_status = student.enrollment_status
                student = student_form.save()
                log_audit_event(
                    action=AuditLog.Action.RECORD_UPDATED,
                    summary=f"Updated student profile {student.student_number}",
                    actor=request.user,
                    request=request,
                    target_model="students.Student",
                    target_id=str(student.public_id),
                    before_data={"class": old_class, "status": old_status},
                    after_data={
                        "class": student.current_class.name if student.current_class else None,
                        "status": student.enrollment_status,
                        "photo_consent": student.photo_consent,
                    },
                )
                messages.success(request, "Student record updated and encrypted fields saved.")
                return redirect("students:admin_student_detail", public_id=student.public_id)

        elif action == "add_guardian":
            guardian_form = GuardianForm(request.POST, prefix="guardian")
            if guardian_form.is_valid():
                guardian = guardian_form.save(commit=False)
                guardian.student = student
                guardian.save()
                log_audit_event(
                    action=AuditLog.Action.RECORD_CREATED,
                    summary=f"Added guardian {guardian.full_name} to {student.student_number}",
                    actor=request.user,
                    request=request,
                    target_model="students.Guardian",
                    target_id=str(guardian.public_id),
                )
                messages.success(request, f"Guardian {guardian.full_name} added.")
                return redirect("students:admin_student_detail", public_id=student.public_id)

        elif action == "delete_guardian":
            guardian_id = request.POST.get("guardian_id")
            guardian = get_object_or_404(Guardian, public_id=guardian_id, student=student)
            name = guardian.full_name
            guardian.delete()
            log_audit_event(
                action=AuditLog.Action.RECORD_DELETED,
                summary=f"Removed guardian {name} from {student.student_number}",
                actor=request.user,
                request=request,
                target_model="students.Guardian",
                target_id=str(guardian_id),
            )
            messages.info(request, f"Removed guardian {name}.")
            return redirect("students:admin_student_detail", public_id=student.public_id)

        elif action == "generate_link_code":
            link_code_form = LinkCodeCreateForm(request.POST, prefix="linkcode")
            if link_code_form.is_valid():
                raw_code, code_hash, code_hint = generate_link_code()
                valid_days = link_code_form.cleaned_data["valid_days"]
                intended_email = (link_code_form.cleaned_data.get("intended_email") or "").strip().lower()
                relationship = link_code_form.cleaned_data["relationship"]

                link_obj = StudentLinkCode.objects.create(
                    student=student,
                    code_hash=code_hash,
                    code_hint=code_hint,
                    relationship=relationship,
                    intended_email=intended_email,
                    expires_at=timezone.now() + timedelta(days=valid_days),
                    created_by=request.user,
                )

                if intended_email:
                    send_mail(
                        subject=f"Parent Portal Link Code for {student.first_name} — Hillside Junior Academy",
                        message=(
                            f"Dear Parent / Guardian,\n\n"
                            f"Your one-time parent portal linking code for {student.full_name} "
                            f"({student.student_number}) is:\n\n"
                            f"    {raw_code}\n\n"
                            f"Sign in to your Parent Portal at {settings.SITE_BASE_URL}/portal/parent/link-child/ "
                            f"to connect your account. This code expires in {valid_days} days and can be used once.\n\n"
                            f"Warm regards,\nHillside Junior Academy Office"
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[intended_email],
                        fail_silently=True,
                    )

                log_audit_event(
                    action=AuditLog.Action.RECORD_CREATED,
                    summary=f"Issued parent link code ({code_hint}) for {student.student_number}",
                    actor=request.user,
                    request=request,
                    target_model="students.StudentLinkCode",
                    target_id=str(link_obj.public_id),
                    after_data={"code_hint": code_hint, "intended_email": intended_email},
                )
                generated_raw_code = raw_code
                messages.success(
                    request,
                    "Single-use linking code generated. Copy it below — for security it will not be displayed again.",
                )

        elif action == "revoke_link_code":
            code_id = request.POST.get("code_id")
            code_obj = get_object_or_404(StudentLinkCode, public_id=code_id, student=student)
            code_obj.revoked = True
            code_obj.save(update_fields=["revoked"])
            log_audit_event(
                action=AuditLog.Action.RECORD_UPDATED,
                summary=f"Revoked link code {code_obj.code_hint} for {student.student_number}",
                actor=request.user,
                request=request,
                target_model="students.StudentLinkCode",
                target_id=str(code_obj.public_id),
            )
            messages.info(request, f"Link code {code_obj.code_hint} has been revoked.")
            return redirect("students:admin_student_detail", public_id=student.public_id)

        elif action == "unlink_parent":
            link_id = request.POST.get("link_id")
            parent_link = get_object_or_404(ParentChildLink, public_id=link_id, student=student)
            parent_email = parent_link.parent.email
            parent_link.delete()
            log_audit_event(
                action=AuditLog.Action.RECORD_DELETED,
                summary=f"Unlinked parent {parent_email} from {student.student_number}",
                actor=request.user,
                request=request,
                target_model="students.ParentChildLink",
                target_id=str(link_id),
            )
            messages.info(request, f"Unlinked parent account {parent_email}.")
            return redirect("students:admin_student_detail", public_id=student.public_id)

    guardians = student.guardians.all()
    parent_links = student.parent_links.select_related("parent").all()
    link_codes = student.link_codes.select_related("used_by", "created_by").all()[:10]

    return render(
        request,
        "portals/students/admin_student_detail.html",
        {
            "portal_title": f"Student: {student.full_name}",
            "student": student,
            "can_edit": can_edit,
            "student_form": student_form,
            "guardian_form": guardian_form,
            "link_code_form": link_code_form,
            "guardians": guardians,
            "parent_links": parent_links,
            "link_codes": link_codes,
            "generated_raw_code": generated_raw_code,
        },
    )


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def student_export_csv_view(request):
    qs, filters = _filtered_students_queryset(request)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="hillside-students.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "Student Number",
            "First Name",
            "Last Name",
            "Date of Birth",
            "Gender",
            "Class",
            "Grade Level",
            "Status",
            "Photo Consent",
            "Medical Alert",
            "Primary Guardian",
            "Guardian Phone",
        ]
    )

    exported_count = 0
    for s in qs:
        primary = next((g for g in s.guardians.all() if g.is_primary), None) or (
            s.guardians.all()[0] if s.guardians.all() else None
        )
        writer.writerow(
            [
                csv_safe_cell(s.student_number),
                csv_safe_cell(s.first_name),
                csv_safe_cell(s.last_name),
                csv_safe_cell(s.date_of_birth.isoformat()),
                csv_safe_cell(s.get_gender_display()),
                csv_safe_cell(s.current_class.name if s.current_class else "Unassigned"),
                csv_safe_cell(s.current_class.grade_level.name if s.current_class else ""),
                csv_safe_cell(s.get_enrollment_status_display()),
                csv_safe_cell("Yes" if s.photo_consent else "No"),
                csv_safe_cell("Yes" if s.has_medical_alert else "No"),
                csv_safe_cell(primary.full_name if primary else ""),
                csv_safe_cell(primary.phone if primary else ""),
            ]
        )
        exported_count += 1

    log_audit_event(
        action=AuditLog.Action.EXPORT_DATA,
        summary=f"Exported {exported_count} student records to CSV",
        actor=request.user,
        request=request,
        target_model="students.Student",
        target_id="csv-export",
        after_data={"count": exported_count, "filters": filters},
    )
    return response


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def classes_manage_view(request):
    can_edit = request.user.role == User.Role.ADMIN or request.user.is_superuser
    class_form = SchoolClassForm(prefix="cls")
    assignment_form = SubjectAssignmentForm(prefix="asgn")

    if request.method == "POST":
        if not can_edit:
            log_audit_event(
                action=AuditLog.Action.PERMISSION_DENIED,
                summary="Read-only user attempted class management change",
                actor=request.user,
                request=request,
                target_model="school.SchoolClass",
            )
            raise PermissionDenied("Only School Office Administrators can modify classes.")

        action = request.POST.get("action", "")
        if action == "create_class":
            class_form = SchoolClassForm(request.POST, prefix="cls")
            if class_form.is_valid():
                sc = class_form.save()
                log_audit_event(
                    action=AuditLog.Action.RECORD_CREATED,
                    summary=f"Created class {sc.name} ({sc.academic_year.year})",
                    actor=request.user,
                    request=request,
                    target_model="school.SchoolClass",
                    target_id=str(sc.public_id),
                )
                messages.success(request, f"Class {sc.name} created.")
                return redirect("students:admin_classes")

        elif action == "assign_subject":
            assignment_form = SubjectAssignmentForm(request.POST, prefix="asgn")
            if assignment_form.is_valid():
                sa = assignment_form.save()
                log_audit_event(
                    action=AuditLog.Action.RECORD_CREATED,
                    summary=f"Assigned {sa.subject.name} in {sa.school_class.name}",
                    actor=request.user,
                    request=request,
                    target_model="school.SubjectAssignment",
                    target_id=str(sa.public_id),
                )
                messages.success(request, f"Assigned {sa.subject.name} to {sa.school_class.name}.")
                return redirect("students:admin_classes")

        elif action == "remove_assignment":
            asgn_id = request.POST.get("assignment_id")
            sa = get_object_or_404(SubjectAssignment, public_id=asgn_id)
            label = str(sa)
            sa.delete()
            log_audit_event(
                action=AuditLog.Action.RECORD_DELETED,
                summary=f"Removed subject assignment {label}",
                actor=request.user,
                request=request,
                target_model="school.SubjectAssignment",
                target_id=str(asgn_id),
            )
            messages.info(request, f"Removed assignment: {label}.")
            return redirect("students:admin_classes")

    classes = (
        SchoolClass.objects.select_related("academic_year", "grade_level", "class_teacher")
        .prefetch_related("subject_assignments__subject", "subject_assignments__teacher", "students")
        .all()
    )
    return render(
        request,
        "portals/students/admin_classes.html",
        {
            "portal_title": "Classes & Teacher Assignments",
            "classes": classes,
            "class_form": class_form,
            "assignment_form": assignment_form,
            "can_edit": can_edit,
        },
    )


@role_required(User.Role.ADMIN)
def class_rollover_view(request):
    form = RolloverForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        source_class = form.cleaned_data["source_class"]
        destination_class = form.cleaned_data["destination_class"]
        mark_graduated = form.cleaned_data["mark_graduated"]

        active_students = Student.objects.filter(
            current_class=source_class,
            enrollment_status=Student.Status.ACTIVE,
        )
        count = active_students.count()

        if count == 0:
            messages.warning(request, f"No active students found in {source_class.name}.")
        else:
            with transaction.atomic():
                if mark_graduated:
                    active_students.update(enrollment_status=Student.Status.GRADUATED)
                    summary = f"Graduated {count} active students from {source_class.name}"
                    msg = f"Marked {count} student(s) in {source_class.name} as Graduated."
                else:
                    active_students.update(current_class=destination_class)
                    summary = f"Promoted {count} students from {source_class.name} to {destination_class.name}"
                    msg = f"Promoted {count} student(s) from {source_class.name} to {destination_class.name}."

            log_audit_event(
                action=AuditLog.Action.RECORD_UPDATED,
                summary=summary,
                actor=request.user,
                request=request,
                target_model="school.SchoolClass",
                target_id=str(source_class.public_id),
                after_data={
                    "count": count,
                    "source": source_class.name,
                    "destination": destination_class.name if destination_class else "Graduated",
                },
            )
            messages.success(request, msg)
            return redirect("students:admin_rollover")

    classes = SchoolClass.objects.filter(is_active=True).select_related("grade_level", "academic_year")
    return render(
        request,
        "portals/students/admin_rollover.html",
        {
            "portal_title": "End-of-Year Class Rollover",
            "form": form,
            "classes": classes,
        },
    )


# ---------------------------------------------------------------------------
# Teacher Portal: Assigned Classes & Scoped Student Profiles
# ---------------------------------------------------------------------------


@role_required(User.Role.TEACHER)
def teacher_classes_view(request):
    assigned_classes = _teacher_assigned_classes_qs(request.user).prefetch_related(
        "subject_assignments__subject",
        "students",
    )
    return render(
        request,
        "portals/students/teacher_classes.html",
        {
            "portal_title": "My Classes & Rosters",
            "assigned_classes": assigned_classes,
        },
    )


@role_required(User.Role.TEACHER)
def teacher_class_roster_view(request, public_id):
    school_class = get_object_or_404(
        SchoolClass.objects.select_related("academic_year", "grade_level", "class_teacher"),
        public_id=public_id,
    )
    _verify_teacher_class_access(request, school_class)

    students = (
        Student.objects.filter(current_class=school_class, enrollment_status=Student.Status.ACTIVE)
        .prefetch_related("guardians")
        .order_by("last_name", "first_name")
    )
    teacher_subjects = SubjectAssignment.objects.filter(
        school_class=school_class,
        teacher=request.user,
    ).select_related("subject")

    return render(
        request,
        "portals/students/teacher_class_roster.html",
        {
            "portal_title": f"Class Roster — {school_class.name}",
            "school_class": school_class,
            "students": students,
            "teacher_subjects": teacher_subjects,
        },
    )


@role_required(User.Role.TEACHER)
def teacher_student_detail_view(request, public_id):
    student = get_object_or_404(
        Student.objects.select_related("current_class__grade_level", "current_class__class_teacher"),
        public_id=public_id,
    )
    _verify_teacher_class_access(request, student.current_class)
    guardians = student.guardians.all()

    return render(
        request,
        "portals/students/teacher_student_detail.html",
        {
            "portal_title": f"Learner Profile — {student.full_name}",
            "student": student,
            "guardians": guardians,
        },
    )


# ---------------------------------------------------------------------------
# Parent Portal: Linked Children & One-Time Link Code Redemption
# ---------------------------------------------------------------------------


@role_required(User.Role.PARENT)
def parent_children_view(request):
    links = (
        ParentChildLink.objects.filter(parent=request.user)
        .select_related(
            "student__current_class__grade_level",
            "student__current_class__academic_year",
            "student__current_class__class_teacher",
        )
        .prefetch_related("student__guardians")
    )
    return render(
        request,
        "portals/students/parent_children.html",
        {
            "portal_title": "My Linked Children",
            "child_links": links,
        },
    )


@role_required(User.Role.PARENT)
def parent_child_detail_view(request, public_id):
    student = get_object_or_404(
        Student.objects.select_related(
            "current_class__grade_level",
            "current_class__academic_year",
            "current_class__class_teacher",
        ),
        public_id=public_id,
    )
    link = _verify_parent_student_link(request, student)

    if request.method == "POST" and request.POST.get("action") == "toggle_photo_consent":
        previous = student.photo_consent
        student.photo_consent = not previous
        student.save(update_fields=["photo_consent", "updated_at"])
        log_audit_event(
            action=AuditLog.Action.RECORD_UPDATED,
            summary=f"Parent updated photo consent for {student.student_number} to {student.photo_consent}",
            actor=request.user,
            request=request,
            target_model="students.Student",
            target_id=str(student.public_id),
            before_data={"photo_consent": previous},
            after_data={"photo_consent": student.photo_consent},
        )
        messages.success(
            request,
            "Photo consent preference updated.",
        )
        return redirect("students:parent_child_detail", public_id=student.public_id)

    guardians = student.guardians.all()
    subject_assignments = (
        SubjectAssignment.objects.filter(school_class=student.current_class)
        .select_related("subject", "teacher")
        if student.current_class
        else []
    )
    return render(
        request,
        "portals/students/parent_child_detail.html",
        {
            "portal_title": f"{student.full_name} — Student Profile",
            "student": student,
            "link": link,
            "guardians": guardians,
            "subject_assignments": subject_assignments,
        },
    )


@role_required(User.Role.PARENT)
def parent_link_child_view(request):
    form = ParentLinkCodeRedeemForm(request.POST or None)
    if request.method == "POST":
        if not check_rate_limit(request, "redeem_link_code", limit=6, window_seconds=300):
            log_audit_event(
                action=AuditLog.Action.PERMISSION_DENIED,
                summary="Parent link code redemption throttled due to repeated attempts",
                actor=request.user,
                request=request,
                target_model="students.StudentLinkCode",
            )
            messages.error(
                request,
                "Too many code attempts. Please wait 5 minutes or contact the School Office.",
            )
            return render(
                request,
                "portals/students/parent_link_child.html",
                {"portal_title": "Link a Child", "form": form},
                status=429,
            )

        if form.is_valid():
            digest = hash_link_code(form.cleaned_data["link_code"])
            with transaction.atomic():
                code_obj = (
                    StudentLinkCode.objects.select_for_update()
                    .select_related("student", "created_by")
                    .filter(code_hash=digest)
                    .first()
                )
                if code_obj is None or not code_obj.is_valid:
                    log_audit_event(
                        action=AuditLog.Action.PERMISSION_DENIED,
                        summary="Invalid, expired, or already used parent link code submitted",
                        actor=request.user,
                        request=request,
                        target_model="students.StudentLinkCode",
                    )
                    form.add_error(
                        "link_code",
                        "That code is invalid, expired, or has already been redeemed. Please ask the School Office for a new code.",
                    )
                elif code_obj.intended_email and code_obj.intended_email.lower() != request.user.email.lower():
                    log_audit_event(
                        action=AuditLog.Action.PERMISSION_DENIED,
                        summary="Parent link code intended for another email address",
                        actor=request.user,
                        request=request,
                        target_model="students.StudentLinkCode",
                        target_id=str(code_obj.public_id),
                    )
                    form.add_error(
                        "link_code",
                        "This code was issued for a different email address. Contact the School Office if you changed your email.",
                    )
                else:
                    link, created = ParentChildLink.objects.get_or_create(
                        parent=request.user,
                        student=code_obj.student,
                        defaults={
                            "relationship": code_obj.relationship,
                            "linked_by": code_obj.created_by,
                        },
                    )
                    code_obj.used_at = timezone.now()
                    code_obj.used_by = request.user
                    code_obj.save(update_fields=["used_at", "used_by"])

                    log_audit_event(
                        action=AuditLog.Action.RECORD_CREATED,
                        summary=f"Parent {request.user.email} linked to student {code_obj.student.student_number}",
                        actor=request.user,
                        request=request,
                        target_model="students.ParentChildLink",
                        target_id=str(link.public_id),
                        after_data={"student_number": code_obj.student.student_number, "created": created},
                    )
                    messages.success(
                        request,
                        f"{code_obj.student.full_name} is now linked to your Parent Portal.",
                    )
                    return redirect("students:parent_child_detail", public_id=code_obj.student.public_id)

    return render(
        request,
        "portals/students/parent_link_child.html",
        {
            "portal_title": "Link a Child",
            "form": form,
        },
    )
