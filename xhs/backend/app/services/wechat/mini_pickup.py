from __future__ import annotations

import base64
import binascii
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import quote

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import (
    WechatMiniPickupCodeAttempt,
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
CODE_TOKEN_TTL_SECONDS = 1800
CODE_ATTEMPT_WINDOW_MINUTES = 10
CODE_ATTEMPT_LIMIT = 10
MAX_VALID_HOURS = 87600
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


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _parse_expires_at(value: Any) -> Optional[datetime]:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("限时截止时间格式不正确") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return parsed


def _item_expired(item: WechatMiniPickupItem, now: Optional[datetime] = None) -> bool:
    current = now or shanghai_now()
    return item.expires_at is not None and item.expires_at <= current


def _active_unlock_row(
    unlock: Optional[WechatMiniPickupUnlock], now: Optional[datetime] = None
) -> Optional[WechatMiniPickupUnlock]:
    if unlock is None:
        return None
    current = now or shanghai_now()
    if unlock.expires_at is not None and unlock.expires_at <= current:
        return None
    return unlock


def _item_methods(item: WechatMiniPickupItem) -> list[str]:
    methods: list[str] = []
    if bool(item.ad_enabled):
        methods.append("ad")
    if int(item.points_cost or 0) > 0:
        methods.append("points")
    if not methods:
        methods.append("free" if bool(item.is_public) else "code")
    return methods


def _pickup_mode(item: WechatMiniPickupItem) -> str:
    public = bool(item.is_public)
    ad = bool(item.ad_enabled)
    cost = max(0, int(item.points_cost or 0))
    if cost > 0 and ad:
        return "public_ad_points" if public else "code_ad_points"
    if cost > 0:
        return "public_points" if public else "code_points"
    if ad:
        return "public_ad" if public else "code_ad"
    return "public_free" if public else "code_direct"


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
    is_public = bool(item.is_public)
    valid_hours = max(0, int(item.valid_hours or 0))
    return {
        "id": item.id,
        "title": item.title or "",
        "description": item.description or "",
        "cover_url": content_files.abs_media_url(item.cover_url),
        "category": (item.category or "").strip(),
        "is_public": is_public,
        "requires_code": not is_public,
        "delivery_type": item.delivery_type or "file",
        "file_name": item.file_name or "",
        "file_size": int(item.file_size or 0),
        "ad_enabled": ad_enabled,
        "points_cost": points_cost,
        "pay_enabled": bool(item.pay_enabled),
        "price_fen": max(0, int(item.price_fen or 0)),
        "free": (not ad_enabled) and points_cost <= 0 and is_public,
        "methods": _item_methods(item),
        "valid_hours": valid_hours,
        "expires_at": _iso(item.expires_at),
        "expired": _item_expired(item),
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
            "is_public": bool(item.is_public),
            "pickup_code": item.pickup_code or "",
            "category": (item.category or "").strip(),
            "valid_hours": max(0, int(item.valid_hours or 0)),
            "expires_at": _iso(item.expires_at),
            "expired": _item_expired(item),
            "methods": _item_methods(item),
            "pickup_mode": _pickup_mode(item),
            "enabled": bool(item.enabled),
            "unlock_count": int(unlock_count or 0),
            "created_at": _iso(item.created_at),
            "updated_at": _iso(item.updated_at),
        }
    )
    return data


def _find_unlock(
    db: Session,
    subject: str,
    item_id: int,
    now: Optional[datetime] = None,
    *,
    include_expired: bool = False,
) -> Optional[WechatMiniPickupUnlock]:
    if not subject:
        return None
    row = db.scalar(
        select(WechatMiniPickupUnlock).where(
            WechatMiniPickupUnlock.subject_hash == subject,
            WechatMiniPickupUnlock.item_id == int(item_id),
        )
    )
    if row is None or include_expired:
        return row
    return _active_unlock_row(row, now)


def _public_item(
    item: WechatMiniPickupItem,
    unlock: Optional[WechatMiniPickupUnlock],
    *,
    code_verified: bool = False,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    current = now or shanghai_now()
    active = _active_unlock_row(unlock, current)
    is_public = bool(item.is_public)
    allowed = is_public or bool(code_verified) or active is not None
    data = _serialize_public_base(item)
    if not allowed:
        data["methods"] = []
        data["ad_enabled"] = False
        data["points_cost"] = 0
        data["free"] = False
    data["unlocked"] = active is not None
    data["unlock_method"] = active.method if active is not None else ""
    data["unlocked_at"] = _iso(active.created_at) if active is not None else ""
    data["unlock_expires_at"] = (
        _iso(active.expires_at) if active is not None and active.expires_at else ""
    )
    data["locked"] = not allowed
    data["code_verified"] = True if is_public else allowed
    return data


def _public_detail(
    db: Session,
    item: WechatMiniPickupItem,
    unlock: Optional[WechatMiniPickupUnlock],
    uid: int,
    *,
    code_verified: bool = False,
) -> dict[str, Any]:
    now = shanghai_now()
    active = _active_unlock_row(unlock, now)
    data = _public_item(item, active, code_verified=code_verified, now=now)
    if active is not None:
        data.update(_delivery_payload(item))
    data["balance"] = _balance(db, uid)
    return data


def _enabled_item(db: Session, item_id: int) -> WechatMiniPickupItem:
    item = db.get(WechatMiniPickupItem, int(item_id))
    if item is None or not item.enabled:
        raise WechatError(-1, "取件内容不存在或已下架")
    if _item_expired(item):
        raise WechatError(-1, "取件内容已过取件期限")
    return item


def _code_digest(item: WechatMiniPickupItem) -> str:
    return link_service.hmac_hex(str(item.pickup_code or ""), "pickup_code")


def _make_code_token(item: WechatMiniPickupItem, subject: str) -> str:
    expires_at = shanghai_now() + timedelta(seconds=CODE_TOKEN_TTL_SECONDS)
    payload = f"{int(item.id)}|{subject}|{expires_at.isoformat(timespec='seconds')}"
    signature = link_service.hmac_hex(f"{payload}|{_code_digest(item)}", "pickup_code_token")
    return f"{_b64url(payload.encode('utf-8'))}.{signature}"


def _verify_code_token(item: WechatMiniPickupItem, subject: str, token: str) -> bool:
    raw = str(token or "").strip()
    if not raw or "." not in raw or not subject or not str(item.pickup_code or "").strip():
        return False
    encoded, signature = raw.rsplit(".", 1)
    try:
        payload = _b64url_decode(encoded).decode("utf-8")
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return False
    parts = payload.split("|")
    if len(parts) != 3:
        return False
    item_id, token_subject, expires_text = parts
    if item_id != str(int(item.id)) or not hmac.compare_digest(token_subject, subject):
        return False
    try:
        expires_at = datetime.fromisoformat(expires_text)
    except ValueError:
        return False
    if expires_at <= shanghai_now():
        return False
    expected = link_service.hmac_hex(f"{payload}|{_code_digest(item)}", "pickup_code_token")
    return hmac.compare_digest(signature, expected)


def _unlock_expiry(item: WechatMiniPickupItem, now: datetime) -> Optional[datetime]:
    hours = max(0, int(item.valid_hours or 0))
    return now + timedelta(hours=hours) if hours > 0 else None


def _save_unlock(
    db: Session,
    session: dict[str, Any],
    item: WechatMiniPickupItem,
    subject: str,
    uid: int,
    mode: str,
    now: datetime,
) -> WechatMiniPickupUnlock:
    row = db.scalar(
        select(WechatMiniPickupUnlock).where(
            WechatMiniPickupUnlock.subject_hash == subject,
            WechatMiniPickupUnlock.item_id == int(item.id),
        )
    )
    if row is None:
        row = WechatMiniPickupUnlock(
            subject_hash=subject,
            item_id=int(item.id),
            method=mode,
            created_at=now,
        )
        db.add(row)
    row.unionid_hash = str(session.get("uh") or "")
    row.mini_openid_hash = str(session.get("moh") or "")
    row.user_id = int(uid or 0)
    row.method = mode
    row.created_at = now
    row.expires_at = _unlock_expiry(item, now)
    return row


def list_public(db: Session, session: dict[str, Any], category: str = "") -> dict[str, Any]:
    subject = _subject(session)
    uid = _uid(session)
    now = shanghai_now()
    all_items = db.scalars(
        select(WechatMiniPickupItem)
        .where(WechatMiniPickupItem.enabled.is_(True))
        .order_by(WechatMiniPickupItem.sort_order.desc(), WechatMiniPickupItem.id.desc())
    ).all()
    active_items = [item for item in all_items if not _item_expired(item, now)]
    categories: list[str] = []
    counts: dict[str, int] = {}
    for item in active_items:
        name = (item.category or "").strip() or "未分类"
        if name not in counts:
            counts[name] = 0
            categories.append(name)
        counts[name] += 1
    selected = (category or "").strip()
    if selected:
        items = [
            item
            for item in active_items
            if ((item.category or "").strip() or "未分类") == selected
        ]
    else:
        items = active_items
    unlocks: dict[int, WechatMiniPickupUnlock] = {}
    if subject:
        rows = db.scalars(
            select(WechatMiniPickupUnlock).where(WechatMiniPickupUnlock.subject_hash == subject)
        ).all()
        for row in rows:
            if _active_unlock_row(row, now) is not None:
                unlocks[int(row.item_id)] = row
    return {
        "items": [_public_item(item, unlocks.get(int(item.id)), now=now) for item in items],
        "categories": [{"name": name, "count": counts[name]} for name in categories],
        "balance": _balance(db, uid),
    }


def get_public(
    db: Session, session: dict[str, Any], item_id: int, code_token: str = ""
) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    subject = _subject(session)
    uid = _uid(session)
    now = shanghai_now()
    unlock = _find_unlock(db, subject, item.id, now)
    code_verified = bool(item.is_public)
    if not code_verified:
        if unlock is not None:
            code_verified = True
        elif _verify_code_token(item, subject, code_token):
            code_verified = True
    return _public_detail(db, item, unlock, uid, code_verified=code_verified)


def verify_code(db: Session, session: dict[str, Any], item_id: int, code: str) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    subject = _subject(session)
    uid = _uid(session)
    if not subject:
        raise WechatError(-1, "登录状态已失效，请重新进入小程序")
    if bool(item.is_public):
        raise WechatError(-1, "该取件为公开取件，无需取件码")
    expected = str(item.pickup_code or "").strip()
    if not expected:
        raise WechatError(-1, "该取件暂未设置取件码")
    now = shanghai_now()
    recent = db.scalar(
        select(func.count())
        .select_from(WechatMiniPickupCodeAttempt)
        .where(
            WechatMiniPickupCodeAttempt.subject_hash == subject,
            WechatMiniPickupCodeAttempt.item_id == item.id,
            WechatMiniPickupCodeAttempt.created_at
            > now - timedelta(minutes=CODE_ATTEMPT_WINDOW_MINUTES),
        )
    )
    if int(recent or 0) >= CODE_ATTEMPT_LIMIT:
        raise WechatError(45009, "取件码错误次数过多，请稍后再试")
    value = str(code or "").strip()
    if not value or not hmac.compare_digest(value, expected):
        db.add(WechatMiniPickupCodeAttempt(subject_hash=subject, item_id=item.id))
        db.commit()
        raise WechatError(-1, "取件码不正确")
    db.execute(
        delete(WechatMiniPickupCodeAttempt).where(
            WechatMiniPickupCodeAttempt.subject_hash == subject,
            WechatMiniPickupCodeAttempt.item_id == item.id,
        )
    )
    unlock_row = _find_unlock(db, subject, item.id, now)
    reward_points = 0
    if unlock_row is None and not bool(item.ad_enabled) and int(item.points_cost or 0) <= 0:
        _save_unlock(db, session, item, subject, uid, "code", now)
        reward_points = _grant_unlock_reward(db, uid)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise WechatError(-1, "取件记录冲突，请重试")
    else:
        db.commit()
    unlock_row = _find_unlock(db, subject, item.id)
    data = _public_detail(db, item, unlock_row, uid, code_verified=True)
    data["code_token"] = _make_code_token(item, subject)
    data["code_expires_in"] = CODE_TOKEN_TTL_SECONDS
    data["pickup_reward_points"] = reward_points
    return data


def _grant_unlock_reward(db: Session, uid: int) -> int:
    if int(uid or 0) <= 0:
        return 0
    from backend.app.services.wechat import mini_growth

    return mini_growth.grant_pickup_reward(db, int(uid))


def create_ad_nonce(
    db: Session, session: dict[str, Any], item_id: int, code_token: str = ""
) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    subject = _subject(session)
    if not subject:
        raise WechatError(-1, "登录状态已失效，请重新进入小程序")
    now = shanghai_now()
    existing = _find_unlock(db, subject, item.id, now)
    if existing is not None:
        return {"already": True, "unlocked": True}
    if not bool(item.is_public) and not _verify_code_token(item, subject, code_token):
        raise WechatError(-1, "请先输入正确的取件码")
    if not item.ad_enabled:
        raise WechatError(-1, "该取件不支持观看视频")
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
    code_token: str = "",
) -> dict[str, Any]:
    item = _enabled_item(db, item_id)
    subject = _subject(session)
    uid = _uid(session)
    if not subject:
        raise WechatError(-1, "登录状态已失效，请重新进入小程序")
    now = shanghai_now()
    existing = _find_unlock(db, subject, item.id, now)
    if existing is not None:
        return {"already": True, **_public_detail(db, item, existing, uid, code_verified=True)}
    is_public = bool(item.is_public)
    if not is_public and not _verify_code_token(item, subject, code_token):
        raise WechatError(-1, "请先输入正确的取件码")
    mode = str(method or "").strip().lower()
    ad_enabled = bool(item.ad_enabled)
    points_cost = max(0, int(item.points_cost or 0))
    if mode == "free":
        if not is_public:
            raise WechatError(-1, "该取件需要先验证取件码")
        if ad_enabled or points_cost > 0:
            raise WechatError(-1, "请选择观看视频或积分兑换")
    elif mode == "code":
        if is_public:
            raise WechatError(-1, "该取件为公开取件，无需取件码")
        if ad_enabled or points_cost > 0:
            raise WechatError(-1, "该取件需完成视频或积分取件")
    elif mode == "points":
        if points_cost <= 0:
            raise WechatError(-1, "该取件未开启积分兑换")
        if uid <= 0:
            raise WechatError(-1, "登录状态已失效，请重新进入小程序")
        from backend.app.services.wechat import mini_growth

        try:
            mini_growth._apply_point_delta(
                db,
                uid,
                -points_cost,
                f"积分兑换取件:{item.title}"[:64],
                require_non_negative=True,
            )
        except ValueError as exc:
            db.rollback()
            raise WechatError(-1, str(exc)) from exc
    elif mode == "ad":
        if not ad_enabled:
            raise WechatError(-1, "该取件未开启视频取件")
        value = str(nonce or "").strip()
        if not value:
            raise WechatError(-1, "缺少广告凭证，请重新观看")
        row = db.scalar(
            select(WechatMiniPickupNonce).where(
                WechatMiniPickupNonce.subject_hash == subject,
                WechatMiniPickupNonce.item_id == item.id,
                WechatMiniPickupNonce.nonce_hash
                == link_service.hmac_hex(value, "pickup_nonce"),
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
                return {
                    "already": True,
                    **_public_detail(db, item, existing, uid, code_verified=True),
                }
            raise WechatError(-1, "凭证已使用，请重新观看广告")
    else:
        raise WechatError(-1, "不支持的取件方式")

    _save_unlock(db, session, item, subject, uid, mode, now)
    reward_points = _grant_unlock_reward(db, uid)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _find_unlock(db, subject, item.id)
        if existing is not None:
            return {"already": True, **_public_detail(db, item, existing, uid, code_verified=True)}
        raise WechatError(-1, "取件记录冲突，请重试")
    unlock_row = _find_unlock(db, subject, item.id)
    return {
        "already": False,
        "pickup_reward_points": reward_points,
        **_public_detail(db, item, unlock_row, uid, code_verified=True),
    }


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
    is_public = bool(pick("is_public", True))
    pickup_code = str(pick("pickup_code", "") or "").strip()[:64]
    category = str(pick("category", "") or "").strip()[:64]
    try:
        valid_hours = max(0, min(MAX_VALID_HOURS, int(pick("valid_hours", 0) or 0)))
    except (TypeError, ValueError):
        valid_hours = 0
    expires_at = _parse_expires_at(pick("expires_at", ""))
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
    if is_public:
        pickup_code = ""
    elif not pickup_code:
        raise ValueError("私下取件请设置取件码")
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
        "is_public": is_public,
        "pickup_code": pickup_code,
        "category": category,
        "valid_hours": valid_hours,
        "expires_at": expires_at,
        "ad_enabled": ad_enabled,
        "points_cost": points_cost,
        "pay_enabled": pay_enabled,
        "price_fen": price_fen,
        "enabled": enabled,
        "sort_order": sort_order,
    }


def admin_share(
    db: Session,
    item_id: int,
    *,
    base_url: str = "",
    width: int = 430,
) -> dict[str, Any]:
    """生成在线取件的直达小程序码与 URL Link 信息。"""
    row = db.get(WechatMiniPickupItem, int(item_id or 0))
    if row is None:
        raise ValueError("取件内容不存在")
    from backend.app.services.wechat import mini as mini_service

    page = "pages/pickup/pickup"
    scene = f"p{int(row.id)}"
    clean_width = max(280, min(1280, int(width or 430)))
    qr_path = (
        f"/api/wechat/mini/brandcode?scene={quote(scene, safe='')}"
        f"&page={quote(page, safe='')}&width={clean_width}"
    )
    url_link = ""
    try:
        url_link = mini_service.page_url_link(db, page, f"id={int(row.id)}") or ""
    except Exception:
        url_link = ""
    base = str(base_url or "").strip().rstrip("/")
    return {
        "item_id": int(row.id),
        "title": row.title or "",
        "page": page,
        "scene": scene,
        "path": f"{page}?id={int(row.id)}",
        "qr_path": qr_path,
        "qr_url": f"{base}{qr_path}" if base else qr_path,
        "qr_width": clean_width,
        "url_link": url_link,
        "url_link_error": (
            ""
            if url_link
            else "小程序链接生成失败：请确认小程序已发布且已开通 URL Link 能力"
        ),
        "enabled": bool(row.enabled),
        "expired": _item_expired(row),
    }


def admin_list(db: Session, keyword: str = "") -> dict[str, Any]:
    statement = select(WechatMiniPickupItem)
    kw = (keyword or "").strip()
    if kw:
        like = f"%{kw}%"
        statement = statement.where(
            WechatMiniPickupItem.title.ilike(like)
            | WechatMiniPickupItem.description.ilike(like)
            | WechatMiniPickupItem.category.ilike(like)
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
        select(func.count())
        .select_from(WechatMiniPickupUnlock)
        .where(WechatMiniPickupUnlock.item_id == row.id)
    )
    return serialize_admin(row, int(count or 0))


def admin_delete(db: Session, item_id: int) -> dict[str, Any]:
    row = db.get(WechatMiniPickupItem, int(item_id))
    if row is None:
        raise ValueError("取件内容不存在")
    db.execute(delete(WechatMiniPickupNonce).where(WechatMiniPickupNonce.item_id == row.id))
    db.execute(
        delete(WechatMiniPickupCodeAttempt).where(WechatMiniPickupCodeAttempt.item_id == row.id)
    )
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
    now = shanghai_now()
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
                "expires_at": _iso(row.expires_at),
                "expired": bool(row.expires_at is not None and row.expires_at <= now),
            }
        )
    return {"total": int(total), "page": page, "page_size": page_size, "items": items}
