"""
Append-only audit trail model for Hillside Junior Academy.

Records all sensitive operations across authentication, student records,
marks, finance, payroll, and permissions. Modifications or deletions of
existing AuditLog entries are strictly blocked at the model layer.
"""

import uuid
from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Immutable audit log entry."""

    class Action(models.TextChoices):
        AUTH_LOGIN = "AUTH_LOGIN", "User Logged In"
        AUTH_LOGIN_FAILED = "AUTH_LOGIN_FAILED", "Login Failed"
        AUTH_LOGOUT = "AUTH_LOGOUT", "User Logged Out"
        AUTH_REGISTER = "AUTH_REGISTER", "Parent Registered"
        AUTH_EMAIL_VERIFIED = "AUTH_EMAIL_VERIFIED", "Email Verified"
        AUTH_2FA_ENABLED = "AUTH_2FA_ENABLED", "2FA Enabled"
        AUTH_2FA_DISABLED = "AUTH_2FA_DISABLED", "2FA Disabled"
        AUTH_2FA_FAILED = "AUTH_2FA_FAILED", "2FA Verification Failed"
        AUTH_PASSWORD_CHANGED = "AUTH_PASSWORD_CHANGED", "Password Changed"
        PERMISSION_DENIED = "PERMISSION_DENIED", "Permission Denied"
        RECORD_CREATED = "RECORD_CREATED", "Record Created"
        RECORD_UPDATED = "RECORD_UPDATED", "Record Updated"
        RECORD_DELETED = "RECORD_DELETED", "Record Deleted"
        MARK_MODIFIED = "MARK_MODIFIED", "Mark Modified"
        PAYMENT_RECORDED = "PAYMENT_RECORDED", "Payment Recorded"
        PAYROLL_MODIFIED = "PAYROLL_MODIFIED", "Payroll Modified"
        EXPORT_DATA = "EXPORT_DATA", "Data Exported"
        SYSTEM_SEED = "SYSTEM_SEED", "System Seeded"

    public_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    actor_email = models.EmailField(blank=True, db_index=True)
    actor_role = models.CharField(max_length=32, blank=True)
    action = models.CharField(max_length=48, choices=Action.choices, db_index=True)
    target_model = models.CharField(max_length=100, blank=True, db_index=True)
    target_id = models.CharField(max_length=100, blank=True, db_index=True)
    summary = models.CharField(max_length=255)
    before_data = models.JSONField(null=True, blank=True)
    after_data = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["action", "created_at"]),
            models.Index(fields=["target_model", "target_id"]),
        ]
        verbose_name = "Audit Log Entry"
        verbose_name_plural = "Audit Log Entries"

    def save(self, *args, **kwargs):
        """Allow initial creation only; block updates to preserve immutability."""
        if self.pk is not None:
            raise PermissionError(
                "AuditLog entries are append-only and cannot be modified."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Block deletion to preserve an immutable audit trail."""
        raise PermissionError(
            "AuditLog entries are append-only and cannot be deleted."
        )

    def __str__(self) -> str:
        who = self.actor_email or "anonymous"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {who} -> {self.action}: {self.summary}"
