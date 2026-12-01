"""Daily class attendance models for Hillside Junior Academy (Phase 3)."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.cms.utils import sanitize_plain_text
from apps.school.models import SchoolClass, Term
from apps.students.models import Student


class AttendanceRecord(models.Model):
    """Per-learner daily attendance entry tied to class, term, and date."""

    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    term = models.ForeignKey(
        Term,
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    date = models.DateField(default=timezone.localdate, db_index=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PRESENT,
        db_index=True,
    )
    reason = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_attendance",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "student__last_name", "student__first_name"]
        unique_together = [("student", "date")]
        indexes = [
            models.Index(fields=["school_class", "date"]),
            models.Index(fields=["student", "term"]),
        ]

    def save(self, *args, **kwargs):
        self.reason = sanitize_plain_text(self.reason)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.student.full_name} ({self.date}): {self.get_status_display()}"
