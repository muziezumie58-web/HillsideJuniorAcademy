from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event

from .forms import NotificationComposeForm
from .models import Notification
from .services import send_notification


@role_required(User.Role.ADMIN)
def notification_list(request):
    notifications = Notification.objects.select_related("recipient", "created_by").all()
    return render(request, "notifications/notification_list.html", {"notifications": notifications})


@role_required(User.Role.ADMIN)
def notification_compose(request):
    form = NotificationComposeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        channel = form.cleaned_data["channel"]
        audience = form.cleaned_data["audience"]
        recipients = []

        if audience == "parents":
            parent_accounts = User.objects.filter(
                role=User.Role.PARENT,
                is_active=True,
                email_verified=True,
            )
            if channel == Notification.Channel.EMAIL:
                parent_accounts = parent_accounts.exclude(email="")
            else:
                parent_accounts = parent_accounts.exclude(phone="")
            recipients = list(parent_accounts)
        else:
            recipient = None
            if channel == "email":
                recipient_email = form.cleaned_data["recipient_email"]
            else:
                recipient_email = ""
            recipient_phone = form.cleaned_data["recipient_phone"]

            recipient = type("Recipient", (), {
                "email": recipient_email,
                "phone": recipient_phone,
                "full_name": recipient_email or recipient_phone,
            })()
            recipients = [recipient]

        created_count = 0
        for recipient in recipients:
            notification = Notification.objects.create(
                recipient=recipient if isinstance(recipient, User) else None,
                recipient_email=getattr(recipient, "email", "") if channel == "email" else "",
                recipient_phone=getattr(recipient, "phone", "") if channel in ("sms", "whatsapp") else "",
                channel=channel,
                subject=form.cleaned_data["subject"],
                message=form.cleaned_data["message"],
                status=Notification.Status.DRAFT,
                created_by=request.user,
            )
            send_notification(notification)
            created_count += 1

        log_audit_event(
            action=AuditLog.Action.RECORD_CREATED,
            summary=f"{created_count} {channel} notification(s) created",
            actor=request.user,
            request=request,
            target_model="notifications.Notification",
            target_id="batch",
        )
        messages.success(request, f"{created_count} notification(s) processed.")
        return redirect("notifications:list")

    return render(request, "notifications/notification_compose.html", {"form": form})


@role_required(User.Role.ADMIN)
@require_POST
def notification_retry(request, pk):
    notification = get_object_or_404(Notification, pk=pk)
    if notification.status not in {
        Notification.Status.FAILED,
        Notification.Status.SKIPPED,
    }:
        raise PermissionDenied("Only failed or skipped notifications can be retried.")
    send_notification(notification)
    messages.success(request, "Notification retry processed.")
    return redirect("notifications:list")
