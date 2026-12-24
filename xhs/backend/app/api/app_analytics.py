from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.core.login_throttle import client_ip_from_request
from backend.app.core.time import SHANGHAI_TZ, shanghai_day_start, shanghai_now, to_shanghai_iso
from backend.app.models import AppEvent
from backend.app.services.web_vitals import SlidingWindowLimiter

router = APIRouter(tags=["app-analytics"])

ALLOWED_APP_IDS = {
    "com.shequn.quicksave": "admin",
    "com.shequn.gallery": "gallery",
}

EVENT_DICTIONARY: dict[str, dict] = {
    "app_launch": {"category": "lifecycle", "label": "启动", "apps": ["admin", "gallery"]},
    "app_foreground": {"category": "lifecycle", "label": "回前台", "apps": ["admin", "gallery"]},
    "app_background": {"category": "lifecycle", "label": "进后台", "apps": ["admin", "gallery"]},
    "screen_view": {"category": "lifecycle", "label": "页面浏览", "apps": ["admin", "gallery"]},
    "login": {"category": "album", "label": "登录", "apps": ["gallery"]},
    "logout": {"category": "album", "label": "登出", "apps": ["gallery"]},
    "album_list_view": {"category": "album", "label": "相册列表浏览", "apps": ["gallery"]},
    "album_open": {"category": "album", "label": "打开相册", "apps": ["gallery"]},
    "image_view": {"category": "album", "label": "查看图片", "apps": ["gallery"]},
    "unlock": {"category": "album", "label": "解锁相册", "apps": ["gallery"]},
    "binding_create": {"category": "admin", "label": "创建绑定", "apps": ["admin"]},
    "binding_update": {"category": "admin", "label": "更新绑定", "apps": ["admin"]},
    "binding_delete": {"category": "admin", "label": "删除绑定", "apps": ["admin"]},
    "review_publish": {"category": "admin", "label": "审核发布", "apps": ["admin"]},
    "album_publish": {"category": "admin", "label": "相册发布", "apps": ["admin"]},
    "draft_publish": {"category": "admin", "label": "草稿发布", "apps": ["admin"]},
}

MAX_BATCH = 100
DEFAULT_RANGE_DAYS = 7
_INGEST_LIMITER = SlidingWindowLimiter(limit=60, window_seconds=60.0)


class EventIn(BaseModel):
    event_name: str = Field(min_length=1, max_length=64)
    occurred_at: Optional[datetime] = None
    props: dict = Field(default_factory=dict)


class IngestPayload(BaseModel):
    app_id: str = Field(min_length=1, max_length=64)
    app_name: str = Field(default="", max_length=128)
    device_id: str = Field(default="", max_length=64)
    person_key: str = Field(default="", max_length=128)
    app_version: str = Field(default="", max_length=32)
    events: list[EventIn] = Field(default_factory=list)


def _day_key(moment: datetime) -> str:
    if moment.tzinfo is not None:
        moment = moment.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return moment.strftime("%Y-%m-%d")


def _category_for(event_name: str) -> tuple[str, int]:
    meta = EVENT_DICTIONARY.get(event_name)
    if not meta:
        return "other", 0
    return str(meta["category"]), 1


def _parse_range(start: Optional[str], end: Optional[str], days: int) -> tuple[datetime, datetime]:
    if start:
        try:
            start_dt = datetime.fromisoformat(start)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="start 格式无效") from exc
        if start_dt.tzinfo is not None:
            start_dt = start_dt.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
        start_dt = shanghai_day_start(start_dt)
    else:
        end_ref = None
        if end:
            try:
                end_ref = datetime.fromisoformat(end)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="end 格式无效") from exc
        start_dt = shanghai_day_start(end_ref) - timedelta(days=max(1, days) - 1)
    if end:
        try:
            end_dt = datetime.fromisoformat(end)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="end 格式无效") from exc
        if end_dt.tzinfo is not None:
            end_dt = end_dt.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
        end_day = shanghai_day_start(end_dt) + timedelta(days=1)
    else:
        end_day = shanghai_day_start() + timedelta(days=1)
    if end_day <= start_dt:
        end_day = start_dt + timedelta(days=1)
    return start_dt, end_day


@router.post("/app-analytics/events")
def ingest_events(payload: IngestPayload, request: Request, db: Session = Depends(get_db)):
    if not _INGEST_LIMITER.allow(client_ip_from_request(request)):
        raise HTTPException(status_code=429, detail="事件上报过于频繁，请稍后再试", headers={"Retry-After": "60"})
    app_id = payload.app_id.strip()
    if app_id not in ALLOWED_APP_IDS:
        raise HTTPException(status_code=400, detail="非法 app_id")
    if not payload.events:
        raise HTTPException(status_code=400, detail="events 不能为空")
    if len(payload.events) > MAX_BATCH:
        raise HTTPException(status_code=400, detail=f"单次最多 {MAX_BATCH} 条")

    now = shanghai_now()
    device_id = (payload.device_id or "").strip()[:64]
    person_key = (payload.person_key or "").strip()[:128]
    app_name = (payload.app_name or ALLOWED_APP_IDS[app_id]).strip()[:128]
    app_version = (payload.app_version or "").strip()[:32]

    rows: list[AppEvent] = []
    for item in payload.events:
        name = (item.event_name or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="event_name 不能为空")
        occurred = item.occurred_at or now
        if occurred.tzinfo is not None:
            occurred = occurred.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
        category, registered = _category_for(name)
        try:
            props_json = json.dumps(item.props or {}, ensure_ascii=False)
        except (TypeError, ValueError):
            props_json = "{}"
        rows.append(
            AppEvent(
                app_id=app_id,
                app_name=app_name,
                event_name=name[:64],
                category=category,
                person_key=person_key,
                device_id=device_id,
                app_version=app_version,
                props=props_json[:8000],
                occurred_at=occurred,
                created_at=now,
                is_registered=registered,
                day_key=_day_key(occurred),
            )
        )

    db.add_all(rows)
    db.commit()
    return {"uploaded": len(rows), "app_id": app_id}


def _scope_filters(app_id: Optional[str], start: datetime, end: datetime):
    conditions = [AppEvent.occurred_at >= start, AppEvent.occurred_at < end]
    if app_id:
        conditions.append(AppEvent.app_id == app_id)
    return conditions


def _person_expr():
    return func.nullif(func.trim(AppEvent.person_key), "")


@router.get("/admin/app-analytics/overview")
def analytics_overview(
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    days: int = Query(DEFAULT_RANGE_DAYS, ge=1, le=90),
    current_user=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    start_dt, end_dt = _parse_range(start, end, days)
    apps = []
    for app_id, label in (("com.shequn.gallery", "用户端 APP"), ("com.shequn.quicksave", "管理端 APP")):
        conds = _scope_filters(app_id, start_dt, end_dt)
        total_events = int(db.scalar(select(func.count()).select_from(AppEvent).where(*conds)) or 0)

        launches = int(
            db.scalar(
                select(func.count())
                .select_from(AppEvent)
                .where(*conds, AppEvent.event_name == "app_launch")
            )
            or 0
        )
        screen_views = int(
            db.scalar(
                select(func.count())
                .select_from(AppEvent)
                .where(*conds, AppEvent.event_name == "screen_view")
            )
            or 0
        )
        logins = int(
            db.scalar(
                select(func.count())
                .select_from(AppEvent)
                .where(*conds, AppEvent.event_name == "login")
            )
            or 0
        )
        unlocks = int(
            db.scalar(
                select(func.count())
                .select_from(AppEvent)
                .where(*conds, AppEvent.event_name == "unlock")
            )
            or 0
        )

        person = _person_expr()
        dau = int(
            db.scalar(
                select(func.count(func.distinct(func.coalesce(person, AppEvent.device_id))))
                .select_from(AppEvent)
                .where(*conds)
            )
            or 0
        )

        today_start = shanghai_day_start()
        first_seen_sub = (
            select(
                func.coalesce(person, AppEvent.device_id).label("pk"),
                func.min(AppEvent.occurred_at).label("first_seen"),
            )
            .where(*conds)
            .group_by(func.coalesce(person, AppEvent.device_id))
            .subquery()
        )
        new_users = int(
            db.scalar(
                select(func.count())
                .select_from(first_seen_sub)
                .where(first_seen_sub.c.first_seen >= today_start)
            )
            or 0
        )
        new_in_range = int(
            db.scalar(
                select(func.count())
                .select_from(first_seen_sub)
                .where(first_seen_sub.c.first_seen >= start_dt)
            )
            or 0
        )

        key_events = {
            "login": logins,
            "unlock": unlocks,
            "album_open": int(
                db.scalar(
                    select(func.count())
                    .select_from(AppEvent)
                    .where(*conds, AppEvent.event_name == "album_open")
                )
                or 0
            ),
            "binding_create": int(
                db.scalar(
                    select(func.count())
                    .select_from(AppEvent)
                    .where(*conds, AppEvent.event_name == "binding_create")
                )
                or 0
            ),
            "review_publish": int(
                db.scalar(
                    select(func.count())
                    .select_from(AppEvent)
                    .where(*conds, AppEvent.event_name == "review_publish")
                )
                or 0
            ),
        }

        apps.append(
            {
                "app_id": app_id,
                "label": label,
                "dau": dau,
                "new_users": new_in_range,
                "new_users_today": new_users,
                "launches": launches,
                "screen_views": screen_views,
                "total_events": total_events,
                "key_events": key_events,
            }
        )

    return {
        "start": start_dt.isoformat(),
        "end": end_dt.isoformat(),
        "days": days,
        "apps": apps,
    }


@router.get("/admin/app-analytics/trend")
def analytics_trend(
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    days: int = Query(DEFAULT_RANGE_DAYS, ge=1, le=90),
    app_id: Optional[str] = Query(None),
    current_user=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if app_id and app_id not in ALLOWED_APP_IDS:
        raise HTTPException(status_code=400, detail="非法 app_id")
    start_dt, end_dt = _parse_range(start, end, days)
    conds = _scope_filters(app_id, start_dt, end_dt)
    person = _person_expr()

    rows = db.execute(
        select(
            AppEvent.day_key,
            AppEvent.event_name,
            func.count().label("cnt"),
            func.count(func.distinct(func.coalesce(person, AppEvent.device_id))).label("users"),
        )
        .where(*conds, AppEvent.day_key.is_not(None))
        .group_by(AppEvent.day_key, AppEvent.event_name)
    ).all()

    day_map: dict[str, dict] = {}
    cursor = shanghai_day_start(start_dt)
    while cursor < end_dt:
        day_map[cursor.strftime("%Y-%m-%d")] = {
            "day": cursor.strftime("%Y-%m-%d"),
            "dau": 0,
            "launches": 0,
            "screen_views": 0,
            "logins": 0,
            "unlocks": 0,
            "album_opens": 0,
            "total": 0,
        }
        cursor += timedelta(days=1)

    for day_key, event_name, cnt, users in rows:
        if day_key not in day_map:
            continue
        bucket = day_map[day_key]
        count = int(cnt or 0)
        bucket["total"] += count
        if event_name == "app_launch":
            bucket["launches"] += count
        elif event_name == "screen_view":
            bucket["screen_views"] += count
        elif event_name == "login":
            bucket["logins"] += count
        elif event_name == "unlock":
            bucket["unlocks"] += count
        elif event_name == "album_open":
            bucket["album_opens"] += count

    # DAU 按日去重
    dau_rows = db.execute(
        select(
            AppEvent.day_key,
            func.count(func.distinct(func.coalesce(person, AppEvent.device_id))),
        )
        .where(*conds, AppEvent.day_key.is_not(None))
        .group_by(AppEvent.day_key)
    ).all()
    for day_key, dau in dau_rows:
        if day_key in day_map:
            day_map[day_key]["dau"] = int(dau or 0)

    return {
        "start": start_dt.isoformat(),
        "end": end_dt.isoformat(),
        "app_id": app_id or "",
        "items": [day_map[key] for key in sorted(day_map.keys())],
    }


@router.get("/admin/app-analytics/events")
def analytics_events(
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    days: int = Query(DEFAULT_RANGE_DAYS, ge=1, le=90),
    app_id: Optional[str] = Query(None),
    event_name: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if app_id and app_id not in ALLOWED_APP_IDS:
        raise HTTPException(status_code=400, detail="非法 app_id")
    start_dt, end_dt = _parse_range(start, end, days)
    conds = _scope_filters(app_id, start_dt, end_dt)
    if event_name:
        conds.append(AppEvent.event_name == event_name)
    if category:
        conds.append(AppEvent.category == category)

    total = int(db.scalar(select(func.count()).select_from(AppEvent).where(*conds)) or 0)
    rows = db.scalars(
        select(AppEvent)
        .where(*conds)
        .order_by(AppEvent.occurred_at.desc(), AppEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = []
    for row in rows:
        meta = EVENT_DICTIONARY.get(row.event_name)
        try:
            props = json.loads(row.props or "{}")
        except json.JSONDecodeError:
            props = {}
        items.append(
            {
                "id": row.id,
                "app_id": row.app_id,
                "app_name": row.app_name,
                "event_name": row.event_name,
                "event_label": (meta or {}).get("label", row.event_name),
                "category": row.category,
                "person_key": row.person_key,
                "device_id": row.device_id,
                "app_version": row.app_version,
                "props": props,
                "is_registered": bool(row.is_registered),
                "occurred_at": to_shanghai_iso(row.occurred_at),
                "created_at": to_shanghai_iso(row.created_at),
            }
        )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
        "start": start_dt.isoformat(),
        "end": end_dt.isoformat(),
    }


@router.get("/admin/app-analytics/dictionary")
def analytics_dictionary(current_user=Depends(get_current_admin)):
    items = [
        {
            "event_name": name,
            "category": meta["category"],
            "label": meta["label"],
            "apps": meta["apps"],
        }
        for name, meta in EVENT_DICTIONARY.items()
    ]
    return {"items": items}
