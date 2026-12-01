"""
School profile, academic calendar, grade levels (Grades 1–7 + Forms 1–6),
subjects, and configurable grading scales for Hillside Junior Academy.
"""

import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class SchoolProfile(models.Model):
    """Singleton institutional profile and branding configuration."""

    school_name = models.CharField(max_length=160, default="Hillside Junior Academy")
    motto = models.CharField(
        max_length=200,
        default="Excellence, Character, Curiosity",
    )
    tagline = models.CharField(
        max_length=255,
        default="A caring private primary school in Zimbabwe preparing confident learners for high school and life.",
    )
    address = models.CharField(
        max_length=255,
        default="14 Hillside Road, Hillside, Harare",
    )
    city = models.CharField(max_length=80, default="Harare")
    country = models.CharField(max_length=80, default="Zimbabwe")
    phone_primary = models.CharField(max_length=40, default="+263 24 274 1120")
    phone_whatsapp = models.CharField(max_length=40, default="+263 77 412 8890")
    email = models.EmailField(default="admissions@hillsidejunior.ac.zw")
    office_hours = models.CharField(
        max_length=120,
        default="Monday – Friday, 07:30 – 16:00",
    )
    headmistress_name = models.CharField(
        max_length=120,
        default="Mrs. Rutendo Chidzonga",
    )
    high_school_teaser_title = models.CharField(
        max_length=160,
        default="Coming Soon: Hillside High School (Forms 1–6)",
    )
    high_school_teaser_summary = models.TextField(
        default=(
            "Building on our primary foundation from ECD to Grade 7, Hillside High School "
            "will open for Form 1 intake soon with small classes, Cambridge & ZIMSEC pathways, "
            "and continuity for our families."
        ),
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "School Profile"
        verbose_name_plural = "School Profile"

    def save(self, *args, **kwargs):
        """Enforce singleton record (pk=1)."""
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def whatsapp_digits(self) -> str:
        """Digits-only WhatsApp number for wa.me links."""
        return "".join(ch for ch in self.phone_whatsapp if ch.isdigit())

    def __str__(self) -> str:
        return self.school_name


class AcademicYear(models.Model):
    """Calendar academic year (e.g. 2026)."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    year = models.PositiveSmallIntegerField(unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["-year"]

    def save(self, *args, **kwargs):
        if self.is_current:
            AcademicYear.objects.exclude(pk=self.pk).update(is_current=False)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Academic Year {self.year}"


class Term(models.Model):
    """Three-term Zimbabwe school calendar model."""

    class TermNumber(models.IntegerChoices):
        TERM_1 = 1, "Term 1"
        TERM_2 = 2, "Term 2"
        TERM_3 = 3, "Term 3"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.CASCADE,
        related_name="terms",
    )
    number = models.PositiveSmallIntegerField(choices=TermNumber.choices)
    name = models.CharField(max_length=50)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False, db_index=True)
    marks_locked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-academic_year__year", "number"]
        unique_together = [("academic_year", "number")]

    def save(self, *args, **kwargs):
        if not self.name:
            self.name = self.get_number_display()
        if self.is_current:
            Term.objects.exclude(pk=self.pk).update(is_current=False)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.academic_year.year})"


class GradeLevel(models.Model):
    """
    Scalable grade/form model supporting Grades 1-7 now,
    and Forms 1-6 (Hillside High School) without schema changes.
    """

    class Stage(models.TextChoices):
        PRIMARY = "primary", "Junior Primary (Grades 1–7)"
        HIGH_SCHOOL = "high_school", "High School (Forms 1–6)"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=60, unique=True)
    code = models.CharField(max_length=20, unique=True)
    stage = models.CharField(
        max_length=20,
        choices=Stage.choices,
        default=Stage.PRIMARY,
        db_index=True,
    )
    sort_order = models.PositiveSmallIntegerField(default=10, db_index=True)
    capacity = models.PositiveSmallIntegerField(default=24)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class Subject(models.Model):
    """Academic subject across primary and upcoming secondary stages."""

    class StageScope(models.TextChoices):
        PRIMARY = "primary", "Primary"
        HIGH_SCHOOL = "high_school", "High School"
        ALL = "all", "All Stages"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, unique=True)
    stage = models.CharField(
        max_length=20,
        choices=StageScope.choices,
        default=StageScope.PRIMARY,
    )
    sort_order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class GradingScale(models.Model):
    """Configurable grading scale per school stage."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    stage = models.CharField(
        max_length=20,
        choices=GradeLevel.Stage.choices,
        default=GradeLevel.Stage.PRIMARY,
    )
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_stage_display()})"


class GradingBand(models.Model):
    """Percentage threshold band within a GradingScale."""

    scale = models.ForeignKey(
        GradingScale,
        on_delete=models.CASCADE,
        related_name="bands",
    )
    min_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    max_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    grade_symbol = models.CharField(max_length=8)
    remark = models.CharField(max_length=80)

    class Meta:
        ordering = ["-min_percentage"]

    def clean(self):
        if self.min_percentage > self.max_percentage:
            raise ValidationError("Minimum percentage cannot exceed maximum percentage.")

    def __str__(self) -> str:
        return f"{self.grade_symbol} ({self.min_percentage}–{self.max_percentage}%): {self.remark}"


class SchoolClass(models.Model):
    """
    Physical class/stream (e.g., Grade 5 Msasa, Grade 1 Red, Form 1 Alpha)
    for a given AcademicYear and GradeLevel.
    """

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="classes",
    )
    grade_level = models.ForeignKey(
        GradeLevel,
        on_delete=models.PROTECT,
        related_name="classes",
    )
    name = models.CharField(max_length=80, help_text="e.g. Grade 5 Msasa or Grade 1 Red")
    stream_code = models.CharField(max_length=24, blank=True, help_text="e.g. A, B, Msasa")
    class_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="homeroom_classes",
        limit_choices_to={"role": "teacher"},
    )
    room_name = models.CharField(max_length=60, blank=True)
    capacity = models.PositiveSmallIntegerField(default=24)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-academic_year__year", "grade_level__sort_order", "name"]
        unique_together = [("academic_year", "name")]
        verbose_name = "Class / Stream"
        verbose_name_plural = "Classes / Streams"

    def save(self, *args, **kwargs):
        if not self.capacity and self.grade_level_id:
            self.capacity = self.grade_level.capacity
        super().save(*args, **kwargs)

    @property
    def active_student_count(self) -> int:
        return self.students.filter(enrollment_status="active").count()

    def __str__(self) -> str:
        return f"{self.name} ({self.academic_year.year})"


class SubjectAssignment(models.Model):
    """Assigns a subject and teacher to a SchoolClass (supports specialist & secondary teachers)."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name="subject_assignments",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="class_assignments",
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subject_assignments",
        limit_choices_to={"role": "teacher"},
    )

    class Meta:
        ordering = ["school_class", "subject__sort_order"]
        unique_together = [("school_class", "subject")]

    def __str__(self) -> str:
        teacher_name = self.teacher.full_name if self.teacher else "Unassigned"
        return f"{self.school_class.name} — {self.subject.name} ({teacher_name})"

