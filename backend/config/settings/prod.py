"""
Production settings for Hillside Junior Academy.

Enforces strict transport security, secure cookies, non-debug mode,
PostgreSQL database requirement, and strict clickjacking / CSP protection.
"""

from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403

DEBUG = False

if SECRET_KEY.startswith("dev-only-") or len(SECRET_KEY) < 50:  # noqa: F405
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be a strong, randomly generated production "
        "secret of at least 50 characters."
    )

if not FIELD_ENCRYPTION_KEY:  # noqa: F405
    raise ImproperlyConfigured(
        "FIELD_ENCRYPTION_KEY must be configured in production."
    )

try:
    Fernet(FIELD_ENCRYPTION_KEY.encode("ascii"))  # noqa: F405
except (UnicodeEncodeError, TypeError, ValueError) as exc:
    raise ImproperlyConfigured(
        "FIELD_ENCRYPTION_KEY must be a valid Fernet key."
    ) from exc

if DB_ENGINE != "postgresql":  # noqa: F405
    raise ImproperlyConfigured(
        "Production must use PostgreSQL (set DB_ENGINE=postgresql)."
    )

REQUIRE_HTTPS = env_bool("DJANGO_REQUIRE_HTTPS", True)  # noqa: F405
ALLOW_CONSOLE_EMAIL = env_bool("DJANGO_ALLOW_CONSOLE_EMAIL", False)  # noqa: F405

site_url = urlsplit(SITE_BASE_URL)  # noqa: F405
if REQUIRE_HTTPS:
    if site_url.scheme != "https" or not site_url.hostname:
        raise ImproperlyConfigured(
            "SITE_BASE_URL must use HTTPS and include the production domain."
        )
elif site_url.scheme not in {"http", "https"} or not site_url.hostname:
    raise ImproperlyConfigured(
        "SITE_BASE_URL must include http:// or https:// and a valid host."
    )

if (
    site_url.hostname not in ALLOWED_HOSTS
    and f".{site_url.hostname}" not in ALLOWED_HOSTS  # noqa: F405
):
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS must include the host configured by SITE_BASE_URL."
    )
if any(host in ALLOWED_HOSTS for host in ("localhost", "127.0.0.1", "0.0.0.0")):  # noqa: F405
    raise ImproperlyConfigured(
        "Remove localhost entries from DJANGO_ALLOWED_HOSTS in production."
    )
if not EMAIL_HOST and not ALLOW_CONSOLE_EMAIL:  # noqa: F405
    raise ImproperlyConfigured(
        "EMAIL_HOST must be configured so production mail is delivered by SMTP "
        "(or set DJANGO_ALLOW_CONSOLE_EMAIL=True during pre-domain testing)."
    )

# HTTPS & HSTS hardening (active whenever DJANGO_REQUIRE_HTTPS=True)
SECURE_SSL_REDIRECT = REQUIRE_HTTPS
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
if REQUIRE_HTTPS:
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
else:
    SECURE_HSTS_SECONDS = 0

# Secure cookies (enabled under HTTPS; relaxed only during explicit HTTP IP testing)
SESSION_COOKIE_SECURE = REQUIRE_HTTPS
CSRF_COOKIE_SECURE = REQUIRE_HTTPS

# Strict framing & content security
X_FRAME_OPTIONS = "DENY"
CSP_FRAME_ANCESTORS = "'none'"

# Production caching (local memory fallback; configure Redis if available)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "hillside-prod-cache",
    }
}
