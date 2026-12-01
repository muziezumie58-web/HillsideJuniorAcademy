"""Phase 3 academics views: assessments, mark entry, term reports, approvals, and PDF downloads."""

from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.school.models import GradeLevel, GradingBand, GradingScale, SchoolClass, Term
from apps.students.models import Student
from apps.students.views import (
    _teacher_assigned_classes_qs,
    _verify_parent_student_link,
    _verify_teacher_class_access,
)

from .forms import AssessmentForm, GradingBandForm
from .models import Assessment, StudentMark, TermReport
from .pdf import generate_report_card_pdf
from .services import compute_student_term_summary


def _resolve_term(request, fallback_year=None) -> Term | None:
    term_id = (request.GET.get("term") or request.POST.get("term") or "").strip()
    if term_id:
        found = Term.objects.select_related("academic_year").filter(public_id=term_id).first()
        if found:
            return found
    if fallback_year is not None:
        yr_term = (
            Term.objects.select_related("academic_year")
            .filter(academic_year=fallback_year, is_current=True)
            .first()
            or Term.objects.select_related("academic_year").filter(academic_year=fallback_year).first()
        )
        if yr_term:
            return yr_term
    return (
        Term.objects.select_related("academic_year").filter(is_current=True).first()
        or Term.objects.select_related("academic_year").first()
    )


def _next_term_default(term: Term) -> date | None:
    next_t = (
        Term.objects.filter(academic_year=term.academic_year, number__gt=term.number)
        .order_by("number")
        .first()
    )
    if next_t:
        return next_t.start_date
    later_t = (
        Term.objects.filter(academic_year__year__gt=term.academic_year.year)
        .order_by("academic_year__year", "number")
        .first()
    )
    return later_t.start_date if later_t else None


# ---------------------------------------------------------------------------
# Teacher Portal: Assessments, Mark Entry & Term Report Comments
# ---------------------------------------------------------------------------


@role_required(User.Role.TEACHER)
def teacher_academics_home_view(request):
    """List teacher's assigned classes with links to assessments, marks, and term reports."""
    terms = Term.objects.select_related("academic_year").all()
    selected_term = _resolve_term(request)
    assigned_classes = _teacher_assigned_classes_qs(request.user)

    class_rows = []
    for sc in assigned_classes:
        assessment_count = (
            Assessment.objects.filter(school_class=sc, term=selected_term).count()
            if selected_term
            else 0
        )
        submitted_or_higher = (
            TermReport.objects.filter(
                school_class=sc,
                term=selected_term,
                status__in=[
                    TermReport.Status.SUBMITTED,
                    TermReport.Status.APPROVED,
                    TermReport.Status.RELEASED,
                ],
            ).count()
            if selected_term
            else 0
        )
        class_rows.append(
            {
                "school_class": sc,
                "active_students": sc.students.filter(enrollment_status=Student.Status.ACTIVE).count(),
                "assessment_count": assessment_count,
                "submitted_or_higher": submitted_or_higher,
            }
        )

    return render(
        request,
        "portals/academics/teacher_academics_home.html",
        {
            "portal_title": "Marks, Assessments & Report Cards",
            "terms": terms,
            "selected_term": selected_term,
            "class_rows": class_rows,
        },
    )


@role_required(User.Role.TEACHER)
def teacher_class_assessments_view(request, class_id):
    """View and create assessments for an assigned class and term."""
    school_class = get_object_or_404(
        SchoolClass.objects.select_related("academic_year", "grade_level", "class_teacher"),
        public_id=class_id,
    )
    _verify_teacher_class_access(request, school_class)

    terms = Term.objects.select_related("academic_year").all()
    selected_term = _resolve_term(request, fallback_year=school_class.academic_year)
    form = AssessmentForm(request.POST or None)

    if request.method == "POST":
        if selected_term is None:
            messages.error(request, "No active school term selected.")
            return redirect("academics:teacher_class_assessments", class_id=school_class.public_id)

        if selected_term.marks_locked:
            log_audit_event(
                action=AuditLog.Action.PERMISSION_DENIED,
                summary=f"Blocked assessment creation while {selected_term.name} marks are locked",
                actor=request.user,
                request=request,
                target_model="school.Term",
                target_id=str(selected_term.public_id),
            )
            raise PermissionDenied("Marks for this term are locked. Contact the School Office.")

        if form.is_valid():
            assessment = form.save(commit=False)
            assessment.school_class = school_class
            assessment.term = selected_term
            assessment.created_by = request.user
            try:
                assessment.full_clean()
                assessment.save()
            except ValidationError as exc:
                form.add_error(None, exc.message_dict if hasattr(exc, "message_dict") else str(exc))
            else:
                log_audit_event(
                    action=AuditLog.Action.RECORD_CREATED,
                    summary=f"Created assessment '{assessment.title}' for {school_class.name} ({assessment.subject.name})",
                    actor=request.user,
                    request=request,
                    target_model="academics.Assessment",
                    target_id=str(assessment.public_id),
                )
                messages.success(
                    request,
                    f"Assessment '{assessment.title}' created. Enter learner scores below.",
                )
                return redirect(
                    "academics:teacher_mark_entry",
                    assessment_id=assessment.public_id,
                )

    assessments = (
        Assessment.objects.filter(school_class=school_class, term=selected_term)
        .select_related("subject", "created_by")
        .prefetch_related("marks")
        if selected_term
        else Assessment.objects.none()
    )
    active_student_count = school_class.students.filter(
        enrollment_status=Student.Status.ACTIVE
    ).count()

    return render(
        request,
        "portals/academics/teacher_class_assessments.html",
        {
            "portal_title": f"Assessments — {school_class.name}",
            "school_class": school_class,
            "terms": terms,
            "selected_term": selected_term,
            "form": form,
            "assessments": assessments,
            "active_student_count": active_student_count,
        },
    )


@role_required(User.Role.TEACHER)
def teacher_mark_entry_view(request, assessment_id):
    """Spreadsheet-style mark entry for an assessment with max-score & term-lock guards."""
    assessment = get_object_or_404(
        Assessment.objects.select_related(
            "school_class__grade_level",
            "school_class__academic_year",
            "subject",
            "term__academic_year",
        ),
        public_id=assessment_id,
    )
    _verify_teacher_class_access(request, assessment.school_class)

    students = list(
        Student.objects.filter(
            current_class=assessment.school_class,
            enrollment_status=Student.Status.ACTIVE,
        ).order_by("last_name", "first_name")
    )

    row_errors: dict[str, str] = {}

    if request.method == "POST":
        if assessment.term.marks_locked:
            log_audit_event(
                action=AuditLog.Action.PERMISSION_DENIED,
                summary=f"Blocked mark edit on locked term {assessment.term.name} ({assessment.title})",
                actor=request.user,
                request=request,
                target_model="academics.Assessment",
                target_id=str(assessment.public_id),
            )
            raise PermissionDenied("Marks for this term are locked and cannot be edited.")

        parsed_rows: list[tuple[Student, Decimal | None, str]] = []
        for student in students:
            key = str(student.public_id)
            raw_score = (request.POST.get(f"score_{key}") or "").strip()
            raw_remark = (request.POST.get(f"remark_{key}") or "").strip()
            if raw_score == "":
                parsed_rows.append((student, None, raw_remark))
                continue
            try:
                val = Decimal(raw_score)
            except (InvalidOperation, ValueError):
                row_errors[key] = "Enter a valid number."
                continue
            if val < 0 or val > assessment.max_score:
                row_errors[key] = f"Score must be between 0 and {assessment.max_score}."
                continue
            parsed_rows.append((student, val, raw_remark))

        if not row_errors:
            saved_count = 0
            with transaction.atomic():
                for student, val, raw_remark in parsed_rows:
                    if val is None:
                        continue
                    StudentMark.objects.update_or_create(
                        assessment=assessment,
                        student=student,
                        defaults={
                            "score": val,
                            "remark": raw_remark,
                            "entered_by": request.user,
                        },
                    )
                    saved_count += 1

            log_audit_event(
                action=AuditLog.Action.MARK_MODIFIED,
                summary=f"Saved {saved_count} mark(s) for {assessment.school_class.name} · {assessment.subject.name} · {assessment.title}",
                actor=request.user,
                request=request,
                target_model="academics.Assessment",
                target_id=str(assessment.public_id),
                after_data={"saved_count": saved_count, "max_score": str(assessment.max_score)},
            )
            messages.success(
                request,
                f"Saved marks for {saved_count} learner(s) in {assessment.title}.",
            )
            return redirect("academics:teacher_mark_entry", assessment_id=assessment.public_id)
        else:
            messages.error(request, "Please correct the highlighted score errors below.")

    existing = {
        m.student_id: m
        for m in StudentMark.objects.filter(assessment=assessment).select_related("student")
    }
    student_rows = []
    for student in students:
        key = str(student.public_id)
        mark = existing.get(student.id)
        submitted_val = (
            request.POST.get(f"score_{key}", "")
            if request.method == "POST"
            else (str(mark.score) if mark else "")
        )
        submitted_remark = (
            request.POST.get(f"remark_{key}", "")
            if request.method == "POST"
            else (mark.remark if mark else "")
        )
        student_rows.append(
            {
                "student": student,
                "mark": mark,
                "score_value": submitted_val,
                "remark_value": submitted_remark,
                "error": row_errors.get(key),
            }
        )

    return render(
        request,
        "portals/academics/teacher_mark_entry.html",
        {
            "portal_title": f"Mark Entry — {assessment.title}",
            "assessment": assessment,
            "school_class": assessment.school_class,
            "student_rows": student_rows,
        },
    )


@role_required(User.Role.TEACHER)
def teacher_class_reports_view(request, class_id):
    """Class teacher comments, conduct/effort ratings, and submission for Headmistress review."""
    school_class = get_object_or_404(
        SchoolClass.objects.select_related("academic_year", "grade_level", "class_teacher"),
        public_id=class_id,
    )
    _verify_teacher_class_access(request, school_class)

    terms = Term.objects.select_related("academic_year").all()
    selected_term = _resolve_term(request, fallback_year=school_class.academic_year)

    students = list(
        Student.objects.filter(
            current_class=school_class,
            enrollment_status=Student.Status.ACTIVE,
        ).order_by("last_name", "first_name")
    )

    if request.method == "POST" and selected_term is not None:
        if selected_term.marks_locked:
            log_audit_event(
                action=AuditLog.Action.PERMISSION_DENIED,
                summary=f"Blocked term report edit on locked term {selected_term.name}",
                actor=request.user,
                request=request,
                target_model="school.Term",
                target_id=str(selected_term.public_id),
            )
            raise PermissionDenied("This term is locked by the School Office.")

        submit_action = request.POST.get("submit_action", "save_draft")
        valid_conduct = {c[0] for c in TermReport.ConductRating.choices}
        valid_effort = {e[0] for e in TermReport.EffortRating.choices}
        default_next = _next_term_default(selected_term)
        updated_count = 0

        with transaction.atomic():
            for student in students:
                key = str(student.public_id)
                report, _ = TermReport.objects.get_or_create(
                    student=student,
                    term=selected_term,
                    defaults={
                        "school_class": school_class,
                        "next_term_begins": default_next,
                        "updated_by": request.user,
                    },
                )
                # Once released or approved by Headmistress, teacher cannot silently overwrite
                if report.status in (TermReport.Status.APPROVED, TermReport.Status.RELEASED):
                    continue

                comment = (request.POST.get(f"comment_{key}") or "").strip()
                conduct = request.POST.get(f"conduct_{key}", report.conduct_grade)
                effort = request.POST.get(f"effort_{key}", report.effort_grade)

                if conduct in valid_conduct:
                    report.conduct_grade = conduct
                if effort in valid_effort:
                    report.effort_grade = effort
                report.class_teacher_comment = comment
                report.school_class = school_class
                if report.next_term_begins is None:
                    report.next_term_begins = default_next
                if submit_action == "submit_review":
                    report.status = TermReport.Status.SUBMITTED
                report.updated_by = request.user
                report.save()
                updated_count += 1

        log_audit_event(
            action=AuditLog.Action.MARK_MODIFIED,
            summary=(
                f"Teacher updated {updated_count} report card(s) in {school_class.name} "
                f"({selected_term.name}; action={submit_action})"
            ),
            actor=request.user,
            request=request,
            target_model="academics.TermReport",
            target_id=str(school_class.public_id),
        )
        if submit_action == "submit_review":
            messages.success(
                request,
                f"Submitted {updated_count} report card(s) in {school_class.name} for Headmistress approval.",
            )
        else:
            messages.success(
                request,
                f"Saved draft comments for {updated_count} learner(s) in {school_class.name}.",
            )
        return redirect(f"{request.path}?term={selected_term.public_id}")

    existing_reports = (
        {
            r.student_id: r
            for r in TermReport.objects.filter(term=selected_term, student__in=students)
        }
        if selected_term
        else {}
    )

    rows = []
    for student in students:
        report = existing_reports.get(student.id)
        summary = compute_student_term_summary(student, selected_term, school_class=school_class) if selected_term else None
        rows.append(
            {
                "student": student,
                "report": report,
                "summary": summary,
            }
        )

    return render(
        request,
        "portals/academics/teacher_class_reports.html",
        {
            "portal_title": f"Term Reports — {school_class.name}",
            "school_class": school_class,
            "terms": terms,
            "selected_term": selected_term,
            "rows": rows,
            "conduct_choices": TermReport.ConductRating.choices,
            "effort_choices": TermReport.EffortRating.choices,
        },
    )


# ---------------------------------------------------------------------------
# Admin & Headmistress Oversight: Term Lock, Grading Scale, Approvals & Release
# ---------------------------------------------------------------------------


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def admin_academics_overview_view(request):
    """School-wide report card review, Headmistress comments, approval, parent release & term lock."""
    terms = Term.objects.select_related("academic_year").all()
    selected_term = _resolve_term(request)
    classes = list(
        SchoolClass.objects.filter(is_active=True)
        .select_related("grade_level", "academic_year", "class_teacher")
        .order_by("grade_level__sort_order", "name")
    )
    selected_class_id = (request.GET.get("class_id") or request.POST.get("class_id") or "").strip()
    selected_class = (
        SchoolClass.objects.filter(public_id=selected_class_id).first()
        if selected_class_id
        else (classes[0] if classes else None)
    )

    primary_scale = (
        GradingScale.objects.filter(stage=GradeLevel.Stage.PRIMARY, is_default=True).first()
        or GradingScale.objects.first()
    )

    if request.method == "POST":
        action = request.POST.get("action", "")

        if action == "toggle_marks_lock" and selected_term is not None:
            previous = selected_term.marks_locked
            selected_term.marks_locked = not previous
            selected_term.save(update_fields=["marks_locked"])
            log_audit_event(
                action=AuditLog.Action.RECORD_UPDATED,
                summary=(
                    f"{'Locked' if selected_term.marks_locked else 'Unlocked'} marks for "
                    f"{selected_term.name} ({selected_term.academic_year.year})"
                ),
                actor=request.user,
                request=request,
                target_model="school.Term",
                target_id=str(selected_term.public_id),
                before_data={"marks_locked": previous},
                after_data={"marks_locked": selected_term.marks_locked},
            )
            messages.success(
                request,
                f"Marks for {selected_term.name} are now {'LOCKED' if selected_term.marks_locked else 'OPEN'}.",
            )
            redirect_url = f"{request.path}?term={selected_term.public_id}"
            if selected_class:
                redirect_url += f"&class_id={selected_class.public_id}"
            return redirect(redirect_url)

        elif action == "update_band":
            band_id = request.POST.get("band_id")
            band = get_object_or_404(GradingBand, id=band_id)
            band_form = GradingBandForm(request.POST, instance=band)
            if band_form.is_valid():
                band_form.save()
                log_audit_event(
                    action=AuditLog.Action.RECORD_UPDATED,
                    summary=f"Updated grading band {band.grade_symbol} ({band.min_percentage}–{band.max_percentage}%)",
                    actor=request.user,
                    request=request,
                    target_model="school.GradingBand",
                    target_id=str(band.id),
                )
                messages.success(request, f"Updated grading band {band.grade_symbol}.")
            else:
                messages.error(request, "Invalid grading band thresholds.")
            redirect_url = f"{request.path}?term={selected_term.public_id}" if selected_term else request.path
            if selected_class:
                redirect_url += f"&class_id={selected_class.public_id}"
            return redirect(redirect_url)

        elif action == "update_single_report" and selected_term is not None:
            report_id = request.POST.get("report_id")
            report = get_object_or_404(TermReport, public_id=report_id)
            workflow = request.POST.get("workflow", "save")
            report.headmistress_comment = (request.POST.get("headmistress_comment") or "").strip()
            next_date_raw = (request.POST.get("next_term_begins") or "").strip()
            if next_date_raw:
                try:
                    report.next_term_begins = date.fromisoformat(next_date_raw)
                except ValueError:
                    pass

            now = timezone.now()
            if workflow == "approve":
                report.status = TermReport.Status.APPROVED
                report.approved_by = request.user
                report.approved_at = now
            elif workflow == "release":
                report.status = TermReport.Status.RELEASED
                if not report.approved_by:
                    report.approved_by = request.user
                    report.approved_at = now
                report.released_at = now
            elif workflow == "unrelease":
                report.status = TermReport.Status.APPROVED
                report.released_at = None

            report.updated_by = request.user
            report.save()

            log_audit_event(
                action=AuditLog.Action.MARK_MODIFIED,
                summary=f"Report workflow '{workflow}' for {report.student.student_number} ({report.term.name})",
                actor=request.user,
                request=request,
                target_model="academics.TermReport",
                target_id=str(report.public_id),
                after_data={"status": report.status},
            )
            messages.success(
                request,
                f"Updated report card for {report.student.full_name} ({report.get_status_display()}).",
            )
            redirect_url = f"{request.path}?term={selected_term.public_id}"
            if selected_class:
                redirect_url += f"&class_id={selected_class.public_id}"
            return redirect(redirect_url)

        elif action == "bulk_release_class" and selected_term is not None and selected_class is not None:
            now = timezone.now()
            active_students = list(
                Student.objects.filter(
                    current_class=selected_class,
                    enrollment_status=Student.Status.ACTIVE,
                )
            )
            default_next = _next_term_default(selected_term)
            released_count = 0
            with transaction.atomic():
                for student in active_students:
                    report, _ = TermReport.objects.get_or_create(
                        student=student,
                        term=selected_term,
                        defaults={
                            "school_class": selected_class,
                            "next_term_begins": default_next,
                            "updated_by": request.user,
                        },
                    )
                    report.school_class = selected_class
                    if not report.next_term_begins:
                        report.next_term_begins = default_next
                    if not report.approved_by:
                        report.approved_by = request.user
                        report.approved_at = now
                    report.status = TermReport.Status.RELEASED
                    report.released_at = now
                    report.updated_by = request.user
                    report.save()
                    released_count += 1

            log_audit_event(
                action=AuditLog.Action.MARK_MODIFIED,
                summary=f"Bulk released {released_count} report card(s) for {selected_class.name} ({selected_term.name})",
                actor=request.user,
                request=request,
                target_model="academics.TermReport",
                target_id=str(selected_class.public_id),
            )
            messages.success(
                request,
                f"Released {released_count} report card(s) for {selected_class.name} to the Parent Portal.",
            )
            return redirect(
                f"{request.path}?term={selected_term.public_id}&class_id={selected_class.public_id}"
            )

    report_rows = []
    if selected_term and selected_class:
        students = list(
            Student.objects.filter(
                current_class=selected_class,
                enrollment_status=Student.Status.ACTIVE,
            ).order_by("last_name", "first_name")
        )
        existing_reports = {
            r.student_id: r
            for r in TermReport.objects.filter(term=selected_term, student__in=students)
        }
        default_next = _next_term_default(selected_term)
        for student in students:
            report = existing_reports.get(student.id)
            if report is None:
                report = TermReport.objects.create(
                    student=student,
                    term=selected_term,
                    school_class=selected_class,
                    next_term_begins=default_next,
                    updated_by=request.user,
                )
            summary = compute_student_term_summary(student, selected_term, school_class=selected_class)
            report_rows.append(
                {
                    "student": student,
                    "report": report,
                    "summary": summary,
                }
            )

    scale_bands = list(primary_scale.bands.order_by("-min_percentage")) if primary_scale else []
    status_counts = {
        "total": TermReport.objects.filter(term=selected_term).count() if selected_term else 0,
        "submitted": TermReport.objects.filter(term=selected_term, status=TermReport.Status.SUBMITTED).count() if selected_term else 0,
        "approved": TermReport.objects.filter(term=selected_term, status=TermReport.Status.APPROVED).count() if selected_term else 0,
        "released": TermReport.objects.filter(term=selected_term, status=TermReport.Status.RELEASED).count() if selected_term else 0,
    }

    return render(
        request,
        "portals/academics/admin_academics_overview.html",
        {
            "portal_title": "Academics, Report Approvals & Grading Scale",
            "terms": terms,
            "selected_term": selected_term,
            "classes": classes,
            "selected_class": selected_class,
            "report_rows": report_rows,
            "primary_scale": primary_scale,
            "scale_bands": scale_bands,
            "status_counts": status_counts,
        },
    )


# ---------------------------------------------------------------------------
# PDF Report Cards & Parent Academics Portal
# ---------------------------------------------------------------------------


@role_required(User.Role.TEACHER, User.Role.ADMIN, User.Role.HEADMISTRESS)
def staff_report_pdf_view(request, report_id):
    """Allow assigned teachers, Admins, and Headmistress to preview/print any term report PDF."""
    report = get_object_or_404(
        TermReport.objects.select_related(
            "student",
            "term__academic_year",
            "school_class__grade_level",
            "school_class__class_teacher",
        ),
        public_id=report_id,
    )
    if request.user.role == User.Role.TEACHER:
        _verify_teacher_class_access(request, report.school_class)

    pdf_bytes = generate_report_card_pdf(report)
    filename = f"Hillside-Report-{report.student.student_number}-{report.term.name.replace(' ', '')}.pdf"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


@role_required(User.Role.PARENT)
def parent_child_academics_view(request, public_id):
    """Parent portal view showing ONLY officially released term reports for a linked child."""
    student = get_object_or_404(
        Student.objects.select_related(
            "current_class__grade_level",
            "current_class__academic_year",
            "current_class__class_teacher",
        ),
        public_id=public_id,
    )
    _verify_parent_student_link(request, student)

    released_reports = list(
        TermReport.objects.filter(
            student=student,
            status=TermReport.Status.RELEASED,
        )
        .select_related("term__academic_year", "school_class__grade_level", "school_class__class_teacher")
        .order_by("-term__academic_year__year", "-term__number")
    )

    selected_id = (request.GET.get("report") or "").strip()
    active_report = (
        next((r for r in released_reports if str(r.public_id) == selected_id), None)
        or (released_reports[0] if released_reports else None)
    )
    summary = (
        compute_student_term_summary(
            student,
            active_report.term,
            school_class=active_report.school_class,
        )
        if active_report
        else None
    )

    return render(
        request,
        "portals/academics/parent_child_academics.html",
        {
            "portal_title": f"{student.full_name} — Report Cards",
            "student": student,
            "released_reports": released_reports,
            "active_report": active_report,
            "summary": summary,
        },
    )


@role_required(User.Role.PARENT)
def parent_report_pdf_view(request, public_id, report_id):
    """Download released PDF report card for a parent's linked child (blocks unreleased reports)."""
    student = get_object_or_404(Student, public_id=public_id)
    _verify_parent_student_link(request, student)

    report = get_object_or_404(
        TermReport.objects.select_related(
            "student",
            "term__academic_year",
            "school_class__grade_level",
            "school_class__class_teacher",
        ),
        public_id=report_id,
        student=student,
    )
    if report.status != TermReport.Status.RELEASED:
        log_audit_event(
            action=AuditLog.Action.PERMISSION_DENIED,
            summary=f"Parent attempted access to unreleased report card ({student.student_number}, {report.term.name})",
            actor=request.user,
            request=request,
            target_model="academics.TermReport",
            target_id=str(report.public_id),
        )
        raise PermissionDenied("This report card has not yet been released by the Headmistress.")

    pdf_bytes = generate_report_card_pdf(report)
    filename = f"Hillside-Report-{student.student_number}-{report.term.name.replace(' ', '')}.pdf"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
