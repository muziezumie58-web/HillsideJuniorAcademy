"""Public home preview, role portal dashboards, healthcheck, and branded error views."""

from django.db import connection
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.academics.models import TermReport
from apps.attendance.models import AttendanceRecord
from apps.audit.models import AuditLog
from apps.students.forms import ParentLinkCodeRedeemForm
from apps.students.models import ParentChildLink, Student

from .models import AcademicYear, GradeLevel, SchoolClass, Subject, Term


def public_home_view(request):
    """Render fallback public landing page if invoked directly."""
    active_grades = GradeLevel.objects.filter(is_active=True)
    upcoming_high_school = GradeLevel.objects.filter(
        stage=GradeLevel.Stage.HIGH_SCHOOL,
        is_active=False,
    )
    return render(
        request,
        "public/home.html",
        {
            "active_grades": active_grades,
            "upcoming_high_school": upcoming_high_school,
        },
    )


def healthcheck_view(request):
    """Lightweight health endpoint verifying database connectivity."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok", "service": "hillside-groups-of-schools"})


@role_required(User.Role.PARENT)
def parent_dashboard_view(request):
    """Parent portal overview dashboard with linked children, released reports & link-code entry."""
    child_links = list(
        ParentChildLink.objects.filter(parent=request.user)
        .select_related(
            "student__current_class__grade_level",
            "student__current_class__class_teacher",
        )
        .prefetch_related("student__guardians")
    )
    released_map = {
        r.student_id: r
        for r in TermReport.objects.filter(
            student__in=[l.student for l in child_links],
            status=TermReport.Status.RELEASED,
        ).select_related("term__academic_year")
    }
    for link in child_links:
        link.latest_released_report = released_map.get(link.student_id)

    return render(
        request,
        "portals/parent_dashboard.html",
        {
            "portal_title": "Parent Portal",
            "child_links": child_links,
            "link_form": ParentLinkCodeRedeemForm(),
        },
    )


@role_required(User.Role.TEACHER)
def teacher_dashboard_view(request):
    """Teacher portal overview dashboard scoped to assigned classes & subjects."""
    assigned_classes = (
        SchoolClass.objects.filter(is_active=True)
        .filter(Q(class_teacher=request.user) | Q(subject_assignments__teacher=request.user))
        .distinct()
        .select_related("academic_year", "grade_level", "class_teacher")
        .prefetch_related("subject_assignments__subject")
    )
    assigned_students = Student.objects.filter(
        current_class__in=assigned_classes,
        enrollment_status=Student.Status.ACTIVE,
    )
    medical_alerts_count = sum(1 for s in assigned_students if s.has_medical_alert)
    subjects = Subject.objects.filter(is_active=True)

    return render(
        request,
        "portals/teacher_dashboard.html",
        {
            "portal_title": "Teacher Portal",
            "assigned_classes": assigned_classes,
            "total_assigned_students": assigned_students.count(),
            "medical_alerts_count": medical_alerts_count,
            "subjects": subjects,
        },
    )


@role_required(User.Role.ADMIN)
def admin_dashboard_view(request):
    """School Office Admin portal dashboard with live student, attendance & report metrics."""
    active_students_qs = Student.objects.filter(enrollment_status=Student.Status.ACTIVE)
    medical_alert_students = sum(1 for s in active_students_qs if s.has_medical_alert)
    current_term = Term.objects.filter(is_current=True).first()
    context = {
        "portal_title": "School Office Admin Portal",
        "stats": {
            "active_students": active_students_qs.count(),
            "active_classes": SchoolClass.objects.filter(is_active=True).count(),
            "linked_parents_count": ParentChildLink.objects.values("parent").distinct().count(),
            "medical_alert_students": medical_alert_students,
            "active_users": User.objects.filter(is_active=True).count(),
            "audit_events": AuditLog.objects.count(),
            "released_reports": TermReport.objects.filter(
                term=current_term, status=TermReport.Status.RELEASED
            ).count()
            if current_term
            else 0,
            "pending_reports": TermReport.objects.filter(
                term=current_term, status=TermReport.Status.SUBMITTED
            ).count()
            if current_term
            else 0,
            "attendance_entries": AttendanceRecord.objects.filter(term=current_term).count()
            if current_term
            else 0,
        },
        "recent_audit_logs": AuditLog.objects.select_related("actor")[:8],
        "academic_years": AcademicYear.objects.prefetch_related("terms").all()[:3],
    }
    return render(request, "portals/admin_dashboard.html", context)


@role_required(User.Role.HEADMISTRESS)
def headmistress_dashboard_view(request):
    """Headmistress oversight dashboard with live student, report approval & audit metrics."""
    active_students_qs = Student.objects.filter(enrollment_status=Student.Status.ACTIVE)
    medical_alert_students = sum(1 for s in active_students_qs if s.has_medical_alert)
    current_term = Term.objects.filter(is_current=True).first()
    context = {
        "portal_title": "Headmistress Oversight Portal",
        "stats": {
            "active_students": active_students_qs.count(),
            "active_classes": SchoolClass.objects.filter(is_active=True).count(),
            "medical_alert_students": medical_alert_students,
            "total_staff_accounts": User.objects.filter(
                role__in=[User.Role.TEACHER, User.Role.ADMIN, User.Role.HEADMISTRESS],
                is_active=True,
            ).count(),
            "parent_accounts": User.objects.filter(role=User.Role.PARENT, is_active=True).count(),
            "current_term": current_term,
            "submitted_reports": TermReport.objects.filter(
                term=current_term, status=TermReport.Status.SUBMITTED
            ).count()
            if current_term
            else 0,
            "released_reports": TermReport.objects.filter(
                term=current_term, status=TermReport.Status.RELEASED
            ).count()
            if current_term
            else 0,
        },
        "recent_audit_logs": AuditLog.objects.select_related("actor")[:8],
    }
    return render(request, "portals/headmistress_dashboard.html", context)


def error_403_view(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404_view(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500_view(request):
    return render(request, "errors/500.html", status=500)
