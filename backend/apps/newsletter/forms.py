"""Newsletter subscription, PDF archive upload, and campaign dispatch forms."""

from django import forms
from django.core.exceptions import ValidationError

from apps.cms.forms import HoneypotMixin
from apps.cms.utils import optimize_image_to_webp, sanitize_plain_text, validate_safe_document

from .models import NewsletterCampaign, NewsletterIssue, NewsletterSubscriber


class NewsletterSubscribeForm(HoneypotMixin, forms.ModelForm):
    consent_recorded = forms.BooleanField(
        required=True,
        label="I agree to receive Hillside Junior Academy newsletters and school updates by email.",
    )

    class Meta:
        model = NewsletterSubscriber
        fields = ("name", "email", "whatsapp_number", "consent_recorded")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-input", "placeholder": "Your full name", "required": True}),
            "email": forms.EmailInput(attrs={"class": "form-input", "placeholder": "parent@example.co.zw", "required": True}),
            "whatsapp_number": forms.TextInput(attrs={"class": "form-input", "placeholder": "WhatsApp number (optional)"}),
        }

    def clean_name(self):
        return sanitize_plain_text(self.cleaned_data["name"])

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_whatsapp_number(self):
        return sanitize_plain_text(self.cleaned_data.get("whatsapp_number", ""))


class NewsletterIssueForm(forms.ModelForm):
    class Meta:
        model = NewsletterIssue
        fields = ("title", "issue_date", "summary", "pdf_file", "cover_image", "status")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "issue_date": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date", "required": True}),
            "summary": forms.Textarea(attrs={"class": "form-textarea", "rows": 3, "required": True}),
            "pdf_file": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "application/pdf"}),
            "cover_image": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def clean_pdf_file(self):
        pdf = self.cleaned_data.get("pdf_file")
        if pdf and hasattr(pdf, "read"):
            validate_safe_document(pdf, allowed_exts={".pdf"})
        return pdf

    def clean_cover_image(self):
        img = self.cleaned_data.get("cover_image")
        if img and hasattr(img, "read") and not isinstance(img, str):
            return optimize_image_to_webp(img, max_width=800)
        return img


class NewsletterCampaignForm(forms.ModelForm):
    class Meta:
        model = NewsletterCampaign
        fields = ("subject", "audience", "body")
        widgets = {
            "subject": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "audience": forms.Select(attrs={"class": "form-select"}),
            "body": forms.Textarea(attrs={"class": "form-textarea", "rows": 8, "required": True}),
        }

    def clean_subject(self):
        return sanitize_plain_text(self.cleaned_data["subject"])

    def clean_body(self):
        return sanitize_plain_text(self.cleaned_data["body"])
