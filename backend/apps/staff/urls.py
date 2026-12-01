"""Staff records and payroll URL routes."""

from django.urls import path

from . import views

app_name = "staff"

urlpatterns = [
    path("portal/admin/staff/", views.staff_list_view, name="staff_list"),
    path(
        "portal/admin/staff/new/",
        views.staff_profile_create_view,
        name="staff_create",
    ),
    path(
        "portal/admin/staff/<int:pk>/edit/",
        views.staff_profile_edit_view,
        name="staff_edit",
    ),
    path("portal/admin/payroll/", views.payroll_run_list_view, name="payroll_list"),
    path(
        "portal/admin/payroll/new/",
        views.payroll_run_create_view,
        name="payroll_create",
    ),
    path(
        "portal/admin/payroll/<int:pk>/",
        views.payroll_run_detail_view,
        name="payroll_run_detail",
    ),
    path(
        "portal/admin/payroll/<int:pk>/approve/",
        views.payroll_run_approve_view,
        name="payroll_approve",
    ),
    path(
        "portal/admin/payroll/<int:pk>/mark-paid/",
        views.payroll_run_mark_paid_view,
        name="payroll_mark_paid",
    ),
    path("portal/staff/payslips/", views.payslip_list_view, name="payslip_list"),
    path(
        "portal/staff/payslips/<int:pk>/pdf/",
        views.payslip_pdf_view,
        name="payslip_pdf",
    ),
]
