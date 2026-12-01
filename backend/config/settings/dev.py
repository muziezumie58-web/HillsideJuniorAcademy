"""
Development settings for Hillside Junior Academy.

Uses SQLite when DB_ENGINE is not postgresql, relaxes HTTPS-only cookie flags
for http://localhost:3000, and disables WhiteNoise manifest requirement so new
static files work immediately during development.
"""

from .base import *  # noqa: F401, F403

DEBUG = env_bool("DJANGO_DEBUG", True)  # noqa: F405
PORTAL_SUBDOMAINS_ENABLED = env_bool("HILLSIDE_PORTAL_SUBDOMAINS_ENABLED", True)  # noqa: F405

ALLOWED_HOSTS = env_list(  # noqa: F405
    "DJANGO_ALLOWED_HOSTS",
    ["localhost", "127.0.0.1", "0.0.0.0", ".localhost", ".run.app"],
)

CSRF_TRUSTED_ORIGINS = env_list(  # noqa: F405
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://*.localhost",
        "https://*.run.app",
    ],
)
ALLOWED_HOSTS = list(dict.fromkeys([*ALLOWED_HOSTS, f".{PORTAL_BASE_DOMAIN}"]))  # noqa: F405

# Use standard staticfiles storage in dev (no collectstatic manifest required)
STORAGES["staticfiles"] = {  # noqa: F405
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
}

# Local HTTP cookies
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# Allow preview embedding in development only; prod.py enforces DENY / 'none'
X_FRAME_OPTIONS = "SAMEORIGIN"
CSP_FRAME_ANCESTORS = "'self' https://*.run.app https://*.google.com https://*.googleusercontent.com"

if not FIELD_ENCRYPTION_KEY:  # noqa: F405
    import base64
    import hashlib

    _digest = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()  # noqa: F405
    FIELD_ENCRYPTION_KEY = base64.urlsafe_b64encode(_digest).decode("ascii")

