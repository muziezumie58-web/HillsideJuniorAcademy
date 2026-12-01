from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["channel", "recipient_email", "recipient_phone", "status", "attempts", "sent_at", "created_at"]
    list_filter = ["channel", "status", "provider", "created_at"]
    search_fields = ["recipient_email", "recipient_phone", "subject", "provider_message_id"]
    readonly_fields = [
        "public_id",
        "attempts",
        "provider",
        "provider_message_id",
        "error_message",
        "queued_at",
        "sent_at",
        "created_at",
        "updated_at",
    ]
