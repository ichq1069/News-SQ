from __future__ import annotations

import os
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api import media_proxy
from backend.app.models import WechatMiniImageDownload
from backend.app.services.wechat.sources import (
    _enrich_xhs_original_urls,
    _stb_item,
    get_stb_image_original,
    stb_public_base,
)


def _fmt_size(num: int) -> str:
    size = float(num or 0)
    if size <= 0:
        return ""
    if size < 1024:
        return f"{int(size)} B"
    size /= 1024
    if size < 1024:
        return f"{size:.1f} KB"
    size /= 1024
    if size < 1024:
        return f"{size:.2f} MB"
    return f"{size / 1024:.2f} GB"


def _query_param(url: str, name: str) -> str:
    try:
        values = parse_qs(urlsplit(url or "").query).get(name) or []
    except Exception:  # noqa: BLE001
        return ""
    return str(values[0]).strip() if values else ""


def _xhs_token(url: str) -> str:
    if "/api/media/xhs-original" in (url or ""):
        return _query_param(url, "token")
    try:
        parsed = urlsplit(url or "")
    except Exception:  # noqa: BLE001
        return ""
    host = (parsed.hostname or "").lower()
    if not (host == "xhscdn.com" or host.endswith(".xhscdn.com") or host.endswith("xiaohongshu.com")):
        return ""
    segment = parsed.path.rstrip("/").rsplit("/", 1)[-1].split("!")[0]
    return segment if segment else ""


def _cache_state(url: str, *, telegram_file_id: str = "") -> dict[str, Any]:
    """根据下载地址推断对应 /api/media 磁盘缓存命中。"""
    u = url or ""
    if "/api/media/xhs-original" in u:
        return media_proxy.remote_cache_info("xhs", _query_param(u, "token"))
    if "/api/media/telegram-original" in u:
        return media_proxy.remote_cache_info("telegram", telegram_file_id)
    if "/api/media/proxy" in u:
        return media_proxy.remote_cache_info("proxy", _query_param(u, "url"))
    return {"available": False, "cached": False, "size": 0}


def _cache_label(state: dict[str, Any]) -> str:
    if state.get("cached"):
        return "已缓存"
    if not state.get("available"):
        return "直链"
    if state.get("expired"):
        return "缓存过期"
    return "未缓存"


def _storage_label(url: str) -> str:
    u = url or ""
    if not u:
        return "未知"
    if "/api/media/xhs-original" in u:
        return "解析地址"
    if "/api/media/telegram-original" in u:
        return "Telegram"
    if "/api/media/yike-original" in u:
        return "一刻相册"
    if "/api/media/proxy" in u:
        inner = _query_param(u, "url")
        host = (urlsplit(inner).hostname or "").lower()
        return "R2" if host.endswith("wo58.cn") else "CDN"
    host = (urlsplit(u).hostname or "").lower()
    if host.endswith("wo58.cn"):
        return "R2"
    return "直链"


def _looks_r2(url: str) -> bool:
    try:
        return (urlsplit(url or "").hostname or "").lower().endswith("wo58.cn")
    except Exception:  # noqa: BLE001
        return False


def build_lookup_item(
    meta: dict[str, Any],
    *,
    album_id: str,
    image_id: str,
    image_url: str,
    thumb: str,
    filename: str = "",
) -> tuple[dict[str, Any], str]:
    """按相册列表同一套规则还原图片地址（含小红书原图解析），供下载信息与转存共用。"""
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    pseudo = {
        "_id": image_id,
        "url": image_url,
        "r2Url": image_url if _looks_r2(image_url) else "",
        "thumb": thumb,
        "originUrl": str(meta.get("originUrl") or "").strip(),
        "originalUrl": str(meta.get("originalUrl") or "").strip(),
        "sourceImageId": str(meta.get("sourceImageId") or "").strip(),
        "sourcePageUrl": str(meta.get("sourcePageUrl") or "").strip(),
        "source": str(meta.get("platform") or meta.get("source") or "").strip(),
        "platform": str(meta.get("platform") or "").strip(),
        "name": filename,
        "filename": filename,
        "mediaType": meta.get("mediaType"),
    }
    item = _stb_item(
        pseudo,
        album_id=album_id,
        kind="image",
        base=stb_public_base(),
        api_base=api_base,
    )
    _enrich_xhs_original_urls([item], api_base)
    return item, api_base


def lookup_download(
    db: Session,
    *,
    image_id: str,
    album_id: str = "",
    binding_id: int = 0,
    account_id: int = 0,
) -> dict[str, Any]:
    """按图片 ID 汇总下载地址、大小、来源存储与缓存状态。"""
    image_id = str(image_id or "").strip()
    if not image_id:
        return {"found": False, "image_id": "", "message": "缺少图片 ID"}

    stmt = select(WechatMiniImageDownload).where(
        WechatMiniImageDownload.image_id == image_id
    )
    if binding_id:
        stmt = stmt.where(WechatMiniImageDownload.binding_id == int(binding_id))
    elif account_id:
        stmt = stmt.where(WechatMiniImageDownload.account_id == int(account_id))
    record = db.scalars(stmt.order_by(WechatMiniImageDownload.id.desc())).first()
    if record is None and not album_id:
        return {
            "found": False,
            "image_id": image_id,
            "message": "未找到该图片的下载记录，请补充相册 ID 后重试",
        }

    album = str(album_id or (record.album_id if record else "") or "").strip()
    filename = str(record.filename if record else "" or "").strip()
    album_name = str(record.album_name if record else "" or "").strip()
    image_url = str(record.image_url if record else "" or "").strip()
    thumb_stored = str(record.thumb if record else "" or "").strip()

    meta: dict[str, Any] = {}
    if album:
        try:
            meta = get_stb_image_original(album, image_id) or {}
        except Exception:  # noqa: BLE001
            meta = {}

    item, api_base = build_lookup_item(
        meta,
        album_id=album,
        image_id=image_id,
        image_url=image_url,
        thumb=thumb_stored,
        filename=filename,
    )

    original_url = str(item.get("original_url") or "").strip()
    preview_url = str(item.get("url") or "").strip()
    thumb_url = str(item.get("thumb") or "").strip()
    source_image_id = str(item.get("source_image_id") or "").strip()

    telegram_file_id = str(
        meta.get("telegramOriginalFileId") or meta.get("telegramFileId") or ""
    ).strip()
    yike_fsid = str(
        meta.get("fsid") or meta.get("assetFsid") or meta.get("yikeFsid") or ""
    ).strip()
    xhs_token = (
        _query_param(original_url, "token")
        or source_image_id
        or _xhs_token(str(meta.get("originUrl") or ""))
    )

    sources: list[dict[str, Any]] = []

    def _add_source(kind: str, label: str, url: str, ident: str = "") -> None:
        url = (url or "").strip()
        if not url:
            return
        cache = media_proxy.remote_cache_info(kind, ident) if ident else {
            "available": False,
            "cached": False,
            "size": 0,
        }
        size = media_proxy.public_probe_size(url)
        if not size and cache.get("cached"):
            size = int(cache.get("size") or 0)
        sources.append(
            {
                "kind": kind,
                "label": label,
                "url": url,
                "size": size,
                "size_text": _fmt_size(size),
                "cached": bool(cache.get("cached")),
                "cache_available": bool(cache.get("available")),
                "cache_label": _cache_label(cache),
                "cache_size": int(cache.get("size") or 0),
            }
        )

    if xhs_token and api_base:
        _add_source(
            "xhs",
            "解析地址",
            f"{api_base}/api/media/xhs-original?token={quote(xhs_token)}",
            xhs_token,
        )
    if telegram_file_id and api_base and album:
        _add_source(
            "telegram",
            "Telegram 冷备",
            f"{api_base}/api/media/telegram-original?album_id={quote(album)}&image_id={quote(image_id)}",
            telegram_file_id,
        )
    if yike_fsid and api_base:
        _add_source(
            "yike",
            "一刻相册",
            f"{api_base}/api/media/yike-original?asset_id={quote(yike_fsid)}",
            yike_fsid,
        )
    r2_url = _looks_r2(image_url) and image_url or ""
    if r2_url:
        _add_source(
            "proxy",
            "R2 存储",
            f"{api_base}/api/media/proxy?url={quote(r2_url, safe='')}" if api_base else r2_url,
            r2_url,
        )

    if not sources and original_url:
        sources.append(
            {
                "kind": "direct",
                "label": _storage_label(original_url),
                "url": original_url,
                "size": 0,
                "size_text": "",
                "cached": False,
                "cache_available": False,
                "cache_label": "直链",
                "cache_size": 0,
            }
        )

    original_cache = _cache_state(original_url, telegram_file_id=telegram_file_id)
    original_size = 0
    if original_cache.get("cached") and original_cache.get("size"):
        original_size = int(original_cache.get("size") or 0)
    if not original_size and original_url:
        original_size = media_proxy.public_probe_size(original_url)
    if not original_size:
        original_size = media_proxy.public_probe_size(str(meta.get("originUrl") or ""))

    thumb_size = 0
    if thumb_url and thumb_url != original_url:
        thumb_size = media_proxy.public_probe_size(thumb_url)
    if not thumb_size and thumb_url == original_url:
        thumb_size = original_size

    distinct_original = bool(
        original_url and thumb_url and original_url != thumb_url
    )
    is_xhs_original = "/api/media/xhs-original" in original_url
    is_original = bool(
        original_url
        and (
            is_xhs_original
            or (distinct_original and (not thumb_size or original_size > thumb_size * 1.05))
        )
    )

    return {
        "found": True,
        "image_id": image_id,
        "album_id": album,
        "album_name": album_name,
        "filename": filename,
        "source_page_url": str(item.get("source_page_url") or "").strip(),
        "original_url": original_url,
        "preview_url": preview_url,
        "thumb_url": thumb_url,
        "original_size": original_size,
        "original_size_text": _fmt_size(original_size),
        "thumb_size": thumb_size,
        "thumb_size_text": _fmt_size(thumb_size),
        "media_kind": "原图" if is_original else "缩略图",
        "storage": _storage_label(original_url),
        "cache_label": _cache_label(original_cache),
        "cached": bool(original_cache.get("cached")),
        "sources": sources,
    }
