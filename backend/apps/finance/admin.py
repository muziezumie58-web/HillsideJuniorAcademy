"""Finance app admin configurations (Phase 4)."""

from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .models import FeeStructure, Invoice, Payment, Credit, Receipt, PaynowLog


@admin.register(FeeStructure)
class FeeStructureAdmin(admin.ModelAdmin):
    """Admin for FeeStructure model."""

    list_display = ["grade", "term", "currency", "total_fee", "is_active", "created_at"]
    list_filter = ["currency", "term", "is_active"]
    search_fields = ["grade"]
    readonly_fields = ["created_at", "updated_at"]

    fieldsets = (
        (None, {"fields": ("grade", "term", "currency")}),
        ("Fee Components", {"fields": ("tuition", "levy", "transport", "extras")}),
        ("Status", {"fields": ("is_active",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def total_fee(self, obj):
        return obj.total_fee()
    total_fee.short_description = _("Total Fee")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    """Admin for Invoice model."""

    list_display = [
        "reference_number",
        "student",
        "fee_structure",
        "status",
        "currency",
        "base_amount",
        "amount_due",
        "amount_paid",
    ]
    list_filter = ["status", "currency", "term"]
    search_fields = ["reference_number", "student__first_name", "student__last_name"]
    readonly_fields = ["date_issued", "date_due"]
    date_hierarchy = "date_issued"

    fieldsets = (
        (None, {"fields": ("student", "fee_structure", "term", "status")}),
        ("Amounts", {"fields": ("base_amount", "discount_amount", "sibling_discount")}),
        ("Currency & Payments", {"fields": ("currency", "amount_paid", "amount_due")}),
        ("Reference & Dates", {"fields": ("reference_number", "date_issued", "date_due")}),
        ("Notes", {"fields": ("notes",), "classes": ("collapse",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("student", "fee_structure")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Admin for Payment model."""

    list_display = [
        "invoice",
        "amount",
        "method",
        "reference",
        "date_paid",
        "confirmed_by",
    ]
    list_filter = ["method", "date_paid"]
    search_fields = ["invoice__reference_number", "reference"]
    readonly_fields = ["date_paid"]

    fieldsets = (
        (None, {"fields": ("invoice", "amount", "method")}),
        ("Payment Details", {"fields": ("reference", "confirmed_by")}),
        ("Proof of Payment", {"fields": ("proof_of_payment",), "classes": ("collapse",)}),
        ("Audit", {"fields": ("audit_note",), "classes": ("collapse",)}),
        ("Timestamps", {"fields": ("date_paid", "created_at"), "classes": ("collapse",)}),
    )


@admin.register(Credit)
class CreditAdmin(admin.ModelAdmin):
    """Admin for Credit model."""

    list_display = ["student", "amount", "credit_type", "description", "date_applied"]
    list_filter = ["credit_type", "date_applied"]
    search_fields = ["student__first_name", "student__last_name", "description"]

    fieldsets = (
        (None, {"fields": ("student", "amount", "credit_type")}),
        ("Details", {"fields": ("description", "applied_to_invoice")}),
        ("Admin", {"fields": ("applied_by", "date_applied"), "classes": ("collapse",)}),
    )


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    """Admin for Receipt model."""

    list_display = ["receipt_number", "invoice", "date_generated", "generated_by", "status"]
    list_filter = ["status", "date_generated"]
    search_fields = ["receipt_number", "invoice__reference_number"]
    readonly_fields = ["date_generated"]

    fieldsets = (
        (None, {"fields": ("invoice", "payment", "receipt_number")}),
        ("Receipt File", {"fields": ("pdf_file",)}),
        ("Generation", {"fields": ("date_generated", "generated_by", "status")}),
        ("Timestamps", {"fields": ("created_at",), "classes": ("collapse",)}),
    )


@admin.register(PaynowLog)
class PaynowLogAdmin(admin.ModelAdmin):
    """Admin for PaynowLog model - audit only."""

    list_display = [
        "transaction_id",
        "invoice",
        "amount",
        "currency",
        "method",
        "status",
        "hash_verified",
        "date_initiated",
    ]
    list_filter = ["status", "hash_verified", "date_initiated"]
    search_fields = ["transaction_id"]
    readonly_fields = [
        "transaction_id",
        "date_initiated",
        "date_callback",
    ]

    fieldsets = (
        (None, {"fields": ("transaction_id", "invoice", "amount", "currency", "method")}),
        ("Status", {"fields": ("status", "hash_verified")}),
        ("Paynow Response", {"fields": ("paynow_response",), "classes": ("collapse",)}),
        ("Dates", {"fields": ("date_initiated", "date_callback"), "classes": ("collapse",)}),
        ("Audit", {"fields": ("created_at",), "classes": ("collapse",)}),
    )

    def has_add_permission(self, request):
        """Prevent manual add - logs created via callbacks only."""
        return False

    def has_change_permission(self, request, obj=None):
        """Prevent editing of logs."""
        return False