from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote, urlparse

from loguru import logger
from sqlalchemy.orm import Session

from backend.app.services.telegram_archive import archive_original_url
from backend.app.services.wechat.sources import stb_public_album


def _api_base() -> str:
    return (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")


def _xhs_token(value: str) -> str:
    from backend.app.services.wechat.mini import _source_image_id

    host = (urlparse(str(value or "")).hostname or "").lower()
    if not (host.endswith("xhscdn.com") or host.endswith("xiaohongshu.com")):
        return ""
    return _source_image_id(value)


def _strip_thumb_suffix(value: str) -> str:
    head, sep, _ = value.partition("!")
    return head if sep and head else value


def _source_url(record: dict[str, Any]) -> str:
    raw = str(record.get("originalUrl") or record.get("originUrl") or "").strip()
    if not raw:
        return ""
    token = _xhs_token(raw)
    base = _api_base()
    if token and base:
        return f"{base}/api/media/xhs-original?token={quote(token, safe='')}"
    if token:
        return _strip_thumb_suffix(raw)
    return raw


def _resolve_from_page(db: Session, record: dict[str, Any]) -> str:
    page = str(record.get("sourcePageUrl") or "").strip()
    if not page:
        return ""
    from backend.app.services.wechat.mini import _parse_entries, _resolve_parse_cached

    try:
        data = _resolve_parse_cached(db, page)
        entries = [entry for entry in _parse_entries(data, page) if entry.get("type") == "image"]
    except Exception as exc:  # noqa: BLE001
        logger.info("backfill parse failed page={} err={}", page[:120], exc)
        return ""
    wanted_id = str(record.get("sourceImageId") or "").strip()
    if wanted_id:
        for entry in entries:
            if entry.get("image_id") == wanted_id:
                return str(entry.get("url") or "")
        return ""
    try:
        index = int(record.get("sourceIndex"))
    except (TypeError, ValueError):
        return ""
    expected = int(record.get("sourceImageCount") or 0)
    if expected and expected != len(entries):
        return ""
    if 0 <= index < len(entries):
        return str(entries[index].get("url") or "")
    return ""


def backfill_album_originals(db: Session, album_id: str, *, limit: int = 10) -> dict[str, Any]:
    """把相册中缺少 Telegram 原图冷备的图片分批归档。"""
    limit = max(1, min(int(limit or 10), 50))
    candidates: list[dict[str, Any]] = []
    page = 1
    page_size = 200
    while len(candidates) < limit and page <= 50:
        data = stb_public_album(
            album_id,
            page=page,
            page_size=page_size,
            extra={"mediaType": "image"},
        )
        images = data.get("images") if isinstance(data, dict) else None
        if not isinstance(images, list) or not images:
            break
        for record in images:
            if not isinstance(record, dict):
                continue
            if str(record.get("telegramOriginalFileId") or "").strip():
                continue
            if str(record.get("mediaType") or "image") != "image":
                continue
            candidates.append(record)
            if len(candidates) >= limit:
                break
        if len(images) < page_size:
            break
        page += 1

    archived = 0
    skipped = 0
    failed = 0
    items: list[dict[str, Any]] = []
    for record in candidates:
        image_id = str(record.get("_id") or "")
        if not image_id:
            continue
        source = _source_url(record) or _resolve_from_page(db, record)
        if not source:
            skipped += 1
            items.append({"id": image_id, "status": "skipped", "reason": "no_source"})
            continue
        try:
            result = archive_original_url(
                db,
                album_id=album_id,
                image_id=image_id,
                url=source,
                platform=str(record.get("platform") or "xhs"),
            )
        except Exception as exc:  # noqa: BLE001
            failed += 1
            items.append({"id": image_id, "status": "failed", "reason": str(exc)[:200]})
            continue
        if result.get("ok"):
            archived += 1
            items.append({"id": image_id, "status": "archived"})
        else:
            failed += 1
            items.append({"id": image_id, "status": "failed", "reason": str(result.get("error") or "")})
    logger.info(
        "backfill originals album={} picked={} archived={} skipped={} failed={}",
        album_id,
        len(candidates),
        archived,
        skipped,
        failed,
    )
    return {
        "ok": True,
        "album_id": album_id,
        "picked": len(candidates),
        "archived": archived,
        "skipped": skipped,
        "failed": failed,
        "items": items,
    }
