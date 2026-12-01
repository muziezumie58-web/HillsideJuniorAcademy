"""Authentication and security forms for Hillside Junior Academy."""

import re

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import User

ZIMBABWE_PHONE_RE = re.compile(r"^(\+263|0)[0-9]{8,10}$")


class LoginForm(forms.Form):
    """Email and password login form compatible with django-axes."""

    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(
            attrs={
                "class": "form-input",
                "placeholder": "parent@example.co.zw",
                "autocomplete": "email",
                "required": True,
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter your password",
                "autocomplete": "current-password",
                "required": True,
            }
        ),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        email = (cleaned.get("email") or "").strip().lower()
        password = cleaned.get("password")

        if email and password:
            self.user_cache = authenticate(
                self.request,
                username=email,
                password=password,
            )
            if self.user_cache is None:
                raise ValidationError(
                    "Invalid email address or password. Please check your details and try again.",
                    code="invalid_login",
                )
            if not self.user_cache.is_active:
                raise ValidationError(
                    "This account has been deactivated. Please contact the school office.",
                    code="inactive",
                )
        return cleaned

    def get_user(self):
        return self.user_cache


class ParentRegistrationForm(forms.ModelForm):
    """Self-service registration form for parents and guardians."""

    password1 = forms.CharField(
        label="Create Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "At least 10 characters with upper, lower, digit & symbol",
                "autocomplete": "new-password",
                "required": True,
            }
        ),
    )
    password2 = forms.CharField(
        label="Confirm Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Re-enter your password",
                "autocomplete": "new-password",
                "required": True,
            }
        ),
    )
    data_consent_accepted = forms.BooleanField(
        required=True,
        label=(
            "I consent to Hillside Junior Academy processing my contact details "
            "and parent portal account in accordance with Zimbabwe's Cyber and "
            "Data Protection Act."
        ),
    )
    # Honeypot anti-spam field (must remain empty)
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

    class Meta:
        model = User
        fields = ("full_name", "email", "phone", "data_consent_accepted")
        widgets = {
            "full_name": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "e.g. Tatenda Moyo",
                    "autocomplete": "name",
                    "required": True,
                }
            ),
            "email": forms.EmailInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "tatenda.moyo@example.co.zw",
                    "autocomplete": "email",
                    "required": True,
                }
            ),
            "phone": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "+263 77 123 4567",
                    "autocomplete": "tel",
                    "required": True,
                }
            ),
        }

    def clean_website_url(self):
        value = self.cleaned_data.get("website_url", "").strip()
        if value:
            raise ValidationError("Automated submission rejected.")
        return value

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError(
                "An account with this email address already exists. Please sign in instead."
            )
        return email

    def clean_phone(self):
        raw_phone = self.cleaned_data.get("phone", "").strip()
        compact = re.sub(r"[\s\-()]", "", raw_phone)
        if not ZIMBABWE_PHONE_RE.match(compact):
            raise ValidationError(
                "Enter a valid Zimbabwean phone number (e.g. +263 77 123 4567 or 0771234567)."
            )
        return raw_phone

    def clean(self):
        cleaned = super().clean()
        pw1 = cleaned.get("password1")
        pw2 = cleaned.get("password2")
        if pw1 and pw2 and pw1 != pw2:
            self.add_error("password2", "The two password fields did not match.")
        if pw1:
            temp_user = User(
                email=cleaned.get("email", ""),
                full_name=cleaned.get("full_name", ""),
            )
            validate_password(pw1, user=temp_user)
        return cleaned


class TOTPVerifyForm(forms.Form):
    """6-digit authenticator token or single-use recovery code form."""

    code = forms.CharField(
        label="Verification Code",
        max_length=16,
        widget=forms.TextInput(
            attrs={
                "class": "form-input text-center font-mono tracking-widest",
                "placeholder": "123456",
                "autocomplete": "one-time-code",
                "inputmode": "text",
                "autofocus": True,
                "required": True,
            }
        ),
    )


class ProfileUpdateForm(forms.ModelForm):
    """Allow authenticated users to update their own name and phone number."""

    class Meta:
        model = User
        fields = ("full_name", "phone")
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-input", "required": True}),
            "phone": forms.TextInput(attrs={"class": "form-input"}),
        }


class TeacherAccountCreateForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Temporary Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-input", "autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Confirm Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-input", "autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = ("full_name", "email", "phone", "profile_picture")
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-input", "autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"class": "form-input", "autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"class": "form-input", "autocomplete": "tel"}),
            "profile_picture": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "image/*"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "The passwords do not match.")
        if password1:
            validate_password(
                password1,
                user=User(
                    email=cleaned.get("email", ""),
                    full_name=cleaned.get("full_name", ""),
                ),
            )
        return cleaned
