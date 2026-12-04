from __future__ import annotations

import hashlib
import hmac
import time

from backend.app.core.config import get_settings

MEDIA_URL_MAX_AGE_SECONDS = 7 * 24 * 3600
_MEDIA_URL_HARD_EXPIRY_SECONDS = 30 * 24 * 3600


def _signing_key() -> bytes:
    return (get_settings().secret_key or "").encode()


def media_sig(file_name: str, exp: int) -> str:
    return hmac.new(
        _signing_key(),
        f"{file_name}:{int(exp)}".encode(),
        hashlib.sha256,
    ).hexdigest()


def _stable_exp(age_seconds: int) -> int:
    """按自然日窗口固定过期时间，避免同一资源每次响应都换签名导致客户端缓存失效。"""
    now = int(time.time())
    day_start = now - (now % 86400)
    return day_start + int(age_seconds)


def sign_media_url(file_name: str, *, age_seconds: int = MEDIA_URL_MAX_AGE_SECONDS) -> str:
    exp = _stable_exp(age_seconds)
    return f"/api/files/media/{file_name}?exp={exp}&sig={media_sig(file_name, exp)}"


def sign_remote_image_url(url: str, *, age_seconds: int = 24 * 3600) -> str:
    """Fallback display URL for remote images that failed to download."""
    from urllib.parse import quote

    exp = _stable_exp(age_seconds)
    return (
        f"/api/files/remote-image?url={quote(url, safe='')}"
        f"&exp={exp}&sig={media_sig(url, exp)}"
    )


def verify_media_sig(file_name: str, exp: int | None, sig: str | None) -> bool:
    if not exp or not sig:
        return False
    try:
        exp_int = int(exp)
    except (TypeError, ValueError):
        return False
    now = int(time.time())
    if exp_int < now or exp_int - now > _MEDIA_URL_HARD_EXPIRY_SECONDS:
        return False
    return hmac.compare_digest(media_sig(file_name, exp_int), str(sig))
