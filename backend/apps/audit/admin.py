"""Read-only Django admin configuration for AuditLog."""

from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "actor_email", "actor_role", "target_model", "ip_address", "summary")
    list_filter = ("action", "actor_role", "target_model")
    search_fields = ("actor_email", "summary", "target_id", "ip_address")
    readonly_fields = (
        "public_id",
        "actor",
        "actor_email",
        "actor_role",
        "action",
        "target_model",
        "target_id",
        "summary",
        "before_data",
        "after_data",
        "ip_address",
        "user_agent",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
