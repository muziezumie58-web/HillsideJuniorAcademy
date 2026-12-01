"""Newsletter PDF archive, double opt-in subscribers, consent records, and email campaigns."""

import uuid
from django.conf import settings
from django.db import models
from django.templatetags.static import static
from django.utils import timezone
from django.utils.text import slugify

from apps.cms.utils import sanitize_plain_text


class NewsletterIssue(models.Model):
    """Termly or monthly school newsletter PDF with cover image and summary."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    issue_date = models.DateField(default=timezone.localdate, db_index=True)
    summary = models.TextField()
    pdf_file = models.FileField(upload_to="newsletters/pdfs/", blank=True)
    static_pdf_path = models.CharField(max_length=255, blank=True)
    cover_image = models.ImageField(upload_to="newsletters/covers/", blank=True)
    static_cover_path = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issue_date", "-id"]

    def save(self, *args, **kwargs):
        self.title = sanitize_plain_text(self.title)
        self.summary = sanitize_plain_text(self.summary)
        if not self.slug:
            base = slugify(self.title)[:170] or "newsletter"
            slug = base
            counter = 1
            while NewsletterIssue.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def pdf_url(self) -> str:
        if self.pdf_file:
            return self.pdf_file.url
        if self.static_pdf_path:
            return static(self.static_pdf_path)
        return ""

    @property
    def cover_url(self) -> str:
        if self.cover_image:
            return self.cover_image.url
        if self.static_cover_path:
            return static(self.static_cover_path)
        return ""

    def __str__(self) -> str:
        return f"{self.title} ({self.issue_date:%b %Y})"


class NewsletterSubscriber(models.Model):
    """Subscriber with double opt-in state and Zimbabwe Data Protection consent log."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Email Confirmation"
        CONFIRMED = "confirmed", "Subscribed (Confirmed)"
        UNSUBSCRIBED = "unsubscribed", "Unsubscribed"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=120)
    email = models.EmailField(unique=True, db_index=True)
    whatsapp_number = models.CharField(max_length=32, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    consent_recorded = models.BooleanField(default=True)
    consent_at = models.DateTimeField(default=timezone.now)
    consent_ip = models.GenericIPAddressField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.email} ({self.get_status_display()})"


class NewsletterCampaign(models.Model):
    """Admin-composed email newsletter dispatch record."""

    class Audience(models.TextChoices):
        SUBSCRIBERS = "subscribers", "Confirmed Newsletter Subscribers"
        PARENTS = "parents", "All Registered Parents"
        ALL = "all", "All Confirmed Subscribers & Parents"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    subject = models.CharField(max_length=180)
    audience = models.CharField(max_length=24, choices=Audience.choices, default=Audience.SUBSCRIBERS)
    body = models.TextField()
    sent_count = models.PositiveIntegerField(default=0)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.subject} ({self.sent_count} recipients)"
