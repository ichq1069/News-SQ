from __future__ import annotations

import os
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatMiniAd, WechatMiniAdView
from backend.app.services.wechat.errors import WechatError

KINDS = ("rewarded", "banner", "grid", "video")
KIND_LABELS = {
    "rewarded": "激励视频",
    "banner": "Banner",
    "grid": "格子广告",
    "video": "视频贴片",
}


def _env_units() -> list[str]:
    values: list[str] = []
    for name in ("WECHAT_MINI_AD_UNIT_IDS", "WECHAT_MINI_AD_UNIT_ID"):
        for part in (os.getenv(name) or "").split(","):
            value = part.strip()
            if value and value not in values:
                values.append(value)
    return values


def ensure_seed(db: Session) -> None:
    try:
        count = db.scalar(select(func.count()).select_from(WechatMiniAd)) or 0
    except Exception:
        return
    if count:
        return
    units = _env_units()
    if not units:
        return
    for index, unit in enumerate(units):
        db.add(
            WechatMiniAd(
                name=f"环境变量广告位 {index + 1}",
                kind="rewarded",
                ad_unit_id=unit,
                weight=100 - index,
                enabled=True,
                remark="由 WECHAT_MINI_AD_UNIT_ID(S) 自动导入",
            )
        )
    try:
        db.commit()
    except Exception:
        db.rollback()


def _detail(row: WechatMiniAd) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "kind": row.kind,
        "kind_label": KIND_LABELS.get(row.kind, row.kind),
        "ad_unit_id": row.ad_unit_id,
        "weight": row.weight,
        "enabled": bool(row.enabled),
        "remark": row.remark,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_ads(db: Session, *, kind: str = "") -> list[dict[str, Any]]:
    ensure_seed(db)
    statement = select(WechatMiniAd)
    if kind:
        statement = statement.where(WechatMiniAd.kind == kind)
    rows = db.scalars(
        statement.order_by(WechatMiniAd.enabled.desc(), WechatMiniAd.weight.desc(), WechatMiniAd.id.asc())
    ).all()
    return [_detail(row) for row in rows]


def ad_units(db: Session, kind: str = "rewarded") -> list[dict[str, Any]]:
    ensure_seed(db)
    rows = db.scalars(
        select(WechatMiniAd)
        .where(WechatMiniAd.kind == kind, WechatMiniAd.enabled.is_(True))
        .order_by(WechatMiniAd.weight.desc(), WechatMiniAd.id.asc())
    ).all()
    return [_detail(row) for row in rows]


def allowed_unit_ids(db: Session, kind: str = "rewarded") -> set[str]:
    return {str(item["ad_unit_id"]) for item in ad_units(db, kind) if item.get("ad_unit_id")}


def daily_ad_view_limit() -> int:
    try:
        value = int(os.getenv("WECHAT_MINI_DAILY_AD_VIEWS", "5") or 5)
    except (TypeError, ValueError):
        value = 5
    return max(1, value)


def _ad_view_day_key() -> str:
    return shanghai_now().strftime("%Y-%m-%d")


def ad_view_state(db: Session, user_id: int) -> dict[str, Any]:
    limit = daily_ad_view_limit()
    used = 0
    if user_id:
        used = int(
            db.scalar(
                select(WechatMiniAdView.count).where(
                    WechatMiniAdView.user_id == user_id,
                    WechatMiniAdView.day_key == _ad_view_day_key(),
                )
            )
            or 0
        )
    remaining = max(0, limit - used)
    return {
        "ad_view_limit": limit,
        "ad_views_used": used,
        "ad_views_remaining": remaining,
        "ad_reached": remaining <= 0,
    }


def ad_views_remaining(db: Session, user_id: int) -> int:
    return int(ad_view_state(db, user_id)["ad_views_remaining"])


def record_ad_view(db: Session, user_id: int) -> bool:
    """原子占用一次当日激励广告额度；已达上限返回 False。"""
    if not user_id:
        return True
    day = _ad_view_day_key()
    limit = daily_ad_view_limit()
    row = db.scalar(
        select(WechatMiniAdView).where(
            WechatMiniAdView.user_id == user_id,
            WechatMiniAdView.day_key == day,
        )
    )
    if row is None:
        try:
            db.add(WechatMiniAdView(user_id=user_id, day_key=day, count=1))
            db.commit()
            return True
        except Exception:
            db.rollback()
            row = db.scalar(
                select(WechatMiniAdView).where(
                    WechatMiniAdView.user_id == user_id,
                    WechatMiniAdView.day_key == day,
                )
            )
            if row is None:
                return False
    result = db.execute(
        update(WechatMiniAdView)
        .where(
            WechatMiniAdView.user_id == user_id,
            WechatMiniAdView.day_key == day,
            WechatMiniAdView.count < limit,
        )
        .values(count=WechatMiniAdView.count + 1)
    )
    if result.rowcount != 1:
        db.rollback()
        return False
    try:
        db.commit()
    except Exception:
        db.rollback()
        return False
    return True


def release_ad_view(db: Session, user_id: int) -> None:
    """失败回滚时归还一次当日额度（不低于 0）。"""
    if not user_id:
        return
    day = _ad_view_day_key()
    try:
        db.execute(
            update(WechatMiniAdView)
            .where(
                WechatMiniAdView.user_id == user_id,
                WechatMiniAdView.day_key == day,
                WechatMiniAdView.count > 0,
            )
            .values(count=WechatMiniAdView.count - 1)
        )
        db.commit()
    except Exception:
        db.rollback()


def _validate_kind(kind: str) -> str:
    value = (kind or "").strip()
    if value not in KINDS:
        raise WechatError(-1, "广告类型不支持")
    return value


def _validate_unit(ad_unit_id: str) -> str:
    value = (ad_unit_id or "").strip()
    if not value or len(value) > 64:
        raise WechatError(-1, "请填写有效的广告位 ID")
    return value


def create_ad(
    db: Session,
    *,
    name: str,
    ad_unit_id: str,
    kind: str = "rewarded",
    weight: int = 10,
    enabled: bool = True,
    remark: str = "",
) -> dict[str, Any]:
    unit = _validate_unit(ad_unit_id)
    existing = db.scalar(select(WechatMiniAd).where(WechatMiniAd.ad_unit_id == unit))
    if existing is not None:
        raise WechatError(-1, "该广告位已存在")
    row = WechatMiniAd(
        name=(name or "").strip()[:64],
        kind=_validate_kind(kind),
        ad_unit_id=unit,
        weight=max(0, min(100000, int(weight))),
        enabled=bool(enabled),
        remark=(remark or "").strip()[:255],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _detail(row)


def update_ad(
    db: Session,
    row: WechatMiniAd,
    *,
    name: Optional[str] = None,
    ad_unit_id: Optional[str] = None,
    kind: Optional[str] = None,
    weight: Optional[int] = None,
    enabled: Optional[bool] = None,
    remark: Optional[str] = None,
) -> dict[str, Any]:
    if ad_unit_id is not None:
        unit = _validate_unit(ad_unit_id)
        duplicate = db.scalar(
            select(WechatMiniAd).where(
                WechatMiniAd.ad_unit_id == unit,
                WechatMiniAd.id != row.id,
            )
        )
        if duplicate is not None:
            raise WechatError(-1, "该广告位已存在")
        row.ad_unit_id = unit
    if name is not None:
        row.name = name.strip()[:64]
    if kind is not None:
        row.kind = _validate_kind(kind)
    if weight is not None:
        row.weight = max(0, min(100000, int(weight)))
    if enabled is not None:
        row.enabled = bool(enabled)
    if remark is not None:
        row.remark = remark.strip()[:255]
    db.commit()
    db.refresh(row)
    return _detail(row)


def disable_ad(db: Session, row: WechatMiniAd) -> dict[str, Any]:
    row.enabled = False
    db.commit()
    db.refresh(row)
    return _detail(row)
