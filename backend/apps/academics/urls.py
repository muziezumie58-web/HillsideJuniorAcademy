"""URL routes for Phase 3 academics, marks, report cards, and PDF generation."""

from django.urls import path

from . import views

app_name = "academics"

urlpatterns = [
    path("portal/teacher/academics/", views.teacher_academics_home_view, name="teacher_home"),
    path(
        "portal/teacher/academics/class/<uuid:class_id>/",
        views.teacher_class_assessments_view,
        name="teacher_class_assessments",
    ),
    path(
        "portal/teacher/academics/assessment/<uuid:assessment_id>/marks/",
        views.teacher_mark_entry_view,
        name="teacher_mark_entry",
    ),
    path(
        "portal/teacher/academics/class/<uuid:class_id>/reports/",
        views.teacher_class_reports_view,
        name="teacher_class_reports",
    ),
    path("portal/admin/academics/", views.admin_academics_overview_view, name="admin_overview"),
    path(
        "portal/academics/report/<uuid:report_id>/pdf/",
        views.staff_report_pdf_view,
        name="staff_report_pdf",
    ),
    path(
        "portal/parent/children/<uuid:public_id>/academics/",
        views.parent_child_academics_view,
        name="parent_child_academics",
    ),
    path(
        "portal/parent/children/<uuid:public_id>/report/<uuid:report_id>/pdf/",
        views.parent_report_pdf_view,
        name="parent_report_pdf",
    ),
]
