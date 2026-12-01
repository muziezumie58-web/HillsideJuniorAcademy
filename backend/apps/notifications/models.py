"""Notification delivery log for email, SMS, and WhatsApp (Phase 6)."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    recipient_email = models.EmailField(blank=True)
    recipient_phone = models.CharField(max_length=32, blank=True)
    channel = models.CharField(max_length=20, choices=Channel.choices)
    subject = models.CharField(max_length=180, blank=True)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    provider = models.CharField(max_length=80, blank=True)
    provider_message_id = models.CharField(max_length=180, blank=True)
    error_message = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    queued_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["channel", "status", "created_at"]),
            models.Index(fields=["recipient", "created_at"]),
        ]

    def mark_sent(self, provider: str = "", provider_message_id: str = "") -> None:
        self.status = self.Status.SENT
        self.provider = provider
        self.provider_message_id = provider_message_id
        self.error_message = ""
        self.sent_at = timezone.now()
        self.save(update_fields=["status", "provider", "provider_message_id", "error_message", "sent_at", "updated_at"])

    def mark_failed(self, error_message: str) -> None:
        self.status = self.Status.FAILED
        self.error_message = error_message[:4000]
        self.save(update_fields=["status", "error_message", "updated_at"])

    def __str__(self) -> str:
        return f"{self.get_channel_display()} to {self.recipient_email or self.recipient_phone or 'recipient'}"
