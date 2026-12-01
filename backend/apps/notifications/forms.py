from django import forms


class NotificationComposeForm(forms.Form):
    channel = forms.ChoiceField(
        choices=(("email", "Email"), ("sms", "SMS"), ("whatsapp", "WhatsApp")),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    audience = forms.ChoiceField(
        choices=(("parents", "All registered parents"), ("custom", "Custom recipient")),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    recipient_email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-input"}),
    )
    recipient_phone = forms.CharField(
        required=False,
        max_length=32,
        widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "+263..."}),
    )
    subject = forms.CharField(
        required=False,
        max_length=180,
        widget=forms.TextInput(attrs={"class": "form-input"}),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-textarea", "rows": 6}),
    )

    def clean(self):
        cleaned = super().clean()
        channel = cleaned.get("channel")
        audience = cleaned.get("audience")
        if audience == "custom":
            if channel == "email" and not cleaned.get("recipient_email"):
                self.add_error("recipient_email", "Enter a recipient email address.")
            if channel in ("sms", "whatsapp") and not cleaned.get("recipient_phone"):
                self.add_error("recipient_phone", "Enter a recipient phone number.")
