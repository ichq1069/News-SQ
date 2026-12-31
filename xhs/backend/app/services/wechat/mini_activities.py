from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatMiniActivity

EFFECT_LABELS = {"ad_free": "免广告查看"}
PUBLIC_ALBUM_NAME = "公共分享"


def _parse_dt(value: Any, fallback: Optional[datetime] = None) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    text = str(value or "").strip().replace("T", " ").replace("/", "-")
    if text:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(text[:19], fmt)
            except ValueError:
                continue
    return fallback or shanghai_now()


def _normalize_album_ids(value: Any) -> list[str]:
    out: list[str] = []
    for raw in value or []:
        item = str(raw or "").strip()
        if item and item not in out:
            out.append(item)
    return out


def _normalize_names(value: Any) -> list[str]:
    out: list[str] = []
    for raw in value or []:
        item = str(raw or "").strip()
        if item and item not in out:
            out.append(item[:64])
    return out


def activity_status(row: WechatMiniActivity, now: Optional[datetime] = None) -> str:
    now = now or shanghai_now()
    if not row.enabled:
        return "disabled"
    if row.start_at and now < row.start_at:
        return "pending"
    if row.end_at and now > row.end_at:
        return "ended"
    return "active"


def activity_payload(row: WechatMiniActivity, now: Optional[datetime] = None) -> dict[str, Any]:
    status = activity_status(row, now)
    return {
        "id": row.id,
        "name": row.name or "",
        "description": row.description or "",
        "effect": row.effect or "ad_free",
        "effect_label": EFFECT_LABELS.get(row.effect or "ad_free", row.effect or ""),
        "album_ids": list(row.album_ids or []),
        "album_names": list(row.album_names or []),
        "banner_text": row.banner_text or "",
        "start_at": row.start_at.isoformat() if row.start_at else None,
        "end_at": row.end_at.isoformat() if row.end_at else None,
        "enabled": bool(row.enabled),
        "status": status,
        "active": status == "active",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def public_payload(row: WechatMiniActivity) -> dict[str, Any]:
    """小程序端展示用的精简活动信息。"""
    return {
        "id": row.id,
        "name": row.name or "",
        "description": row.description or "",
        "banner_text": row.banner_text or "",
        "effect": row.effect or "ad_free",
        "start_at": row.start_at.isoformat() if row.start_at else None,
        "end_at": row.end_at.isoformat() if row.end_at else None,
    }


def list_activities(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(WechatMiniActivity).order_by(WechatMiniActivity.id.desc())).all()
    return [activity_payload(row) for row in rows]


def create_activity(db: Session, payload: dict[str, Any], *, user_id: Optional[int] = None) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()[:64]
    if not name:
        raise ValueError("请填写活动名称")
    start_at = _parse_dt(payload.get("start_at"))
    end_at = _parse_dt(payload.get("end_at"), fallback=start_at)
    if end_at <= start_at:
        raise ValueError("结束时间必须晚于开始时间")
    effect = str(payload.get("effect") or "ad_free").strip()[:16] or "ad_free"
    if effect not in EFFECT_LABELS:
        raise ValueError("不支持的活动权益")
    row = WechatMiniActivity(
        name=name,
        description=str(payload.get("description") or "").strip()[:2000],
        effect=effect,
        album_ids=_normalize_album_ids(payload.get("album_ids")),
        album_names=_normalize_names(payload.get("album_names")),
        banner_text=str(payload.get("banner_text") or "").strip()[:128],
        start_at=start_at,
        end_at=end_at,
        enabled=bool(payload.get("enabled", True)),
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return activity_payload(row)


def update_activity(db: Session, activity_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.get(WechatMiniActivity, int(activity_id or 0))
    if row is None:
        raise ValueError("活动不存在")
    if "name" in payload:
        name = str(payload.get("name") or "").strip()[:64]
        if not name:
            raise ValueError("请填写活动名称")
        row.name = name
    if "description" in payload:
        row.description = str(payload.get("description") or "").strip()[:2000]
    if "effect" in payload:
        effect = str(payload.get("effect") or "ad_free").strip()[:16] or "ad_free"
        if effect not in EFFECT_LABELS:
            raise ValueError("不支持的活动权益")
        row.effect = effect
    if "album_ids" in payload:
        row.album_ids = _normalize_album_ids(payload.get("album_ids"))
    if "album_names" in payload:
        row.album_names = _normalize_names(payload.get("album_names"))
    if "banner_text" in payload:
        row.banner_text = str(payload.get("banner_text") or "").strip()[:128]
    if "start_at" in payload:
        row.start_at = _parse_dt(payload.get("start_at"), fallback=row.start_at)
    if "end_at" in payload:
        row.end_at = _parse_dt(payload.get("end_at"), fallback=row.end_at)
    if row.start_at and row.end_at and row.end_at <= row.start_at:
        raise ValueError("结束时间必须晚于开始时间")
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
    db.commit()
    db.refresh(row)
    return activity_payload(row)


def toggle_activity(db: Session, activity_id: int, enabled: Optional[bool] = None) -> dict[str, Any]:
    row = db.get(WechatMiniActivity, int(activity_id or 0))
    if row is None:
        raise ValueError("活动不存在")
    row.enabled = (not bool(row.enabled)) if enabled is None else bool(enabled)
    db.commit()
    db.refresh(row)
    return activity_payload(row)


def delete_activity(db: Session, activity_id: int) -> bool:
    row = db.get(WechatMiniActivity, int(activity_id or 0))
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def _covers_binding(row: WechatMiniActivity, binding: Any) -> bool:
    album_id = str(getattr(binding, "album_id", "") or "")
    album_name = str(getattr(binding, "album_name", "") or "")
    ids = [str(x) for x in (row.album_ids or []) if str(x)]
    if ids:
        if album_id and album_id in ids:
            return True
        names = [str(x) for x in (row.album_names or []) if str(x)]
        return bool(album_name and album_name in names)
    # 未指定相册时默认覆盖公共分享相册
    return album_name == PUBLIC_ALBUM_NAME


def active_for_binding(db: Session, binding: Any, *, now: Optional[datetime] = None) -> Optional[WechatMiniActivity]:
    now = now or shanghai_now()
    rows = db.scalars(
        select(WechatMiniActivity)
        .where(
            WechatMiniActivity.enabled.is_(True),
            WechatMiniActivity.effect == "ad_free",
            WechatMiniActivity.start_at <= now,
            WechatMiniActivity.end_at >= now,
        )
        .order_by(WechatMiniActivity.id.desc())
    ).all()
    for row in rows:
        if _covers_binding(row, binding):
            return row
    return None
