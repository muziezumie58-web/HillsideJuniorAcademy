from django import forms

from apps.students.models import Student

from .models import FeeStructure, Invoice, Payment


class FeeStructureForm(forms.ModelForm):
    class Meta:
        model = FeeStructure
        fields = ["grade", "term", "currency", "tuition", "levy", "transport", "extras", "is_active"]
        widgets = {
            "grade": forms.TextInput(attrs={"class": "form-input"}),
            "term": forms.Select(attrs={"class": "form-select"}),
            "currency": forms.Select(attrs={"class": "form-select"}),
            "tuition": forms.NumberInput(attrs={"class": "form-input", "step": "0.01"}),
            "levy": forms.NumberInput(attrs={"class": "form-input", "step": "0.01"}),
            "transport": forms.NumberInput(attrs={"class": "form-input", "step": "0.01"}),
            "extras": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
        }


class InvoiceCreateForm(forms.ModelForm):
    student = forms.ModelChoiceField(
        queryset=Student.objects.filter(enrollment_status=Student.Status.ACTIVE).order_by("last_name", "first_name"),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    fee_structure = forms.ModelChoiceField(
        queryset=FeeStructure.objects.filter(is_active=True).order_by("grade", "term"),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    term = forms.ChoiceField(
        choices=FeeStructure.Term.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = Invoice
        fields = ["student", "fee_structure", "term", "date_due", "notes"]
        widgets = {
            "date_due": forms.DateInput(attrs={"class": "form-input", "type": "date"}),
            "notes": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
        }


class PaymentCreateForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["invoice", "amount", "method", "reference", "proof_of_payment", "audit_note"]
        widgets = {
            "invoice": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(attrs={"class": "form-input", "step": "0.01"}),
            "method": forms.Select(attrs={"class": "form-select"}),
            "reference": forms.TextInput(attrs={"class": "form-input"}),
            "audit_note": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
        }
