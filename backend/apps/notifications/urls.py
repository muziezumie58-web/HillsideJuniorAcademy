from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.notification_list, name="list"),
    path("compose/", views.notification_compose, name="compose"),
    path("<int:pk>/retry/", views.notification_retry, name="retry"),
]
