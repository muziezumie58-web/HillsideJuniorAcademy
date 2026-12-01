"""Staff and payroll forms."""

from calendar import monthrange
from datetime import date

from django import forms
from django.db.models import Q

from apps.accounts.models import User

from .models import PayrollRun, Payslip, StaffProfile


class StaffProfileForm(forms.ModelForm):
    bank_account_number = forms.CharField(
        label="Bank account number",
        required=False,
        help_text="Leave blank to keep the encrypted number already on file.",
        widget=forms.TextInput(
            attrs={"class": "form-input", "autocomplete": "off"}
        ),
    )

    class Meta:
        model = StaffProfile
        fields = (
            "user",
            "employee_number",
            "job_title",
            "department",
            "start_date",
            "end_date",
            "monthly_salary",
            "salary_currency",
            "bank_name",
            "is_active",
        )
        widgets = {
            "user": forms.Select(attrs={"class": "form-select"}),
            "employee_number": forms.TextInput(attrs={"class": "form-input"}),
            "job_title": forms.TextInput(attrs={"class": "form-input"}),
            "department": forms.TextInput(attrs={"class": "form-input"}),
            "start_date": forms.DateInput(attrs={"class": "form-input", "type": "date"}),
            "end_date": forms.DateInput(attrs={"class": "form-input", "type": "date"}),
            "monthly_salary": forms.NumberInput(
                attrs={"class": "form-input", "min": "0", "step": "0.01"}
            ),
            "salary_currency": forms.Select(attrs={"class": "form-select"}),
            "bank_name": forms.TextInput(attrs={"class": "form-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-checkbox"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        eligible_users = User.objects.exclude(role=User.Role.PARENT)
        if self.instance.pk:
            eligible_users = eligible_users.filter(
                Q(staff_profile__isnull=True) | Q(pk=self.instance.user_id)
            )
        else:
            eligible_users = eligible_users.filter(staff_profile__isnull=True)
        self.fields["user"].queryset = eligible_users.order_by("full_name")

    def save(self, commit=True):
        profile = super().save(commit=False)
        bank_account_number = self.cleaned_data["bank_account_number"]
        if bank_account_number:
            profile.bank_account_number = bank_account_number
        if commit:
            profile.save()
            self.save_m2m()
        return profile


class PayrollRunForm(forms.ModelForm):
    class Meta:
        model = PayrollRun
        fields = ("year", "month", "currency")
        widgets = {
            "year": forms.NumberInput(
                attrs={"class": "form-input", "min": "2000", "step": "1"}
            ),
            "month": forms.Select(
                attrs={"class": "form-select"},
                choices=[(month, month) for month in range(1, 13)],
            ),
            "currency": forms.Select(attrs={"class": "form-select"}),
        }


class PayslipForm(forms.ModelForm):
    class Meta:
        model = Payslip
        fields = ("staff_profile", "allowances", "deductions")
        widgets = {
            "staff_profile": forms.Select(attrs={"class": "form-select"}),
            "allowances": forms.NumberInput(
                attrs={"class": "form-input", "min": "0", "step": "0.01"}
            ),
            "deductions": forms.NumberInput(
                attrs={"class": "form-input", "min": "0", "step": "0.01"}
            ),
        }

    def __init__(self, payroll_run, *args, **kwargs):
        self.payroll_run = payroll_run
        super().__init__(*args, **kwargs)
        period_end = date(
            payroll_run.year,
            payroll_run.month,
            monthrange(payroll_run.year, payroll_run.month)[1],
        )
        self.fields["staff_profile"].queryset = (
            StaffProfile.objects.filter(
                is_active=True,
                salary_currency=payroll_run.currency,
            )
            .filter(Q(end_date__isnull=True) | Q(end_date__gte=period_end))
            .exclude(payslips__payroll_run=payroll_run)
            .select_related("user")
            .order_by("user__full_name")
        )

    def clean(self):
        cleaned = super().clean()
        staff_profile = cleaned.get("staff_profile")
        allowances = cleaned.get("allowances")
        deductions = cleaned.get("deductions")
        if staff_profile and allowances is not None and deductions is not None:
            if deductions > staff_profile.monthly_salary + allowances:
                self.add_error("deductions", "Deductions cannot exceed gross pay.")
        return cleaned

    def save(self, commit=True):
        payslip = super().save(commit=False)
        payslip.payroll_run = self.payroll_run
        payslip.base_salary = payslip.staff_profile.monthly_salary
        payslip.gross_pay = payslip.base_salary + payslip.allowances
        payslip.net_pay = payslip.gross_pay - payslip.deductions
        if commit:
            payslip.save()
        return payslip
