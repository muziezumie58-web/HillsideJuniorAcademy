"""Finance app URL configurations (Phase 4)."""

from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    # Fee structures
    path("fee-structures/", views.fee_structure_list, name="fee_structure_list"),
    path("fee-structures/create/", views.fee_structure_create, name="fee_structure_create"),
    path("fee-structures/<int:pk>/toggle/", views.fee_structure_toggle, name="fee_structure_toggle"),
    # Invoice URLs
    path("invoices/", views.invoice_list, name="invoice_list"),
    path("invoices/create/", views.invoice_create, name="invoice_create"),
    path("invoices/<int:pk>/", views.invoice_detail, name="invoice_detail"),
    path("invoices/<int:pk>/pay/", views.invoice_pay, name="invoice_pay"),
    # Payment URLs
    path("payments/", views.payment_list, name="payment_list"),
    path("payments/create/", views.payment_create, name="payment_create"),
    # Paynow URLs
    path("paynow/initiate/", views.paynow_initiate, name="paynow_initiate"),
    path("paynow/callback/", views.paynow_callback, name="paynow_callback"),
    # Receipt URLs
    path("receipts/<int:pk>/", views.receipt_download, name="receipt_download"),
    # Student fee balance
    path("student/<int:student_id>/balance/", views.student_fee_balance, name="student_fee_balance"),
]