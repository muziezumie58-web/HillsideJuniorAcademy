"""Email, SMS, and WhatsApp delivery adapters."""

import json
import re
from http.client import HTTPException
from smtplib import SMTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import Notification


def sms_whatsapp_is_configured(channel: str | None = None) -> bool:
    if channel == Notification.Channel.SMS:
        return bool(
            getattr(settings, "SMS_API_URL", "")
            and getattr(settings, "SMS_API_KEY", "")
        )
    if channel == Notification.Channel.WHATSAPP:
        return bool(
            getattr(settings, "WHATSAPP_API_URL", "")
            and getattr(settings, "WHATSAPP_API_TOKEN", "")
        )
    return any(
        (
            getattr(settings, "SMS_API_URL", "")
            and getattr(settings, "SMS_API_KEY", ""),
            getattr(settings, "WHATSAPP_API_URL", "")
            and getattr(settings, "WHATSAPP_API_TOKEN", ""),
        )
    )


def _normalize_phone_number(value: str) -> str:
    normalized = re.sub(r"[\s().-]", "", value)
    if normalized.startswith("0"):
        normalized = "+263" + normalized[1:]
    elif normalized.startswith("263"):
        normalized = "+" + normalized
    if not re.fullmatch(r"\+[1-9]\d{7,14}", normalized):
        raise ValueError("Enter a valid phone number in international format.")
    return normalized


def _provider_config(channel: str) -> tuple[str, str, str]:
    if channel == Notification.Channel.SMS:
        return (
            getattr(settings, "SMS_API_URL", ""),
            getattr(settings, "SMS_API_KEY", ""),
            "sms_api",
        )
    return (
        getattr(settings, "WHATSAPP_API_URL", ""),
        getattr(settings, "WHATSAPP_API_TOKEN", ""),
        "whatsapp_api",
    )


def _send_http_notification(notification: Notification) -> Notification:
    endpoint, credential, provider = _provider_config(notification.channel)
    if not endpoint or not credential:
        notification.status = Notification.Status.SKIPPED
        notification.error_message = (
            f"{notification.get_channel_display()} provider URL and credential are required."
        )
        notification.save(
            update_fields=["status", "error_message", "updated_at"]
        )
        return notification

    try:
        parsed_endpoint = urlsplit(endpoint)
        endpoint_hostname = parsed_endpoint.hostname
    except ValueError:
        notification.mark_failed("Provider endpoint must be a valid HTTPS URL.")
        return notification
    local_http_allowed = settings.DEBUG and endpoint_hostname in {
        "localhost",
        "127.0.0.1",
        "::1",
    }
    if (
        parsed_endpoint.username
        or parsed_endpoint.password
        or not endpoint_hostname
        or (parsed_endpoint.scheme != "https" and not (
            parsed_endpoint.scheme == "http" and local_http_allowed
        ))
    ):
        notification.mark_failed("Provider endpoint must be a valid HTTPS URL.")
        return notification

    try:
        recipient_phone = _normalize_phone_number(notification.recipient_phone)
    except ValueError as exc:
        notification.mark_failed(str(exc))
        return notification

    payload = json.dumps(
        {
            "to": recipient_phone,
            "message": notification.message,
            "subject": notification.subject,
            "notification_id": str(notification.public_id),
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Notification-ID": str(notification.public_id),
    }
    if notification.channel == Notification.Channel.SMS:
        headers["X-API-Key"] = credential
    else:
        headers["Authorization"] = f"Bearer {credential}"
    try:
        request = Request(endpoint, data=payload, headers=headers, method="POST")
        with urlopen(
            request,
            timeout=getattr(settings, "NOTIFICATIONS_REQUEST_TIMEOUT", 10),
        ) as response:
            response_body = response.read(65536)
    except HTTPError as exc:
        notification.mark_failed(f"Notification provider returned HTTP {exc.code}.")
        return notification
    except (HTTPException, OSError, TimeoutError, URLError, ValueError) as exc:
        notification.mark_failed(
            f"Notification provider request failed ({type(exc).__name__})."
        )
        return notification

    try:
        response_data = json.loads(response_body.decode("utf-8")) if response_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        response_data = {}
    if not isinstance(response_data, dict):
        response_data = {}
    provider_message_id = response_data.get("message_id") or response_data.get("id")
    notification.mark_sent(
        provider=provider,
        provider_message_id=str(provider_message_id or "")[:180],
    )
    return notification


def send_notification(notification: Notification) -> Notification:
    notification.attempts += 1
    notification.status = Notification.Status.QUEUED
    notification.queued_at = timezone.now()
    notification.save(update_fields=["attempts", "status", "queued_at", "updated_at"])

    if notification.channel == Notification.Channel.EMAIL:
        if not notification.recipient_email:
            notification.mark_failed("Recipient email is missing.")
            return notification
        try:
            sent = send_mail(
                notification.subject or "Hillside Junior Academy",
                notification.message,
                settings.DEFAULT_FROM_EMAIL,
                [notification.recipient_email],
                fail_silently=False,
            )
        except (SMTPException, OSError, TimeoutError, ValueError) as exc:
            notification.mark_failed(f"Email delivery failed ({type(exc).__name__}).")
            return notification
        if sent:
            notification.mark_sent(provider="django_email")
        else:
            notification.mark_failed("Email backend did not accept the message.")
        return notification

    if not notification.recipient_phone:
        notification.mark_failed("Recipient phone number is missing.")
        return notification
    return _send_http_notification(notification)
