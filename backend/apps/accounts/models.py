"""
Custom User model, role definitions, and TOTP 2FA support.

Public-facing references use UUID `public_id` to prevent IDOR.
"""

import secrets
import uuid

import pyotp
from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

from .crypto import decrypt_value, encrypt_value


def teacher_profile_picture_upload_path(instance, filename):
    return f"teachers/profile-pictures/{instance.public_id}/{filename}"


class UserManager(BaseUserManager):
    """Custom manager using normalized email as unique login identifier."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("email_verified", True)
        extra_fields.setdefault("role", User.Role.ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Primary authentication user for Hillside Junior Academy."""

    class Role(models.TextChoices):
        ADMIN = "admin", "School Admin"
        HEADMISTRESS = "headmistress", "Headmistress"
        TEACHER = "teacher", "Teacher"
        PARENT = "parent", "Parent / Guardian"

    public_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )
    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=24, blank=True)
    profile_picture = models.ImageField(
        upload_to=teacher_profile_picture_upload_path,
        blank=True,
        help_text="Optional profile picture for teacher portal accounts.",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.PARENT,
        db_index=True,
    )

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)

    # 2FA (TOTP) fields — secret stored encrypted at rest
    totp_secret_encrypted = models.TextField(blank=True)
    totp_enabled = models.BooleanField(default=False)
    totp_backup_codes_hash = models.JSONField(default=list, blank=True)

    # Zimbabwe Cyber & Data Protection Act consent tracking
    data_consent_accepted = models.BooleanField(default=False)
    data_consent_at = models.DateTimeField(null=True, blank=True)

    date_joined = models.DateTimeField(default=timezone.now)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name", "email"]
        verbose_name = "User Account"
        verbose_name_plural = "User Accounts"

    def __str__(self) -> str:
        return f"{self.full_name} ({self.get_role_display()})"

    @property
    def requires_2fa(self) -> bool:
        """2FA is mandatory for Admin, Headmistress, and platform superusers unless disabled via env."""
        if not getattr(settings, "ENFORCE_MANDATORY_2FA", True):
            return False
        return self.role in {self.Role.ADMIN, self.Role.HEADMISTRESS} or self.is_superuser

    @property
    def totp_secret(self) -> str:
        """Return decrypted TOTP base32 secret."""
        return decrypt_value(self.totp_secret_encrypted)

    @totp_secret.setter
    def totp_secret(self, raw_secret: str) -> None:
        self.totp_secret_encrypted = encrypt_value(raw_secret) if raw_secret else ""

    def get_totp_uri(self, issuer_name: str = "Hillside Junior Academy") -> str:
        """Generate otpauth:// URI for authenticator apps."""
        secret = self.totp_secret
        if not secret:
            return ""
        return pyotp.totp.TOTP(secret).provisioning_uri(
            name=self.email,
            issuer_name=issuer_name,
        )

    def verify_totp_code(self, code: str) -> bool:
        """Verify a 6-digit TOTP token or consume a single-use recovery code."""
        cleaned = (code or "").strip().replace(" ", "").upper()
        if not cleaned:
            return False

        secret = self.totp_secret
        if secret and cleaned.isdigit() and len(cleaned) == 6:
            totp = pyotp.TOTP(secret)
            if totp.verify(cleaned, valid_window=1):
                return True

        # Check single-use backup codes
        for idx, hashed in enumerate(self.totp_backup_codes_hash or []):
            if check_password(cleaned, hashed):
                remaining = list(self.totp_backup_codes_hash)
                remaining.pop(idx)
                self.totp_backup_codes_hash = remaining
                self.save(update_fields=["totp_backup_codes_hash"])
                return True
        return False

    def generate_backup_codes(self, count: int = 8) -> list[str]:
        """Generate fresh single-use recovery codes and store only their hashes."""
        plain_codes = [
            f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
            for _ in range(count)
        ]
        self.totp_backup_codes_hash = [make_password(code) for code in plain_codes]
        return plain_codes

    def get_dashboard_url_name(self) -> str:
        """Return the named URL for this user's primary role dashboard."""
        mapping = {
            self.Role.ADMIN: "school:admin_dashboard",
            self.Role.HEADMISTRESS: "school:headmistress_dashboard",
            self.Role.TEACHER: "school:teacher_dashboard",
            self.Role.PARENT: "school:parent_dashboard",
        }
        return mapping.get(self.role, "school:parent_dashboard")
