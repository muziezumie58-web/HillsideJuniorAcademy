"""CMS security, sanitization, image optimization, and rate-limiting helpers."""

import hashlib
import io
import re
from pathlib import Path

import nh3
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

YOUTUBE_ID_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
VIMEO_ID_RE = re.compile(r"vimeo\.com/(?:video/)?(\d{6,12})")

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_DOC_BYTES = 8 * 1024 * 1024


def sanitize_plain_text(value: str) -> str:
    """Strip all HTML/JS tags so CMS content is clean plain text (auto-escaped once by templates)."""
    if not value:
        return ""
    cleaned = nh3.clean(value, tags=set())
    return (
        cleaned.replace("&amp;", "&")
        .replace("&#x27;", "'")
        .replace("&#39;", "'")
        .replace("&quot;", '"')
        .strip()
    )


def optimize_image_to_webp(uploaded_file, max_width: int = 1280, quality: int = 78) -> ContentFile:
    """
    Validate an uploaded image, strip EXIF metadata, resize to <= max_width,
    and convert to compressed WebP for fast loading on slow connections.
    """
    if uploaded_file.size > MAX_IMAGE_BYTES:
        raise ValidationError("Image file must be 5 MB or smaller.")

    try:
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        img.verify()
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
    except Exception as exc:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP image file.") from exc

    if img.format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError("Only JPEG, PNG, and WebP images are supported.")

    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        background.paste(img, mask=img.split()[-1] if "A" in img.getbands() else None)
        img = background
    elif img.mode != "RGB":
        img = img.convert("RGB")

    if img.width > max_width:
        ratio = max_width / float(img.width)
        new_height = max(1, int(img.height * ratio))
        img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

    buffer = io.BytesIO()
    img.save(buffer, format="WEBP", quality=quality, method=6)
    stem = Path(uploaded_file.name).stem
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "-", stem).strip("-") or "image"
    return ContentFile(buffer.getvalue(), name=f"{safe_stem}.webp")


def validate_safe_document(uploaded_file, allowed_exts: set[str] | None = None) -> None:
    """Validate document file extension, size, and PDF magic bytes."""
    allowed = allowed_exts or {".pdf", ".docx", ".xlsx"}
    if uploaded_file.size > MAX_DOC_BYTES:
        raise ValidationError("Document must be 8 MB or smaller.")

    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in allowed:
        raise ValidationError(f"Unsupported file type. Allowed: {', '.join(sorted(allowed))}.")

    if ext == ".pdf":
        uploaded_file.seek(0)
        header = uploaded_file.read(5)
        uploaded_file.seek(0)
        if header != b"%PDF-":
            raise ValidationError("Invalid PDF file signature.")


def parse_safe_video_embed(url: str) -> str:
    """
    Accept only valid YouTube or Vimeo URLs and return an embeddable URL.
    Rejects raw HTML embeds or arbitrary domains.
    """
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    yt_match = YOUTUBE_ID_RE.search(cleaned)
    if yt_match:
        return f"https://www.youtube-nocookie.com/embed/{yt_match.group(1)}"
    vm_match = VIMEO_ID_RE.search(cleaned)
    if vm_match:
        return f"https://player.vimeo.com/video/{vm_match.group(1)}"
    raise ValidationError("Enter a valid YouTube or Vimeo video link (raw embed HTML is not permitted).")


def check_rate_limit(request, scope: str, limit: int = 8, window_seconds: int = 300) -> bool:
    """Return True if the request is within rate limit, False if throttled."""
    ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get(
        "REMOTE_ADDR", "unknown"
    )
    digest = hashlib.sha256(f"{scope}:{ip}".encode("utf-8")).hexdigest()[:24]
    cache_key = f"rl:{digest}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return False
    cache.set(cache_key, count + 1, timeout=window_seconds)
    return True
