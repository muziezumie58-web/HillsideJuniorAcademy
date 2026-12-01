"""Role-based and object-level access decorators."""

from functools import wraps
from urllib.parse import quote

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event


def _login_url_for_path(path: str) -> str:
    """Route unauthenticated visitors to the matching role login extension."""
    if path.startswith("/portal/teacher/"):
        return reverse("teacher_login")
    if path.startswith("/portal/admin/"):
        return reverse("admin_login")
    if path.startswith("/portal/headmistress/"):
        return reverse("headmistress_login")
    return reverse("accounts:login")


def role_required(*allowed_roles: str):
    """
    Restrict view access to authenticated, email-verified users holding one
    of `allowed_roles`. Logs unauthorized access attempts to AuditLog.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                login_path = _login_url_for_path(request.path)
                return redirect(f"{login_path}?next={quote(request.get_full_path())}")

            if not user.email_verified and not user.is_superuser:
                messages.warning(
                    request,
                    "Please verify your email address before accessing your portal.",
                )
                return redirect("accounts:verify_email_sent")

            if user.role not in allowed_roles and not user.is_superuser:
                log_audit_event(
                    action=AuditLog.Action.PERMISSION_DENIED,
                    summary=f"Unauthorized access attempt to {request.path}",
                    actor=user,
                    request=request,
                    target_model="HTTP",
                    target_id=request.path,
                )
                raise PermissionDenied("You do not have permission to access this area.")

            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator
