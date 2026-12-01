"""Register student and linking models in owner Django admin."""

from django.contrib import admin

from .models import Guardian, ParentChildLink, Student, StudentLinkCode


class GuardianInline(admin.TabularInline):
    model = Guardian
    extra = 0


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("student_number", "full_name", "current_class", "enrollment_status", "photo_consent")
    list_filter = ("enrollment_status", "current_class")
    search_fields = ("student_number", "first_name", "last_name")
    readonly_fields = ("public_id", "student_number", "created_at", "updated_at")
    inlines = [GuardianInline]


@admin.register(ParentChildLink)
class ParentChildLinkAdmin(admin.ModelAdmin):
    list_display = ("parent", "student", "relationship", "linked_at")


@admin.register(StudentLinkCode)
class StudentLinkCodeAdmin(admin.ModelAdmin):
    list_display = ("code_hint", "student", "relationship", "expires_at", "used_at", "revoked")
    readonly_fields = ("code_hash", "code_hint")
