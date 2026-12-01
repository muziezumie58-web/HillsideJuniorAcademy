"""Owner Django admin registrations for CMS models."""

from django.contrib import admin

from .models import (
    CmsPage,
    ContactMessage,
    DailyPageMetric,
    DownloadDocument,
    FAQItem,
    Facility,
    GalleryAlbum,
    GalleryPhoto,
    HighSchoolInterest,
    JobVacancy,
    NewsPost,
    PageBlock,
    PageRevision,
    SchoolEvent,
    StaffProfilePublic,
    Testimonial,
    TourBooking,
    PublicAdmissionForm,
)


class PageBlockInline(admin.TabularInline):
    model = PageBlock
    extra = 0


@admin.register(CmsPage)
class CmsPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "nav_section", "status", "updated_at")
    list_filter = ("status", "nav_section")
    inlines = [PageBlockInline]


class GalleryPhotoInline(admin.TabularInline):
    model = GalleryPhoto
    extra = 0


@admin.register(GalleryAlbum)
class GalleryAlbumAdmin(admin.ModelAdmin):
    list_display = ("title", "visibility", "event_date", "status")
    inlines = [GalleryPhotoInline]


admin.site.register(PageRevision)
admin.site.register(StaffProfilePublic)
admin.site.register(Facility)
admin.site.register(NewsPost)
admin.site.register(SchoolEvent)
admin.site.register(DownloadDocument)
admin.site.register(Testimonial)
admin.site.register(FAQItem)
admin.site.register(JobVacancy)
admin.site.register(ContactMessage)
admin.site.register(TourBooking)
admin.site.register(HighSchoolInterest)
admin.site.register(DailyPageMetric)
