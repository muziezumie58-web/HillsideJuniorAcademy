"""
Symmetric field-level encryption helpers using Fernet.

Used for sensitive personal data at rest (TOTP secrets, medical notes, and
staff bank account details).
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _get_fernet() -> Fernet:
    """Return configured Fernet cipher instance."""
    configured_key = getattr(settings, "FIELD_ENCRYPTION_KEY", "").strip()
    if configured_key:
        return Fernet(configured_key.encode("utf-8"))

    if not settings.DEBUG:
        raise ImproperlyConfigured(
            "FIELD_ENCRYPTION_KEY must be set when DEBUG is False."
        )

    # Deterministic dev-only fallback derived from SECRET_KEY
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    derived_key = base64.urlsafe_b64encode(digest)
    return Fernet(derived_key)


def encrypt_value(plaintext: str) -> str:
    """Encrypt a plaintext string into a UTF-8 Fernet token."""
    if not plaintext:
        return ""
    token = _get_fernet().encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_value(ciphertext: str) -> str:
    """Decrypt a UTF-8 Fernet token back to plaintext."""
    if not ciphertext:
        return ""
    try:
        raw = _get_fernet().decrypt(ciphertext.encode("utf-8"))
        return raw.decode("utf-8")
    except InvalidToken:
        return ""
