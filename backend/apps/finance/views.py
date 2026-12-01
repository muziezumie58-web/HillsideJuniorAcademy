"""Phase 4 finance views with manual reconciliation and Paynow-ready hooks."""

from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.students.models import ParentChildLink, Student

from .forms import FeeStructureForm, InvoiceCreateForm, PaymentCreateForm
from .models import FeeStructure, Invoice, Payment, PaynowLog, Receipt
from .services import generate_receipt_pdf


def _paynow_is_configured() -> bool:
    return bool(
        getattr(settings, "PAYNOW_INTEGRATION_ID", "")
        and getattr(settings, "PAYNOW_INTEGRATION_KEY", "")
    )


@role_required(User.Role.ADMIN)
def fee_structure_list(request):
    structures = FeeStructure.objects.all().order_by("grade", "term", "currency")
    return render(request, "finance/fee_structure_list.html", {"structures": structures})


@role_required(User.Role.ADMIN)
def fee_structure_create(request):
    form = FeeStructureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Fee structure saved.")
        return redirect("finance:fee_structure_list")
    return render(request, "finance/fee_structure_form.html", {"form": form})


@role_required(User.Role.ADMIN)
@require_POST
def fee_structure_toggle(request, pk):
    structure = get_object_or_404(FeeStructure, pk=pk)
    structure.is_active = not structure.is_active
    structure.save(update_fields=["is_active", "updated_at"])
    messages.success(request, f"Fee structure {'activated' if structure.is_active else 'deactivated'}.")
    return redirect("finance:fee_structure_list")


@role_required(User.Role.ADMIN)
def invoice_list(request):
    invoices = Invoice.objects.select_related("student", "fee_structure").order_by("-date_issued")
    return render(request, "finance/invoice_list.html", {"invoices": invoices})


@role_required(User.Role.ADMIN)
def invoice_create(request):
    form = InvoiceCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        fee = form.cleaned_data["fee_structure"]
        base_amount = fee.total_fee()
        invoice = form.save(commit=False)
        invoice.base_amount = base_amount
        invoice.amount_due = base_amount
        invoice.amount_paid = Decimal("0")
        invoice.currency = fee.currency
        invoice.reference_number = f"INV-{timezone.localdate().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"
        invoice.status = Invoice.Status.OPEN
        invoice.save()
        log_audit_event(
            action=AuditLog.Action.RECORD_CREATED,
            summary=f"Invoice {invoice.reference_number} created for {invoice.student.full_name}",
            actor=request.user,
            request=request,
            target_model="finance.Invoice",
            target_id=str(invoice.pk),
        )
        messages.success(request, f"Invoice {invoice.reference_number} created.")
        return redirect("finance:invoice_detail", pk=invoice.pk)
    return render(request, "finance/invoice_create.html", {"form": form})


@role_required(User.Role.ADMIN, User.Role.PARENT)
def invoice_detail(request, pk):
    invoice = get_object_or_404(
        Invoice.objects.select_related("student", "fee_structure"),
        pk=pk,
    )
    if request.user.role == User.Role.PARENT:
        if not ParentChildLink.objects.filter(
            parent=request.user,
            student=invoice.student,
            can_view_finance=True,
        ).exists():
            raise PermissionDenied("You cannot view this learner's invoice.")
    payments = invoice.payments.select_related("confirmed_by").order_by("-date_paid")
    return render(request, "finance/invoice_detail.html", {"invoice": invoice, "payments": payments})


@role_required(User.Role.ADMIN)
@transaction.atomic
def invoice_pay(request, pk):
    invoice = get_object_or_404(Invoice.objects.select_for_update().select_related("student"), pk=pk)
    form = PaymentCreateForm(request.POST or None, initial={"invoice": invoice})
    if request.method == "POST" and form.is_valid():
        payment = form.save(commit=False)
        if payment.invoice_id != invoice.pk:
            raise PermissionDenied("The payment must be assigned to this invoice.")
        amount = Decimal(str(payment.amount))
        if amount <= 0:
            form.add_error("amount", "Payment amount must be greater than zero.")
        elif amount > Decimal(str(invoice.amount_due)):
            form.add_error("amount", "Payment amount cannot exceed the balance due.")
        else:
            payment.confirmed_by = request.user
            payment.save()
            invoice.mark_as_paid(amount)
            Receipt.objects.create(
                invoice=invoice,
                payment=payment,
                receipt_number=f"REC-{timezone.localdate().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}",
                pdf_file="",
                generated_by=request.user,
                status="pending",
            )
            log_audit_event(
                action=AuditLog.Action.PAYMENT_RECORDED,
                summary=f"{amount} {invoice.currency} payment recorded for invoice {invoice.reference_number}",
                actor=request.user,
                request=request,
                target_model="finance.Payment",
                target_id=str(payment.pk),
            )
            messages.success(request, "Payment recorded and invoice balance updated.")
            return redirect("finance:invoice_detail", pk=invoice.pk)
    return render(request, "finance/payment_create.html", {"form": form, "invoice": invoice})


@role_required(User.Role.ADMIN)
def payment_list(request):
    payments = Payment.objects.select_related("invoice__student", "confirmed_by").order_by("-date_paid")
    return render(request, "finance/payment_list.html", {"payments": payments})


@role_required(User.Role.ADMIN)
def payment_create(request):
    form = PaymentCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        payment = form.save(commit=False)
        invoice = payment.invoice
        amount = Decimal(str(payment.amount))
        if amount <= 0:
            form.add_error("amount", "Payment amount must be greater than zero.")
        elif amount > Decimal(str(invoice.amount_due)):
            form.add_error("amount", "Payment amount cannot exceed the balance due.")
        else:
            payment.confirmed_by = request.user
            payment.save()
            invoice.mark_as_paid(amount)
            Receipt.objects.create(
                invoice=invoice,
                payment=payment,
                receipt_number=f"REC-{timezone.localdate().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}",
                pdf_file="",
                generated_by=request.user,
                status="pending",
            )
            messages.success(request, "Payment recorded.")
            return redirect("finance:payment_list")
    return render(request, "finance/payment_create.html", {"form": form})


@role_required(User.Role.ADMIN)
def receipt_download(request, pk):
    receipt = get_object_or_404(Receipt.objects.select_related("invoice__student", "payment"), pk=pk)
    if not receipt.pdf_file:
        from django.core.files.base import ContentFile

        pdf_bytes = generate_receipt_pdf(receipt)
        receipt.pdf_file.save(
            f"{receipt.receipt_number}.pdf",
            ContentFile(pdf_bytes),
            save=True,
        )
        receipt.status = "generated"
        receipt.save(update_fields=["status"])
    response = HttpResponse(receipt.pdf_file.read(), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{receipt.receipt_number}.pdf"'
    return response


@role_required(User.Role.PARENT)
def student_fee_balance(request, student_id):
    student = get_object_or_404(Student, pk=student_id)
    link = ParentChildLink.objects.filter(
        parent=request.user,
        student=student,
        can_view_finance=True,
    ).first()
    if not link:
        raise PermissionDenied("You cannot view finance information for this learner.")
    invoices = Invoice.objects.filter(student=student).order_by("-date_issued")
    totals = invoices.aggregate(
        due=Sum("amount_due"),
        paid=Sum("amount_paid"),
    )
    return render(
        request,
        "finance/student_fee_balance.html",
        {
            "student": student,
            "invoices": invoices,
            "balance_due": totals["due"] or Decimal("0"),
            "amount_paid": totals["paid"] or Decimal("0"),
        },
    )


@role_required(User.Role.PARENT)
@require_POST
def paynow_initiate(request):
    if not _paynow_is_configured():
        return HttpResponse(
            "Paynow is not configured yet. Manual and reconciliation features remain available.",
            status=503,
        )
    # Integration adapter placeholder: credentials are intentionally not required for current operation.
    return HttpResponse("Paynow integration adapter is ready for configuration.", status=202)


@require_POST
def paynow_callback(request):
    if not _paynow_is_configured():
        return HttpResponse("Paynow is not configured.", status=503)
    transaction_id = request.POST.get("reference") or request.POST.get("pollurl") or uuid4().hex
    PaynowLog.objects.update_or_create(
        transaction_id=str(transaction_id),
        defaults={
            "amount": Decimal(request.POST.get("amount", "0") or "0"),
            "currency": request.POST.get("currency", "USD"),
            "method": request.POST.get("method", ""),
            "status": PaynowLog.Status.PENDING,
            "paynow_response": dict(request.POST),
            "hash_verified": False,
            "date_callback": timezone.now(),
        },
    )
    return HttpResponse("OK")
