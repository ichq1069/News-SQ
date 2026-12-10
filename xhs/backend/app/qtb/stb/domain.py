"""对齐 server/src/utils/domain.js 的主机名/后缀规范化。"""

from __future__ import annotations

import re
from typing import Optional

_HOST_RE = re.compile(r"^(?!-)(?:[a-z0-9-]{1,63}\.)+[a-z]{2,}$")
_SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,30})[a-z0-9]$")
_RESERVED_SLUGS = {
    "admin", "api", "a", "album", "albums", "assets", "login",
    "register", "settings", "uploads", "user", "users",
}


def normalize_host(value) -> Optional[str]:
    raw = str(value or "").strip().lower()
    raw = re.sub(r"^https?://", "", raw)
    raw = re.sub(r"/.*$", "", raw)
    raw = re.sub(r":\d+$", "", raw)
    raw = re.sub(r"\.$", "", raw)
    raw = re.sub(r"^www\.", "", raw)
    if not raw:
        return ""
    return raw if _HOST_RE.match(raw) else None


def normalize_slug(value) -> Optional[str]:
    raw = str(value or "").strip().lower()
    raw = re.sub(r"^/+|/+$", "", raw)
    if not raw:
        return ""
    if not _SLUG_RE.match(raw) or raw in _RESERVED_SLUGS:
        return None
    return raw
