"""Staff records and payroll portal views."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event

from .forms import PayrollRunForm, PayslipForm, StaffProfileForm
from .models import PayrollRun, Payslip, StaffProfile
from .services import generate_payslip_pdf


@role_required(User.Role.ADMIN)
def staff_list_view(request):
    profiles = StaffProfile.objects.select_related("user").all()
    return render(
        request,
        "portals/staff/staff_list.html",
        {"portal_title": "Staff Records", "staff_profiles": profiles},
    )


@role_required(User.Role.ADMIN)
def staff_profile_create_view(request):
    form = StaffProfileForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        profile = form.save()
        log_audit_event(
            action=AuditLog.Action.RECORD_CREATED,
            summary=f"Staff record created for {profile.user.email}",
            actor=request.user,
            request=request,
            target_model="staff.StaffProfile",
            target_id=str(profile.pk),
            after_data={
                "employee_number": profile.employee_number,
                "job_title": profile.job_title,
                "user_id": profile.user_id,
            },
        )
        messages.success(request, "Staff record created.")
        return redirect("staff:staff_list")
    return render(
        request,
        "portals/staff/staff_form.html",
        {"portal_title": "Add Staff Record", "form": form},
    )


@role_required(User.Role.ADMIN)
def staff_profile_edit_view(request, pk):
    profile = get_object_or_404(
        StaffProfile.objects.select_related("user"),
        pk=pk,
    )
    form = StaffProfileForm(request.POST or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        before = {
            "employee_number": profile.employee_number,
            "job_title": profile.job_title,
            "is_active": profile.is_active,
        }
        profile = form.save()
        log_audit_event(
            action=AuditLog.Action.RECORD_UPDATED,
            summary=f"Staff record updated for {profile.user.email}",
            actor=request.user,
            request=request,
            target_model="staff.StaffProfile",
            target_id=str(profile.pk),
            before_data=before,
            after_data={
                "employee_number": profile.employee_number,
                "job_title": profile.job_title,
                "is_active": profile.is_active,
            },
        )
        messages.success(request, "Staff record updated.")
        return redirect("staff:staff_list")
    return render(
        request,
        "portals/staff/staff_form.html",
        {
            "portal_title": "Edit Staff Record",
            "form": form,
            "staff_profile": profile,
        },
    )


@role_required(User.Role.ADMIN)
def payroll_run_list_view(request):
    runs = PayrollRun.objects.select_related("created_by").prefetch_related("items")
    return render(
        request,
        "portals/staff/payroll_list.html",
        {"portal_title": "Payroll", "payroll_runs": runs},
    )


@role_required(User.Role.ADMIN)
def payroll_run_create_view(request):
    form = PayrollRunForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        payroll_run = form.save(commit=False)
        payroll_run.created_by = request.user
        try:
            payroll_run.save()
        except IntegrityError:
            form.add_error(
                None,
                "A payroll run already exists for that month and currency.",
            )
        else:
            log_audit_event(
                action=AuditLog.Action.PAYROLL_MODIFIED,
                summary=f"Draft payroll run created: {payroll_run}",
                actor=request.user,
                request=request,
                target_model="staff.PayrollRun",
                target_id=str(payroll_run.pk),
                after_data={
                    "year": payroll_run.year,
                    "month": payroll_run.month,
                    "currency": payroll_run.currency,
                    "status": payroll_run.status,
                },
            )
            messages.success(request, "Draft payroll run created.")
            return redirect("staff:payroll_run_detail", pk=payroll_run.pk)
    return render(
        request,
        "portals/staff/payroll_run_form.html",
        {"portal_title": "Create Payroll Run", "form": form},
    )


@role_required(User.Role.ADMIN)
def payroll_run_detail_view(request, pk):
    payroll_run = get_object_or_404(
        PayrollRun.objects.select_related("created_by", "approved_by", "paid_by")
        .prefetch_related("items__staff_profile__user"),
        pk=pk,
    )
    form = PayslipForm(payroll_run, request.POST or None)
    if request.method == "POST" and payroll_run.status == PayrollRun.Status.DRAFT:
        if form.is_valid():
            try:
                payslip = form.save()
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                log_audit_event(
                    action=AuditLog.Action.PAYROLL_MODIFIED,
                    summary=f"Payslip added for {payslip.staff_profile.user.email} to {payroll_run}",
                    actor=request.user,
                    request=request,
                    target_model="staff.Payslip",
                    target_id=str(payslip.pk),
                    after_data={
                        "employee_number": payslip.staff_profile.employee_number,
                        "gross_pay": str(payslip.gross_pay),
                        "deductions": str(payslip.deductions),
                        "net_pay": str(payslip.net_pay),
                    },
                )
                messages.success(request, "Payslip added to the draft payroll.")
                return redirect("staff:payroll_run_detail", pk=payroll_run.pk)
    elif request.method == "POST":
        form.add_error(None, "Payslips cannot be changed after the run is approved.")
    return render(
        request,
        "portals/staff/payroll_detail.html",
        {
            "portal_title": str(payroll_run),
            "payroll_run": payroll_run,
            "form": form,
        },
    )


@role_required(User.Role.ADMIN)
@require_POST
def payroll_run_approve_view(request, pk):
    with transaction.atomic():
        payroll_run = get_object_or_404(
            PayrollRun.objects.select_for_update(),
            pk=pk,
        )
        if payroll_run.status != PayrollRun.Status.DRAFT:
            messages.error(request, "Only draft payroll runs can be approved.")
            return redirect("staff:payroll_run_detail", pk=pk)
        if not payroll_run.items.exists():
            messages.error(request, "Add at least one payslip before approval.")
            return redirect("staff:payroll_run_detail", pk=pk)
        payroll_run.status = PayrollRun.Status.APPROVED
        payroll_run.approved_by = request.user
        payroll_run.save(update_fields=["status", "approved_by", "updated_at"])
    log_audit_event(
        action=AuditLog.Action.PAYROLL_MODIFIED,
        summary=f"Payroll run approved: {payroll_run}",
        actor=request.user,
        request=request,
        target_model="staff.PayrollRun",
        target_id=str(payroll_run.pk),
        after_data={"status": payroll_run.status},
    )
    messages.success(request, "Payroll run approved; payslips are now available to staff.")
    return redirect("staff:payroll_run_detail", pk=pk)


@role_required(User.Role.ADMIN)
@require_POST
def payroll_run_mark_paid_view(request, pk):
    with transaction.atomic():
        payroll_run = get_object_or_404(
            PayrollRun.objects.select_for_update(),
            pk=pk,
        )
        if payroll_run.status != PayrollRun.Status.APPROVED:
            messages.error(request, "Only approved payroll runs can be marked as paid.")
            return redirect("staff:payroll_run_detail", pk=pk)
        payroll_run.status = PayrollRun.Status.PAID
        payroll_run.paid_by = request.user
        payroll_run.paid_at = timezone.now()
        payroll_run.save(
            update_fields=["status", "paid_by", "paid_at", "updated_at"]
        )
    log_audit_event(
        action=AuditLog.Action.PAYROLL_MODIFIED,
        summary=f"Payroll run marked paid: {payroll_run}",
        actor=request.user,
        request=request,
        target_model="staff.PayrollRun",
        target_id=str(payroll_run.pk),
        after_data={"status": payroll_run.status},
    )
    messages.success(request, "Payroll run marked as paid.")
    return redirect("staff:payroll_run_detail", pk=pk)


@role_required(User.Role.ADMIN, User.Role.TEACHER, User.Role.HEADMISTRESS)
def payslip_list_view(request):
    payslips = Payslip.objects.select_related(
        "payroll_run",
        "staff_profile__user",
    )
    if request.user.role != User.Role.ADMIN and not request.user.is_superuser:
        payslips = payslips.filter(
            staff_profile__user=request.user,
            payroll_run__status__in=[
                PayrollRun.Status.APPROVED,
                PayrollRun.Status.PAID,
            ],
        )
    return render(
        request,
        "portals/staff/payslip_list.html",
        {
            "portal_title": "My Payslips" if request.user.role != User.Role.ADMIN else "Staff Payslips",
            "payslips": payslips,
        },
    )


@role_required(User.Role.ADMIN, User.Role.TEACHER, User.Role.HEADMISTRESS)
def payslip_pdf_view(request, pk):
    payslip = get_object_or_404(
        Payslip.objects.select_related(
            "payroll_run",
            "staff_profile__user",
        ),
        pk=pk,
    )
    is_admin = request.user.role == User.Role.ADMIN or request.user.is_superuser
    if not is_admin and payslip.staff_profile.user_id != request.user.pk:
        raise PermissionDenied("You can only view your own payslips.")
    if not is_admin and payslip.payroll_run.status == PayrollRun.Status.DRAFT:
        raise PermissionDenied("This payslip has not been approved for release.")

    response = HttpResponse(generate_payslip_pdf(payslip), content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="payslip-{payslip.period_label}-'
        f'{payslip.staff_profile.employee_number}.pdf"'
    )
    return response
