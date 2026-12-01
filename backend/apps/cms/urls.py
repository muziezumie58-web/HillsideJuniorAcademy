"""URL routes for public website pages and Admin CMS management."""

from django.urls import path

from . import views

app_name = "cms"

urlpatterns = [
    # About Us & sub-pages
    path("about/", views.about_overview_view, name="about"),
    path("about/story/", views.about_story_view, name="about_story"),
    path("about/headmistress/", views.about_headmistress_view, name="about_headmistress"),
    path("about/team/", views.about_team_view, name="about_team"),
    path("about/ethos/", views.about_ethos_view, name="about_ethos"),
    path("about/facilities/", views.about_facilities_view, name="about_facilities"),
    # Academics & High School waitlist
    path("academics/", views.academics_view, name="academics"),
    path("academics/high-school/", views.high_school_view, name="high_school"),
    # Admissions & Tour Booking
    path("admissions/", views.admissions_view, name="admissions"),
    path("admission/form/", views.admission_form_view, name="admission_form"),
    path("admission/form/submit/", views.admission_form_submit, name="admission_form_submit"),
    path("admission/<uuid:public_id>/", views.admission_detail_view, name="admission_detail"),
    path("admission/<uuid:public_id>/status/", views.admission_status_view, name="admission_status"),
    # News, Events, Calendar (.ics) & Downloads
    path("news/", views.news_list_view, name="news_list"),
    path("news/<slug:slug>/", views.news_detail_view, name="news_detail"),
    path("events/", views.events_calendar_view, name="events_calendar"),
    path("events/<slug:slug>/calendar.ics", views.event_ics_view, name="event_ics"),
    path("downloads/", views.downloads_view, name="downloads"),
    # Gallery
    path("gallery/", views.gallery_list_view, name="gallery_list"),
    path("gallery/<slug:slug>/", views.gallery_detail_view, name="gallery_detail"),
    # Contact & Extra Pages
    path("contact/", views.contact_view, name="contact"),
    path("careers/", views.careers_view, name="careers"),
    path("testimonials/", views.testimonials_view, name="testimonials"),
    path("faqs/", views.faqs_view, name="faqs"),
    path("privacy-policy/", views.legal_page_view, {"slug": "privacy-policy"}, name="privacy_policy"),
    path("terms-of-use/", views.legal_page_view, {"slug": "terms-of-use"}, name="terms_of_use"),
    path("cookie-notice/", views.legal_page_view, {"slug": "cookie-notice"}, name="cookie_notice"),
    path("cms-preview/<uuid:public_id>/", views.cms_page_preview_view, name="page_preview"),
    # Admin CMS Portal routes
    path("portal/admin/cms/", views.cms_admin_overview_view, name="admin_cms_overview"),
    path("portal/admin/cms/pages/<uuid:public_id>/", views.cms_page_edit_view, name="admin_page_edit"),
    path(
        "portal/admin/cms/pages/<uuid:public_id>/restore/<uuid:rev_id>/",
        views.cms_page_restore_revision_view,
        name="admin_page_restore_revision",
    ),
    path("portal/admin/cms/blocks/<uuid:block_id>/delete/", views.cms_block_delete_view, name="admin_block_delete"),
    path("portal/admin/cms/news/", views.cms_news_manage_view, name="admin_news_manage"),
    path("portal/admin/cms/events/", views.cms_events_manage_view, name="admin_events_manage"),
    path("portal/admin/cms/gallery/", views.cms_gallery_manage_view, name="admin_gallery_manage"),
    path("portal/admin/cms/gallery/<uuid:public_id>/photos/", views.cms_gallery_album_photos_view, name="admin_gallery_album_photos"),
    path("portal/admin/cms/downloads/", views.cms_downloads_manage_view, name="admin_downloads_manage"),
    path("portal/admin/cms/directory/", views.cms_directory_manage_view, name="admin_directory_manage"),
    path("portal/admin/cms/inbox/", views.cms_inbox_view, name="admin_inbox"),
]
