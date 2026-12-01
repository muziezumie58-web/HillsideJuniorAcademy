"""Forms for Phase 3 assessments and configurable grading bands."""

from django import forms

from apps.school.models import GradingBand, Subject

from .models import Assessment


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = [
            "subject",
            "title",
            "assessment_type",
            "max_score",
            "weight_percentage",
            "assessed_date",
        ]
        widgets = {
            "subject": forms.Select(attrs={"class": "form-select"}),
            "title": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. Mid-Term Test 1"}
            ),
            "assessment_type": forms.Select(attrs={"class": "form-select"}),
            "max_score": forms.NumberInput(
                attrs={"class": "form-input", "step": "0.5", "min": "1", "max": "500"}
            ),
            "weight_percentage": forms.NumberInput(
                attrs={"class": "form-input", "min": "1", "max": "100"}
            ),
            "assessed_date": forms.DateInput(format="%Y-%m-%d", attrs={"class": "form-input", "type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].queryset = Subject.objects.filter(is_active=True).order_by(
            "sort_order", "name"
        )


class GradingBandForm(forms.ModelForm):
    class Meta:
        model = GradingBand
        fields = ["min_percentage", "max_percentage", "grade_symbol", "remark"]
        widgets = {
            "min_percentage": forms.NumberInput(
                attrs={"class": "form-input", "step": "0.01", "min": "0", "max": "100"}
            ),
            "max_percentage": forms.NumberInput(
                attrs={"class": "form-input", "step": "0.01", "min": "0", "max": "100"}
            ),
            "grade_symbol": forms.TextInput(attrs={"class": "form-input", "maxlength": "8"}),
            "remark": forms.TextInput(attrs={"class": "form-input", "maxlength": "80"}),
        }
