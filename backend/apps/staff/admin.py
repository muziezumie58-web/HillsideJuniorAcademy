"""Django admin configuration for staff records and payroll."""

from django.contrib import admin

from .models import PayrollRun, Payslip, StaffProfile


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = (
        "employee_number",
        "user",
        "job_title",
        "salary_currency",
        "is_active",
    )
    list_filter = ("salary_currency", "is_active", "department")
    search_fields = ("employee_number", "user__full_name", "user__email")
    exclude = ("bank_account_encrypted",)


class PayslipInline(admin.TabularInline):
    model = Payslip
    extra = 0
    can_delete = False
    readonly_fields = (
        "staff_profile",
        "base_salary",
        "allowances",
        "deductions",
        "gross_pay",
        "net_pay",
    )

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(PayrollRun)
class PayrollRunAdmin(admin.ModelAdmin):
    list_display = ("year", "month", "currency", "status", "created_by", "paid_at")
    list_filter = ("year", "month", "currency", "status")
    readonly_fields = (
        "status",
        "created_by",
        "approved_by",
        "paid_by",
        "paid_at",
        "created_at",
        "updated_at",
    )
    inlines = (PayslipInline,)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = (
        "staff_profile",
        "payroll_run",
        "gross_pay",
        "deductions",
        "net_pay",
    )
    list_filter = ("payroll_run__year", "payroll_run__month", "payroll_run__currency")
    search_fields = (
        "staff_profile__employee_number",
        "staff_profile__user__full_name",
    )
    readonly_fields = (
        "payroll_run",
        "staff_profile",
        "base_salary",
        "allowances",
        "deductions",
        "gross_pay",
        "net_pay",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
