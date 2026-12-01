"""Public inquiry forms and Admin CMS forms with sanitization and media validation."""

from django import forms
from django.core.exceptions import ValidationError

from .models import (
    CmsPage,
    ContactMessage,
    DownloadDocument,
    FAQItem,
    Facility,
    GalleryAlbum,
    HighSchoolInterest,
    JobVacancy,
    NewsPost,
    PageBlock,
    SchoolEvent,
    StaffProfilePublic,
    Testimonial,
    TourBooking,
)
from .utils import (
    optimize_image_to_webp,
    parse_safe_video_embed,
    sanitize_plain_text,
    validate_safe_document,
)


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """Form field supporting bulk upload of multiple image files."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"class": "form-input", "accept": "image/*"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_file_clean(item, initial) for item in data]
        return [single_file_clean(data, initial)] if data else []


class HoneypotMixin(forms.Form):
    """Adds a hidden honeypot field to reject automated bot submissions."""

    website_url = forms.CharField(
        required=False,
        widget=forms.TextInput(
            attrs={
                "tabindex": "-1",
                "autocomplete": "off",
                "aria-hidden": "true",
                "class": "hp-field",
            }
        ),
    )

    def clean_website_url(self):
        if self.cleaned_data.get("website_url", "").strip():
            raise ValidationError("Automated submission rejected.")
        return ""


class ContactForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ("sender_name", "sender_email", "sender_phone", "subject", "message")
        widgets = {
            "sender_name": forms.TextInput(attrs={"class": "form-input", "placeholder": "Your full name", "required": True}),
            "sender_email": forms.EmailInput(attrs={"class": "form-input", "placeholder": "you@example.co.zw", "required": True}),
            "sender_phone": forms.TextInput(attrs={"class": "form-input", "placeholder": "+263 77 000 0000"}),
            "subject": forms.TextInput(attrs={"class": "form-input", "placeholder": "How can we help?", "required": True}),
            "message": forms.Textarea(attrs={"class": "form-textarea", "rows": 4, "placeholder": "Write your message...", "required": True}),
        }

    def clean(self):
        cleaned = super().clean()
        for field in ("sender_name", "sender_phone", "subject", "message"):
            if field in cleaned and cleaned[field]:
                cleaned[field] = sanitize_plain_text(cleaned[field])
        return cleaned


class TourBookingForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = TourBooking
        fields = (
            "parent_name",
            "email",
            "phone",
            "child_name",
            "target_grade",
            "preferred_date",
            "preferred_time",
            "notes",
        )
        widgets = {
            "parent_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "email": forms.EmailInput(attrs={"class": "form-input", "required": True}),
            "phone": forms.TextInput(attrs={"class": "form-input", "placeholder": "+263 77 123 4567", "required": True}),
            "child_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "target_grade": forms.Select(
                attrs={"class": "form-select"},
                choices=[
                    ("Grade 1", "Grade 1"),
                    ("Grade 2", "Grade 2"),
                    ("Grade 3", "Grade 3"),
                    ("Grade 4", "Grade 4"),
                    ("Grade 5", "Grade 5"),
                    ("Grade 6", "Grade 6"),
                    ("Grade 7", "Grade 7"),
                ],
            ),
            "preferred_date": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date", "required": True}),
            "preferred_time": forms.Select(
                attrs={"class": "form-select"},
                choices=[
                    ("08:30", "08:30 Morning Tour"),
                    ("10:30", "10:30 Mid-Morning Tour"),
                    ("14:00", "14:00 Afternoon Tour"),
                ],
            ),
            "notes": forms.Textarea(attrs={"class": "form-textarea", "rows": 3, "placeholder": "Any questions for our admissions team?"}),
        }

    def clean(self):
        cleaned = super().clean()
        for field in ("parent_name", "phone", "child_name", "notes"):
            if field in cleaned and cleaned[field]:
                cleaned[field] = sanitize_plain_text(cleaned[field])
        return cleaned


class HighSchoolInterestForm(HoneypotMixin, forms.ModelForm):
    data_consent = forms.BooleanField(
        required=True,
        label="I consent to Hillside Junior Academy contacting me regarding secondary school intake updates.",
    )

    class Meta:
        model = HighSchoolInterest
        fields = (
            "parent_name",
            "email",
            "phone",
            "child_name",
            "current_grade",
            "target_form",
            "intended_year",
            "notes",
            "data_consent",
        )
        widgets = {
            "parent_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "email": forms.EmailInput(attrs={"class": "form-input", "required": True}),
            "phone": forms.TextInput(attrs={"class": "form-input", "placeholder": "+263 77 123 4567", "required": True}),
            "child_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "current_grade": forms.TextInput(attrs={"class": "form-input", "placeholder": "e.g. Grade 6", "required": True}),
            "target_form": forms.Select(
                attrs={"class": "form-select"},
                choices=[
                    ("Form 1", "Form 1"),
                    ("Form 2", "Form 2"),
                    ("Form 3", "Form 3"),
                    ("Form 4", "Form 4"),
                    ("Lower 6 (Form 5)", "Lower 6 (Form 5)"),
                ],
            ),
            "intended_year": forms.NumberInput(attrs={"class": "form-input", "min": 2027, "max": 2033}),
            "notes": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
        }

    def clean(self):
        cleaned = super().clean()
        for field in ("parent_name", "phone", "child_name", "current_grade", "notes"):
            if field in cleaned and cleaned[field]:
                cleaned[field] = sanitize_plain_text(cleaned[field])
        return cleaned


class CmsPageForm(forms.ModelForm):
    class Meta:
        model = CmsPage
        fields = ("title", "subtitle", "meta_title", "meta_description", "status")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "subtitle": forms.TextInput(attrs={"class": "form-input"}),
            "meta_title": forms.TextInput(attrs={"class": "form-input"}),
            "meta_description": forms.TextInput(attrs={"class": "form-input"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }


class PageBlockForm(forms.ModelForm):
    class Meta:
        model = PageBlock
        fields = (
            "block_type",
            "sort_order",
            "heading",
            "subheading",
            "body",
            "image",
            "video_url",
            "cta_label",
            "cta_url",
            "is_active",
        )
        widgets = {
            "block_type": forms.Select(attrs={"class": "form-select"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-input"}),
            "heading": forms.TextInput(attrs={"class": "form-input"}),
            "subheading": forms.TextInput(attrs={"class": "form-input"}),
            "body": forms.Textarea(attrs={"class": "form-textarea", "rows": 4}),
            "image": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
            "video_url": forms.URLInput(attrs={"class": "form-input", "placeholder": "https://www.youtube.com/watch?v=..."}),
            "cta_label": forms.TextInput(attrs={"class": "form-input"}),
            "cta_url": forms.TextInput(attrs={"class": "form-input"}),
        }

    def clean_video_url(self):
        val = self.cleaned_data.get("video_url", "")
        return parse_safe_video_embed(val) if val else ""

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if img and hasattr(img, "read") and not isinstance(img, str):
            return optimize_image_to_webp(img)
        return img


class NewsPostForm(forms.ModelForm):
    class Meta:
        model = NewsPost
        fields = ("title", "category", "summary", "body", "cover_image", "status")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "summary": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "body": forms.Textarea(attrs={"class": "form-textarea", "rows": 6, "required": True}),
            "cover_image": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def clean_cover_image(self):
        img = self.cleaned_data.get("cover_image")
        if img and hasattr(img, "read") and not isinstance(img, str):
            return optimize_image_to_webp(img)
        return img


class SchoolEventForm(forms.ModelForm):
    class Meta:
        model = SchoolEvent
        fields = (
            "title",
            "event_type",
            "start_datetime",
            "end_datetime",
            "location",
            "description",
            "is_public",
            "status",
        )
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "event_type": forms.Select(attrs={"class": "form-select"}),
            "start_datetime": forms.DateTimeInput(attrs={"class": "form-input", "type": "datetime-local", "required": True}),
            "end_datetime": forms.DateTimeInput(attrs={"class": "form-input", "type": "datetime-local", "required": True}),
            "location": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "description": forms.Textarea(attrs={"class": "form-textarea", "rows": 4}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }


class GalleryAlbumForm(forms.ModelForm):
    class Meta:
        model = GalleryAlbum
        fields = ("title", "description", "visibility", "cover_image", "video_url", "event_date", "status")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "description": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
            "visibility": forms.Select(attrs={"class": "form-select"}),
            "cover_image": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
            "video_url": forms.URLInput(attrs={"class": "form-input", "placeholder": "YouTube or Vimeo URL (optional)"}),
            "event_date": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def clean_video_url(self):
        val = self.cleaned_data.get("video_url", "")
        return parse_safe_video_embed(val) if val else ""

    def clean_cover_image(self):
        img = self.cleaned_data.get("cover_image")
        if img and hasattr(img, "read") and not isinstance(img, str):
            return optimize_image_to_webp(img)
        return img


class GalleryPhotoBulkUploadForm(forms.Form):
    photos = MultipleImageField(label="Select Photos (auto-compressed to WebP)")
    caption = forms.CharField(
        required=False,
        max_length=200,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "Optional caption applied to uploaded photos"}),
    )

    def clean_photos(self):
        files = self.cleaned_data.get("photos", [])
        if not files:
            raise ValidationError("Select at least one photo to upload.")
        return [optimize_image_to_webp(f) for f in files]

    def clean_caption(self):
        return sanitize_plain_text(self.cleaned_data.get("caption", ""))


class DownloadDocumentForm(forms.ModelForm):
    class Meta:
        model = DownloadDocument
        fields = ("title", "category", "description", "file", "is_published", "sort_order")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "description": forms.TextInput(attrs={"class": "form-input"}),
            "file": forms.ClearableFileInput(attrs={"class": "form-input"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-input"}),
        }

    def clean_file(self):
        doc = self.cleaned_data.get("file")
        if doc and hasattr(doc, "read"):
            validate_safe_document(doc)
        return doc


class StaffProfilePublicForm(forms.ModelForm):
    class Meta:
        model = StaffProfilePublic
        fields = ("full_name", "role_title", "department", "bio", "photo", "sort_order", "is_published")
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "role_title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "bio": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-input"}),
        }

    def clean_photo(self):
        img = self.cleaned_data.get("photo")
        if img and hasattr(img, "read") and not isinstance(img, str):
            return optimize_image_to_webp(img, max_width=800)
        return img


class FacilityForm(forms.ModelForm):
    class Meta:
        model = Facility
        fields = ("name", "description", "photo", "sort_order", "is_published")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "description": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-input"}),
        }

    def clean_photo(self):
        img = self.cleaned_data.get("photo")
        if img and hasattr(img, "read") and not isinstance(img, str):
            return optimize_image_to_webp(img)
        return img


class TestimonialForm(forms.ModelForm):
    class Meta:
        model = Testimonial
        fields = ("author_name", "relationship", "quote", "sort_order", "is_published")
        widgets = {
            "author_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "relationship": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "quote": forms.Textarea(attrs={"class": "form-textarea", "rows": 3, "required": True}),
            "sort_order": forms.NumberInput(attrs={"class": "form-input"}),
        }


class FAQItemForm(forms.ModelForm):
    class Meta:
        model = FAQItem
        fields = ("question", "answer", "category", "sort_order", "is_published")
        widgets = {
            "question": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "answer": forms.Textarea(attrs={"class": "form-textarea", "rows": 3, "required": True}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-input"}),
        }


class JobVacancyForm(forms.ModelForm):
    class Meta:
        model = JobVacancy
        fields = ("title", "department", "employment_type", "closing_date", "summary", "requirements", "application_email", "status")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "department": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "employment_type": forms.TextInput(attrs={"class": "form-input"}),
            "closing_date": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date", "required": True}),
            "summary": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
            "requirements": forms.Textarea(attrs={"class": "form-textarea", "rows": 4}),
            "application_email": forms.EmailInput(attrs={"class": "form-input"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }
