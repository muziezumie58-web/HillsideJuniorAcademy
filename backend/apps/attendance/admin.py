"""Admin registration for daily attendance records."""

from django.contrib import admin

from .models import AttendanceRecord


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("date", "student", "school_class", "term", "status", "recorded_by")
    list_filter = ("status", "term", "school_class", "date")
    search_fields = ("student__first_name", "student__last_name", "student__student_number")
    readonly_fields = ("public_id", "created_at", "updated_at")
