import hashlib
import re

from django.conf import settings
from django.core.cache import cache

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_XML_INVALID_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def safe_spreadsheet_text(value) -> str:
    """Neutralize spreadsheet formula injection and strip XML 1.0 illegal control chars."""
    text = "" if value is None else str(value)
    text = _XML_INVALID_CHARS.sub("", text)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def sanitize_single_line(value, limit: int = 120) -> str:
    """Collapse whitespace/control chars to protect prompts, logs, and headers."""
    text = _XML_INVALID_CHARS.sub("", str(value or ""))
    return " ".join(text.split())[:limit]


def parse_content_length(request) -> int | None:
    """Return non-negative integer Content-Length or None if header is malformed."""
    raw = str(request.META.get("CONTENT_LENGTH") or "").strip()
    if not raw:
        return 0
    if not raw.isdecimal():
        return None
    return int(raw)


def hash_visitor_key(identifier: str, *, length: int = 16) -> str:
    digest = hashlib.sha256(f"{settings.SECRET_KEY}:{identifier}".encode("utf-8")).hexdigest()
    return digest[:length]


def atomic_rate_hit(key: str, window_seconds: int) -> int:
    """Increment a rate-limit counter without extending its expiry window."""
    if cache.add(key, 1, timeout=window_seconds):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        return 1
