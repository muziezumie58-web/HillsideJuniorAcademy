"""Audit logging services with IP extraction and sensitive field redaction."""

import logging
from typing import Any

from django.http import HttpRequest

from .models import AuditLog

logger = logging.getLogger("apps.audit")

SENSITIVE_KEYS = {
    "password",
    "password1",
    "password2",
    "new_password1",
    "new_password2",
    "totp_secret",
    "totp_backup_codes_hash",
    "bank_account",
    "bank_account_number",
    "secret",
    "token",
    "csrfmiddlewaretoken",
}


def get_client_ip(request: HttpRequest | None) -> str | None:
    """Extract the originating client IP address safely."""
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def sanitize_audit_payload(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """Redact secrets and passwords from before/after JSON payloads."""
    if payload is None:
        return None
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        if key.lower() in SENSITIVE_KEYS or "secret" in key.lower() or "password" in key.lower():
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = sanitize_audit_payload(value)
        else:
            cleaned[key] = value
    return cleaned


def log_audit_event(
    *,
    action: str,
    summary: str,
    actor=None,
    actor_email: str = "",
    request: HttpRequest | None = None,
    target_model: str = "",
    target_id: str = "",
    before_data: dict[str, Any] | None = None,
    after_data: dict[str, Any] | None = None,
) -> AuditLog:
    """Create an immutable AuditLog entry."""
    resolved_actor = actor
    if resolved_actor is None and request is not None and getattr(request, "user", None):
        if request.user.is_authenticated:
            resolved_actor = request.user

    email_value = actor_email
    role_value = ""
    if resolved_actor is not None and getattr(resolved_actor, "is_authenticated", False):
        email_value = email_value or getattr(resolved_actor, "email", "")
        role_value = getattr(resolved_actor, "role", "")

    user_agent = ""
    if request is not None:
        user_agent = request.META.get("HTTP_USER_AGENT", "")[:512]

    entry = AuditLog.objects.create(
        actor=resolved_actor if getattr(resolved_actor, "pk", None) else None,
        actor_email=email_value,
        actor_role=role_value,
        action=action,
        target_model=target_model,
        target_id=str(target_id) if target_id else "",
        summary=summary[:255],
        before_data=sanitize_audit_payload(before_data),
        after_data=sanitize_audit_payload(after_data),
        ip_address=get_client_ip(request),
        user_agent=user_agent,
    )
    logger.info("Audit %s (%s): %s", action, email_value or "system", summary)
    return entry
