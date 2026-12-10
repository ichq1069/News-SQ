"""移植 server/src/routes/display.js：缩略图转码与缓存。

- 现网路径：GET /api/images/display?url=&w=&q=
- 原实现用 sharp + webp；此处用 Pillow 输出 webp，缓存目录与键算法保持一致。
"""

from __future__ import annotations

import hashlib
import io
import os
import threading
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from PIL import Image

from backend.app.qtb.stb.db import get_collection

router = APIRouter()

_MAX_BYTES = 30 * 1024 * 1024
_UA = (
    "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
    "Chrome/124 Mobile Safari/537.36"
)


def _uploads_root() -> Path:
    return Path(os.getenv("QTB_UPLOADS_ROOT", "/workspace/uploads"))


def _cache_dir() -> Path:
    return _uploads_root() / ".cache" / "display"


def _image_hosts() -> list[str]:
    raw = os.getenv("DISPLAY_IMAGE_HOSTS", "wo58.cn,dhso.top")
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


def _host_allowed(host: str) -> bool:
    value = (host or "").lower().rstrip(".")
    if not value:
        return False
    return any(value == s or value.endswith("." + s) for s in _image_hosts())


def _local_path_for(raw: str) -> Path | None:
    pathname = raw
    try:
        parsed = urlparse(raw)
        if not _host_allowed(parsed.hostname or ""):
            return None
        pathname = unquote(parsed.path)
    except Exception:
        try:
            pathname = unquote(raw.split("?")[0])
        except Exception:
            return None
    if not pathname.startswith("/uploads/"):
        return None
    normalized = pathname.lstrip("/")
    parts = os.path.normpath(normalized).replace("\\", "/")
    if parts.startswith("..") or ".." in parts.split("/"):
        return None
    root = _uploads_root().resolve()
    target = (root.parent / parts).resolve()
    if root.parent.resolve() != target.parent.parent and not str(target).startswith(str(root.parent.resolve())):
        return None
    return target


def _fetch_remote(raw: str) -> bytes:
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("unsupported scheme")
    if not _host_allowed(parsed.hostname or ""):
        raise ValueError("host not allowed")
    resp = requests.get(
        raw,
        headers={"User-Agent": _UA, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"},
        timeout=15,
        allow_redirects=True,
    )
    if resp.status_code >= 400:
        raise ValueError(f"upstream {resp.status_code}")
    ctype = (resp.headers.get("content-type") or "").lower()
    if ctype and not ctype.startswith("image/"):
        raise ValueError("not an image")
    data = resp.content
    if len(data) > _MAX_BYTES:
        raise ValueError("image too large")
    return data


def _read_source(raw: str) -> bytes:
    local = _local_path_for(raw)
    if local and local.is_file():
        return local.read_bytes()
    return _fetch_remote(raw)


_thumb_cache = {"at": 0.0, "value": None}
_inflight: dict[str, threading.Lock] = {}
_inflight_guard = threading.Lock()


def _get_thumb_settings() -> dict:
    import time

    now = time.monotonic()
    if now - _thumb_cache["at"] < 30 and _thumb_cache["value"] is not None:
        return _thumb_cache["value"]
    try:
        doc = get_collection("configs").find_one({}, {"thumbnail": 1})
        value = (doc or {}).get("thumbnail") or {}
    except Exception:
        value = _thumb_cache["value"] or {}
    _thumb_cache["at"] = now
    _thumb_cache["value"] = value
    return value


def _resolve_params(width: str | None, quality: str | None) -> tuple[dict, int, int]:
    settings = _get_thumb_settings()

    def _int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0

    default_width = _int(settings.get("listWidth")) or 480
    default_quality = _int(settings.get("quality")) or 72
    w = min(1920, max(64, _int(width) or default_width))
    q = min(85, max(50, _int(quality) or default_quality))
    return settings, w, q


def _cache_target(raw: str, width: int, quality: int) -> tuple[str, Path]:
    key = hashlib.sha256(f"{raw}|{width}|{quality}".encode("utf-8")).hexdigest()
    return key, _cache_dir() / f"{key}.webp"


def _build_thumb(raw: str, width: int, quality: int, target: Path) -> bytes:
    source = _read_source(raw)
    img = Image.open(io.BytesIO(source))
    if img.width > width:
        ratio = width / float(img.width)
        img = img.resize((width, max(1, int(img.height * ratio))), Image.LANCZOS)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="WEBP", quality=quality)
    output = buf.getvalue()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(output)
    os.replace(tmp, target)
    return output


def _get_or_build(raw: str, width: int, quality: int) -> bytes:
    target = _cache_target(raw, width, quality)[1]
    with _inflight_guard:
        lock = _inflight.get(str(target))
        if lock is None:
            lock = threading.Lock()
            _inflight[str(target)] = lock
    try:
        with lock:
            if target.is_file() and target.stat().st_size > 0:
                return target.read_bytes()
            return _build_thumb(raw, width, quality, target)
    finally:
        with _inflight_guard:
            _inflight.pop(str(target), None)


@router.get("/images/display")
def display(
    request: Request,
    url: str = Query(""),
    w: str = Query(None),
    q: str = Query(None),
):
    raw = (url or "").strip()
    if not raw:
        return JSONResponse({"error": "url is required"}, status_code=400)
    if __import__("re").search(r"\.(gif|svg)(\?|$)", raw, __import__("re").IGNORECASE):
        return RedirectResponse(raw, status_code=302)

    settings, width, quality = _resolve_params(w, q)
    if settings.get("enabled") is False:
        return RedirectResponse(raw, status_code=302)

    target = _cache_target(raw, width, quality)[1]
    if target.is_file() and target.stat().st_size > 0:
        return FileResponse(
            target,
            media_type="image/webp",
            headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Display-Cache": "hit"},
        )
    try:
        output = _get_or_build(raw, width, quality)
        return Response(
            content=output,
            media_type="image/webp",
            headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Display-Cache": "built"},
        )
    except Exception:
        return JSONResponse({"error": "display image unavailable"}, status_code=404)