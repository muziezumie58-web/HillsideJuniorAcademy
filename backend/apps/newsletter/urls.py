"""URL routes for newsletter archive, double opt-in, unsubscribe, and Admin management."""

from django.urls import path

from . import views

app_name = "newsletter"

urlpatterns = [
    path("newsletter/", views.newsletter_archive_view, name="archive"),
    path("newsletter/subscribe/", views.newsletter_subscribe_view, name="subscribe"),
    path("newsletter/confirm/<str:token>/", views.newsletter_confirm_view, name="confirm"),
    path("newsletter/unsubscribe/<str:token>/", views.newsletter_unsubscribe_view, name="unsubscribe"),
    path("portal/admin/newsletter/", views.newsletter_admin_manage_view, name="admin_manage"),
]
