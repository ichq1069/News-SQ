from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Optional

from loguru import logger
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatMiniSegmentCampaign,
    WechatMiniSegmentCampaignGrant,
    WechatMiniUser,
)

SEGMENT_LABELS: dict[str, str] = {
    "total": "全部用户",
    "new": "今日新增",
    "returning": "今日回流",
    "active": "今日活跃",
    "dau": "今日登录",
    "silent_7": "沉默≥7天",
    "silent_14": "沉默≥14天",
    "silent_30": "沉默≥30天",
    "never_login": "从未登录",
}
SEGMENT_KEYS = tuple(SEGMENT_LABELS)
# 今日登录类分群：支持发放后对今天后续进入分群的用户自动补发
AUTO_REPEAT_SEGMENTS = ("new", "returning", "active", "dau")
GIFT_ACTION_LABELS = {
    "points": "积分",
    "unlock": "解锁次数",
    "makeup": "补签卡",
    "item": "商品",
    "code": "用户组兑换码",
}
# 可作为订阅消息受众的分群（排除 total）
AUDIENCE_SEGMENTS = tuple(key for key in SEGMENT_KEYS if key != "total")

# 升级维护受影响用户处理状态：复用反馈事件表记录“已发放/已忽略”标记，避免新增表结构
_MAINTENANCE_ISSUED_MARKER = "maintenance_compensation"
_MAINTENANCE_IGNORED_MARKER = "maintenance_ignored"
_MAINTENANCE_MARKER_TYPES = (_MAINTENANCE_ISSUED_MARKER, _MAINTENANCE_IGNORED_MARKER)
MAINTENANCE_STATUS_LABELS = {"pending": "未发放", "issued": "已发放", "ignored": "已忽略"}


def _day_start(now):
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def segment_condition(segment: str, now=None):
    """返回分群对应的 SQLAlchemy 过滤条件；total 返回 None。"""
    moment = now or shanghai_now()
    day_start = _day_start(moment)
    if segment == "total":
        return None
    if segment == "new":
        return WechatMiniUser.created_at >= day_start
    if segment == "returning":
        return and_(
            WechatMiniUser.last_login_at >= day_start,
            WechatMiniUser.prev_login_at.is_not(None),
            WechatMiniUser.prev_login_at <= moment - timedelta(days=7),
        )
    if segment == "active":
        return and_(
            WechatMiniUser.last_login_at >= day_start,
            WechatMiniUser.created_at < day_start,
            or_(
                WechatMiniUser.prev_login_at.is_(None),
                WechatMiniUser.prev_login_at > moment - timedelta(days=7),
            ),
        )
    if segment == "dau":
        return WechatMiniUser.last_login_at >= day_start
    if segment in ("silent_7", "silent_14", "silent_30"):
        days = int(segment.split("_")[1])
        return and_(
            WechatMiniUser.last_login_at.is_not(None),
            WechatMiniUser.last_login_at < moment - timedelta(days=days),
        )
    if segment == "never_login":
        return WechatMiniUser.last_login_at.is_(None)
    raise ValueError(f"不支持的分群: {segment}")


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def counts(db: Session) -> list[dict[str, Any]]:
    now = shanghai_now()
    result: list[dict[str, Any]] = []
    for key, label in SEGMENT_LABELS.items():
        condition = segment_condition(key, now)
        query = select(func.count()).select_from(WechatMiniUser)
        if condition is not None:
            query = query.where(condition)
        result.append({"key": key, "label": label, "count": int(db.scalar(query) or 0)})
    return result


def list_users(
    db: Session, segment: str, *, page: int = 1, page_size: int = 20
) -> dict[str, Any]:
    now = shanghai_now()
    condition = segment_condition(segment, now)
    page = max(1, int(page or 1))
    page_size = min(100, max(1, int(page_size or 20)))
    statement = select(WechatMiniUser)
    if condition is not None:
        statement = statement.where(condition)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatMiniUser.last_login_at.desc(), WechatMiniUser.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "segment": segment,
        "label": SEGMENT_LABELS.get(segment, segment),
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "users": [
            {
                "id": row.id,
                "uid": row.uid,
                "nickname": row.nickname,
                "avatar_url": row.avatar_url,
                "account_id": row.account_id,
                "login_count": row.login_count,
                "created_at": _iso(row.created_at),
                "last_login_at": _iso(row.last_login_at),
                "prev_login_at": _iso(row.prev_login_at),
            }
            for row in rows
        ],
    }


def openid_hashes(db: Session, segment: str) -> set[str]:
    """分群对应的用户 mini_openid_hash 集合，供订阅消息受众过滤。"""
    now = shanghai_now()
    condition = segment_condition(segment, now)
    statement = select(WechatMiniUser.mini_openid_hash).where(
        WechatMiniUser.mini_openid_hash != ""
    )
    if condition is not None:
        statement = statement.where(condition)
    return {str(value) for value in db.scalars(statement).all() if value}


def segment_user_ids(db: Session, segment: str) -> list[int]:
    now = shanghai_now()
    condition = segment_condition(segment, now)
    statement = select(WechatMiniUser.id).order_by(WechatMiniUser.id)
    if condition is not None:
        statement = statement.where(condition)
    return [int(value) for value in db.scalars(statement).all()]


def user_segment_map(
    db: Session,
    user_id: int,
    segment_keys: list[str],
    *,
    now: Optional[datetime] = None,
) -> dict[str, bool]:
    """一次查询用户后，在内存中按当前状态判断多个分群归属。"""
    keys = [str(key or "").strip() for key in (segment_keys or []) if str(key or "").strip()]
    keys = [key for key in keys if key in SEGMENT_KEYS]
    result = {key: False for key in keys}
    if not keys:
        return result
    if "total" in result:
        result["total"] = True
        if len(keys) == 1:
            return result
    try:
        user = db.get(WechatMiniUser, int(user_id)) if int(user_id or 0) > 0 else None
    except (TypeError, ValueError):
        user = None
    if user is None:
        return result
    moment = now or shanghai_now()
    day_start = _day_start(moment)
    cutoff_7 = moment - timedelta(days=7)
    created_at = getattr(user, "created_at", None)
    last_login_at = getattr(user, "last_login_at", None)
    prev_login_at = getattr(user, "prev_login_at", None)
    for key in keys:
        if key == "total":
            result[key] = True
        elif key == "new":
            result[key] = bool(created_at and created_at >= day_start)
        elif key == "returning":
            result[key] = bool(
                last_login_at
                and last_login_at >= day_start
                and prev_login_at is not None
                and prev_login_at <= cutoff_7
            )
        elif key == "active":
            result[key] = bool(
                last_login_at
                and last_login_at >= day_start
                and created_at
                and created_at < day_start
                and (prev_login_at is None or prev_login_at > cutoff_7)
            )
        elif key == "dau":
            result[key] = bool(last_login_at and last_login_at >= day_start)
        elif key in ("silent_7", "silent_14", "silent_30"):
            days = int(key.split("_")[1])
            result[key] = bool(last_login_at is not None and last_login_at < moment - timedelta(days=days))
        elif key == "never_login":
            result[key] = last_login_at is None
    return result


def user_matches_segments(
    db: Session,
    user_id: int,
    segment_keys: list[str],
    *,
    now: Optional[datetime] = None,
) -> bool:
    """按用户当前状态实时判断是否属于任一分群（用于动态分群站内通知）。"""
    result = user_segment_map(db, user_id, segment_keys, now=now)
    return any(result.values())


def send_notice(
    db: Session,
    segment: str,
    payload: dict[str, Any],
    *,
    created_by: Optional[int] = None,
) -> dict[str, Any]:
    """向分群发送站内通知；今日类分群可开启覆盖今天后续登录的用户（动态分群）。"""
    from backend.app.services.wechat import mini_notices

    if segment not in SEGMENT_KEYS or segment == "total":
        raise ValueError("不支持的分群")
    auto_repeat = bool(payload.get("auto_repeat"))
    if auto_repeat and segment not in AUTO_REPEAT_SEGMENTS:
        raise ValueError("仅今日登录类分群（今日登录/新增/回流/活跃）支持覆盖今天后续登录用户")
    user_ids = segment_user_ids(db, segment)
    if not user_ids and not auto_repeat:
        raise ValueError("该分群暂无用户")
    data = {
        "title": payload.get("title") or "",
        "body": payload.get("body") or "",
        "level": payload.get("level") or "info",
        "scope": "segment" if auto_repeat else "users",
        "target_segments": [segment] if auto_repeat else None,
        "target_user_ids": None if auto_repeat else user_ids,
        "show_inbox": bool(payload.get("show_inbox", True)),
        "show_popup": bool(payload.get("show_popup", False)),
        "show_banner": bool(payload.get("show_banner", False)),
        "popup_policy": payload.get("popup_policy") or "once",
        "action_type": payload.get("action_type") or "none",
        "action_value": payload.get("action_value") or "",
        "enabled": bool(payload.get("enabled", True)),
    }
    result = mini_notices.create_notice(db, data, created_by=created_by)
    result["recipients"] = len(user_ids)
    result["auto_repeat"] = auto_repeat
    result["covers_later_today"] = auto_repeat
    return result


def _grant_item(
    db: Session,
    user_ids: list[int],
    item_id: str,
    quantity: int,
    *,
    unlock_validity: str = "",
) -> dict[str, Any]:
    """按积分商品能力给分群用户直接发放：解锁次数 / 补签卡。"""
    from backend.app.services.wechat import mini_growth

    meta = mini_growth.DEFAULT_SPEND_BY_ID.get(item_id) or {}
    category = str(meta.get("category") or mini_growth.LEGACY_SPEND_CATEGORY.get(item_id) or "")
    validity = ""
    if category == "unlock":
        validity = mini_growth.normalize_unlock_validity(
            unlock_validity or meta.get("unlock_validity"),
            mini_growth.UNLOCK_VALIDITY_PERMANENT,
        )
        for user_id in user_ids:
            mini_growth.grant_unlock_bonus(db, user_id, quantity, validity=validity)
    elif category == "checkin":
        for user_id in user_ids:
            account = mini_growth._point_account(db, user_id)
            account.makeup_cards = int(account.makeup_cards or 0) + quantity
    else:
        raise ValueError("该商品暂不支持分群发放，请选择解锁次数或补签卡")
    result = {
        "item_id": item_id,
        "item_name": str(meta.get("name") or item_id),
        "category": category,
        "quantity": quantity,
    }
    if validity:
        result["unlock_validity"] = validity
    return result


def _send_gift_to_users(
    db: Session,
    user_ids: list[int],
    payload: dict[str, Any],
    *,
    created_by: Optional[int] = None,
) -> dict[str, Any]:
    """向指定用户 ID 列表发放积分 / 解锁次数 / 补签卡 / 兑换码，并同步发一条站内通知。"""
    from backend.app.models import WechatMiniUserGroup
    from backend.app.services.wechat import mini_growth, mini_notices

    action = str(payload.get("action") or "").strip()
    if action not in ("points", "unlock", "makeup", "item", "code"):
        raise ValueError("发放类型不支持")
    title = str(payload.get("title") or "").strip()
    body = str(payload.get("body") or "").strip()
    quantity = max(1, min(int(payload.get("quantity") or payload.get("amount") or 1), 100))
    meta: dict[str, Any] = {}
    if action == "points":
        amount = max(1, min(int(payload.get("amount") or 0), 100000))
        reason = str(payload.get("reason") or "分群运营发放积分")[:64]
        for user_id in user_ids:
            mini_growth.add_points(db, user_id, amount, reason)
        db.commit()
        if not title:
            title = "积分奖励到账"
        if not body:
            body = f"你收到 {amount} 积分奖励，可在「积分兑换」中使用。"
        meta = {"amount": amount}
    elif action == "unlock":
        validity = mini_growth.normalize_unlock_validity(
            payload.get("unlock_validity"), mini_growth.UNLOCK_VALIDITY_PERMANENT
        )
        meta = _grant_item(db, user_ids, "extra_unlock", quantity, unlock_validity=validity)
        db.commit()
        validity_text = (
            "永久有效"
            if validity == mini_growth.UNLOCK_VALIDITY_PERMANENT
            else "仅限当日使用，次日失效"
        )
        if not title:
            title = "解锁次数已到账"
        if not body:
            body = f"你收到 {quantity} 次解锁次数（{validity_text}），可在相册解锁页使用。"
    elif action == "makeup":
        meta = _grant_item(db, user_ids, "makeup_card", quantity)
        db.commit()
        if not title:
            title = "补签卡已到账"
        if not body:
            body = f"你收到补签卡 ×{quantity}，可在签到页补签使用。"
    elif action == "item":
        item_id = str(payload.get("item_id") or "").strip()
        if not item_id:
            raise ValueError("请选择要发放的商品")
        meta = _grant_item(
            db,
            user_ids,
            item_id,
            quantity,
            unlock_validity=str(payload.get("unlock_validity") or ""),
        )
        db.commit()
        if not title:
            title = "赠品已到账"
        if not body:
            if meta.get("category") == "unlock":
                validity_text = (
                    "永久有效"
                    if meta.get("unlock_validity") == mini_growth.UNLOCK_VALIDITY_PERMANENT
                    else "仅限当日使用，次日失效"
                )
                body = f"你收到「{meta['item_name']}」×{quantity}（{validity_text}），可在相册解锁页使用。"
            else:
                body = f"你收到「{meta['item_name']}」×{quantity}，可到「我的权益」查看当前权益。"
    else:
        group_id = int(payload.get("group_id") or 0)
        if group_id <= 0:
            raise ValueError("请选择要发放的用户组")
        group = db.get(WechatMiniUserGroup, group_id)
        if group is None:
            raise ValueError("用户组不存在")
        days = max(0, min(int(payload.get("expires_days") or 0), 3650))
        max_uses = max(1, min(int(payload.get("max_uses") or len(user_ids)), len(user_ids)))
        code_payload = mini_growth.create_code(
            db,
            group.account_id,
            group_id,
            max_uses=max_uses,
            expires_days=days,
        )
        code = str(code_payload.get("code") or "")
        if not title:
            title = f"专属兑换码：{group.name}"
        if not body:
            valid = f"有效期 {days} 天" if days else "长期有效"
            body = f"兑换码 {code}，可在小程序「用户组兑换」中领取「{group.name}」，{valid}。"
        meta = {
            "code": code,
            "group_id": group_id,
            "group_name": group.name,
            "max_uses": max_uses,
        }
    data = {
        "title": title,
        "body": body,
        "level": payload.get("level") or "success",
        "scope": "users",
        "target_user_ids": user_ids,
        "show_inbox": bool(payload.get("show_inbox", True)),
        "show_popup": bool(payload.get("show_popup", True)),
        "show_banner": bool(payload.get("show_banner", False)),
        "popup_policy": payload.get("popup_policy") or "once",
        "action_type": payload.get("action_type") or ("privileges" if action in ("item", "unlock", "makeup") else "none"),
        "action_value": payload.get("action_value") or "",
        "enabled": True,
    }
    result = mini_notices.create_notice(db, data, created_by=created_by)
    result.update({"recipients": len(user_ids), "granted": len(user_ids), "action": action, **meta})
    return result


def _campaign_end_at(now: datetime, raw: Any) -> datetime:
    if raw:
        text = str(raw).strip().replace("Z", "+00:00")
        try:
            value = datetime.fromisoformat(text)
            if value.tzinfo is not None:
                from backend.app.core.time import SHANGHAI_TZ

                value = value.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
            if value > now:
                return value
        except ValueError:
            pass
    return now.replace(hour=23, minute=59, second=59, microsecond=999999)


def _campaign_dict(db: Session, row: WechatMiniSegmentCampaign) -> dict[str, Any]:
    payload = row.payload if isinstance(row.payload, dict) else {}
    action = str(payload.get("action") or "")
    granted = int(
        db.scalar(
            select(func.count())
            .select_from(WechatMiniSegmentCampaignGrant)
            .where(
                WechatMiniSegmentCampaignGrant.campaign_id == row.id,
                WechatMiniSegmentCampaignGrant.status == "granted",
            )
        )
        or 0
    )
    return {
        "id": row.id,
        "segment": row.segment or "",
        "segment_label": SEGMENT_LABELS.get(row.segment or "", row.segment or ""),
        "action": action,
        "action_label": GIFT_ACTION_LABELS.get(action, action),
        "title": str(payload.get("title") or ""),
        "body": str(payload.get("body") or ""),
        "start_at": _iso(row.start_at),
        "end_at": _iso(row.end_at),
        "enabled": bool(row.enabled),
        "granted_count": granted,
        "created_at": _iso(row.created_at),
    }


def send_gift(
    db: Session,
    segment: str,
    payload: dict[str, Any],
    *,
    created_by: Optional[int] = None,
) -> dict[str, Any]:
    """向分群当前用户发放奖励；开启 auto_repeat 时，今天后续进入该分群的用户登录会自动补发。"""
    auto_repeat = bool(payload.get("auto_repeat"))
    if auto_repeat and segment not in AUTO_REPEAT_SEGMENTS:
        raise ValueError("仅今日登录类分群（今日登录/新增/回流/活跃）支持后续登录自动补发")
    user_ids = segment_user_ids(db, segment)
    if not user_ids and not auto_repeat:
        raise ValueError("该分群暂无用户")
    if not auto_repeat:
        return _send_gift_to_users(db, user_ids, payload, created_by=created_by)
    action = str(payload.get("action") or "").strip()
    if action not in ("points", "unlock", "makeup", "item", "code"):
        raise ValueError("发放类型不支持")
    now = shanghai_now()
    end_at = _campaign_end_at(now, payload.get("end_at"))
    stored_payload = {k: v for k, v in payload.items() if k not in ("auto_repeat", "end_at")}
    campaign = WechatMiniSegmentCampaign(
        segment=segment,
        payload=stored_payload,
        start_at=now,
        end_at=end_at,
        enabled=True,
        created_by=created_by,
    )
    db.add(campaign)
    try:
        db.flush()
        if user_ids:
            result = _send_gift_to_users(db, user_ids, payload, created_by=created_by)
        else:
            result = {"recipients": 0, "granted": 0, "action": action}
        for user_id in user_ids:
            db.add(
                WechatMiniSegmentCampaignGrant(
                    campaign_id=campaign.id,
                    user_id=int(user_id),
                    status="granted",
                    note="发放时已到账",
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    result.update({
        "campaign_id": campaign.id,
        "auto_repeat": True,
        "auto_repeat_until": end_at.isoformat(),
    })
    return result


def apply_login_campaigns(db: Session, user: WechatMiniUser) -> list[dict[str, Any]]:
    """登录事件触发：今日登录类分群活动对今天后续登录的用户自动补发奖励和通知。"""
    from loguru import logger

    now = shanghai_now()
    campaigns = db.scalars(
        select(WechatMiniSegmentCampaign)
        .where(
            WechatMiniSegmentCampaign.enabled.is_(True),
            WechatMiniSegmentCampaign.start_at <= now,
            WechatMiniSegmentCampaign.end_at >= now,
        )
        .order_by(WechatMiniSegmentCampaign.id.asc())
    ).all()
    results: list[dict[str, Any]] = []
    for campaign in campaigns:
        try:
            condition = segment_condition(campaign.segment, now)
            if condition is None:
                continue
            matched = db.scalar(
                select(WechatMiniUser.id).where(
                    and_(WechatMiniUser.id == int(user.id), condition)
                )
            )
            if not matched:
                continue
            existing = db.scalar(
                select(WechatMiniSegmentCampaignGrant.id).where(
                    WechatMiniSegmentCampaignGrant.campaign_id == campaign.id,
                    WechatMiniSegmentCampaignGrant.user_id == int(user.id),
                )
            )
            if existing:
                continue
            payload = dict(campaign.payload or {})
            try:
                _send_gift_to_users(db, [int(user.id)], payload, created_by=campaign.created_by)
                db.add(
                    WechatMiniSegmentCampaignGrant(
                        campaign_id=campaign.id,
                        user_id=int(user.id),
                        status="granted",
                    )
                )
                db.commit()
                results.append({"campaign_id": campaign.id, "status": "granted"})
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                try:
                    db.add(
                        WechatMiniSegmentCampaignGrant(
                            campaign_id=campaign.id,
                            user_id=int(user.id),
                            status="failed",
                            note=str(exc)[:500],
                        )
                    )
                    db.commit()
                except Exception:  # noqa: BLE001
                    db.rollback()
                logger.warning(f"分群补发失败 campaign={campaign.id} user={user.id}: {exc}")
                results.append({"campaign_id": campaign.id, "status": "failed"})
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(f"分群补发检查失败 campaign={campaign.id}: {exc}")
    return results


def _record_maintenance_markers(
    db: Session,
    targets: list[dict[str, Any]],
    marker_type: str,
    *,
    created_by: Optional[int] = None,
    note: str = "",
) -> int:
    """在既有反馈表中写入升级补偿处理标记，避免新增表结构。"""
    from backend.app.models import WechatMiniFeedback

    now = shanghai_now()
    seen: set[tuple[int, str]] = set()
    count = 0
    for item in targets or []:
        uid = str(item.get("uid") or "").strip()[:32]
        try:
            user_id = max(0, int(item.get("user_id") or 0))
        except (TypeError, ValueError):
            user_id = 0
        if not user_id and not uid:
            continue
        key = (user_id, uid)
        if key in seen:
            continue
        seen.add(key)
        db.add(
            WechatMiniFeedback(
                user_id=user_id,
                uid=uid,
                nickname=str(item.get("nickname") or "")[:64],
                page="admin:maintenance",
                error_type=marker_type,
                error_message=str(note or "")[:200],
                error_detail=json.dumps({"created_by": created_by}, ensure_ascii=False),
                created_at=now,
            )
        )
        count += 1
    return count


def ignore_maintenance_users(
    db: Session,
    targets: list[dict[str, Any]],
    *,
    created_by: Optional[int] = None,
) -> dict[str, Any]:
    from backend.app.models import WechatMiniUser

    normalized: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for item in targets if isinstance(targets, list) else []:
        if not isinstance(item, dict):
            continue
        uid = str(item.get("uid") or "").strip()[:32]
        try:
            user_id = max(0, int(item.get("user_id") or 0))
        except (TypeError, ValueError):
            user_id = 0
        if not user_id and not uid:
            continue
        key = (user_id, uid)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(
            {
                "user_id": user_id,
                "uid": uid,
                "nickname": str(item.get("nickname") or "")[:64],
            }
        )
    if not normalized:
        raise ValueError("请选择要忽略的用户")
    if len(normalized) > 500:
        raise ValueError("单次最多处理 500 位用户")
    ids = [item["user_id"] for item in normalized if item["user_id"] > 0]
    uids = [item["uid"].upper() for item in normalized if item["uid"]]
    by_id: dict[int, WechatMiniUser] = {}
    by_uid: dict[str, WechatMiniUser] = {}
    if ids:
        for user in db.scalars(select(WechatMiniUser).where(WechatMiniUser.id.in_(ids))).all():
            by_id[int(user.id)] = user
    if uids:
        for user in db.scalars(
            select(WechatMiniUser).where(func.upper(WechatMiniUser.uid).in_(uids))
        ).all():
            by_uid[str(user.uid or "").upper()] = user
    for item in normalized:
        user = by_id.get(item["user_id"]) if item["user_id"] else None
        if user is None and item["uid"]:
            user = by_uid.get(item["uid"].upper())
        if user is None:
            continue
        if item["user_id"] <= 0:
            item["user_id"] = int(user.id)
        if not item["uid"]:
            item["uid"] = str(user.uid or "")
        if not item["nickname"]:
            item["nickname"] = str(user.nickname or "")[:64]
    count = _record_maintenance_markers(
        db,
        normalized,
        _MAINTENANCE_IGNORED_MARKER,
        created_by=created_by,
        note="管理员已忽略升级补偿",
    )
    db.commit()
    return {"ignored": count}


def _looks_like_maintenance_compensation(notice: Any) -> bool:
    title = str(getattr(notice, "title", "") or "").strip()
    body = str(getattr(notice, "body", "") or "")
    if "系统升级补偿" in title:
        return True
    return ("升级维护" in body and "补偿" in body) or ("系统升级" in body and "补偿" in body)


def maintenance_affected_users(
    db: Session, *, days: int = 7, limit: int = 100
) -> dict[str, Any]:
    """汇总系统升级/维护期间请求失败的小程序用户，并附带未发放/已发放/已忽略状态。"""
    from backend.app.models import WechatMiniFeedback, WechatMiniNotice

    days = max(1, min(90, int(days or 7)))
    limit = max(1, min(500, int(limit or 100)))
    since = shanghai_now() - timedelta(days=days)
    rows = db.execute(
        select(
            WechatMiniFeedback.user_id,
            WechatMiniFeedback.uid,
            func.max(WechatMiniFeedback.nickname),
            func.count(WechatMiniFeedback.id),
            func.min(WechatMiniFeedback.created_at),
            func.max(WechatMiniFeedback.created_at),
        )
        .where(
            WechatMiniFeedback.error_type == "maintenance_hit",
            WechatMiniFeedback.created_at >= since,
        )
        .group_by(WechatMiniFeedback.user_id, WechatMiniFeedback.uid)
        .order_by(func.max(WechatMiniFeedback.created_at).desc())
        .limit(limit)
    ).all()

    by_id: dict[int, tuple[Any, int, int, str]] = {}
    by_uid: dict[str, tuple[Any, int, int, str]] = {}

    def put_event(user_id: int, uid: str, status: str, when: Any, priority: int, event_id: int) -> None:
        if when is None:
            return
        event = (when, priority, int(event_id or 0), status)

        def is_newer(candidate: tuple[Any, int, int, str], current: Optional[tuple[Any, int, int, str]]) -> bool:
            if current is None:
                return True
            return (candidate[0], candidate[1], candidate[2]) > (current[0], current[1], current[2])

        if user_id > 0:
            old = by_id.get(user_id)
            if is_newer(event, old):
                by_id[user_id] = event
        uid_text = str(uid or "").strip()
        if uid_text:
            old = by_uid.get(uid_text)
            if is_newer(event, old):
                by_uid[uid_text] = event

    marker_rows = db.scalars(
        select(WechatMiniFeedback)
        .where(
            WechatMiniFeedback.error_type.in_(_MAINTENANCE_MARKER_TYPES),
            WechatMiniFeedback.created_at >= since,
        )
        .order_by(WechatMiniFeedback.created_at.asc(), WechatMiniFeedback.id.asc())
    ).all()
    for row in marker_rows:
        status_value = "issued" if row.error_type == _MAINTENANCE_ISSUED_MARKER else "ignored"
        put_event(int(row.user_id or 0), row.uid or "", status_value, row.created_at, 2, int(row.id or 0))

    notices = db.scalars(
        select(WechatMiniNotice)
        .where(
            WechatMiniNotice.created_at >= since,
            WechatMiniNotice.scope == "users",
        )
        .order_by(WechatMiniNotice.created_at.asc(), WechatMiniNotice.id.asc())
        .limit(1000)
    ).all()
    for notice in notices:
        if not _looks_like_maintenance_compensation(notice):
            continue
        for value in notice.target_user_ids or []:
            try:
                target_id = int(value)
            except (TypeError, ValueError):
                continue
            if target_id > 0:
                put_event(target_id, "", "issued", notice.created_at, 1, int(notice.id or 0))

    items: list[dict[str, Any]] = []
    status_counts = {"pending": 0, "issued": 0, "ignored": 0}
    for user_id, uid, nickname, count, first_at, last_at in rows:
        rows_detail = db.scalars(
            select(WechatMiniFeedback)
            .where(
                WechatMiniFeedback.error_type == "maintenance_hit",
                WechatMiniFeedback.user_id == int(user_id or 0),
                WechatMiniFeedback.uid == (uid or ""),
                WechatMiniFeedback.created_at >= since,
            )
            .order_by(WechatMiniFeedback.id.desc())
            .limit(30)
        ).all()
        pages: list[str] = []
        for row in rows_detail:
            candidates: list[str] = []
            if row.page:
                candidates.append(str(row.page))
            try:
                detail = json.loads(row.error_detail or "{}")
                if isinstance(detail, dict):
                    for hit in detail.get("hits") or []:
                        if not isinstance(hit, dict):
                            continue
                        if hit.get("page"):
                            candidates.append(str(hit.get("page")))
                        elif hit.get("path"):
                            candidates.append(str(hit.get("path")))
            except Exception:
                pass
            for value in candidates:
                value = value.strip()[:120]
                if value and value not in pages:
                    pages.append(value)
                if len(pages) >= 10:
                    break
            if len(pages) >= 10:
                break
        candidates_event: list[tuple[Any, int, int, str]] = []
        if int(user_id or 0) > 0:
            event = by_id.get(int(user_id or 0))
            if event is not None:
                candidates_event.append(event)
        if uid:
            event = by_uid.get(str(uid))
            if event is not None:
                candidates_event.append(event)
        latest_event = max(candidates_event, key=lambda item: (item[0], item[1], item[2])) if candidates_event else None
        status_value = "pending"
        handled_at = None
        if latest_event is not None and last_at is not None and latest_event[0] >= last_at:
            status_value = latest_event[3]
            handled_at = _iso(latest_event[0])
        status_counts[status_value] = status_counts.get(status_value, 0) + 1
        items.append(
            {
                "user_id": int(user_id or 0),
                "uid": uid or "",
                "nickname": nickname or "",
                "hit_count": int(count or 0),
                "first_at": _iso(first_at),
                "last_at": _iso(last_at),
                "pages": pages,
                "status": status_value,
                "status_label": MAINTENANCE_STATUS_LABELS.get(status_value, status_value),
                "handled_at": handled_at,
            }
        )
    return {"items": items, "total": len(items), "days": days, "status_counts": status_counts}


def list_campaigns(db: Session, *, limit: int = 50) -> dict[str, Any]:
    rows = db.scalars(
        select(WechatMiniSegmentCampaign)
        .order_by(WechatMiniSegmentCampaign.id.desc())
        .limit(max(1, min(200, int(limit or 50))))
    ).all()
    return {"items": [_campaign_dict(db, row) for row in rows]}


def disable_campaign(db: Session, campaign_id: int) -> dict[str, Any]:
    row = db.get(WechatMiniSegmentCampaign, int(campaign_id or 0))
    if row is None:
        raise ValueError("补发活动不存在")
    row.enabled = False
    db.commit()
    return _campaign_dict(db, row)


def send_gift_to_users(
    db: Session,
    payload: dict[str, Any],
    *,
    created_by: Optional[int] = None,
) -> dict[str, Any]:
    """按 UID 或用户 ID 定向发放奖励（指定个别人）。"""
    raw_uids = payload.get("uids") if isinstance(payload.get("uids"), list) else []
    raw_ids = payload.get("user_ids") if isinstance(payload.get("user_ids"), list) else []
    uids: list[str] = []
    for value in raw_uids:
        text = str(value or "").strip().upper()
        if text and text not in uids:
            uids.append(text[:32])
    ids: list[int] = []
    for value in raw_ids:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0 and number not in ids:
            ids.append(number)
    if not uids and not ids:
        raise ValueError("请填写要发放的用户 UID")
    if len(uids) + len(ids) > 500:
        raise ValueError("单次最多向 500 位用户发放")
    clauses = []
    if uids:
        clauses.append(WechatMiniUser.uid.in_(uids))
    if ids:
        clauses.append(WechatMiniUser.id.in_(ids))
    users = db.scalars(select(WechatMiniUser).where(or_(*clauses))).all()
    if not users:
        raise ValueError("未找到对应用户，请检查 UID")
    user_ids = [int(user.id) for user in users]
    result = _send_gift_to_users(db, user_ids, payload, created_by=created_by)
    if payload.get("maintenance_compensation"):
        try:
            _record_maintenance_markers(
                db,
                [
                    {
                        "user_id": int(user.id),
                        "uid": str(user.uid or ""),
                        "nickname": str(user.nickname or ""),
                    }
                    for user in users
                ],
                _MAINTENANCE_ISSUED_MARKER,
                created_by=created_by,
                note="系统升级补偿已发放",
            )
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(f"maintenance compensation marker failed: {exc}")
    found_uids = {str(user.uid or "").upper() for user in users if user.uid}
    missing = [uid for uid in uids if uid not in found_uids]
    result["uids"] = [str(user.uid or "") for user in users if user.uid]
    if missing:
        result["missing"] = missing[:50]
    return result


def list_gift_groups(db: Session) -> dict[str, Any]:
    """可发放兑换码的用户组列表（含所属账号，供后台选择）。"""
    from backend.app.models import WechatMiniUserGroup

    rows = db.scalars(
        select(WechatMiniUserGroup).order_by(
            WechatMiniUserGroup.account_id.asc(), WechatMiniUserGroup.id.asc()
        )
    ).all()
    items = [
        {
            "id": row.id,
            "name": row.name,
            "account_id": row.account_id,
            "is_default": bool(row.is_default),
        }
        for row in rows
    ]
    return {"items": items}
