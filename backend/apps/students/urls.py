"""URL routes for Phase 2 Student Records, Classes, Teacher Rosters, and Parent Linking."""

from django.urls import path

from . import views

app_name = "students"

urlpatterns = [
    # Admin & Headmistress Student & Class Routes
    path("portal/admin/students/", views.student_directory_view, name="admin_student_list"),
    path("portal/admin/students/create/", views.student_create_view, name="admin_student_create"),
    path("portal/admin/students/import-excel/", views.student_excel_import_view, name="admin_student_import_excel"),
    path("portal/admin/students/import-excel/template.xlsx", views.student_excel_template_view, name="admin_student_import_template"),
    path("portal/admin/students/import-excel/preview/<uuid:public_id>/", views.student_excel_import_preview_view, name="admin_student_import_preview"),
    path("portal/admin/students/import-excel/preview/<uuid:public_id>/confirm/", views.student_excel_import_confirm_view, name="admin_student_import_confirm"),
    path("portal/admin/students/export.csv", views.student_export_csv_view, name="admin_student_export_csv"),
    path("portal/admin/students/<uuid:public_id>/", views.student_detail_view, name="admin_student_detail"),
    path("portal/admin/classes/", views.classes_manage_view, name="admin_classes"),
    path("portal/admin/rollover/", views.class_rollover_view, name="admin_rollover"),
    # Teacher Portal Routes
    path("portal/teacher/classes/", views.teacher_classes_view, name="teacher_classes"),
    path("portal/teacher/classes/<uuid:public_id>/", views.teacher_class_roster_view, name="teacher_class_roster"),
    path("portal/teacher/students/<uuid:public_id>/", views.teacher_student_detail_view, name="teacher_student_detail"),
    # Parent Portal Routes
    path("portal/parent/children/", views.parent_children_view, name="parent_children"),
    path("portal/parent/children/<uuid:public_id>/", views.parent_child_detail_view, name="parent_child_detail"),
    path("portal/parent/link-child/", views.parent_link_child_view, name="parent_link_child"),
]
