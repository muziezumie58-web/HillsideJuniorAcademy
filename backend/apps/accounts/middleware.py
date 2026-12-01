"""Security middleware: mandatory 2FA enforcement and strict HTTP security headers."""

from urllib.parse import urlsplit

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class Enforce2FAMiddleware:
    """
    Enforce TOTP two-factor authentication for:
    - Admin, Headmistress, and superuser accounts (mandatory)
    - Teacher / Parent accounts that have opted in to 2FA
    """

    EXEMPT_PREFIXES = (
        "/accounts/",
        "/static/",
        "/media/",
        "/health/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        path = request.path

        if (
            user is not None
            and user.is_authenticated
            and not any(path.startswith(prefix) for prefix in self.EXEMPT_PREFIXES)
        ):
            is_protected_area = path.startswith("/portal/") or path.startswith(
                f"/{settings.ADMIN_URL_PATH}"
            ) or path.startswith("/audit/")
            host = (urlsplit(f"//{request.get_host()}").hostname or "").lower()
            is_local_development_quick_login = (
                settings.DEBUG
                and request.session.get("development_quick_login", False)
                and (
                    host in {"localhost", "127.0.0.1", "::1"}
                    or host.endswith(".localhost")
                )
            )

            if is_protected_area and not is_local_development_quick_login:
                if user.requires_2fa and not user.totp_enabled:
                    return redirect(reverse("accounts:two_factor_setup"))
                if (user.requires_2fa or user.totp_enabled) and not request.session.get(
                    "totp_verified", False
                ):
                    return redirect(f"{reverse('accounts:two_factor_verify')}?next={path}")

        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Attach strict Content-Security-Policy and Permissions-Policy headers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        frame_ancestors = getattr(settings, "CSP_FRAME_ANCESTORS", "'none'")
        csp = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "frame-src 'self' https://www.youtube-nocookie.com https://player.vimeo.com https://www.openstreetmap.org; "
            "connect-src 'self'; "
            "form-action 'self'; "
            "base-uri 'self'; "
            f"frame-ancestors {frame_ancestors};"
        )
        response.setdefault("Content-Security-Policy", csp)
        response.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        return response
