from __future__ import annotations

import os
import random
import secrets
import threading
import time

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse

from backend.app.services.wechat import sources

router = APIRouter(prefix="/public", tags=["public"])

_TOTAL_TTL_SECONDS = 60
_PAGE_SIZE = 24
_MAX_PICK_TRIES = 4
_TOTAL_CACHE: dict[str, tuple[int, float]] = {}
_CACHE_LOCK = threading.Lock()


def _album_id() -> str:
    return (os.getenv("SQ_RANDOM_IMAGE_ALBUM_ID") or "").strip()


def _api_key() -> str:
    return (os.getenv("SQ_RANDOM_IMAGE_API_KEY") or "").strip()


def _check_key(request: Request, key: str) -> None:
    album_id = _album_id()
    expected = _api_key()
    if not album_id or not expected:
        raise HTTPException(status_code=503, detail="随机图片接口未配置")
    provided = (key or request.headers.get("x-api-key") or "").strip()
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="API Key 无效")


def _total(album_id: str) -> int:
    now = time.time()
    with _CACHE_LOCK:
        cached = _TOTAL_CACHE.get(album_id)
        if cached and cached[1] > now:
            return cached[0]
    data = sources.list_stb_media(album_id=album_id, page=1, page_size=1)
    total = int(data.get("total") or 0)
    with _CACHE_LOCK:
        if len(_TOTAL_CACHE) > 32:
            _TOTAL_CACHE.clear()
        _TOTAL_CACHE[album_id] = (total, now + _TOTAL_TTL_SECONDS)
    return total


def _pick(album_id: str) -> dict | None:
    total = _total(album_id)
    if total <= 0:
        return None
    pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    for _ in range(_MAX_PICK_TRIES):
        page = random.randint(1, pages)
        data = sources.list_stb_media(
            album_id=album_id, page=page, page_size=_PAGE_SIZE
        )
        items = [item for item in data.get("items") or [] if item.get("url")]
        if items:
            return random.choice(items)
    return None


def _headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",
    }


@router.get("/random-image")
def random_image(
    request: Request,
    key: str = Query(default=""),
    fmt: str = Query(default="json", alias="format"),
):
    _check_key(request, key)
    mode = str(fmt or "json").strip().lower()
    if mode not in ("json", "image"):
        raise HTTPException(status_code=400, detail="format 仅支持 json 或 image")
    album_id = _album_id()
    item = _pick(album_id)
    if item is None:
        raise HTTPException(status_code=404, detail="该相册暂无可用图片")
    if mode == "image":
        return RedirectResponse(item["url"], status_code=302, headers=_headers())
    payload = {
        "url": item.get("url") or "",
        "thumb": item.get("thumb") or "",
        "width": int(item.get("width") or 0),
        "height": int(item.get("height") or 0),
        "title": item.get("title") or "",
        "album_id": item.get("album_id") or album_id,
        "media_type": item.get("media_type") or "image",
        "created_at": item.get("created_at"),
    }
    return JSONResponse(payload, headers=_headers())
