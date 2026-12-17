from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Any, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatMiniPickupItem,
    WechatMiniPickupNonce,
    WechatMiniPickupUnlock,
    WechatMiniPointAccount,
    WechatMiniUser,
)
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import content_files
from backend.app.services.wechat.errors import WechatError

NONCE_TTL_SECONDS = 600
HOURLY_NONCE_LIMIT = 30
DELIVERY_TYPES = ("file", "link", "code")


def _iso(value: Any) -> str:
    return value.isoformat() if value else ""


def _subject(session: dict[str, Any]) -> str:
    return str(session.get("sh") or "")


def _uid(session: dict[str, Any]) -> int:
    try:
        return int(session.get("uid") or 0)
    except (TypeError, ValueError):
        return 0


def _balance(db: Session, uid: int) -> int:
    if uid <= 0:
        return 0
    account = db.scalar(
        select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == uid)
    )
    return int(account.balance or 0) if account is not None else 0


def _delivery_payload(item: WechatMiniPickupItem) -> dict[str, Any]:
    return {
        "delivery_type": item.delivery_type or "file",
        "file_url": content_files.abs_media_url(item.file_url),
        "file_name": item.file_name or "",
        "file_size": int(item.file_size or 0),
        "link_url": item.link_url or "",
        "extract_code": item.extract_code or "",
        "pickup_tip": item.pickup_tip or "",
    }


def _serialize_public_base(item: WechatMiniPickupItem) -> dict[str, Any]:
    ad_enabled = bool(item.ad_enabled)
    points_cost = max(0, int(item.points_cost or 0))
    return {
        "id": item.id,
        "title": item.title or "",
        "description": item.description or "",
        "cover_url": content_files.abs_media_url(item.cover_url),
        "delivery_type": item.delivery_type or "file",
        "file_name": item.file_name or "",
        "file_size": int(item.file_size or 0),
        "ad_enabled": ad_enabled,
        "points_cost": points_cost,
        "pay_enabled": bool(item.pay_enabled),
        "price_fen": max(0, int(item.price_fen or 0)),
        "free": (not ad_enabled) and points_cost <= 0,
        "sort_order": int(item.sort_order or 0),
    }


def serialize_admin(item: WechatMiniPickupItem, unlock_count: int = 0) -> dict[str, Any]:
    data = _serialize_public_base(item)
    data.update(
        {
            "cover_url": content_files.abs_media_url(item.cover_url),
            "file_url": content_files.abs_media_url(item.file_url),
            "link_url": item.link_url or "",
            "extract_code": item.extract_code or "",
            "pickup_tip": item.pickup_tip or "",
            "enabled": bool(item.enabled),
            "unlock_count": int(unlock_count or 0),
            "created_at": _iso(item.created_at),
            "updated_at": _iso(item.updated_at),
        }
    )
    return data


def _find_unlock(db: Session, subject: str, item_id: int) -> Optional[WechatMiniPickupUnlock]:
    if not subject:
        return None
    return db.scalar(
        select(WechatMiniPickupUnlock).where(
            WechatMiniPickupUnlock.subject_hash == subject,
            WechatMiniPickupUnlock.item_id == int(item_id),
        )
    )


def _public_item(item: WechatMiniPickupItem, unlock: Optional[WechatMiniPickupUnlock]) -> dict[str, Any]:
    data = _serialize_public_base(item)
    data["unlocked"] = unlock is not None
    data["unlock_method"] = unlock.method if unlock is not None else ""
    data["unlocked_at"] = _iso(unlock.created_at) if unlock is not None else ""
    return data


def _public_detail(
    db: Session, item: WechatMiniPickupItem, unlock: Optional[WechatMiniPickupUnlock], uid: int
) -> dict[str, Any]:
    data = _public_item(item, unlock)
    if unlock is not None:
        data.update(_delivery_payload(item))
    data["balance"] = _balance(db, uid)
    return data


def _enabled_item(db: Session, item_id: int) -> WechatMiniPickupItem:
    item = db.get(WechatMiniPickupItem, int(item_id))
    if item is None or not item.enabled:
        raise WechatError(-1, "取件内容不存在或已下架")
    return item


def list_public(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    subject = _subject(session)
    uid = _uid(session)
    items = db.scalars(
        select(WechatMiniPickupItem)
        .where(WechatMiniPickupItem.enabled.is_(True))
        .order_by(WechatMiniPickupItem.sort_order.desc(), WechatMiniPickupItem.id.desc())
    ).all()
    unlocks: dict[int, WechatMiniPickupUnlock] = {}
    if subject:
        rows = db.scalars(
            select(WechatMiniPickupUnlock).where(WechatMiniPickupUnlock.subject_hash == subject)
        ).all()
        unlocks = {int(row.item_id): row for row in rows}
    return {
        "items": [_public_item(item, unlocks.get(int(item.id))) for item in items],
        "balance": _balance(db, uid),
    }


def get_public(db: Session, session: dict[str, Any], item_id: int) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    subject = _subject(session)
    return _public_detail(db, item, _find_unlock(db, subject, item.id), _uid(session))


def create_ad_nonce(db: Session, session: dict[str, Any], item_id: int) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    if not item.ad_enabled:
        raise WechatError(-1, "该取件不支持观看视频")
    subject = _subject(session)
    if not subject:
        raise WechatError(-1, "登录状态已失效，请重新进入小程序")
    existing = _find_unlock(db, subject, item.id)
    if existing is not None:
        return {"already": True, "unlocked": True}
    now = shanghai_now()
    recent = db.scalar(
        select(func.count())
        .select_from(WechatMiniPickupNonce)
        .where(
            WechatMiniPickupNonce.subject_hash == subject,
            WechatMiniPickupNonce.created_at > now - timedelta(hours=1),
        )
    )
    if int(recent or 0) >= HOURLY_NONCE_LIMIT:
        raise WechatError(45009, "操作过于频繁，请稍后再试")
    nonce = secrets.token_urlsafe(24)
    db.add(
        WechatMiniPickupNonce(
            subject_hash=subject,
            item_id=item.id,
            nonce_hash=link_service.hmac_hex(nonce, "pickup_nonce"),
            expires_at=now + timedelta(seconds=NONCE_TTL_SECONDS),
        )
    )
    db.commit()
    return {"nonce": nonce, "expires_in": NONCE_TTL_SECONDS, "item_id": int(item.id)}


def unlock(
    db: Session,
    session: dict[str, Any],
    item_id: int,
    *,
    method: str,
    nonce: str = "",
) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    subject = _subject(session)
    uid = _uid(session)
    if not subject:
        raise WechatError(-1, "登录状态已失效，请重新进入小程序")
    existing = _find_unlock(db, subject, item.id)
    if existing is not None:
        return {"already": True, **_public_detail(db, item, existing, uid)}
    mode = str(method or "").strip().lower()
    now = shanghai_now()
    if mode == "free":
        if bool(item.ad_enabled) or int(item.points_cost or 0) > 0:
            raise WechatError(-1, "请选择观看视频或积分兑换")
    elif mode == "points":
        cost = int(item.points_cost or 0)
        if cost <= 0:
            raise WechatError(-1, "该取件未开启积分兑换")
        if uid <= 0:
            raise WechatError(-1, "登录状态已失效，请重新进入小程序")
        from backend.app.services.wechat import mini_growth

        try:
            mini_growth._apply_point_delta(
                db,
                uid,
                -cost,
                f"积分兑换取件:{item.title}"[:64],
                require_non_negative=True,
            )
        except ValueError as exc:
            db.rollback()
            raise WechatError(-1, str(exc)) from exc
    elif mode == "ad":
        if not item.ad_enabled:
            raise WechatError(-1, "该取件未开启视频取件")
        value = str(nonce or "").strip()
        if not value:
            raise WechatError(-1, "缺少广告凭证，请重新观看")
        row = db.scalar(
            select(WechatMiniPickupNonce).where(
                WechatMiniPickupNonce.subject_hash == subject,
                WechatMiniPickupNonce.item_id == item.id,
                WechatMiniPickupNonce.nonce_hash == link_service.hmac_hex(value, "pickup_nonce"),
            )
        )
        if row is None or row.expires_at <= now or row.used_at is not None:
            raise WechatError(-1, "凭证无效或已过期，请重新观看广告")
        consumed = db.execute(
            update(WechatMiniPickupNonce)
            .where(WechatMiniPickupNonce.id == row.id, WechatMiniPickupNonce.used_at.is_(None))
            .values(used_at=now)
        )
        if consumed.rowcount != 1:
            db.rollback()
            existing = _find_unlock(db, subject, item.id)
            if existing is not None:
                return {"already": True, **_public_detail(db, item, existing, uid)}
            raise WechatError(-1, "凭证已使用，请重新观看广告")
    else:
        raise WechatError(-1, "不支持的取件方式")

    db.add(
        WechatMiniPickupUnlock(
            subject_hash=subject,
            unionid_hash=str(session.get("uh") or ""),
            mini_openid_hash=str(session.get("moh") or ""),
            user_id=uid,
            item_id=item.id,
            method=mode,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _find_unlock(db, subject, item.id)
        if existing is not None:
            return {"already": True, **_public_detail(db, item, existing, uid)}
        raise WechatError(-1, "取件记录冲突，请重试")
    unlock_row = _find_unlock(db, subject, item.id)
    return {"already": False, **_public_detail(db, item, unlock_row, uid)}


def _clean_payload(
    payload: dict[str, Any], current: Optional[WechatMiniPickupItem] = None
) -> dict[str, Any]:
    src = payload if isinstance(payload, dict) else {}

    def pick(key: str, default: Any) -> Any:
        if key in src and src.get(key) is not None:
            return src.get(key)
        if current is not None:
            return getattr(current, key)
        return default

    title = str(pick("title", "") or "").strip()[:128]
    if not title:
        raise ValueError("请填写取件标题")
    description = str(pick("description", "") or "").strip()[:2000]
    cover_url = str(pick("cover_url", "") or "").strip()[:512]
    delivery_type = str(pick("delivery_type", "file") or "file").strip().lower()
    if delivery_type not in DELIVERY_TYPES:
        raise ValueError("取件类型仅支持文件、链接或提取码")
    file_url = str(pick("file_url", "") or "").strip()[:512]
    file_name = str(pick("file_name", "") or "").strip()[:255]
    try:
        file_size = max(0, int(pick("file_size", 0) or 0))
    except (TypeError, ValueError):
        file_size = 0
    link_url = str(pick("link_url", "") or "").strip()[:512]
    extract_code = str(pick("extract_code", "") or "").strip()[:128]
    pickup_tip = str(pick("pickup_tip", "") or "").strip()[:500]
    ad_enabled = bool(pick("ad_enabled", True))
    try:
        points_cost = max(0, min(1_000_000, int(pick("points_cost", 0) or 0)))
    except (TypeError, ValueError):
        points_cost = 0
    pay_enabled = bool(pick("pay_enabled", False))
    try:
        price_fen = max(0, min(100_000_000, int(pick("price_fen", 0) or 0)))
    except (TypeError, ValueError):
        price_fen = 0
    enabled = bool(pick("enabled", True))
    try:
        sort_order = max(-1_000_000, min(1_000_000, int(pick("sort_order", 0) or 0)))
    except (TypeError, ValueError):
        sort_order = 0
    if delivery_type == "file" and not file_url:
        raise ValueError("请先上传取件文件或填写文件地址")
    if delivery_type == "link" and not link_url:
        raise ValueError("请填写取件链接")
    if delivery_type == "code" and not extract_code:
        raise ValueError("请填写提取码或取件内容")
    return {
        "title": title,
        "description": description,
        "cover_url": cover_url,
        "delivery_type": delivery_type,
        "file_url": file_url,
        "file_name": file_name,
        "file_size": file_size,
        "link_url": link_url,
        "extract_code": extract_code,
        "pickup_tip": pickup_tip,
        "ad_enabled": ad_enabled,
        "points_cost": points_cost,
        "pay_enabled": pay_enabled,
        "price_fen": price_fen,
        "enabled": enabled,
        "sort_order": sort_order,
    }


def admin_list(db: Session, keyword: str = "") -> dict[str, Any]:
    statement = select(WechatMiniPickupItem)
    kw = (keyword or "").strip()
    if kw:
        like = f"%{kw}%"
        statement = statement.where(
            WechatMiniPickupItem.title.ilike(like) | WechatMiniPickupItem.description.ilike(like)
        )
    rows = db.scalars(
        statement.order_by(WechatMiniPickupItem.sort_order.desc(), WechatMiniPickupItem.id.desc())
    ).all()
    ids = [row.id for row in rows]
    counts: dict[int, int] = {}
    if ids:
        counts = {
            int(item_id): int(count or 0)
            for item_id, count in db.execute(
                select(WechatMiniPickupUnlock.item_id, func.count())
                .where(WechatMiniPickupUnlock.item_id.in_(ids))
                .group_by(WechatMiniPickupUnlock.item_id)
            ).all()
        }
    return {"items": [serialize_admin(row, counts.get(int(row.id), 0)) for row in rows]}


def admin_create(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    data = _clean_payload(payload)
    row = WechatMiniPickupItem(**data)
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_admin(row)


def admin_update(db: Session, item_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.get(WechatMiniPickupItem, int(item_id))
    if row is None:
        raise ValueError("取件内容不存在")
    data = _clean_payload(payload, row)
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    count = db.scalar(
        select(func.count()).select_from(WechatMiniPickupUnlock).where(WechatMiniPickupUnlock.item_id == row.id)
    )
    return serialize_admin(row, int(count or 0))


def admin_delete(db: Session, item_id: int) -> dict[str, Any]:
    row = db.get(WechatMiniPickupItem, int(item_id))
    if row is None:
        raise ValueError("取件内容不存在")
    db.execute(delete(WechatMiniPickupNonce).where(WechatMiniPickupNonce.item_id == row.id))
    db.execute(delete(WechatMiniPickupUnlock).where(WechatMiniPickupUnlock.item_id == row.id))
    db.execute(delete(WechatMiniPickupItem).where(WechatMiniPickupItem.id == row.id))
    db.commit()
    return {"ok": True, "id": int(item_id)}


def admin_list_unlocks(
    db: Session, *, page: int = 1, page_size: int = 20, item_id: int = 0
) -> dict[str, Any]:
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    statement = (
        select(WechatMiniPickupUnlock, WechatMiniPickupItem, WechatMiniUser)
        .join(WechatMiniPickupItem, WechatMiniPickupItem.id == WechatMiniPickupUnlock.item_id)
        .outerjoin(WechatMiniUser, WechatMiniUser.id == WechatMiniPickupUnlock.user_id)
    )
    if item_id:
        statement = statement.where(WechatMiniPickupUnlock.item_id == int(item_id))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniPickupUnlock.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for row, item, user in rows:
        items.append(
            {
                "id": row.id,
                "item_id": row.item_id,
                "item_title": item.title if item else "",
                "user_id": row.user_id,
                "uid": (user.uid if user else "") or "",
                "nickname": (user.nickname if user else "") or "",
                "method": row.method or "",
                "created_at": _iso(row.created_at),
            }
        )
    return {"total": int(total), "page": page, "page_size": page_size, "items": items}
