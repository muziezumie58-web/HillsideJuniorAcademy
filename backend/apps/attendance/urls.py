"""URL routes for Phase 3 daily attendance registers and oversight."""

from django.urls import path

from . import views

app_name = "attendance"

urlpatterns = [
    path("portal/teacher/attendance/", views.teacher_attendance_home_view, name="teacher_home"),
    path(
        "portal/teacher/attendance/<uuid:class_id>/",
        views.teacher_attendance_register_view,
        name="teacher_register",
    ),
    path("portal/admin/attendance/", views.admin_attendance_overview_view, name="admin_overview"),
    path(
        "portal/parent/children/<uuid:public_id>/attendance/",
        views.parent_child_attendance_view,
        name="parent_child_attendance",
    ),
]
