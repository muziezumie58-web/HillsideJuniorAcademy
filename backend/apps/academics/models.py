"""Assessment, mark entry, teacher comment, and report card models (Phase 3)."""

import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.cms.utils import sanitize_plain_text
from apps.school.models import SchoolClass, Subject, Term
from apps.students.models import Student


class Assessment(models.Model):
    """Gradable coursework, mid-term test, or end-of-term exam for a class subject."""

    class AssessmentType(models.TextChoices):
        COURSEWORK = "coursework", "Coursework / Assignment"
        MIDTERM = "midterm", "Mid-Term Test"
        EXAM = "exam", "End-of-Term Exam"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    term = models.ForeignKey(
        Term,
        on_delete=models.PROTECT,
        related_name="assessments",
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name="assessments",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="assessments",
    )
    title = models.CharField(max_length=120)
    assessment_type = models.CharField(
        max_length=20,
        choices=AssessmentType.choices,
        default=AssessmentType.MIDTERM,
    )
    max_score = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("100.00"))
    weight_percentage = models.PositiveSmallIntegerField(
        default=100,
        help_text="Relative contribution weight toward term average (e.g. 40 for Mid-Term, 60 for Exam).",
    )
    assessed_date = models.DateField(default=timezone.localdate)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_assessments",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-assessed_date", "subject__sort_order", "title"]
        unique_together = [("term", "school_class", "subject", "title")]
        indexes = [
            models.Index(fields=["school_class", "term"]),
        ]

    def clean(self):
        if self.max_score is None or self.max_score <= 0:
            raise ValidationError("Maximum score must be greater than zero.")
        if self.weight_percentage == 0:
            raise ValidationError("Weight percentage must be at least 1.")

    def save(self, *args, **kwargs):
        self.title = sanitize_plain_text(self.title)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.school_class.name} · {self.subject.name} · {self.title} ({self.term.name})"


class StudentMark(models.Model):
    """Individual learner score for an Assessment."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.CASCADE,
        related_name="marks",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="marks",
    )
    score = models.DecimalField(max_digits=6, decimal_places=2)
    remark = models.CharField(max_length=160, blank=True)
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entered_marks",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student__last_name", "student__first_name"]
        unique_together = [("assessment", "student")]

    def clean(self):
        if self.score is None:
            raise ValidationError("Score is required.")
        if self.score < 0:
            raise ValidationError("Score cannot be negative.")
        if self.assessment_id and self.score > self.assessment.max_score:
            raise ValidationError(
                f"Score ({self.score}) cannot exceed maximum score ({self.assessment.max_score})."
            )

    def save(self, *args, **kwargs):
        self.remark = sanitize_plain_text(self.remark)
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def percentage(self) -> Decimal:
        if not self.assessment_id or self.assessment.max_score <= 0:
            return Decimal("0.00")
        return ((self.score / self.assessment.max_score) * Decimal("100")).quantize(
            Decimal("0.01")
        )

    def __str__(self) -> str:
        return f"{self.student.full_name} — {self.assessment.title}: {self.score}/{self.assessment.max_score}"


class TermReport(models.Model):
    """
    End-of-term pastoral/academic report card with Headmistress approval & release workflow.
    Parents may only view and download PDFs once status == RELEASED.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted for Review"
        APPROVED = "approved", "Approved by Headmistress"
        RELEASED = "released", "Released to Parents"

    class ConductRating(models.TextChoices):
        EXCELLENT = "Excellent", "Excellent"
        VERY_GOOD = "Very Good", "Very Good"
        GOOD = "Good", "Good"
        DEVELOPING = "Developing", "Developing"

    class EffortRating(models.TextChoices):
        OUTSTANDING = "Outstanding", "Outstanding"
        COMMENDABLE = "Commendable", "Commendable"
        SATISFACTORY = "Satisfactory", "Satisfactory"
        NEEDS_EFFORT = "Needs Effort", "Needs Effort"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="term_reports",
    )
    term = models.ForeignKey(
        Term,
        on_delete=models.PROTECT,
        related_name="term_reports",
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.PROTECT,
        related_name="term_reports",
    )
    class_teacher_comment = models.TextField(blank=True)
    headmistress_comment = models.TextField(blank=True)
    conduct_grade = models.CharField(
        max_length=24,
        choices=ConductRating.choices,
        default=ConductRating.VERY_GOOD,
    )
    effort_grade = models.CharField(
        max_length=24,
        choices=EffortRating.choices,
        default=EffortRating.COMMENDABLE,
    )
    next_term_begins = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_reports",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_reports",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-term__academic_year__year", "-term__number", "student__last_name"]
        unique_together = [("student", "term")]

    def save(self, *args, **kwargs):
        self.class_teacher_comment = sanitize_plain_text(self.class_teacher_comment)
        self.headmistress_comment = sanitize_plain_text(self.headmistress_comment)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.student.full_name} — {self.term.name} Report ({self.get_status_display()})"
