"""URL routes for audit app."""

from django.urls import path

from .views import audit_log_list_view

app_name = "audit"

urlpatterns = [
    path("logs/", audit_log_list_view, name="log_list"),
]
