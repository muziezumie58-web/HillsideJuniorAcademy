"""URL routing for accounts app."""

from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "accounts"

urlpatterns = [
    path("staff/teachers/create/", views.admin_teacher_create_view, name="admin_teacher_create"),
    path("login/", views.login_view, name="login"),
    path(
        "dev-login/<str:portal_role>/",
        views.development_quick_login_view,
        name="development_quick_login",
    ),
    path("logout/", views.logout_view, name="logout"),
    path("register/", views.register_parent_view, name="register"),
    path("verify-email-sent/", views.verify_email_sent_view, name="verify_email_sent"),
    path("resend-verification/", views.resend_verification_view, name="resend_verification"),
    path("verify-email/<str:token>/", views.verify_email_view, name="verify_email"),
    path("2fa/setup/", views.two_factor_setup_view, name="two_factor_setup"),
    path("2fa/verify/", views.two_factor_verify_view, name="two_factor_verify"),
    path("2fa/disable/", views.two_factor_disable_view, name="two_factor_disable"),
    path("profile/", views.profile_view, name="profile"),
    path("dashboard/", views.dashboard_redirect_view, name="dashboard_redirect"),
    # Password reset flow
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="accounts/password_reset.html",
            email_template_name="emails/password_reset_email.txt",
            subject_template_name="emails/password_reset_subject.txt",
            success_url=reverse_lazy("accounts:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="accounts/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html",
            success_url=reverse_lazy("accounts:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="accounts/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
]
