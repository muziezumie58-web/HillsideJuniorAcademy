"""Django admin registrations for Phase 3 academics models."""

from django.contrib import admin

from .models import Assessment, StudentMark, TermReport


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "school_class",
        "subject",
        "term",
        "assessment_type",
        "max_score",
        "weight_percentage",
        "assessed_date",
    )
    list_filter = ("term", "assessment_type", "school_class__grade_level")
    search_fields = ("title", "school_class__name", "subject__name")


@admin.register(StudentMark)
class StudentMarkAdmin(admin.ModelAdmin):
    list_display = ("student", "assessment", "score", "entered_by", "updated_at")
    list_filter = ("assessment__term", "assessment__school_class")
    search_fields = ("student__first_name", "student__last_name", "student__student_number")


@admin.register(TermReport)
class TermReportAdmin(admin.ModelAdmin):
    list_display = ("student", "school_class", "term", "status", "conduct_grade", "effort_grade", "released_at")
    list_filter = ("status", "term", "school_class")
    search_fields = ("student__first_name", "student__last_name", "student__student_number")
