"""Portal URL routes."""

from django.urls import path

from . import views

app_name = "school"

urlpatterns = [
    path("parent/", views.parent_dashboard_view, name="parent_dashboard"),
    path("teacher/", views.teacher_dashboard_view, name="teacher_dashboard"),
    path("admin/", views.admin_dashboard_view, name="admin_dashboard"),
    path("headmistress/", views.headmistress_dashboard_view, name="headmistress_dashboard"),
]
