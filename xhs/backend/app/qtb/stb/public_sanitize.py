from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote, urlsplit

_TELEGRAM_BOT_FILE_RE = re.compile(r"^https?://api\.telegram\.org/file/bot[^/]+/", re.I)

# 公开相册接口只下发展示所需字段；其余内部字段（ip/md5/sha1/路径/来源/token 等）一律不返回
PUBLIC_IMAGE_FIELDS = (
    "_id",
    "album",
    "name",
    "title",
    "thumb",
    "url",
    "width",
    "height",
    "duration",
    "mediaType",
    "remarks",
    "tags",
    "capturedAt",
    "createdAt",
    "date",
    "broken",
    "brokenAt",
    "brokenReason",
    "isPublic",
)

_PUBLIC_COVER_FIELDS = ("_id", "thumb", "url")

_ALBUM_SENSITIVE_KEYS = (
    "accessPassword",
    "whitelist",
    "accessRequests",
    "telegramUrl",
    "telegramFileId",
    "telegramOriginalFileId",
    "telegramOriginalMessageId",
    "telegramOriginalChatId",
    "telegramOriginalSize",
    "telegramOriginalAt",
)


def is_telegram_bot_file_url(value: Any) -> bool:
    raw = str(value or "").strip()
    if not raw:
        return False
    try:
        parsed = urlsplit(raw)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    return host == "api.telegram.org" and (parsed.path or "").lower().startswith("/file/bot")


def _public_media_base() -> str:
    return (os.getenv("SQ_PUBLIC_BASE") or "https://xhs-down.wo58.cn").strip().rstrip("/")


def telegram_proxy_url(album_id: Any, image_id: Any) -> str:
    base = _public_media_base()
    return (
        f"{base}/api/media/telegram-original"
        f"?album_id={quote(str(album_id or ''), safe='')}"
        f"&image_id={quote(str(image_id or ''), safe='')}"
    )


def rewrite_public_url(value: Any, album_id: Any, image_id: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if is_telegram_bot_file_url(raw):
        return telegram_proxy_url(album_id, image_id)
    return raw


def sanitize_public_cover(cover: Any, album_id: Any) -> Any:
    if not isinstance(cover, dict):
        return cover
    image_id = str(cover.get("_id") or "")
    out: dict[str, Any] = {}
    for key in _PUBLIC_COVER_FIELDS:
        if key not in cover:
            continue
        value = cover.get(key)
        if key in ("thumb", "url"):
            value = rewrite_public_url(value, album_id, image_id)
        out[key] = value
    return out


def sanitize_public_image(doc: Any) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return {}
    album_id = doc.get("album")
    image_id = doc.get("_id")
    out: dict[str, Any] = {}
    for key in PUBLIC_IMAGE_FIELDS:
        if key not in doc:
            continue
        value = doc.get(key)
        if key in ("thumb", "url"):
            value = rewrite_public_url(value, album_id, image_id)
        out[key] = value
    return out


def sanitize_public_album(album: Any) -> dict[str, Any]:
    if not isinstance(album, dict):
        return {}
    out = dict(album)
    for key in _ALBUM_SENSITIVE_KEYS:
        out.pop(key, None)
    album_id = out.get("_id")
    for key in ("coverImage", "coverFallback"):
        if key not in out or out.get(key) is None:
            continue
        out[key] = sanitize_public_cover(out.get(key), album_id)
    return out
