from __future__ import annotations

import hashlib
import mimetypes
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from loguru import logger

from backend.app.core.config import get_settings

router = APIRouter(prefix="/media", tags=["media"])

# 仅代理公开 CDN 素材，避免被当成任意 URL 出口
_ALLOWED_SUFFIXES = (
    "twimg.com",
    "cdninstagram.com",
    "fbcdn.net",
    "sinaimg.cn",
    "sinaimg.com",
    "weibocdn.com",
    "xhscdn.com",
    "xiaohongshu.com",
    "douyinpic.com",
    "douyincdn.com",
    "byteimg.com",
    "hdslb.com",
    "tiktokcdn.com",
    "tiktokcdn-us.com",
    "stbfile.wo58.cn",
    "mmbiz.qpic.cn",
    "mmbiz.qpic.com",
    "postimg.cc",
    "googleusercontent.com",
    "gstatic.com",
)
_CACHE_TTL_SECONDS = 7 * 24 * 3600
_MAX_BYTES = 30 * 1024 * 1024
_ALLOWED_CONTENT_PREFIX = ("image/", "video/", "application/octet-stream")


def _host_allowed(host: str) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host or "." not in host or host.replace(".", "").isdigit():
        return False
    return any(host == suffix or host.endswith("." + suffix) for suffix in _ALLOWED_SUFFIXES)


def _site_referer(host: str) -> str:
    """防盗链站点需要站点首页 Referer，裸 host 根路径常被拒。"""
    host = (host or "").lower()
    if host.endswith("douyinpic.com") or host.endswith("douyincdn.com") or host.endswith("byteimg.com"):
        return "https://www.douyin.com/"
    if host.endswith("xhscdn.com") or host.endswith("xiaohongshu.com"):
        return "https://www.xiaohongshu.com/"
    if host.endswith("sinaimg.cn") or host.endswith("sinaimg.com") or host.endswith("weibocdn.com"):
        return "https://weibo.com/"
    if host.endswith("twimg.com"):
        return "https://x.com/"
    if host.endswith("cdninstagram.com") or host.endswith("fbcdn.net"):
        return "https://www.instagram.com/"
    if host.endswith("hdslb.com"):
        return "https://www.bilibili.com/"
    if host.endswith("mmbiz.qpic.cn") or host.endswith("mmbiz.qpic.com"):
        return "https://mp.weixin.qq.com/"
    if host.endswith("googleusercontent.com") or host.endswith("gstatic.com"):
        return "https://photos.google.com/"
    if host.endswith("postimg.cc"):
        return "https://postimages.org/"
    return f"https://{host}/"


def _proxy_for(platform: str) -> dict[str, str] | None:
    key = (platform or "").strip().lower()
    if key not in ("ins", "x"):
        return None
    try:
        from sqlalchemy import select

        from backend.app.core.database import SessionLocal
        from backend.app.models import InsSetting, XSetting

        db = SessionLocal()
        try:
            model = InsSetting if key == "ins" else XSetting
            row = db.scalars(select(model).order_by(model.id.asc())).first()
            proxy = ((row.proxy if row else "") or "").strip()
            return {"http": proxy, "https": proxy} if proxy else None
        finally:
            db.close()
    except Exception:
        return None


def _cache_dir() -> Path:
    path = Path(get_settings().storage_dir) / "media_cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _guess_ext(content_type: str, url: str) -> str:
    guessed = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ""
    if guessed and guessed != ".bin":
        return ".jpg" if guessed == ".jpe" else guessed
    suffix = Path(url.split("?")[0]).suffix.lower()
    return suffix if suffix and len(suffix) <= 6 else ".img"


@router.get("/proxy")
def proxy_media(
    url: str = Query(..., min_length=8, max_length=4096),
    platform: str = Query("", max_length=16),
):
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="unsupported scheme")
    if not _host_allowed(parsed.hostname or ""):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="host not allowed")

    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    for cached in _cache_dir().glob(f"{key}.*"):
        if time.time() - cached.stat().st_mtime < _CACHE_TTL_SECONDS and cached.stat().st_size > 0:
            media_type = mimetypes.guess_type(cached.name)[0] or "image/jpeg"
            return FileResponse(
                cached,
                media_type=media_type,
                headers={"Cache-Control": "public, max-age=604800, immutable"},
            )

    import requests

    host = (parsed.hostname or "").lower()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Referer": _site_referer(host),
    }
    buffer: bytearray | None = None
    content_type = "image/jpeg"
    for attempt in range(2):
        try:
            with requests.get(
                url,
                timeout=(8, 20),
                headers=headers,
                proxies=_proxy_for(platform),
                allow_redirects=True,
                stream=True,
            ) as resp:
                if resp.status_code in (404, 410):
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="远程图片已失效",
                    )
                if resp.status_code >= 400:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"upstream {resp.status_code}",
                    )
                content_type = (resp.headers.get("content-type") or "image/jpeg").split(";")[0].strip()
                if not content_type.startswith(_ALLOWED_CONTENT_PREFIX):
                    raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="unsupported media")
                buffer = bytearray()
                for chunk in resp.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    buffer.extend(chunk)
                    if len(buffer) > _MAX_BYTES:
                        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="media too large")
            break
        except HTTPException:
            raise
        except Exception as exc:
            buffer = None
            if attempt == 0:
                time.sleep(0.4)
                continue
            logger.warning(f"media proxy failed for {url[:100]}: {exc}")
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="media fetch failed") from exc

    if not buffer:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="empty media")
    target = _cache_dir() / f"{key}{_guess_ext(content_type, url)}"
    tmp = target.with_suffix(target.suffix + ".part")
    tmp.write_bytes(bytes(buffer))
    tmp.replace(target)
    return Response(
        content=bytes(buffer),
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )
