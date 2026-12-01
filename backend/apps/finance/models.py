"""USD fee structures, invoices, payments, receipts, and Paynow logs (Phase 4)."""

from decimal import Decimal

from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


def fee_image_upload_path(instance, filename):
    """Upload path for fee-related images (receipts, proof of payment)."""
    return f"fee_receipts/{instance.id}/{filename}"


class FeeStructure(models.Model):
    """Fee structure defined per grade per term."""

    class Currency(models.TextChoices):
        USD = "USD", _("US Dollar")
        ZIG = "ZIG", _("ZiG")

    class Term(models.TextChoices):
        TERM1 = "1", _("Term 1")
        TERM2 = "2", _("Term 2")
        TERM3 = "3", _("Term 3")

    grade = models.CharField(
        max_length=10,
        help_text="Grade level, e.g., 'Form 1', 'Form 2', etc.",
    )
    term = models.CharField(
        max_length=1,
        choices=Term.choices,
        help_text="Term number (1, 2, or 3).",
    )
    currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.USD,
        help_text="Fee currency (USD or ZiG).",
    )
    tuition = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Base tuition fee for this grade and term.",
    )
    levy = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        default=0,
        help_text="School levy/ development fee.",
    )
    transport = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        default=0,
        help_text="Transport/ bus fee (0 if not applicable).",
    )
    extras = models.JSONField(
        blank=True,
        default=dict,
        help_text="Optional extra items (e.g., exam fees, activity fees).",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Whether this fee structure is currently active.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Fee Structure")
        verbose_name_plural = _("Fee Structures")
        unique_together = ("grade", "term", "currency")
        ordering = ["grade", "term"]

    def __str__(self):
        return f"{self.grade} - {self.get_term_display()} ({self.get_currency_display()})"

    def total_fee(self):
        """Calculate total fee from individual components."""
        total = self.tuition + self.levy + self.transport
        extras_sum = sum(
            (Decimal(str(value)) for value in self.extras.values()),
            Decimal("0"),
        ) if self.extras else Decimal("0")
        return total + extras_sum


class Invoice(models.Model):
    """Invoice generated from a fee structure for a specific student."""

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        OPEN = "open", _("Open")
        PAID = "paid", _("Paid")
        PARTIALLY_PAID = "partially_paid", _("Partially Paid")
        CLOSED = "closed", _("Closed")

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.CASCADE,
        related_name="invoices",
        help_text="Student associated with this invoice.",
    )
    fee_structure = models.ForeignKey(
        FeeStructure,
        on_delete=models.CASCADE,
        related_name="invoices",
        help_text="Fee structure this invoice is based on.",
    )
    term = models.CharField(
        max_length=1,
        choices=FeeStructure.Term.choices,
        help_text="Term this invoice covers.",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        help_text="Current invoice status.",
    )
    base_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Total fee amount from the fee structure.",
    )
    amount_due = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Remaining amount due after payments.",
    )
    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Total amount paid so far.",
    )
    currency = models.CharField(
        max_length=3,
        choices=FeeStructure.Currency.choices,
        default=FeeStructure.Currency.USD,
        help_text="Invoice currency.",
    )
    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Discount applied to this invoice.",
    )
    sibling_discount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Sibling discount applied.",
    )
    reference_number = models.CharField(
        max_length=50,
        unique=True,
        help_text="Unique invoice reference number.",
    )
    date_issued = models.DateTimeField(auto_now_add=True)
    date_due = models.DateField(
        help_text="Payment due date.",
    )
    notes = models.TextField(
        blank=True,
        help_text="Additional notes for the invoice.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Invoice")
        verbose_name_plural = _("Invoices")
        ordering = ["-date_issued"]

    def __str__(self):
        return f"Invoice {self.reference_number} - {self.student}"

    def clean(self):
        """Validate invoice before save."""
        if self.amount_due < 0:
            self.amount_due = 0
        if self.amount_paid < 0:
            self.amount_paid = 0
        if self.amount_paid > self.base_amount:
            self.amount_paid = self.base_amount
        if self.amount_due == 0 and self.amount_paid > 0:
            self.amount_due = max(0, self.base_amount - self.amount_paid)

    def get_absolute_url(self):
        """URL to invoice detail view."""
        return reverse("finance:invoice_detail", args=[str(self.pk)])

    def mark_as_paid(self, amount):
        """Mark invoice as paid with a payment amount."""
        from decimal import Decimal

        amount = Decimal(str(amount))
        self.amount_paid = Decimal(str(self.amount_paid)) + amount
        self.amount_due = max(
            Decimal("0"),
            Decimal(str(self.base_amount)) - Decimal(str(self.amount_paid)),
        )
        if self.amount_paid >= self.base_amount:
            self.status = self.Status.PAID
        elif self.amount_paid > 0:
            self.status = self.Status.PARTIALLY_PAID
        else:
            self.status = self.Status.OPEN
        self.save(update_fields=["amount_paid", "amount_due", "status", "updated_at"])


class Payment(models.Model):
    """Record of a payment made against an invoice."""

    class PaymentMethod(models.TextChoices):
        CASH = "cash", _("Cash")
        BANK_TRANSFER = "bank_transfer", _("Bank Transfer")
        ECOCASH = "ecoCash", _("EcoCash")
        ONEMONEY = "oneMoney", _("OneMoney")
        CARD = "card", _("Card")
        OTHER = "other", _("Other")

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name="payments",
        help_text="Payment this payment is against.",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Payment amount.",
    )
    method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        help_text="Payment method used.",
    )
    reference = models.CharField(
        max_length=100,
        blank=True,
        help_text="Payment reference/transaction ID (e.g., EcoCash transaction ID).",
    )
    date_paid = models.DateTimeField(auto_now_add=True)
    confirmed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="confirmed_payments",
        help_text="Admin who confirmed the payment (for bank transfers).",
    )
    proof_of_payment = models.ImageField(
        upload_to=fee_image_upload_path,
        null=True,
        blank=True,
        help_text="Uploaded proof of payment (receipt, EcoCash screenshot, etc.).",
    )
    audit_note = models.TextField(
        blank=True,
        help_text="Notes about the payment audit trail.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("Payment")
        verbose_name_plural = _("Payments")
        ordering = ["-date_paid"]

    def __str__(self):
        return f"Payment {self.amount} {self.invoice} via {self.get_method_display()}"


class Credit(models.Model):
    """Credit applied to a student's account (sibling discounts, adjustments)."""

    class CreditType(models.TextChoices):
        SIBLING_DISCOUNT = "sibling", _("Sibling Discount")
        ADJUSTMENT = "adjustment", _("Adjustment")
        PROMO = "promo", _("Promotional Offer")
        OTHER = "other", _("Other")

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.CASCADE,
        related_name="credits",
        help_text="Student this credit applies to.",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Credit amount.",
    )
    credit_type = models.CharField(
        max_length=20,
        choices=CreditType.choices,
        default=CreditType.OTHER,
        help_text="Type of credit.",
    )
    description = models.CharField(
        max_length=255,
        blank=True,
        help_text="Description of the credit.",
    )
    applied_to_invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="credits_applied",
        help_text="Invoice this credit was applied to.",
    )
    date_applied = models.DateTimeField(auto_now_add=True)
    applied_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="credits_applied_by",
        help_text="Admin who applied the credit.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("Credit")
        verbose_name_plural = _("Credits")
        ordering = ["-" "date_applied"]

    def __str__(self):
        return f"Credit {self.amount} {self.get_credit_type_display()} for {self.student}"


class Receipt(models.Model):
    """PDF receipt generated for a payment."""

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name="receipts",
        help_text="Receipt this receipt is for.",
    )
    payment = models.ForeignKey(
        Payment,
        on_delete=models.CASCADE,
        related_name="receipts",
        help_text="Payment this receipt records.",
    )
    receipt_number = models.CharField(
        max_length=50,
        unique=True,
        help_text="Unique receipt number.",
    )
    pdf_file = models.FileField(
        upload_to=fee_image_upload_path,
        help_text="Generated PDF receipt file.",
    )
    date_generated = models.DateTimeField(auto_now_add=True)
    generated_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        help_text="Admin who generated the receipt.",
    )
    status = models.CharField(
        max_length=20,
        default="pending",
        help_text="Receipt generation status.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("Receipt")
        verbose_name_plural = _("Receipts")
        ordering = ["-" "date_generated"]

    def __str__(self):
        return f"Receipt {self.receipt_number} - {self.invoice}"


class PaynowLog(models.Model):
    """Log of Paynow payment attempts for audit and reconciliation."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SUCCESS = "success", _("Success")
        FAILED = "failed", _("Failed")
        EXPIRED = "expired", _("Expired")

    transaction_id = models.CharField(
        max_length=100,
        unique=True,
        help_text="Paynow transaction ID.",
    )
    invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="paynow_logs",
        help_text="Invoice associated with this transaction.",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Payment amount.",
    )
    currency = models.CharField(
        max_length=3,
        choices=FeeStructure.Currency.choices,
        default=FeeStructure.Currency.USD,
        help_text="Payment currency.",
    )
    method = models.CharField(
        max_length=20,
        blank=True,
        help_text="Paynow payment method (ecocash, onemoney, card).",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        help_text="Paynow transaction status.",
    )
    paynow_response = models.JSONField(
        blank=True,
        default=dict,
        help_text="Raw Paynow API response for debugging.",
    )
    hash_verified = models.BooleanField(
        default=False,
        help_text="Whether the Paynow hash was verified on callback.",
    )
    date_initiated = models.DateTimeField(auto_now_add=True)
    date_callback = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the Paynow callback was received.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("Paynow Log")
        verbose_name_plural = _("Paynow Logs")
        ordering = ["-" "date_initiated"]

    def __str__(self):
        return f"Paynow {self.transaction_id} - {self.get_status_display()}"
