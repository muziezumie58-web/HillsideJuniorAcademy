"""Root URL configuration for Hillside Junior Academy."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.accounts.views import staff_login_view
from apps.cms.views import home_view, robots_txt_view, sitemap_xml_view
from apps.school.views import healthcheck_view

# Customize platform owner Django admin branding
admin.site.site_header = "Hillside Junior Academy — Owner Administration"
admin.site.site_title = "Hillside Owner Vault"
admin.site.index_title = "System & Database Administration"

urlpatterns = [
    path("", home_view, name="public_home"),
    path("health/", healthcheck_view, name="healthcheck"),
    path("sitemap.xml", sitemap_xml_view, name="sitemap_xml"),
    path("robots.txt", robots_txt_view, name="robots_txt"),
    # Dedicated unlisted staff sign-in extension links (no buttons on public site)
    path("teacher/", staff_login_view, {"portal_role": "teacher"}, name="teacher_login"),
    path("admin/", staff_login_view, {"portal_role": "admin"}, name="admin_login"),
    path("headmistress/", staff_login_view, {"portal_role": "headmistress"}, name="headmistress_login"),
    path("accounts/", include("apps.accounts.urls")),
    path("portal/", include("apps.school.urls")),
    path("audit/", include("apps.audit.urls")),
    path("", include("apps.students.urls")),
    path("", include("apps.attendance.urls")),
    path("", include("apps.academics.urls")),
    path("finance/", include("apps.finance.urls")),
    path("", include("apps.staff.urls")),
    path("portal/admin/notifications/", include("apps.notifications.urls")),
    path("", include("apps.cms.urls")),
    path("", include("apps.newsletter.urls")),
    # Non-default owner admin path (protected by Enforce2FAMiddleware)
    path(settings.ADMIN_URL_PATH, admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = "apps.school.views.error_403_view"
handler404 = "apps.school.views.error_404_view"
handler500 = "apps.school.views.error_500_view"
