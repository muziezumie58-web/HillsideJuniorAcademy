"""Security utilities for student link codes and CSV formula-injection protection."""

import hashlib
import secrets


def generate_link_code() -> tuple[str, str, str]:
    """
    Generate a human-readable single-use parent linking code.
    Returns (raw_code, sha256_hash, hint). Plaintext raw_code is NEVER stored.
    """
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # Excludes ambiguous 0/O, 1/I
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    raw_code = f"HJA-{part1}-{part2}"
    digest = hash_link_code(raw_code)
    hint = f"HJA-{part1[:2]}**-****"
    return raw_code, digest, hint


def normalize_link_code(raw_code: str) -> str:
    return (raw_code or "").strip().upper().replace(" ", "")


def hash_link_code(raw_code: str) -> str:
    normalized = normalize_link_code(raw_code)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def csv_safe_cell(value) -> str:
    """
    Neutralize spreadsheet formula injection (OWASP CSV Injection)
    before writing cells to CSV exports.
    """
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text
