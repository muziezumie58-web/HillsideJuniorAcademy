"""
Student records, encrypted sensitive health/identity data, guardians,
and single-use cryptographic parent-child linking codes.
"""

from datetime import timedelta
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.accounts.crypto import decrypt_value, encrypt_value
from apps.cms.utils import sanitize_plain_text
from apps.school.models import SchoolClass


class Student(models.Model):
    """Enrolled learner record with encrypted medical & identity fields."""

    class Gender(models.TextChoices):
        FEMALE = "F", "Female"
        MALE = "M", "Male"
        OTHER = "O", "Other / Prefer Not to Say"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        GRADUATED = "graduated", "Graduated"
        TRANSFERRED = "transferred", "Transferred"
        WITHDRAWN = "withdrawn", "Withdrawn"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    student_number = models.CharField(max_length=24, unique=True, editable=False, db_index=True)
    first_name = models.CharField(max_length=80)
    middle_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80)
    preferred_name = models.CharField(max_length=80, blank=True)
    admission_number = models.CharField(max_length=50, unique=True, null=True, blank=True)
    year_of_admission = models.PositiveSmallIntegerField(null=True, blank=True)
    previous_school = models.CharField(max_length=255, blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=32, blank=True)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=2, choices=Gender.choices)

    current_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
    )
    enrollment_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    admission_date = models.DateField(default=timezone.localdate)
    home_address = models.CharField(max_length=255, blank=True)

    # Encrypted at rest (Fernet AES-128-CBC + HMAC-SHA256)
    birth_certificate_encrypted = models.TextField(blank=True)
    medical_conditions_encrypted = models.TextField(blank=True)
    doctor_contact_encrypted = models.TextField(blank=True)
    emergency_notes_encrypted = models.TextField(blank=True)

    photo_consent = models.BooleanField(
        default=False,
        help_text="Parent/guardian consented to school gallery photography.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    def save(self, *args, **kwargs):
        self.first_name = sanitize_plain_text(self.first_name)
        self.middle_name = sanitize_plain_text(self.middle_name)
        self.last_name = sanitize_plain_text(self.last_name)
        self.preferred_name = sanitize_plain_text(self.preferred_name)
        self.admission_number = sanitize_plain_text(self.admission_number or "") or None
        self.previous_school = sanitize_plain_text(self.previous_school)
        self.emergency_contact_name = sanitize_plain_text(self.emergency_contact_name)
        self.emergency_contact_phone = sanitize_plain_text(self.emergency_contact_phone)
        self.home_address = sanitize_plain_text(self.home_address)
        if not self.student_number:
            year = self.admission_date.year if self.admission_date else timezone.localdate().year
            prefix = f"HJA-{year}-"
            last = (
                Student.objects.filter(student_number__startswith=prefix)
                .order_by("-student_number")
                .values_list("student_number", flat=True)
                .first()
            )
            seq = (int(last.split("-")[-1]) + 1) if last else 1
            self.student_number = f"{prefix}{seq:04d}"
        super().save(*args, **kwargs)

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)

    @property
    def initials(self) -> str:
        first = self.first_name[:1].upper() if self.first_name else ""
        last = self.last_name[:1].upper() if self.last_name else ""
        return f"{first}{last}" or "ST"

    @property
    def birth_certificate_number(self) -> str:
        return decrypt_value(self.birth_certificate_encrypted)

    @birth_certificate_number.setter
    def birth_certificate_number(self, val: str) -> None:
        cleaned = sanitize_plain_text(val)
        self.birth_certificate_encrypted = encrypt_value(cleaned) if cleaned else ""

    @property
    def medical_conditions(self) -> str:
        return decrypt_value(self.medical_conditions_encrypted)

    @medical_conditions.setter
    def medical_conditions(self, val: str) -> None:
        cleaned = sanitize_plain_text(val)
        self.medical_conditions_encrypted = encrypt_value(cleaned) if cleaned else ""

    @property
    def doctor_contact(self) -> str:
        return decrypt_value(self.doctor_contact_encrypted)

    @doctor_contact.setter
    def doctor_contact(self, val: str) -> None:
        cleaned = sanitize_plain_text(val)
        self.doctor_contact_encrypted = encrypt_value(cleaned) if cleaned else ""

    @property
    def emergency_notes(self) -> str:
        return decrypt_value(self.emergency_notes_encrypted)

    @emergency_notes.setter
    def emergency_notes(self, val: str) -> None:
        cleaned = sanitize_plain_text(val)
        self.emergency_notes_encrypted = encrypt_value(cleaned) if cleaned else ""

    @property
    def has_medical_alert(self) -> bool:
        note = self.medical_conditions.strip().lower()
        return bool(note and note not in {"none", "none reported", "n/a", "nil"})

    def __str__(self) -> str:
        return f"{self.full_name} ({self.student_number})"


class Guardian(models.Model):
    """Emergency and family contact details attached to a student record."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardians")
    full_name = models.CharField(max_length=150)
    relationship = models.CharField(max_length=60, default="Mother")
    phone = models.CharField(max_length=32)
    alternate_phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    is_primary = models.BooleanField(default=True)
    is_emergency_contact = models.BooleanField(default=True)
    pickup_authorized = models.BooleanField(default=True)

    class Meta:
        ordering = ["-is_primary", "full_name"]

    def save(self, *args, **kwargs):
        self.full_name = sanitize_plain_text(self.full_name)
        self.relationship = sanitize_plain_text(self.relationship)
        self.phone = sanitize_plain_text(self.phone)
        self.alternate_phone = sanitize_plain_text(self.alternate_phone)
        self.address = sanitize_plain_text(self.address)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.full_name} ({self.relationship} of {self.student.first_name})"


class StudentImportPreview(models.Model):
    """Short-lived encrypted workbook staging for review before importing."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_import_previews",
    )
    workbook_encrypted = models.TextField()
    preview_encrypted = models.TextField()
    expires_at = models.DateTimeField(db_index=True)
    imported_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Student import preview {self.public_id}"


class ParentChildLink(models.Model):
    """Verified portal access link between a Parent User account and a Student."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    parent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="child_links",
        limit_choices_to={"role": "parent"},
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="parent_links",
    )
    relationship = models.CharField(max_length=60, default="Parent / Guardian")
    can_view_academics = models.BooleanField(default=True)
    can_view_finance = models.BooleanField(default=True)
    can_receive_alerts = models.BooleanField(default=True)
    linked_at = models.DateTimeField(auto_now_add=True)
    linked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_parent_links",
    )

    class Meta:
        unique_together = [("parent", "student")]
        ordering = ["student__first_name"]

    def __str__(self) -> str:
        return f"{self.parent.email} -> {self.student.full_name}"


def default_link_expiry():
    return timezone.now() + timedelta(days=14)


class StudentLinkCode(models.Model):
    """
    Single-use cryptographic linking code issued by School Admin.
    Only the SHA-256 hash is stored; raw code is displayed once upon issuance.
    """

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="link_codes",
    )
    code_hash = models.CharField(max_length=64, unique=True, db_index=True)
    code_hint = models.CharField(max_length=20)
    relationship = models.CharField(max_length=60, default="Parent / Guardian")
    intended_email = models.EmailField(blank=True)
    expires_at = models.DateTimeField(default=default_link_expiry)
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="redeemed_link_codes",
    )
    revoked = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="generated_link_codes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_valid(self) -> bool:
        return (not self.revoked) and self.used_at is None and self.expires_at >= timezone.now()

    def __str__(self) -> str:
        return f"LinkCode({self.code_hint}) for {self.student.student_number}"
