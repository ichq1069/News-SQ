from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now, shanghai_range, to_shanghai_iso
from backend.app.models import (
    DownloadJob,
    Note,
    NoteAsset,
    Task,
    UnifiedUser,
    UnifiedUserLink,
    WechatAlbumLink,
    WechatAlbumLinkEvent,
    WechatDraft,
    WechatMessage,
    WechatMiniAd,
    WechatMiniNonce,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatPublishRecord,
    WechatQrcodeEvent,
    WechatSubscribeConsent,
    WechatSubscriber,
)
from backend.app.services.unified import stb as stb_client
from backend.app.services.unified.links import SOURCE_MINI

CACHE_TTL_SECONDS = 60
SUPPORTED_DAYS = (7, 30)
COLLECT_TASK_TYPES = ("crawl", "monitoring_crawl")

_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()


def reset_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _count(db: Session, model: Any, *conditions: Any) -> int:
    statement = select(func.count()).select_from(model)
    if conditions:
        statement = statement.where(*conditions)
    return int(db.scalar(statement) or 0)


def _count_between(db: Session, model: Any, column: Any, start: datetime, end: datetime, *conditions: Any) -> int:
    return _count(db, model, column >= start, column < end, *conditions)


def _daily_counts(
    db: Session,
    model: Any,
    column: Any,
    start: datetime,
    end: datetime,
    *conditions: Any,
) -> dict[str, int]:
    statement = (
        select(func.date(column), func.count())
        .select_from(model)
        .where(column >= start, column < end, *conditions)
        .group_by(func.date(column))
    )
    result: dict[str, int] = {}
    for day, value in db.execute(statement).all():
        key = str(day)[:10]
        if key:
            result[key] = int(value or 0)
    return result


def _sum_between(
    db: Session,
    model: Any,
    value_column: Any,
    time_column: Any,
    start: datetime,
    end: datetime,
    *conditions: Any,
) -> int:
    statement = (
        select(func.coalesce(func.sum(value_column), 0))
        .select_from(model)
        .where(time_column >= start, time_column < end, *conditions)
    )
    return int(db.scalar(statement) or 0)


def _day_keys(start: datetime, days: int) -> list[str]:
    return [(start + timedelta(days=index)).strftime("%Y-%m-%d") for index in range(days)]


def _dual_channel_count(db: Session) -> int:
    rows = db.execute(
        select(UnifiedUserLink.unified_id, UnifiedUserLink.source, UnifiedUserLink.meta)
        .join(UnifiedUser, UnifiedUser.id == UnifiedUserLink.unified_id)
        .where(UnifiedUser.status == "active")
    ).all()
    channels: dict[int, set[str]] = {}
    for unified_id, source, meta in rows:
        bucket = channels.setdefault(int(unified_id), set())
        bucket.add("mini" if source == SOURCE_MINI else "official")
        for channel in (meta or {}).get("channels") or []:
            if channel in ("mini", "official"):
                bucket.add(channel)
    return sum(1 for items in channels.values() if {"mini", "official"} <= items)


def _stb_stats(days: int) -> dict[str, Any]:
    try:
        return stb_client.stats(days)
    except stb_client.StbUnavailable as exc:
        return {"available": False, "error": str(exc)}
    except Exception as exc:  # 兜底，STB 异常不能影响其余分区
        return {"available": False, "error": f"STB 统计失败: {exc.__class__.__name__}"}


def _build(db: Session, days: int) -> dict[str, Any]:
    now = shanghai_now()
    start, range_end = shanghai_range(days, now=now)
    end = min(now, range_end)
    if end <= start:
        end = start

    audience = {
        "unified": _count(db, UnifiedUser, UnifiedUser.status == "active"),
        "new": _count_between(db, UnifiedUser, UnifiedUser.created_at, start, end),
        "official_fans": _count(
            db,
            WechatSubscriber,
            WechatSubscriber.channel == "official",
            WechatSubscriber.subscribed.is_(True),
        ),
        "mini_users": _count(db, WechatMiniUser),
        "dual_channel": _dual_channel_count(db),
        "messages": _count_between(db, WechatMessage, WechatMessage.created_at, start, end),
        "scans": _count_between(
            db, WechatQrcodeEvent, WechatQrcodeEvent.created_at, start, end, WechatQrcodeEvent.event_type == "scan"
        ),
        "follows": _count_between(
            db,
            WechatQrcodeEvent,
            WechatQrcodeEvent.created_at,
            start,
            end,
            WechatQrcodeEvent.event_type == "subscribe",
        ),
        "unlocks": _count_between(db, WechatMiniUnlock, WechatMiniUnlock.created_at, start, end),
        "consents": _count_between(
            db,
            WechatSubscribeConsent,
            WechatSubscribeConsent.created_at,
            start,
            end,
            WechatSubscribeConsent.status == "accept",
        ),
        "album_opens": _sum_between(
            db,
            WechatAlbumLink,
            WechatAlbumLink.open_count,
            WechatAlbumLink.last_open_at,
            start,
            end,
        ),
        "drafts": _count_between(db, WechatDraft, WechatDraft.created_at, start, end),
        "publishes": _count_between(db, WechatPublishRecord, WechatPublishRecord.created_at, start, end),
    }

    sq = {
        "notes": _count_between(db, Note, Note.created_at, start, end, Note.deleted_at.is_(None)),
        "image_assets": _count(db, NoteAsset, NoteAsset.asset_type == "image", NoteAsset.deleted_at.is_(None)),
        "video_assets": _count(db, NoteAsset, NoteAsset.asset_type == "video", NoteAsset.deleted_at.is_(None)),
        "collect_tasks": _count_between(
            db, Task, Task.created_at, start, end, Task.task_type.in_(COLLECT_TASK_TYPES)
        ),
        "downloads_done": _count_between(
            db,
            DownloadJob,
            DownloadJob.finished_at,
            start,
            end,
            DownloadJob.status.in_(("done", "partial")),
        ),
        "downloads_failed": _count_between(
            db, DownloadJob, DownloadJob.finished_at, start, end, DownloadJob.status == "failed"
        ),
    }

    stb = _stb_stats(days)

    ad_exposures = _count_between(db, WechatMiniNonce, WechatMiniNonce.created_at, start, end)
    ad_clicks = _count_between(
        db,
        WechatMiniNonce,
        WechatMiniNonce.clicked_at,
        start,
        end,
        WechatMiniNonce.clicked_at.is_not(None),
    )
    ad = {
        "exposures": ad_exposures,
        "clicks": ad_clicks,
        "ctr": round(ad_clicks / ad_exposures * 100, 1) if ad_exposures else 0.0,
        "unlocks": audience["unlocks"],
        "units": _count(db, WechatMiniAd, WechatMiniAd.enabled.is_(True)),
        "rewarded_units": _count(
            db, WechatMiniAd, WechatMiniAd.enabled.is_(True), WechatMiniAd.kind == "rewarded"
        ),
    }

    messages = _daily_counts(db, WechatMessage, WechatMessage.created_at, start, end)
    scans = _daily_counts(
        db, WechatQrcodeEvent, WechatQrcodeEvent.created_at, start, end, WechatQrcodeEvent.event_type == "scan"
    )
    unlocks = _daily_counts(db, WechatMiniUnlock, WechatMiniUnlock.created_at, start, end)
    ad_clicks_by_day = _daily_counts(
        db,
        WechatMiniNonce,
        WechatMiniNonce.clicked_at,
        start,
        end,
        WechatMiniNonce.clicked_at.is_not(None),
    )
    ad_exposures_by_day = _daily_counts(db, WechatMiniNonce, WechatMiniNonce.created_at, start, end)
    album_opens_by_day = _daily_counts(
        db,
        WechatAlbumLinkEvent,
        WechatAlbumLinkEvent.created_at,
        start,
        end,
        WechatAlbumLinkEvent.event_type == "open",
    )
    notes = _daily_counts(db, Note, Note.created_at, start, end, Note.deleted_at.is_(None))
    stb_uploads = {
        str(item.get("day"))[:10]: int(item.get("images") or 0)
        for item in stb.get("daily") or []
        if item.get("day")
    }

    daily = [
        {
            "day": day,
            "messages": messages.get(day, 0),
            "ad_exposures": ad_exposures_by_day.get(day, 0),
            "ad_clicks": ad_clicks_by_day.get(day, 0),
            "scans": scans.get(day, 0),
            "unlocks": unlocks.get(day, 0),
            "album_opens": album_opens_by_day.get(day, 0),
            "sq_notes": notes.get(day, 0),
            "stb_uploads": stb_uploads.get(day, 0),
        }
        for day in _day_keys(start, days)
    ]

    return {
        "range": {
            "start": to_shanghai_iso(start),
            "end": to_shanghai_iso(end),
            "days": days,
            "timezone": "Asia/Shanghai",
        },
        "audience": audience,
        "sq": sq,
        "stb": stb,
        "ad": ad,
        "daily": daily,
    }


def overview(db: Session, days: int = 7, refresh: bool = False) -> dict[str, Any]:
    days = days if days in SUPPORTED_DAYS else 7
    if not refresh:
        with _CACHE_LOCK:
            cached = _CACHE.get(days)
            if cached is not None and cached[0] > time.monotonic():
                return cached[1]
    payload = _build(db, days)
    with _CACHE_LOCK:
        _CACHE[days] = (time.monotonic() + CACHE_TTL_SECONDS, payload)
    return payload
