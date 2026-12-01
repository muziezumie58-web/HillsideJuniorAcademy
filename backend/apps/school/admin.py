"""Register school structure models in owner Django admin."""

from django.contrib import admin

from .models import (
    AcademicYear,
    GradeLevel,
    GradingBand,
    GradingScale,
    SchoolClass,
    SchoolProfile,
    Subject,
    SubjectAssignment,
    Term,
)


class TermInline(admin.TabularInline):
    model = Term
    extra = 0


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("year", "start_date", "end_date", "is_current")
    inlines = [TermInline]


class GradingBandInline(admin.TabularInline):
    model = GradingBand
    extra = 1


@admin.register(GradingScale)
class GradingScaleAdmin(admin.ModelAdmin):
    list_display = ("name", "stage", "is_default")
    inlines = [GradingBandInline]


class SubjectAssignmentInline(admin.TabularInline):
    model = SubjectAssignment
    extra = 1


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ("name", "grade_level", "academic_year", "class_teacher", "capacity", "is_active")
    list_filter = ("academic_year", "grade_level", "is_active")
    inlines = [SubjectAssignmentInline]


admin.site.register(SchoolProfile)
admin.site.register(GradeLevel)
admin.site.register(Subject)
