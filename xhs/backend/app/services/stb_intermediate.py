from __future__ import annotations

import logging
import os
import random
import time
from datetime import timedelta
from typing import Any, Iterable, Optional

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import StbIntermediateImage, StbIntermediateSetting

logger = logging.getLogger(__name__)

PUBLIC_ALBUM_NAME = (os.getenv("STB_PUBLIC_ALBUM_NAME") or "公共分享").strip()
PLAN_DAYS = 7
_ALBUM_CACHE: dict[str, Any] = {"at": 0.0, "items": []}
_ALBUM_CACHE_SECONDS = 300
_LAST_RUN_DAY = ""


class PlanError(ValueError):
    """规划操作业务错误，API 层转 400。"""


def _stb_base() -> str:
    return (os.getenv("STB_BASE_URL") or "").strip().rstrip("/")


def _stb_push_secret() -> str:
    return (os.getenv("STB_PUSH_SECRET") or "").strip()


def _stb_albums(*, force: bool = False) -> list[dict[str, Any]]:
    now = time.time()
    if not force and _ALBUM_CACHE["items"] and now - float(_ALBUM_CACHE["at"] or 0) < _ALBUM_CACHE_SECONDS:
        return list(_ALBUM_CACHE["items"])
    base = _stb_base()
    secret = _stb_push_secret()
    if not base or not secret:
        return list(_ALBUM_CACHE["items"])
    try:
        response = requests.get(
            f"{base}/api/parse/xhs-import/albums",
            params={"secret": secret},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json() if response.content else {}
        items = data.get("albums") if isinstance(data, dict) else []
        items = [item for item in (items or []) if isinstance(item, dict)]
        _ALBUM_CACHE["items"] = items
        _ALBUM_CACHE["at"] = now
        return list(items)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load STB albums failed: %s", exc)
        return list(_ALBUM_CACHE["items"])


def resolve_public_target(*, album_id: str = "", album_name: str = "") -> Optional[dict[str, str]]:
    target_name = (album_name or "").strip()
    target_id = str(album_id or "").strip()
    if target_name == PUBLIC_ALBUM_NAME:
        if target_id:
            return {"id": target_id, "name": target_name}
        for album in _stb_albums():
            if str(album.get("name") or "").strip() == PUBLIC_ALBUM_NAME:
                return {
                    "id": str(album.get("id") or album.get("_id") or ""),
                    "name": PUBLIC_ALBUM_NAME,
                }
        return {"id": "", "name": target_name}
    if target_id:
        for album in _stb_albums():
            if str(album.get("id") or album.get("_id") or "") == target_id:
                if str(album.get("name") or "").strip() == PUBLIC_ALBUM_NAME:
                    return {"id": target_id, "name": PUBLIC_ALBUM_NAME}
                return None
    return None


def _local_media_exists(local_path: str) -> bool:
    if not local_path:
        return False
    from pathlib import Path

    name = Path(local_path).name
    if not name or ".." in name:
        return False
    try:
        from backend.app.core.config import get_settings

        media_dir = Path(get_settings().storage_dir) / "media" / name
    except Exception:
        return False
    return media_dir.is_file()


def _media_ref(item: dict[str, Any]) -> str:
    from backend.app.core.signed_url import sign_media_url

    local_path = str(item.get("local_path") or "").strip()
    if local_path and _local_media_exists(local_path):
        return sign_media_url(local_path)
    source_url = str(item.get("source_url") or "").strip()
    if source_url:
        return source_url
    # 本地文件已丢失且无 source_url 时，仍返回签名地址（可能命中缓存/后续补回）
    if local_path:
        return sign_media_url(local_path)
    return ""


def _absolute_media(ref: str) -> str:
    if not ref:
        return ""
    if ref.startswith(("http://", "https://")):
        return ref
    base = (os.getenv("XHS_MEDIA_BASE") or "").strip().rstrip("/")
    return f"{base}{ref}" if base else ref


def _dedupe_key(item: dict[str, Any]) -> tuple[str, str, str]:
    album_id = str(item.get("album_id") or "")
    asset_id = str(item.get("asset_id") or "")
    note_id = str(item.get("note_id") or "")
    source = str(item.get("source_url") or "").strip()
    local = str(item.get("local_path") or "").strip()
    if asset_id:
        return (album_id, f"asset:{asset_id}")
    if source:
        return (album_id, f"note:{note_id}:{source}")
    return (album_id, f"note:{note_id}:local:{local}")


def mark_notes_pushed(db: Session, *, user_id: Optional[int], note_ids: Iterable[str]) -> int:
    """中间库入队后把对应笔记标为已推 STB，避免「已推STB=否」仍命中。"""
    if user_id is None:
        return 0
    ids = sorted({str(n or "").strip() for n in note_ids if str(n or "").strip()})
    if not ids:
        return 0
    from backend.app.models import Note

    rows = db.scalars(
        select(Note).where(
            Note.user_id == user_id,
            Note.note_id.in_(ids),
            Note.stb_pushed_at.is_(None),
            Note.deleted_at.is_(None),
        )
    ).all()
    now = shanghai_now()
    for note in rows:
        note.stb_pushed_at = now
    if rows:
        db.commit()
    return len(rows)


def queue_items(
    db: Session,
    *,
    user_id: Optional[int],
    items: Iterable[dict[str, Any]],
    album_id: str,
    album_name: str,
) -> int:
    materialized = [dict(raw) for raw in items]
    queued = 0
    seen: set[tuple[str, str, str]] = set()
    for item in materialized:
        item["album_id"] = album_id or item.get("album_id") or ""
        item["album_name"] = album_name or item.get("album_name") or PUBLIC_ALBUM_NAME
        key = _dedupe_key(item)
        if key in seen:
            continue
        seen.add(key)
        asset_id = item.get("asset_id")
        source_url = str(item.get("source_url") or "").strip()
        existing = None
        active_statuses = ("pending", "published", "duplicate")
        if asset_id:
            existing = db.scalar(
                select(StbIntermediateImage.id).where(
                    StbIntermediateImage.status.in_(active_statuses),
                    StbIntermediateImage.album_id == item["album_id"],
                    StbIntermediateImage.asset_id == int(asset_id),
                ).limit(1)
            )
        elif source_url:
            existing = db.scalar(
                select(StbIntermediateImage.id).where(
                    StbIntermediateImage.status.in_(active_statuses),
                    StbIntermediateImage.album_id == item["album_id"],
                    StbIntermediateImage.source_url == source_url,
                ).limit(1)
            )
        else:
            local_path = str(item.get("local_path") or "").strip()
            if local_path:
                existing = db.scalar(
                    select(StbIntermediateImage.id).where(
                        StbIntermediateImage.status.in_(active_statuses),
                        StbIntermediateImage.album_id == item["album_id"],
                        StbIntermediateImage.local_path == local_path,
                    ).limit(1)
                )
        if existing:
            continue
        row = StbIntermediateImage(
            user_id=user_id,
            note_id=str(item.get("note_id") or ""),
            asset_id=int(asset_id) if asset_id else None,
            media_type=str(item.get("media_type") or "image"),
            local_path=str(item.get("local_path") or ""),
            source_url=source_url,
            cover_url=str(item.get("cover_url") or ""),
            note_url=str(item.get("note_url") or ""),
            title=str(item.get("title") or "")[:255],
            content=str(item.get("content") or ""),
            author_name=str(item.get("author_name") or "")[:128],
            tags=item.get("tags") or [],
            album_id=item["album_id"],
            album_name=item["album_name"],
            status="pending",
        )
        db.add(row)
        queued += 1
    if queued:
        db.commit()
    mark_notes_pushed(
        db,
        user_id=user_id,
        note_ids=[str(item.get("note_id") or "") for item in materialized],
    )
    return queued


def push_videos_direct(
    db: Session,
    *,
    user_id: Optional[int],
    items: Iterable[dict[str, Any]],
    album_id: str,
    album_name: str,
) -> dict[str, Any]:
    """视频不入每日 30 张中间库，直接推送到 STB 公共分享相册。

    图片仍走 queue_items 的每日额度；视频在这里按 note 分组后立即推送。
    """
    base = _stb_base()
    secret = _stb_push_secret()
    if not base or not secret:
        return {"ok": False, "error": "STB 推送配置缺失", "created": 0, "skipped": 0, "failed": 0, "notes": 0, "album_id": album_id}

    target_name = (album_name or "").strip() or PUBLIC_ALBUM_NAME
    target_id = str(album_id or "").strip()
    if not target_id:
        target = resolve_public_target(album_name=target_name)
        if target:
            target_id = target.get("id") or ""
    if not target_name:
        target_name = PUBLIC_ALBUM_NAME

    groups: dict[str, list[dict[str, Any]]] = {}
    for raw in items:
        if not isinstance(raw, dict) or str(raw.get("media_type") or "") != "video":
            continue
        note_id = str(raw.get("note_id") or "").strip() or f"video:{_dedupe_key(raw)[2]}"
        groups.setdefault(note_id, []).append(raw)

    created = skipped = failed = error_count = 0
    errors: list[str] = []
    for note_id, rows in groups.items():
        first = rows[0]
        video_urls: list[str] = []
        for row in rows:
            absolute = _absolute_media(_media_ref(row))
            if absolute and absolute not in video_urls:
                video_urls.append(absolute)
        if not video_urls:
            failed += len(rows)
            continue
        note = {
            "note_id": note_id,
            "note_url": str(first.get("note_url") or ""),
            "title": str(first.get("title") or ""),
            "content": str(first.get("content") or ""),
            "author_name": str(first.get("author_name") or ""),
            "tags": first.get("tags") or [],
            "image_urls": [],
            "video_urls": video_urls,
            "cover_url": str(first.get("cover_url") or ""),
        }
        try:
            from backend.app.api.platforms.xhs.crawl import _push_notes_to_stb

            result = _push_notes_to_stb(base, secret, [note], album_name=target_name, album_id=target_id)
        except Exception as exc:  # noqa: BLE001
            failed += len(rows)
            error_count += 1
            errors.append(str(exc)[:300])
            continue
        result = result if isinstance(result, dict) else {}
        created += int(result.get("created") or 0)
        skipped += int(result.get("skipped") or 0)
        failed += int(result.get("failed") or 0)

    if created or skipped:
        mark_notes_pushed(db, user_id=user_id, note_ids=list(groups.keys()))
    return {
        "ok": error_count == 0,
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "notes": len(groups),
        "album_id": target_id,
        "error": errors[0] if errors else "",
    }


def _pending_query(album_id: str = ""):
    stmt = select(StbIntermediateImage).where(StbIntermediateImage.status == "pending")
    if album_id:
        stmt = stmt.where(StbIntermediateImage.album_id == album_id)
    return stmt.order_by(StbIntermediateImage.created_at, StbIntermediateImage.id)


def _due_rows(db: Session, limit: int) -> list[StbIntermediateImage]:
    today = shanghai_now().date().isoformat()
    rows = db.scalars(_pending_query()).all()
    due = [row for row in rows if not row.scheduled_day or row.scheduled_day <= today]
    selected: list[StbIntermediateImage] = []

    def collect(picked: list[StbIntermediateImage]) -> None:
        groups: dict[tuple[str, str], list[StbIntermediateImage]] = {}
        for row in picked:
            groups.setdefault((row.album_id, row.note_id), []).append(row)
        keys = list(groups.keys())
        random.shuffle(keys)
        for key in keys:
            if len(selected) >= limit:
                break
            remaining = limit - len(selected)
            selected.extend(groups[key][:remaining])

    # 当天排期优先，剩余额度再补历史积压，避免当天计划被旧内容挤掉
    collect([row for row in due if row.scheduled_day == today])
    collect([row for row in due if row.scheduled_day != today])
    return selected


def _fresh_ref(db: Session, row: StbIntermediateImage) -> str:
    if row.local_path:
        return _media_ref({"local_path": row.local_path, "source_url": ""})
    if row.asset_id:
        from backend.app.api.notes import _asset_display_url
        from backend.app.models import NoteAsset

        asset = db.get(NoteAsset, row.asset_id)
        if asset is not None and asset.deleted_at is None:
            return _asset_display_url(asset)
    return str(row.source_url or "")


def _publish_group(db: Session, rows: list[StbIntermediateImage], base: str, secret: str) -> dict[str, Any]:
    from backend.app.api.platforms.xhs.crawl import _push_notes_to_stb

    first = rows[0]
    album_id = first.album_id
    album_name = first.album_name or PUBLIC_ALBUM_NAME
    if not album_id:
        target = resolve_public_target(album_name=album_name)
        if target:
            album_id = target.get("id") or ""
    image_urls: list[str] = []
    video_urls: list[str] = []
    for row in rows:
        absolute = _absolute_media(_fresh_ref(db, row))
        if not absolute:
            continue
        bucket = video_urls if row.media_type == "video" else image_urls
        if absolute not in bucket:
            bucket.append(absolute)
    if not image_urls and not video_urls:
        return {"failed": len(rows), "created": 0, "skipped": 0, "album_id": album_id}
    note = {
        "note_id": first.note_id,
        "note_url": first.note_url,
        "title": first.title,
        "content": first.content,
        "author_name": first.author_name,
        "tags": first.tags or [],
        "image_urls": image_urls,
        "video_urls": video_urls,
        "cover_url": first.cover_url,
    }
    try:
        result = _push_notes_to_stb(base, secret, [note], album_name=album_name, album_id=album_id)
    except Exception as exc:  # noqa: BLE001
        return {"failed": len(rows), "created": 0, "skipped": 0, "album_id": album_id, "error": str(exc)[:500]}
    result = result if isinstance(result, dict) else {}
    result["album_id"] = str(result.get("album_id") or album_id)
    return result


def publish_due(db: Session, *, limit: Optional[int] = None) -> dict[str, Any]:
    if limit is None:
        limit = int(get_settings(db).get("batch_size") or 30)
    base = _stb_base()
    secret = _stb_push_secret()
    if not base or not secret:
        return {"ok": False, "error": "STB 推送配置缺失", "published": 0, "failed": 0}
    target = max(1, int(limit or 30))
    published = 0
    failed = 0
    duplicate_count = 0
    notes = 0
    selected = 0
    errors: list[str] = []
    # 撞到已存在的同图会消耗本轮名额，继续往后取，直到真正补满 target 或池子取空
    for _round in range(6):
        need = target - published
        if need <= 0:
            break
        rows = _due_rows(db, need)
        if not rows:
            break
        selected += len(rows)
        notes += len(rows)
        # 单张推送：STB 的 created/skipped 才能精确对应到具体这一行，
        # 避免整组被部分跳过时把重复图也记成已补入。
        for row in rows:
            result = _publish_group(db, [row], base, secret)
            group_failed = int(result.get("failed") or 0)
            created = int(result.get("created") or 0)
            skipped = int(result.get("skipped") or 0)
            if group_failed == 0 and created == 0 and skipped > 0:
                # 被 STB 以同图/同链接跳过：这张早已在相册中，
                # 不能记为已补入，否则会静默吃掉当天额度并导致草稿无图。
                row.status = "duplicate"
                row.attempts = int(row.attempts or 0) + 1
                row.last_error = "STB 已存在同图，跳过"
                duplicate_count += 1
            elif group_failed == 0 and (created + skipped) > 0:
                row.status = "published"
                row.published_at = shanghai_now()
                row.attempts = int(row.attempts or 0) + 1
                row.last_error = ""
                row.stb_image_id = str(result.get("image_id") or "")
                published += 1
            else:
                error = str(result.get("error") or "")
                if not error and group_failed == 0:
                    error = "STB 未接收图片"
                row.status = "failed"
                row.attempts = int(row.attempts or 0) + 1
                row.last_error = error[:500]
                failed += 1
                if error:
                    errors.append(error)
        db.commit()
    return {
        "ok": not errors,
        "published": published,
        "failed": failed,
        "duplicate": duplicate_count,
        "notes": notes,
        "selected": selected,
        "errors": errors[:5],
    }


def _display_url(row: StbIntermediateImage) -> str:
    return _media_ref({"local_path": row.local_path, "source_url": row.source_url})


def serialize(row: StbIntermediateImage, *, absolute: bool = False) -> dict[str, Any]:
    url = _display_url(row)
    if absolute and url.startswith("/"):
        public_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
        if public_base:
            url = f"{public_base}{url}"
    return {
        "id": row.id,
        "note_id": row.note_id,
        "asset_id": row.asset_id,
        "media_type": row.media_type or "image",
        "url": url,
        "thumb": url,
        "cover_url": row.cover_url,
        "note_url": row.note_url,
        "title": row.title,
        "content": row.content,
        "author_name": row.author_name,
        "album_id": row.album_id,
        "album_name": row.album_name,
        "status": row.status,
        "scheduled_day": row.scheduled_day,
        "attempts": int(row.attempts or 0),
        "last_error": row.last_error,
        "published_at": row.published_at.isoformat() if row.published_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_items(db: Session, *, status: str = "", page: int = 1, limit: int = 20) -> dict[str, Any]:
    from sqlalchemy import func

    stmt = select(StbIntermediateImage)
    count_stmt = select(func.count(StbIntermediateImage.id))
    if status:
        stmt = stmt.where(StbIntermediateImage.status == status)
        count_stmt = count_stmt.where(StbIntermediateImage.status == status)
    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(StbIntermediateImage.created_at.desc(), StbIntermediateImage.id.desc())
        .offset((max(1, page) - 1) * max(1, limit))
        .limit(max(1, limit))
    ).all()
    return {"total": total, "items": [serialize(row) for row in rows]}


def delete_items(db: Session, ids: list[int]) -> int:
    if not ids:
        return 0
    rows = db.scalars(
        select(StbIntermediateImage).where(StbIntermediateImage.id.in_(ids))
    ).all()
    count = 0
    for row in rows:
        db.delete(row)
        count += 1
    db.commit()
    return count


def delete_pending(db: Session, *, album_id: str, ids: list[int]) -> int:
    if not ids:
        return 0
    rows = db.scalars(
        select(StbIntermediateImage).where(
            StbIntermediateImage.id.in_(ids),
            StbIntermediateImage.album_id == album_id,
            StbIntermediateImage.status == "pending",
        )
    ).all()
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)


def retry_items(db: Session, ids: list[int]) -> int:
    if not ids:
        return 0
    rows = db.scalars(
        select(StbIntermediateImage).where(
            StbIntermediateImage.id.in_(ids),
            StbIntermediateImage.status == "failed",
        )
    ).all()
    for row in rows:
        row.status = "pending"
        row.last_error = ""
    db.commit()
    return len(rows)


def update_schedule(db: Session, *, album_id: str, ids: list[int], day: str) -> int:
    if not ids:
        return 0
    rows = db.scalars(
        select(StbIntermediateImage).where(
            StbIntermediateImage.id.in_(ids),
            StbIntermediateImage.album_id == album_id,
            StbIntermediateImage.status == "pending",
        )
    ).all()
    value = str(day or "").strip() or None
    for row in rows:
        row.scheduled_day = value
    db.commit()
    return len(rows)


def pending_for_album(db: Session, album_id: str, *, limit: int = 60) -> list[StbIntermediateImage]:
    return list(
        db.scalars(
            _pending_query(album_id).limit(max(1, limit))
        ).all()
    )


def plan_window_days(*, today: Optional[Any] = None) -> list[str]:
    base = today or shanghai_now().date()
    return [(base + timedelta(days=i)).isoformat() for i in range(PLAN_DAYS)]


def _day_label(day: str, today: str) -> str:
    if day == today:
        return "今天"
    try:
        from datetime import date as date_cls

        d = date_cls.fromisoformat(day)
        t = date_cls.fromisoformat(today)
        delta = (d - t).days
        if delta == 1:
            return "明天"
        if delta == 2:
            return "后天"
        return f"{d.month}月{d.day}日"
    except ValueError:
        return day


def _unscheduled_pool(db: Session) -> list[StbIntermediateImage]:
    return list(
        db.scalars(
            select(StbIntermediateImage)
            .where(
                StbIntermediateImage.status == "pending",
                StbIntermediateImage.scheduled_day.is_(None),
            )
            .order_by(StbIntermediateImage.created_at, StbIntermediateImage.id)
        ).all()
    )


def plan_view(db: Session) -> dict[str, Any]:
    today = shanghai_now().date().isoformat()
    days = plan_window_days(today=shanghai_now().date())
    window = set(days)
    rows = db.scalars(
        select(StbIntermediateImage)
        .where(
            StbIntermediateImage.status == "pending",
            StbIntermediateImage.scheduled_day.in_(days),
        )
        .order_by(
            StbIntermediateImage.scheduled_day,
            StbIntermediateImage.created_at,
            StbIntermediateImage.id,
        )
    ).all()
    grouped: dict[str, list[StbIntermediateImage]] = {day: [] for day in days}
    for row in rows:
        day = str(row.scheduled_day or "")
        if day in window:
            grouped[day].append(row)
    pool = _unscheduled_pool(db)
    settings = get_settings(db)
    return {
        "today": today,
        "days": [
            {
                "day": day,
                "label": _day_label(day, today),
                "count": len(grouped[day]),
                "items": [serialize(row) for row in grouped[day]],
            }
            for day in days
        ],
        "unscheduled_count": len(pool),
        "batch_size": int(settings["batch_size"]),
        "auto_plan_enabled": bool(int(settings.get("auto_plan_enabled") or 0)),
    }


def auto_plan(
    db: Session,
    *,
    batch_size: Optional[int] = None,
) -> dict[str, Any]:
    """未排期 pending → 写入未来 7 天 scheduled_day；同 note 成组、从早到晚填 batch_size。"""
    settings = get_settings(db)
    target = int(batch_size if batch_size is not None else settings["batch_size"] or 30)
    target = max(1, min(target, 200))
    today = shanghai_now().date()
    days = plan_window_days(today=today)
    day_list = days

    # 逾期未推完的计划回到未排期池，避免旧日期积压长期占用每日 30 条额度
    overdue_rows = db.scalars(
        select(StbIntermediateImage).where(
            StbIntermediateImage.status == "pending",
            StbIntermediateImage.scheduled_day.is_not(None),
            StbIntermediateImage.scheduled_day < today.isoformat(),
        )
    ).all()
    reset_overdue = 0
    for row in overdue_rows:
        row.scheduled_day = None
        reset_overdue += 1

    existing_rows = db.scalars(
        select(StbIntermediateImage).where(
            StbIntermediateImage.status == "pending",
            StbIntermediateImage.scheduled_day.in_(day_list),
        )
    ).all()
    counts = {day: 0 for day in day_list}
    for row in existing_rows:
        day = str(row.scheduled_day or "")
        if day in counts:
            counts[day] += 1

    pool = _unscheduled_pool(db)
    skipped = 0
    assigned = 0
    failed = 0
    if not pool:
        if reset_overdue:
            db.commit()
        return {
            "assigned": 0,
            "skipped": 0,
            "failed": 0,
            "batch_size": target,
            "reset_overdue": reset_overdue,
            "days": [{"day": day, "count": counts[day]} for day in day_list],
        }

    groups: dict[tuple[str, str], list[StbIntermediateImage]] = {}
    for row in pool:
        groups.setdefault((row.album_id, row.note_id), []).append(row)
    group_keys = list(groups.keys())

    for day in day_list:
        remaining = target - counts[day]
        if remaining <= 0:
            continue
        while remaining > 0 and group_keys:
            key = group_keys[0]
            group = groups[key]
            if not group:
                group_keys.pop(0)
                continue
            take = min(remaining, len(group))
            taken = group[:take]
            groups[key] = group[take:]
            if not groups[key]:
                group_keys.pop(0)
            for row in taken:
                try:
                    row.scheduled_day = day
                    assigned += 1
                    remaining -= 1
                    counts[day] += 1
                except Exception:  # noqa: BLE001
                    failed += 1
                    skipped += 1
        if remaining > 0:
            # 池空
            break

    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("auto_plan commit failed: %s", exc)
        return {
            "assigned": 0,
            "skipped": len(pool),
            "failed": len(pool),
            "batch_size": target,
            "reset_overdue": reset_overdue,
            "days": [{"day": day, "count": counts[day]} for day in day_list],
            "error": str(exc)[:500],
        }

    return {
        "assigned": assigned,
        "skipped": skipped,
        "failed": failed,
        "batch_size": target,
        "reset_overdue": reset_overdue,
        "days": [{"day": day, "count": counts[day]} for day in day_list],
    }


def _load_pending_plan_item(db: Session, item_id: int) -> StbIntermediateImage:
    row = db.get(StbIntermediateImage, item_id)
    if row is None or row.status != "pending":
        raise PlanError("条目不存在或不可调整")
    return row


def _assert_in_window(day: str) -> str:
    value = str(day or "").strip()
    if not value:
        raise PlanError("请选择规划日期")
    days = plan_window_days(today=shanghai_now().date())
    if value not in days:
        raise PlanError("请选择今天起 7 天内的日期")
    return value


def swap_item(db: Session, *, item_id: int, replacement_id: int) -> dict[str, Any]:
    if int(item_id) == int(replacement_id):
        raise PlanError("不能与自身更换")
    item = _load_pending_plan_item(db, item_id)
    _assert_in_window(str(item.scheduled_day or ""))
    replacement = db.get(StbIntermediateImage, int(replacement_id))
    if replacement is None or replacement.status != "pending":
        raise PlanError("替换条目不存在或不是待补入")
    if replacement.scheduled_day:
        raise PlanError("请选择未排期的待补入图片")
    day = str(item.scheduled_day)
    try:
        replacement.scheduled_day = day
        item.scheduled_day = None
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise PlanError(f"更换失败：{exc}") from exc
    return {
        "ok": True,
        "item_id": item.id,
        "replacement_id": replacement.id,
        "day": day,
        "affected_days": [day],
    }


def reschedule_item(db: Session, *, item_id: int, day: str) -> dict[str, Any]:
    item = _load_pending_plan_item(db, item_id)
    target = _assert_in_window(day)
    old = str(item.scheduled_day or "") or None
    try:
        item.scheduled_day = target
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise PlanError(f"改期失败：{exc}") from exc
    affected = [target]
    if old and old != target:
        affected.append(old)
    return {"ok": True, "item_id": item.id, "day": target, "affected_days": affected}


def unschedule_item(db: Session, *, item_id: int) -> dict[str, Any]:
    item = _load_pending_plan_item(db, item_id)
    old = str(item.scheduled_day or "") or None
    try:
        item.scheduled_day = None
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise PlanError(f"移出失败：{exc}") from exc
    return {
        "ok": True,
        "item_id": item.id,
        "affected_days": [old] if old else [],
    }


def list_unscheduled_pool(
    db: Session,
    *,
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    from sqlalchemy import func

    stmt = select(StbIntermediateImage).where(
        StbIntermediateImage.status == "pending",
        StbIntermediateImage.scheduled_day.is_(None),
    )
    count_stmt = select(func.count(StbIntermediateImage.id)).where(
        StbIntermediateImage.status == "pending",
        StbIntermediateImage.scheduled_day.is_(None),
    )
    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(StbIntermediateImage.created_at, StbIntermediateImage.id)
        .offset((max(1, page) - 1) * max(1, limit))
        .limit(max(1, min(limit, 100)))
    ).all()
    return {"total": total, "items": [serialize(row) for row in rows]}


def get_settings(db: Session) -> dict[str, Any]:
    row = db.get(StbIntermediateSetting, 1)
    if row is None:
        row = StbIntermediateSetting(
            id=1,
            publish_hour=3,
            publish_minute=0,
            batch_size=30,
            auto_plan_enabled=1,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    auto_plan_enabled = getattr(row, "auto_plan_enabled", 1)
    if auto_plan_enabled is None:
        auto_plan_enabled = 1
    return {
        "publish_hour": int(row.publish_hour if row.publish_hour is not None else 3),
        "publish_minute": int(row.publish_minute if row.publish_minute is not None else 0),
        "batch_size": int(row.batch_size if row.batch_size is not None else 30),
        "auto_plan_enabled": int(auto_plan_enabled or 0),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_settings(
    db: Session,
    *,
    publish_hour: int,
    publish_minute: int,
    batch_size: int,
    auto_plan_enabled: Optional[int] = None,
) -> dict[str, Any]:
    row = db.get(StbIntermediateSetting, 1)
    if row is None:
        row = StbIntermediateSetting(id=1)
        db.add(row)
    row.publish_hour = max(0, min(23, int(publish_hour)))
    row.publish_minute = max(0, min(59, int(publish_minute)))
    row.batch_size = max(1, min(200, int(batch_size)))
    if auto_plan_enabled is not None:
        row.auto_plan_enabled = 1 if int(auto_plan_enabled) else 0
    elif getattr(row, "auto_plan_enabled", None) is None:
        row.auto_plan_enabled = 1
    db.commit()
    db.refresh(row)
    return get_settings(db)


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")

    def _job() -> None:
        global _LAST_RUN_DAY
        db = SessionLocal()
        try:
            config = get_settings(db)
            now = shanghai_now()
            if now.hour != int(config["publish_hour"]) or now.minute != int(config["publish_minute"]):
                return
            day_key = now.strftime("%Y-%m-%d")
            if _LAST_RUN_DAY == day_key:
                return
            _LAST_RUN_DAY = day_key
            if int(config.get("auto_plan_enabled") or 0):
                try:
                    plan_result = auto_plan(db)
                    logger.info("STB intermediate auto plan before publish: %s", plan_result)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("STB intermediate auto plan failed: %s", exc)
                    db.rollback()
            result = publish_due(db, limit=int(config["batch_size"]))
            logger.info(
                "STB intermediate daily publish (%02d:%02d, %s): %s",
                config["publish_hour"],
                config["publish_minute"],
                config["batch_size"],
                result,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("STB intermediate daily publish failed: %s", exc)
        finally:
            db.close()

    scheduler.add_job(
        _job,
        "interval",
        seconds=30,
        id="stb_intermediate_daily",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    return scheduler


def shutdown_scheduler(scheduler: Optional[BackgroundScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
