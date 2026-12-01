"""Daily attendance views for Teacher, Admin/Headmistress, and Parent portals."""

from datetime import date

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.school.models import SchoolClass, Term
from apps.students.models import Student
from apps.students.views import (
    _teacher_assigned_classes_qs,
    _verify_parent_student_link,
    _verify_teacher_class_access,
)

from .models import AttendanceRecord


def _parse_selected_date(raw: str | None) -> date:
    if raw:
        try:
            return date.fromisoformat(raw.strip())
        except ValueError:
            pass
    return timezone.localdate()


def summarize_student_attendance(student: Student, term: Term | None) -> dict:
    """Compute present/late/absent/excused totals and rate for a learner in a term."""
    qs = AttendanceRecord.objects.filter(student=student)
    if term is not None:
        qs = qs.filter(term=term)
    records = list(qs)
    present = sum(1 for r in records if r.status == AttendanceRecord.Status.PRESENT)
    late = sum(1 for r in records if r.status == AttendanceRecord.Status.LATE)
    absent = sum(1 for r in records if r.status == AttendanceRecord.Status.ABSENT)
    excused = sum(1 for r in records if r.status == AttendanceRecord.Status.EXCUSED)
    total = len(records)
    attended = present + late
    rate = round((attended / total) * 100, 1) if total else 100.0
    return {
        "total_days": total,
        "present": present,
        "late": late,
        "absent": absent,
        "excused": excused,
        "attendance_rate": rate,
        "records": records,
    }


@role_required(User.Role.TEACHER)
def teacher_attendance_home_view(request):
    """List teacher's assigned classes with quick links to take today's register."""
    assigned_classes = _teacher_assigned_classes_qs(request.user)
    today = timezone.localdate()
    class_rows = []
    for sc in assigned_classes:
        active_count = sc.students.filter(enrollment_status=Student.Status.ACTIVE).count()
        marked_today = AttendanceRecord.objects.filter(school_class=sc, date=today).count()
        class_rows.append(
            {
                "school_class": sc,
                "active_count": active_count,
                "marked_today": marked_today,
            }
        )
    return render(
        request,
        "portals/attendance/teacher_attendance_home.html",
        {
            "portal_title": "Daily Attendance Registers",
            "today": today,
            "class_rows": class_rows,
        },
    )


@role_required(User.Role.TEACHER)
def teacher_attendance_register_view(request, class_id):
    """Take or edit daily attendance register for an assigned class."""
    school_class = get_object_or_404(
        SchoolClass.objects.select_related("academic_year", "grade_level", "class_teacher"),
        public_id=class_id,
    )
    _verify_teacher_class_access(request, school_class)

    selected_date = _parse_selected_date(request.GET.get("date") or request.POST.get("date"))
    current_term = (
        Term.objects.filter(academic_year=school_class.academic_year, is_current=True).first()
        or Term.objects.filter(academic_year=school_class.academic_year).first()
        or Term.objects.filter(is_current=True).first()
    )

    students = list(
        Student.objects.filter(
            current_class=school_class,
            enrollment_status=Student.Status.ACTIVE,
        ).order_by("last_name", "first_name")
    )

    if request.method == "POST":
        if current_term is None:
            messages.error(request, "No active school term is configured for this academic year.")
            return redirect("attendance:teacher_register", class_id=school_class.public_id)

        mark_all_present = request.POST.get("mark_all_present") == "1"
        valid_statuses = {choice[0] for choice in AttendanceRecord.Status.choices}
        counts = {s: 0 for s in valid_statuses}

        with transaction.atomic():
            for student in students:
                key = str(student.public_id)
                status = (
                    AttendanceRecord.Status.PRESENT
                    if mark_all_present
                    else request.POST.get(f"status_{key}", AttendanceRecord.Status.PRESENT)
                )
                if status not in valid_statuses:
                    status = AttendanceRecord.Status.PRESENT
                reason = "" if mark_all_present else request.POST.get(f"reason_{key}", "")

                AttendanceRecord.objects.update_or_create(
                    student=student,
                    date=selected_date,
                    defaults={
                        "school_class": school_class,
                        "term": current_term,
                        "status": status,
                        "reason": reason,
                        "recorded_by": request.user,
                    },
                )
                counts[status] += 1

        log_audit_event(
            action=AuditLog.Action.RECORD_UPDATED,
            summary=f"Attendance saved for {school_class.name} on {selected_date.isoformat()}",
            actor=request.user,
            request=request,
            target_model="attendance.AttendanceRecord",
            target_id=str(school_class.public_id),
            after_data={"date": selected_date.isoformat(), "counts": counts},
        )
        messages.success(
            request,
            f"Saved attendance for {len(students)} learner(s) in {school_class.name} ({selected_date:%d %b %Y}).",
        )
        return redirect(
            f"{request.path}?date={selected_date.isoformat()}"
        )

    existing = {
        rec.student_id: rec
        for rec in AttendanceRecord.objects.filter(school_class=school_class, date=selected_date)
    }

    roster_rows = []
    for student in students:
        rec = existing.get(student.id)
        roster_rows.append(
            {
                "student": student,
                "status": rec.status if rec else AttendanceRecord.Status.PRESENT,
                "reason": rec.reason if rec else "",
                "saved": rec is not None,
            }
        )

    return render(
        request,
        "portals/attendance/teacher_register.html",
        {
            "portal_title": f"Attendance — {school_class.name}",
            "school_class": school_class,
            "selected_date": selected_date,
            "current_term": current_term,
            "roster_rows": roster_rows,
            "status_choices": AttendanceRecord.Status.choices,
            "already_saved": len(existing) > 0,
        },
    )


@role_required(User.Role.ADMIN, User.Role.HEADMISTRESS)
def admin_attendance_overview_view(request):
    """School-wide daily attendance oversight for Admin and Headmistress."""
    selected_date = _parse_selected_date(request.GET.get("date"))
    classes = list(
        SchoolClass.objects.filter(is_active=True)
        .select_related("grade_level", "academic_year", "class_teacher")
        .order_by("grade_level__sort_order", "name")
    )

    records = list(
        AttendanceRecord.objects.filter(date=selected_date)
        .select_related("student", "school_class", "recorded_by")
    )
    by_class: dict[int, list[AttendanceRecord]] = {}
    for rec in records:
        by_class.setdefault(rec.school_class_id, []).append(rec)

    class_summaries = []
    totals = {"present": 0, "late": 0, "absent": 0, "excused": 0, "students": 0}
    for sc in classes:
        active_count = sc.students.filter(enrollment_status=Student.Status.ACTIVE).count()
        recs = by_class.get(sc.id, [])
        p = sum(1 for r in recs if r.status == AttendanceRecord.Status.PRESENT)
        l = sum(1 for r in recs if r.status == AttendanceRecord.Status.LATE)
        a = sum(1 for r in recs if r.status == AttendanceRecord.Status.ABSENT)
        e = sum(1 for r in recs if r.status == AttendanceRecord.Status.EXCUSED)
        totals["students"] += active_count
        totals["present"] += p
        totals["late"] += l
        totals["absent"] += a
        totals["excused"] += e
        class_summaries.append(
            {
                "school_class": sc,
                "active_count": active_count,
                "marked_count": len(recs),
                "present": p,
                "late": l,
                "absent": a,
                "excused": e,
            }
        )

    flagged_records = [
        r for r in records if r.status in (AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE)
    ]

    return render(
        request,
        "portals/attendance/admin_overview.html",
        {
            "portal_title": "School Attendance Oversight",
            "selected_date": selected_date,
            "class_summaries": class_summaries,
            "totals": totals,
            "flagged_records": flagged_records,
        },
    )


@role_required(User.Role.PARENT)
def parent_child_attendance_view(request, public_id):
    """Scoped attendance history for a parent's linked child."""
    student = get_object_or_404(
        Student.objects.select_related("current_class__grade_level", "current_class__academic_year"),
        public_id=public_id,
    )
    _verify_parent_student_link(request, student)

    terms = Term.objects.select_related("academic_year").all()
    term_id = request.GET.get("term")
    selected_term = (
        terms.filter(public_id=term_id).first() if term_id else Term.objects.filter(is_current=True).first()
    )
    summary = summarize_student_attendance(student, selected_term)

    return render(
        request,
        "portals/attendance/parent_child_attendance.html",
        {
            "portal_title": f"{student.full_name} — Attendance",
            "student": student,
            "terms": terms,
            "selected_term": selected_term,
            "summary": summary,
        },
    )
