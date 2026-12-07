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
        sources: list[str] = []
        direct = _source_url(record)
        if direct:
            sources.append(direct)
        from_page = _resolve_from_page(db, record)
        if from_page and from_page not in sources:
            sources.append(from_page)
        if not sources:
            skipped += 1
            items.append({"id": image_id, "status": "skipped", "reason": "no_source"})
            continue
        result: dict[str, Any] = {}
        for source in sources:
            try:
                result = archive_original_url(
                    db,
                    album_id=album_id,
                    image_id=image_id,
                    url=source,
                    platform=str(record.get("platform") or "xhs"),
                )
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "error": str(exc)[:200]}
            if result.get("ok"):
                break
        if result.get("ok"):
            archived += 1
            items.append({"id": image_id, "status": "archived"})
        else:
            failed += 1
            items.append({"id": image_id, "status": "failed", "reason": str(result.get("error") or "")[:200]})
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

def _note_images(raw: Any) -> list[dict[str, str]]:
    data = raw if isinstance(raw, dict) else {}
    if isinstance(data.get("data"), dict):
        items = data["data"].get("items")
        if isinstance(items, list) and items and isinstance(items[0], dict):
            data = items[0]
    elif isinstance(data.get("items"), list) and data["items"] and isinstance(data["items"][0], dict):
        data = data["items"][0]
    images = data.get("image_list") or (data.get("note_card") or {}).get("image_list") or []
    result: list[dict[str, str]] = []
    for image in images:
        if not isinstance(image, dict):
            continue
        url = ""
        for info in image.get("info_list") or []:
            if isinstance(info, dict) and str(info.get("url") or "").strip():
                url = str(info["url"]).strip()
                break
        if not url:
            url = str(image.get("url_default") or image.get("url_pre") or "").strip()
        if not url:
            continue
        result.append({"url": url, "image_id": _xhs_token(url)})
    return result


def _resolve_note_images(db: Session, note: Any) -> list[dict[str, str]]:
    images = _note_images(getattr(note, "raw_json", None))
    if images:
        return images
    if str(getattr(note, "platform", "") or "") != "xhs":
        return []
    from backend.app.services.wechat.mini import _parse_entries, _resolve_parse_cached
    from backend.app.services.wechat.sources import _note_page_url

    page = _note_page_url("xhs", str(getattr(note, "note_id", "") or ""), getattr(note, "raw_json", None))
    if not page:
        return []
    try:
        data = _resolve_parse_cached(db, page)
    except Exception as exc:  # noqa: BLE001
        logger.info("repair resolve failed note={} err={}", getattr(note, "note_id", ""), str(exc)[:120])
        return []
    return [
        {"url": str(entry.get("url") or ""), "image_id": str(entry.get("image_id") or "")}
        for entry in _parse_entries(data, page)
        if entry.get("type") == "image"
    ]


def _album_records(album_id: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    page = 1
    while page <= 60:
        data = stb_public_album(album_id, page=page, page_size=200, extra={"mediaType": "image"})
        images = data.get("images") if isinstance(data, dict) else None
        if not isinstance(images, list) or not images:
            break
        records.extend(record for record in images if isinstance(record, dict))
        if len(images) < 200:
            break
        page += 1
    return records


def _needs_source_repair(record: dict[str, Any]) -> bool:
    origin = str(record.get("originUrl") or "").strip().lower()
    if not origin or "wo58.cn" in origin or "stbfile" in origin:
        return True
    return False


def repair_album_source_meta(db: Session, album_id: str, *, limit: int = 500) -> dict[str, Any]:
    """用本地笔记原始数据修复 STB 的 originUrl 与来源页，解决原图只有缩略图的问题。"""
    limit = max(1, min(int(limit or 500), 5000))
    from sqlalchemy import select

    from backend.app.models.note import Note, NoteAsset
    from backend.app.services.wechat.sources import _note_page_url, set_stb_source_meta

    records = _album_records(album_id)
    by_url = {
        str(record.get("url") or "").strip(): record
        for record in records
        if _needs_source_repair(record) and str(record.get("url") or "").strip()
    }
    if not by_url:
        return {"ok": True, "album_id": album_id, "candidates": 0, "repaired": 0, "skipped": 0, "failed": 0}

    updated = 0
    skipped = 0
    failed = 0
    items: list[dict[str, Any]] = []
    urls = list(by_url)
    for start in range(0, len(urls), 300):
        if updated >= limit:
            break
        chunk = urls[start:start + 300]
        rows = db.execute(
            select(NoteAsset, Note)
            .join(Note, Note.id == NoteAsset.note_id)
            .where(NoteAsset.url.in_(chunk), Note.deleted_at.is_(None))
        ).all()
        image_cache: dict[int, list[dict[str, str]]] = {}
        for asset, note in rows:
            if updated >= limit:
                break
            if asset.asset_type != "image":
                continue
            record = by_url.get(str(asset.url or "").strip())
            if not record:
                skipped += 1
                continue
            images = image_cache.get(note.id)
            if images is None:
                images = _resolve_note_images(db, note)
                image_cache[note.id] = images
            try:
                position = int(asset.sort_order)
            except (TypeError, ValueError):
                position = -1
            if not images or not (0 <= position < len(images)):
                skipped += 1
                continue
            entry = images[position]
            image_id = str(record.get("_id") or "")
            if not image_id or not entry.get("url"):
                skipped += 1
                continue
            page_url = _note_page_url(str(note.platform or ""), str(note.note_id or ""), note.raw_json)
            try:
                set_stb_source_meta(
                    album_id,
                    image_id,
                    {
                        "platform": "xhs",
                        "originUrl": entry["url"],
                        "sourcePageUrl": page_url,
                        "sourcePageTitle": str(note.title or ""),
                        "sourceIndex": position,
                        "sourceImageId": entry.get("image_id") or "",
                        "sourceImageCount": len(images),
                    },
                )
                updated += 1
                items.append({"id": image_id, "status": "repaired"})
            except Exception as exc:  # noqa: BLE001
                failed += 1
                items.append({"id": image_id, "status": "failed", "reason": str(exc)[:200]})
    logger.info(
        "repair source meta album={} candidates={} repaired={} skipped={} failed={}",
        album_id,
        len(by_url),
        updated,
        skipped,
        failed,
    )
    return {
        "ok": True,
        "album_id": album_id,
        "candidates": len(by_url),
        "repaired": updated,
        "skipped": skipped,
        "failed": failed,
        "items": items[:50],
    }

