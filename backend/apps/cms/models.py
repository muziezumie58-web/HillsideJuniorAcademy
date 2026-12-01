"""
CMS models for Hillside Junior Academy public website.

Supports block-based editable pages with draft/published states and revision
history, news & public notices, events calendar, photo gallery albums,
downloads, staff profiles, facilities, testimonials, FAQs, careers, and
public inquiry inboxes. Raw HTML/JS is strictly prohibited.
"""

import uuid
from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .utils import parse_safe_video_embed, sanitize_plain_text


class CmsPage(models.Model):
    """Editable public website page with draft/publish workflow."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    class NavSection(models.TextChoices):
        HOME = "home", "Home"
        ABOUT = "about", "About Us"
        ACADEMICS = "academics", "Academics"
        ADMISSIONS = "admissions", "Admissions"
        EXTRA = "extra", "Information & Policies"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    slug = models.SlugField(max_length=120, unique=True)
    title = models.CharField(max_length=160)
    nav_section = models.CharField(max_length=24, choices=NavSection.choices, default=NavSection.EXTRA)
    subtitle = models.CharField(max_length=255, blank=True)
    meta_title = models.CharField(max_length=160, blank=True)
    meta_description = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cms_pages_updated",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nav_section", "title"]

    def save(self, *args, **kwargs):
        self.title = sanitize_plain_text(self.title)
        self.subtitle = sanitize_plain_text(self.subtitle)
        self.meta_title = sanitize_plain_text(self.meta_title)
        self.meta_description = sanitize_plain_text(self.meta_description)
        if self.status == self.Status.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def create_revision(self, user=None, note: str = "Saved snapshot") -> "PageRevision":
        """Capture an undoable JSON snapshot of this page and its blocks."""
        last_rev = self.revisions.order_by("-revision_number").first()
        next_num = (last_rev.revision_number + 1) if last_rev else 1
        blocks_snapshot = [
            {
                "block_type": b.block_type,
                "sort_order": b.sort_order,
                "heading": b.heading,
                "subheading": b.subheading,
                "body": b.body,
                "static_image_path": b.static_image_path,
                "video_url": b.video_url,
                "cta_label": b.cta_label,
                "cta_url": b.cta_url,
                "is_active": b.is_active,
            }
            for b in self.blocks.order_by("sort_order", "id")
        ]
        return PageRevision.objects.create(
            page=self,
            revision_number=next_num,
            snapshot_json={
                "title": self.title,
                "subtitle": self.subtitle,
                "meta_title": self.meta_title,
                "meta_description": self.meta_description,
                "status": self.status,
                "blocks": blocks_snapshot,
            },
            created_by=user,
            note=sanitize_plain_text(note)[:180],
        )

    def __str__(self) -> str:
        return f"{self.title} (/{self.slug})"


class PageBlock(models.Model):
    """Structured content block inside a CmsPage (no raw HTML/JS permitted)."""

    class BlockType(models.TextChoices):
        HERO = "hero", "Hero Banner"
        TEXT_IMAGE = "text_image", "Text & Image"
        GALLERY = "gallery", "Gallery Preview"
        STAFF_GRID = "staff_grid", "Staff Grid"
        TESTIMONIAL = "testimonial", "Testimonials"
        CTA = "cta", "Call to Action"
        FAQ = "faq", "FAQ Accordion"
        DOWNLOADS = "downloads", "Downloads List"
        MAP = "map", "Campus Map"
        VIDEO_EMBED = "video_embed", "Video Embed (YouTube/Vimeo)"
        EVENTS_LIST = "events_list", "Upcoming Events List"
        NEWS_LIST = "news_list", "Latest News List"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    page = models.ForeignKey(CmsPage, on_delete=models.CASCADE, related_name="blocks")
    block_type = models.CharField(max_length=24, choices=BlockType.choices, default=BlockType.TEXT_IMAGE)
    sort_order = models.PositiveSmallIntegerField(default=10, db_index=True)
    heading = models.CharField(max_length=180, blank=True)
    subheading = models.CharField(max_length=255, blank=True)
    body = models.TextField(blank=True)
    image = models.ImageField(upload_to="cms/blocks/", blank=True)
    static_image_path = models.CharField(max_length=255, blank=True)
    video_url = models.URLField(blank=True)
    cta_label = models.CharField(max_length=80, blank=True)
    cta_url = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def save(self, *args, **kwargs):
        self.heading = sanitize_plain_text(self.heading)
        self.subheading = sanitize_plain_text(self.subheading)
        self.body = sanitize_plain_text(self.body)
        self.cta_label = sanitize_plain_text(self.cta_label)
        if self.video_url:
            self.video_url = parse_safe_video_embed(self.video_url)
        super().save(*args, **kwargs)

    @property
    def resolved_image_url(self) -> str:
        if self.image:
            return self.image.url
        if self.static_image_path:
            return static(self.static_image_path)
        return ""

    def __str__(self) -> str:
        return f"{self.page.slug} — {self.get_block_type_display()}: {self.heading}"


class PageRevision(models.Model):
    """Revision history snapshot for undoing CMS page edits."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    page = models.ForeignKey(CmsPage, on_delete=models.CASCADE, related_name="revisions")
    revision_number = models.PositiveIntegerField()
    snapshot_json = models.JSONField()
    note = models.CharField(max_length=180, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-revision_number"]
        unique_together = [("page", "revision_number")]

    def __str__(self) -> str:
        return f"{self.page.slug} rev #{self.revision_number}"


class StaffProfilePublic(models.Model):
    """Public Meet the Team profile displayed on About Us -> Meet the Team."""

    class Department(models.TextChoices):
        LEADERSHIP = "leadership", "School Leadership"
        TEACHING = "teaching", "Teaching Staff"
        SUPPORT = "support", "Administration & Support"
        GOVERNING = "governing", "School Development Committee"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    full_name = models.CharField(max_length=120)
    role_title = models.CharField(max_length=120)
    department = models.CharField(max_length=24, choices=Department.choices, default=Department.TEACHING)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="cms/team/", blank=True)
    static_image_path = models.CharField(max_length=255, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=10)
    is_published = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "full_name"]

    @property
    def photo_url(self) -> str:
        if self.photo:
            return self.photo.url
        if self.static_image_path:
            return static(self.static_image_path)
        return ""

    def __str__(self) -> str:
        return f"{self.full_name} — {self.role_title}"


class Facility(models.Model):
    """School facilities showcased on About Us -> Facilities."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=120)
    description = models.TextField()
    photo = models.ImageField(upload_to="cms/facilities/", blank=True)
    static_image_path = models.CharField(max_length=255, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=10)
    is_published = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "Facilities"

    @property
    def photo_url(self) -> str:
        if self.photo:
            return self.photo.url
        if self.static_image_path:
            return static(self.static_image_path)
        return ""

    def __str__(self) -> str:
        return self.name


class NewsPost(models.Model):
    """Public news posts and public parent notices."""

    class Category(models.TextChoices):
        SCHOOL_NEWS = "school_news", "School News"
        PUBLIC_NOTICE = "public_notice", "Public Notice"
        ACHIEVEMENTS = "achievements", "Academics & Achievements"
        SPORTS = "sports", "Sports & Culture"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    category = models.CharField(max_length=24, choices=Category.choices, default=Category.SCHOOL_NEWS)
    summary = models.CharField(max_length=280)
    body = models.TextField()
    cover_image = models.ImageField(upload_to="cms/news/", blank=True)
    static_image_path = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    published_at = models.DateTimeField(default=timezone.now, db_index=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-id"]

    def save(self, *args, **kwargs):
        self.title = sanitize_plain_text(self.title)
        self.summary = sanitize_plain_text(self.summary)
        self.body = sanitize_plain_text(self.body)
        if not self.slug:
            base = slugify(self.title)[:170] or "news-post"
            slug = base
            counter = 1
            while NewsPost.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def image_url(self) -> str:
        if self.cover_image:
            return self.cover_image.url
        if self.static_image_path:
            return static(self.static_image_path)
        return ""

    def get_absolute_url(self) -> str:
        return reverse("cms:news_detail", kwargs={"slug": self.slug})

    def __str__(self) -> str:
        return self.title


class SchoolEvent(models.Model):
    """Public and parent calendar events with .ics export and schema.org metadata."""

    class EventType(models.TextChoices):
        ACADEMIC = "academic", "Academic"
        SPORTS = "sports", "Sports"
        CULTURAL = "cultural", "Cultural & Arts"
        PARENTS = "parents", "Parents & Admissions"
        HOLIDAY = "holiday", "School Holiday"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    event_type = models.CharField(max_length=24, choices=EventType.choices, default=EventType.ACADEMIC)
    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField()
    location = models.CharField(max_length=160, default="Main Campus")
    description = models.TextField(blank=True)
    is_public = models.BooleanField(default=True, db_index=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_datetime"]

    def save(self, *args, **kwargs):
        self.title = sanitize_plain_text(self.title)
        self.location = sanitize_plain_text(self.location)
        self.description = sanitize_plain_text(self.description)
        if not self.slug:
            base = slugify(self.title)[:170] or "event"
            slug = base
            counter = 1
            while SchoolEvent.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.title} ({self.start_datetime:%d %b %Y})"


class GalleryAlbum(models.Model):
    """Photo album with public or parents-only visibility and safe video embed."""

    class Visibility(models.TextChoices):
        PUBLIC = "public", "Public"
        PARENTS_ONLY = "parents_only", "Parents & Staff Only (Login Required)"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    description = models.TextField(blank=True)
    visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.PUBLIC,
        db_index=True,
    )
    cover_image = models.ImageField(upload_to="cms/gallery/covers/", blank=True)
    static_cover_path = models.CharField(max_length=255, blank=True)
    video_url = models.URLField(blank=True, help_text="Optional YouTube or Vimeo link")
    event_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    sort_order = models.PositiveSmallIntegerField(default=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "-event_date"]

    def save(self, *args, **kwargs):
        self.title = sanitize_plain_text(self.title)
        self.description = sanitize_plain_text(self.description)
        if self.video_url:
            self.video_url = parse_safe_video_embed(self.video_url)
        if not self.slug:
            base = slugify(self.title)[:160] or "album"
            slug = base
            counter = 1
            while GalleryAlbum.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def cover_url(self) -> str:
        if self.cover_image:
            return self.cover_image.url
        if self.static_cover_path:
            return static(self.static_cover_path)
        first_photo = self.photos.first()
        return first_photo.image_url if first_photo else ""

    def get_absolute_url(self) -> str:
        return reverse("cms:gallery_detail", kwargs={"slug": self.slug})

    def __str__(self) -> str:
        return self.title


class GalleryPhoto(models.Model):
    """Compressed WebP photograph inside a GalleryAlbum."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    album = models.ForeignKey(GalleryAlbum, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="cms/gallery/photos/", blank=True)
    static_image_path = models.CharField(max_length=255, blank=True)
    caption = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=10)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def save(self, *args, **kwargs):
        self.caption = sanitize_plain_text(self.caption)
        super().save(*args, **kwargs)

    @property
    def image_url(self) -> str:
        if self.image:
            return self.image.url
        if self.static_image_path:
            return static(self.static_image_path)
        return ""

    def __str__(self) -> str:
        return self.caption or f"Photo #{self.pk} in {self.album.title}"


class DownloadDocument(models.Model):
    """Organized downloadable documents for parents and prospective families."""

    class Category(models.TextChoices):
        APPLICATION_FORMS = "application_forms", "Application Forms"
        UNIFORM_LIST = "uniform_list", "Uniform Lists"
        STATIONERY_LIST = "stationery_list", "Stationery Lists"
        TERM_CALENDAR = "term_calendar", "Term Calendar"
        FEE_STRUCTURE = "fee_structure", "Fee Structure"
        SCHOOL_POLICIES = "school_policies", "School Policies"
        NEWSLETTERS = "newsletters", "Newsletters"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=32, choices=Category.choices, db_index=True)
    description = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to="cms/downloads/", blank=True)
    static_file_path = models.CharField(max_length=255, blank=True)
    is_published = models.BooleanField(default=True, db_index=True)
    sort_order = models.PositiveSmallIntegerField(default=10)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "sort_order", "title"]

    @property
    def file_url(self) -> str:
        if self.file:
            return self.file.url
        if self.static_file_path:
            return static(self.static_file_path)
        return ""

    def __str__(self) -> str:
        return f"{self.title} ({self.get_category_display()})"


class Testimonial(models.Model):
    """Parent and community testimonials."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    author_name = models.CharField(max_length=120)
    relationship = models.CharField(max_length=120)
    quote = models.TextField()
    sort_order = models.PositiveSmallIntegerField(default=10)
    is_published = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return f"{self.author_name} ({self.relationship})"


class FAQItem(models.Model):
    """Frequently Asked Questions rendered as accessible accordions."""

    class Category(models.TextChoices):
        ADMISSIONS = "admissions", "Admissions"
        ACADEMICS = "academics", "Academics"
        FEES = "fees", "Fees & Payments"
        GENERAL = "general", "School Life & Safeguarding"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    question = models.CharField(max_length=240)
    answer = models.TextField()
    category = models.CharField(max_length=24, choices=Category.choices, default=Category.ADMISSIONS)
    sort_order = models.PositiveSmallIntegerField(default=10)
    is_published = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return self.question


class JobVacancy(models.Model):
    """School career opportunities with email application instructions."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=160)
    department = models.CharField(max_length=100)
    employment_type = models.CharField(max_length=80, default="Full-Time")
    closing_date = models.DateField()
    summary = models.TextField()
    requirements = models.TextField()
    application_email = models.EmailField(default="careers@example.org")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-closing_date", "title"]
        verbose_name_plural = "Job Vacancies"

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()})"


class ContactMessage(models.Model):
    """Contact form messages stored in Admin inbox and emailed to the office."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sender_name = models.CharField(max_length=120)
    sender_email = models.EmailField()
    sender_phone = models.CharField(max_length=32, blank=True)
    subject = models.CharField(max_length=180)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.sender_name}: {self.subject}"


class TourBooking(models.Model):
    """School tour requests submitted from the Admissions page."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    parent_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=32)
    child_name = models.CharField(max_length=120)
    target_grade = models.CharField(max_length=60)
    preferred_date = models.DateField()
    preferred_time = models.CharField(max_length=40, default="09:00")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Tour: {self.parent_name} ({self.preferred_date})"


class HighSchoolInterest(models.Model):
    """Waitlist & interest entries for the upcoming Hillside High School (Forms 1-6)."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    parent_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=32)
    child_name = models.CharField(max_length=120)
    current_grade = models.CharField(max_length=60)
    target_form = models.CharField(max_length=40, default="Form 1")
    intended_year = models.PositiveSmallIntegerField(default=2027)
    notes = models.TextField(blank=True)
    data_consent = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.child_name} -> {self.target_form} ({self.intended_year})"


class PublicAdmissionForm(models.Model):
    """Public admission application form for new students."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        UNDER_REVIEW = "under_review", _("Under Review")
        ACCEPTED = "accepted", _("Accepted")
        REJECTED = "rejected", _("Rejected")
        WAITLISTED = "waitlisted", _("Waitlisted")

    class ApplicationType(models.TextChoices):
        STANDARD = "standard", _("Standard Admission")
        HIGH_SCHOOL = "high_school", _("High School Entry")
        SIBLING = "sibling", _("Sibling Admission")

    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=32, blank=True)
    postal_address = models.TextField(blank=True)
    
    child_first_name = models.CharField(max_length=120)
    child_last_name = models.CharField(max_length=120)
    child_dob = models.DateField(
        help_text="Date of birth (child must be 5+ for Form 1)"
    )
    current_grade = models.CharField(
        max_length=60,
        blank=True,
        help_text="Current grade level (if applicable)"
    )
    previous_school = models.CharField(
        max_length=255,
        blank=True,
        help_text="Name of previous school (if applicable)"
    )
    
    application_type = models.CharField(
        max_length=20,
        choices=ApplicationType.choices,
        default=ApplicationType.STANDARD,
    )
    
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Sibling link - if applying with sibling
    sibling_name = models.CharField(
        max_length=120,
        blank=True,
        help_text="Name of sibling already at Hillside"
    )
    
    # Document uploads (private storage)
    birth_certificate = models.FileField(
        upload_to="admission_documents/%Y/%m/%d/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(
            allowed_extensions=[".pdf", ".jpg", ".png", ".jpeg"]
        )],
    )
    passport_photo = models.FileField(
        upload_to="admission_documents/%Y/%m/%d/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(
            allowed_extensions=[".jpg", ".png", ".jpeg"]
        )],
    )
    report_card = models.FileField(
        upload_to="admission_documents/%Y/%m/%d/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(
            allowed_extensions=[".pdf", ".jpg", ".png", ".jpeg"]
        )],
    )
    other_documents = models.FileField(
        upload_to="admission_documents/%Y/%m/%d/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(
            allowed_extensions=[".pdf", ".jpg", ".png", ".jpeg"]
        )],
        help_text="Additional documents (optional)"
    )
    
    # Consent and spam protection
    data_consent = models.BooleanField(
        default=False,
        help_text="Consent for data processing per Zimbabwe Data Protection Act"
    )
    spam_guard = models.CharField(
        max_length=64,
        blank=True,
        help_text="Honeypot field - should be left empty"
    )
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.TextField(blank=True)
    
    # Administrative fields
    assigned_admission_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admission_applications_assigned",
    )
    decision_date = models.DateTimeField(null=True, blank=True)
    parent_notified_at = models.DateTimeField(null=True, blank=True)
    parent_link_code = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        help_text="Generated when application is accepted; links to parent portal"
    )
    
    class Meta:
        ordering = ["-applied_at"]
    
    def __str__(self) -> str:
        return f"Admission: {self.first_name} {self.last_name} - {self.child_first_name} {self.child_last_name}"
    
    @property
    def is_complete(self) -> bool:
        """Check if all required fields are filled."""
        return all([
            self.first_name,
            self.last_name,
            self.email,
            self.child_first_name,
            self.child_last_name,
            self.child_dob,
            self.data_consent,
        ])
    
    def get_absolute_url(self):
        """URL to application detail view."""
        return reverse("cms:admission_detail", args=[str(self.public_id)])


class DailyPageMetric(models.Model):
    """Privacy-friendly aggregate visit counter (no PII or IP stored)."""

    date = models.DateField(default=timezone.localdate, db_index=True)
    path = models.CharField(max_length=255)
    view_count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("date", "path")]
        ordering = ["-date", "-view_count"]

    def __str__(self) -> str:
        return f"{self.date} {self.path}: {self.view_count}"
