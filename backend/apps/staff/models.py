"""Staff records, encrypted bank details, payroll runs, and payslips."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.accounts.crypto import decrypt_value, encrypt_value


class StaffProfile(models.Model):
    class Currency(models.TextChoices):
        USD = "USD", "US Dollar"
        ZIG = "ZIG", "ZiG"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="staff_profile",
    )
    employee_number = models.CharField(max_length=32, unique=True)
    job_title = models.CharField(max_length=120)
    department = models.CharField(max_length=120, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    monthly_salary = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    salary_currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.USD,
    )
    bank_name = models.CharField(max_length=120, blank=True)
    bank_account_encrypted = models.TextField(blank=True, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__full_name", "employee_number"]

    def clean(self):
        if self.user_id and self.user.role == "parent":
            raise ValidationError({"user": "Parent accounts cannot have staff records."})
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before the start date."})

    @property
    def bank_account_number(self) -> str:
        return decrypt_value(self.bank_account_encrypted)

    @bank_account_number.setter
    def bank_account_number(self, value: str) -> None:
        self.bank_account_encrypted = encrypt_value(value.strip()) if value else ""

    def __str__(self) -> str:
        return f"{self.employee_number} — {self.user.full_name}"


class PayrollRun(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        PAID = "paid", "Paid"

    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    currency = models.CharField(max_length=3, choices=StaffProfile.Currency.choices)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payroll_runs_created",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_runs_approved",
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_runs_paid",
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month", "currency"]
        constraints = [
            models.UniqueConstraint(
                fields=["year", "month", "currency"],
                name="unique_payroll_period_currency",
            ),
        ]

    def clean(self):
        if not 2000 <= self.year <= 9999:
            raise ValidationError({"year": "Enter a payroll year between 2000 and 9999."})
        if not 1 <= self.month <= 12:
            raise ValidationError({"month": "Enter a month between 1 and 12."})

    @property
    def total_net_pay(self) -> Decimal:
        return sum(
            self.items.values_list("net_pay", flat=True),
            Decimal("0.00"),
        )

    def __str__(self) -> str:
        return f"{self.year}-{self.month:02d} {self.currency} payroll"


class Payslip(models.Model):
    payroll_run = models.ForeignKey(
        PayrollRun,
        on_delete=models.PROTECT,
        related_name="items",
    )
    staff_profile = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name="payslips",
    )
    base_salary = models.DecimalField(max_digits=12, decimal_places=2)
    allowances = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    deductions = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    gross_pay = models.DecimalField(max_digits=12, decimal_places=2)
    net_pay = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["staff_profile__user__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["payroll_run", "staff_profile"],
                name="unique_staff_per_payroll_run",
            ),
        ]

    def clean(self):
        if self.payroll_run_id and self.staff_profile_id:
            if self.payroll_run.currency != self.staff_profile.salary_currency:
                raise ValidationError(
                    {"staff_profile": "Staff salary currency must match the payroll run."}
                )
        if self.payroll_run_id and self.payroll_run.status != PayrollRun.Status.DRAFT:
            raise ValidationError("Payslips can only be added to a draft payroll run.")
        if self.base_salary is None or self.allowances is None or self.deductions is None:
            return
        if self.base_salary < 0 or self.allowances < 0 or self.deductions < 0:
            raise ValidationError("Salary, allowances, and deductions cannot be negative.")
        self.gross_pay = self.base_salary + self.allowances
        if self.deductions > self.gross_pay:
            raise ValidationError({"deductions": "Deductions cannot exceed gross pay."})
        self.net_pay = self.gross_pay - self.deductions

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.staff_profile} — {self.payroll_run}"

    @property
    def period_label(self) -> str:
        return f"{self.payroll_run.year}-{self.payroll_run.month:02d}"
