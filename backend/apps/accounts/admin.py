"""Django owner admin configuration for custom User model."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm

from .models import User


class AdminUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email", "full_name", "phone", "role", "email_verified", "profile_picture")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    model = User
    add_form = AdminUserCreationForm
    list_display = ("email", "full_name", "role", "email_verified", "totp_enabled", "is_active")
    list_filter = ("role", "email_verified", "totp_enabled", "is_active", "is_staff")
    search_fields = ("email", "full_name", "phone")
    ordering = ("email",)
    readonly_fields = ("public_id", "date_joined", "last_login", "last_login_ip", "email_verified_at", "data_consent_at")

    fieldsets = (
        (None, {"fields": ("public_id", "email", "password")}),
        ("Personal Info", {"fields": ("full_name", "phone", "profile_picture", "role")}),
        ("Verification & 2FA", {"fields": ("email_verified", "email_verified_at", "totp_enabled")}),
        ("Data Protection", {"fields": ("data_consent_accepted", "data_consent_at")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Timestamps", {"fields": ("date_joined", "last_login", "last_login_ip")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "full_name",
                    "phone",
                    "role",
                    "profile_picture",
                    "password1",
                    "password2",
                    "email_verified",
                ),
            },
        ),
    )
