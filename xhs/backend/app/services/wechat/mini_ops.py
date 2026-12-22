from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniAlbumUnlockCode,
    WechatMiniNotifyBinding,
    WechatMiniSegmentGrant,
    WechatMiniSegmentRule,
    WechatMiniSegmentRun,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatSubscriber,
    WechatSubscribeConsent,
    WechatSubscribeTemplate,
)
from backend.app.services.wechat import mini_segments

LOGIN_SEGMENTS = {"new", "returning", "active", "dau"}
SCHEDULE_SEGMENTS = {"silent_7", "silent_14", "silent_30", "never_login"}
ALL_SEGMENTS = LOGIN_SEGMENTS | SCHEDULE_SEGMENTS
REWARD_TYPES = ("points", "unlock", "makeup", "group", "item", "group_code", "album_code")
GLOBAL_RECALL_DAYS = 7
DEFAULT_RUN_HOUR = 9
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

DEFAULT_BINDINGS = [
    {"button_key": "unlock_ad", "label": "解锁看广告", "channel": "mini", "sort": 10},
    {"button_key": "upload", "label": "上传素材", "channel": "mini", "sort": 20},
    {"button_key": "checkin", "label": "每日签到", "channel": "mini", "sort": 30},
    {"button_key": "share", "label": "分享好友", "channel": "mini", "sort": 40},
    {"button_key": "mine_notify", "label": "个人中心通知开关", "channel": "mini", "sort": 50},
    {"button_key": "comeback", "label": "回归召回提醒", "channel": "both", "sort": 60},
]


def _today_key(moment: Optional[datetime] = None) -> str:
    return (moment or shanghai_now()).strftime("%Y-%m-%d")


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _parse_dt(value: Any) -> Optional[datetime]:
    if not value:
        return None
    parsed = value
    if not isinstance(parsed, datetime):
        text = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
    if parsed.tzinfo is not None:
        from backend.app.core.time import SHANGHAI_TZ

        parsed = parsed.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return parsed


def _state_exp() -> int:
    from backend.app.core.time import SHANGHAI_TZ

    return int((shanghai_now().replace(tzinfo=SHANGHAI_TZ) + timedelta(minutes=10)).timestamp())


def _normalize_segments(raw: Any) -> list[str]:
    items = raw if isinstance(raw, list) else []
    result: list[str] = []
    for item in items:
        key = str(item or "").strip()
        if key and key not in result:
            result.append(key)
    return result


def _rule_dict(row: WechatMiniSegmentRule) -> dict[str, Any]:
    return {
        "id": row.id,
        "account_id": row.account_id,
        "name": row.name or "",
        "segments": row.segments or [],
        "trigger_mode": row.trigger_mode,
        "reward_type": row.reward_type,
        "reward_payload": row.reward_payload or {},
        "return_days": int(row.return_days or 7),
        "cooldown_days": int(row.cooldown_days or 0),
        "daily_cap": int(row.daily_cap or 0),
        "notify_enabled": bool(row.notify_enabled),
        "notify_button_key": row.notify_button_key or "",
        "start_at": _iso(row.start_at),
        "end_at": _iso(row.end_at),
        "priority": int(row.priority or 0),
        "enabled": bool(row.enabled),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _grant_dict(row: WechatMiniSegmentGrant, rule_name: str = "") -> dict[str, Any]:
    return {
        "id": row.id,
        "rule_id": row.rule_id,
        "rule_name": rule_name,
        "user_id": row.user_id,
        "segment": row.segment,
        "grant_date": row.grant_date,
        "reward_type": row.reward_type,
        "reward_payload": row.reward_payload or {},
        "status": row.status,
        "note": row.note or "",
        "created_at": _iso(row.created_at),
    }


def _binding_dict(row: WechatMiniNotifyBinding) -> dict[str, Any]:
    return {
        "id": row.id,
        "account_id": row.account_id,
        "button_key": row.button_key,
        "label": row.label or "",
        "channel": row.channel,
        "mini_template_id": row.mini_template_id or "",
        "official_template_id": row.official_template_id or "",
        "page": row.page or "",
        "title": row.title or "",
        "content": row.content or "",
        "data_json": row.data_json or {},
        "enabled": bool(row.enabled),
        "sort": int(row.sort or 0),
        "updated_at": _iso(row.updated_at),
    }


def _validate_reward(reward_type: str, payload: dict[str, Any]) -> None:
    if reward_type not in REWARD_TYPES:
        raise ValueError("奖励类型不支持")
    if reward_type == "points":
        amount = int(payload.get("amount") or 0)
        if amount < 1 or amount > 100000:
            raise ValueError("积分数量需在 1-100000 之间")
    elif reward_type in ("unlock", "makeup"):
        amount = int(payload.get("amount") or 0)
        if amount < 1 or amount > 100:
            raise ValueError("奖励数量需在 1-100 之间")
    elif reward_type == "group":
        if int(payload.get("group_id") or 0) <= 0:
            raise ValueError("请选择试用用户组")
        days = int(payload.get("days") or 7)
        if days < 1 or days > 3650:
            raise ValueError("试用天数需在 1-3650 之间")
    elif reward_type == "item":
        if not str(payload.get("item_id") or "").strip():
            raise ValueError("请选择发放商品")
        qty = int(payload.get("quantity") or 1)
        if qty < 1 or qty > 100:
            raise ValueError("商品数量需在 1-100 之间")
    elif reward_type == "group_code":
        if int(payload.get("group_id") or 0) <= 0:
            raise ValueError("请选择兑换码对应的用户组")
        days = int(payload.get("expires_days") or 0)
        if days < 0 or days > 3650:
            raise ValueError("有效期需在 0-3650 天之间")
    elif reward_type == "album_code":
        if int(payload.get("binding_id") or 0) <= 0:
            raise ValueError("请选择相册解锁码对应的相册")
        days = int(payload.get("expires_days") or 0)
        if days < 0 or days > 3650:
            raise ValueError("有效期需在 0-3650 天之间")


def _validate_rule(payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("请填写规则名称")
    segments = _normalize_segments(payload.get("segments"))
    if not segments:
        raise ValueError("请至少选择一个分群")
    for segment in segments:
        if segment not in ALL_SEGMENTS:
            raise ValueError(f"不支持的分群: {segment}")
    trigger_mode = str(payload.get("trigger_mode") or "login").strip()
    if trigger_mode not in ("login", "schedule"):
        raise ValueError("触发模式不支持")
    if trigger_mode == "login" and any(item in SCHEDULE_SEGMENTS for item in segments):
        raise ValueError("沉默与从未登录分群只支持定时触发")
    if trigger_mode == "schedule" and any(item in LOGIN_SEGMENTS for item in segments):
        raise ValueError("新增/回流/活跃/登录分群只支持登录触发")
    reward_type = str(payload.get("reward_type") or "points").strip()
    reward_payload = payload.get("reward_payload") or {}
    if not isinstance(reward_payload, dict):
        raise ValueError("奖励参数格式不正确")
    reward_payload = dict(reward_payload)
    _validate_reward(reward_type, reward_payload)
    if reward_type == "unlock" or "unlock_validity" in reward_payload:
        validity = str(reward_payload.get("unlock_validity") or "permanent").strip().lower()
        if validity not in ("day", "permanent"):
            raise ValueError("解锁次数有效期仅支持 day 或 permanent")
        reward_payload["unlock_validity"] = validity
    start_at = _parse_dt(payload.get("start_at"))
    end_at = _parse_dt(payload.get("end_at"))
    if start_at and end_at and end_at <= start_at:
        raise ValueError("结束时间需晚于开始时间")
    return {
        "name": name[:64],
        "segments": segments,
        "trigger_mode": trigger_mode,
        "reward_type": reward_type,
        "reward_payload": reward_payload,
        "return_days": max(1, min(int(payload.get("return_days") or 7), 3650)),
        "cooldown_days": max(0, min(int(payload.get("cooldown_days") or 0), 3650)),
        "daily_cap": max(0, int(payload.get("daily_cap") or 0)),
        "notify_enabled": bool(payload.get("notify_enabled", False)),
        "notify_button_key": str(payload.get("notify_button_key") or "")[:32],
        "start_at": start_at,
        "end_at": end_at,
        "priority": int(payload.get("priority") or 0),
        "enabled": bool(payload.get("enabled", True)),
    }


def list_rules(db: Session, *, account_id: int = 0) -> dict[str, Any]:
    rows = db.scalars(
        select(WechatMiniSegmentRule)
        .where(WechatMiniSegmentRule.account_id == account_id)
        .order_by(
            WechatMiniSegmentRule.enabled.desc(),
            WechatMiniSegmentRule.priority.desc(),
            WechatMiniSegmentRule.id.desc(),
        )
    ).all()
    return {"items": [_rule_dict(row) for row in rows]}


def save_rule(
    db: Session,
    payload: dict[str, Any],
    *,
    operator_id: Optional[int] = None,
    rule_id: Optional[int] = None,
) -> dict[str, Any]:
    data = _validate_rule(payload)
    if rule_id:
        row = db.get(WechatMiniSegmentRule, rule_id)
        if row is None:
            raise ValueError("规则不存在")
    else:
        row = WechatMiniSegmentRule(account_id=int(payload.get("account_id") or 0), created_by=operator_id)
        db.add(row)
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return _rule_dict(row)


def toggle_rule(db: Session, rule_id: int) -> dict[str, Any]:
    row = db.get(WechatMiniSegmentRule, rule_id)
    if row is None:
        raise ValueError("规则不存在")
    row.enabled = not bool(row.enabled)
    db.commit()
    db.refresh(row)
    return _rule_dict(row)


def delete_rule(db: Session, rule_id: int) -> None:
    row = db.get(WechatMiniSegmentRule, rule_id)
    if row is None:
        raise ValueError("规则不存在")
    db.delete(row)
    db.commit()


def list_grants(
    db: Session,
    *,
    rule_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    page = max(1, int(page or 1))
    page_size = min(100, max(1, int(page_size or 20)))
    statement = select(WechatMiniSegmentGrant, WechatMiniSegmentRule.name).outerjoin(
        WechatMiniSegmentRule, WechatMiniSegmentRule.id == WechatMiniSegmentGrant.rule_id
    )
    if rule_id:
        statement = statement.where(WechatMiniSegmentGrant.rule_id == rule_id)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniSegmentGrant.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [_grant_dict(grant, name or "") for grant, name in rows]
    user_ids = {int(item["user_id"] or 0) for item in items if int(item.get("user_id") or 0) > 0}
    user_map: dict[int, WechatMiniUser] = {}
    if user_ids:
        for user in db.scalars(
            select(WechatMiniUser).where(WechatMiniUser.id.in_(list(user_ids)))
        ).all():
            user_map[int(user.id)] = user
    for item in items:
        user = user_map.get(int(item.get("user_id") or 0))
        item["user_uid"] = str(user.uid or "") if user is not None else ""
        item["user_nickname"] = str(user.nickname or "") if user is not None else ""
    return {
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "items": items,
    }


def _rule_active(rule: WechatMiniSegmentRule, now: datetime) -> bool:
    if not rule.enabled:
        return False
    if rule.start_at and now < rule.start_at:
        return False
    if rule.end_at and now > rule.end_at:
        return False
    return True


def _segment_matches(
    db: Session, user_id: int, segment: str, now: datetime, return_days: int
) -> bool:
    if segment == "returning":
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        condition = and_(
            WechatMiniUser.id == user_id,
            WechatMiniUser.last_login_at >= day_start,
            WechatMiniUser.prev_login_at.is_not(None),
            WechatMiniUser.prev_login_at <= now - timedelta(days=max(1, int(return_days or 7))),
        )
    else:
        base = mini_segments.segment_condition(segment, now)
        if base is None:
            condition = WechatMiniUser.id == user_id
        else:
            condition = and_(WechatMiniUser.id == user_id, base)
    return db.scalar(select(WechatMiniUser.id).where(condition)) is not None


def _match_segment(
    db: Session, user_id: int, segments: list[str], now: datetime, return_days: int
) -> Optional[str]:
    for segment in segments:
        if _segment_matches(db, user_id, segment, now, return_days):
            return segment
    return None


def _last_recall_at(db: Session, user_id: int) -> Optional[datetime]:
    return db.scalar(
        select(func.max(WechatMiniSegmentGrant.created_at))
        .join(WechatMiniSegmentRule, WechatMiniSegmentRule.id == WechatMiniSegmentGrant.rule_id)
        .where(
            WechatMiniSegmentGrant.user_id == user_id,
            WechatMiniSegmentGrant.status == "granted",
            WechatMiniSegmentRule.trigger_mode == "schedule",
        )
    )


def _generate_album_code(db: Session) -> str:
    for _ in range(12):
        value = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(10))
        exists = db.scalar(
            select(WechatMiniAlbumUnlockCode.id).where(WechatMiniAlbumUnlockCode.code == value)
        )
        if not exists:
            return value
    raise ValueError("生成相册解锁码失败，请重试")


def grant_reward(db: Session, user_id: int, rule: WechatMiniSegmentRule) -> dict[str, Any]:
    from backend.app.services.wechat import mini_growth

    payload = rule.reward_payload or {}
    reward_type = rule.reward_type
    if reward_type == "points":
        amount = max(1, min(int(payload.get("amount") or 0), 100000))
        mini_growth.add_points(db, user_id, amount, f"分群运营:{rule.name}"[:64])
        return {"amount": amount}
    if reward_type == "unlock":
        amount = max(1, min(int(payload.get("amount") or 0), 100))
        validity = mini_growth.normalize_unlock_validity(
            payload.get("unlock_validity"), mini_growth.UNLOCK_VALIDITY_PERMANENT
        )
        mini_growth.grant_unlock_bonus(db, user_id, amount, validity=validity)
        return {"amount": amount, "unlock_validity": validity}
    if reward_type == "makeup":
        amount = max(1, min(int(payload.get("amount") or 0), 100))
        account = mini_growth._point_account(db, user_id)
        account.makeup_cards = int(account.makeup_cards or 0) + amount
        db.flush()
        return {"amount": amount}
    if reward_type == "group":
        group_id = int(payload.get("group_id") or 0)
        days = max(1, min(int(payload.get("days") or 7), 3650))
        return mini_growth.grant_trial_group(db, user_id, group_id, days)
    if reward_type == "item":
        item_id = str(payload.get("item_id") or "").strip()
        quantity = max(1, min(int(payload.get("quantity") or 1), 100))
        meta = mini_growth.DEFAULT_SPEND_BY_ID.get(item_id) or {}
        category = str(meta.get("category") or mini_growth.LEGACY_SPEND_CATEGORY.get(item_id) or "")
        if category == "unlock":
            validity = mini_growth.normalize_unlock_validity(
                payload.get("unlock_validity") or meta.get("unlock_validity"),
                mini_growth.UNLOCK_VALIDITY_PERMANENT,
            )
            mini_growth.grant_unlock_bonus(db, user_id, quantity, validity=validity)
            return {
                "item_id": item_id,
                "quantity": quantity,
                "category": category,
                "unlock_validity": validity,
            }
        if category == "checkin":
            account = mini_growth._point_account(db, user_id)
            account.makeup_cards = int(account.makeup_cards or 0) + quantity
            db.flush()
            return {"item_id": item_id, "quantity": quantity, "category": category}
        raise ValueError("该商品暂不支持自动发放，请选择解锁次数或补签卡")
    if reward_type == "group_code":
        group_id = int(payload.get("group_id") or 0)
        group = db.get(WechatMiniUserGroup, group_id)
        if group is None:
            raise ValueError("用户组不存在")
        days = max(0, min(int(payload.get("expires_days") or 0), 3650))
        code_payload = mini_growth.create_code(
            db,
            int(group.account_id or 0),
            group_id,
            max_uses=1,
            expires_days=days,
        )
        return {"code": code_payload.get("code"), "group_id": group_id, "group_name": group.name}
    if reward_type == "album_code":
        binding_id = int(payload.get("binding_id") or 0)
        binding = db.get(WechatAlbumBinding, binding_id)
        if binding is None:
            raise ValueError("相册不存在")
        days = max(0, min(int(payload.get("expires_days") or 0), 3650))
        now = shanghai_now()
        code = _generate_album_code(db)
        row = WechatMiniAlbumUnlockCode(
            code=code,
            user_id=user_id,
            rule_id=rule.id,
            binding_id=binding_id,
            expires_at=(now + timedelta(days=days)) if days else None,
            created_at=now,
        )
        db.add(row)
        db.flush()
        return {"code": code, "binding_id": binding_id, "expires_days": days}
    raise ValueError("奖励类型不支持")


def _record_grant(
    db: Session,
    *,
    rule: WechatMiniSegmentRule,
    user_id: int,
    segment: str,
    today: str,
    status: str,
    reward: Optional[dict[str, Any]] = None,
    note: str = "",
) -> None:
    db.add(
        WechatMiniSegmentGrant(
            rule_id=rule.id,
            user_id=user_id,
            segment=segment,
            grant_date=today,
            reward_type=rule.reward_type,
            reward_payload=reward or {},
            status=status,
            note=note[:1000],
        )
    )


def _try_grant(
    db: Session,
    rule: WechatMiniSegmentRule,
    user_id: int,
    segment: str,
    now: datetime,
    *,
    is_schedule: bool,
) -> dict[str, Any]:
    today = _today_key(now)
    existing = db.scalar(
        select(WechatMiniSegmentGrant.id).where(
            WechatMiniSegmentGrant.rule_id == rule.id,
            WechatMiniSegmentGrant.user_id == user_id,
            WechatMiniSegmentGrant.grant_date == today,
        )
    )
    if existing:
        return {"status": "skipped", "reason": "今日已发放"}
    if int(rule.cooldown_days or 0) > 0:
        cutoff = now - timedelta(days=int(rule.cooldown_days or 0))
        recent = db.scalar(
            select(WechatMiniSegmentGrant.id).where(
                WechatMiniSegmentGrant.rule_id == rule.id,
                WechatMiniSegmentGrant.user_id == user_id,
                WechatMiniSegmentGrant.status == "granted",
                WechatMiniSegmentGrant.created_at >= cutoff,
            )
        )
        if recent:
            return {"status": "skipped", "reason": "冷却中"}
    if int(rule.daily_cap or 0) > 0:
        count = db.scalar(
            select(func.count()).select_from(WechatMiniSegmentGrant).where(
                WechatMiniSegmentGrant.rule_id == rule.id,
                WechatMiniSegmentGrant.grant_date == today,
                WechatMiniSegmentGrant.status == "granted",
            )
        )
        if int(count or 0) >= int(rule.daily_cap or 0):
            return {"status": "skipped", "reason": "达到每日上限", "cap": True}
    if is_schedule:
        last = _last_recall_at(db, user_id)
        if last is not None and last >= now - timedelta(days=GLOBAL_RECALL_DAYS):
            return {"status": "skipped", "reason": "全局召回冷却中"}
    try:
        reward = grant_reward(db, user_id, rule)
        _record_grant(
            db,
            rule=rule,
            user_id=user_id,
            segment=segment,
            today=today,
            status="granted",
            reward=reward,
        )
        db.commit()
        return {"status": "granted", "reward": reward}
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        try:
            _record_grant(
                db,
                rule=rule,
                user_id=user_id,
                segment=segment,
                today=today,
                status="failed",
                note=str(exc),
            )
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
        return {"status": "failed", "reason": str(exc)}


def evaluate_login(db: Session, user: WechatMiniUser) -> list[dict[str, Any]]:
    now = shanghai_now()
    rules = db.scalars(
        select(WechatMiniSegmentRule)
        .where(
            WechatMiniSegmentRule.account_id == int(user.account_id or 0),
            WechatMiniSegmentRule.trigger_mode == "login",
            WechatMiniSegmentRule.enabled.is_(True),
        )
        .order_by(WechatMiniSegmentRule.priority.desc(), WechatMiniSegmentRule.id.asc())
    ).all()
    results: list[dict[str, Any]] = []
    for rule in rules:
        if not _rule_active(rule, now):
            continue
        matched = _match_segment(
            db, int(user.id), list(rule.segments or []), now, int(rule.return_days or 7)
        )
        if not matched:
            continue
        outcome = _try_grant(db, rule, int(user.id), matched, now, is_schedule=False)
        outcome.update({"rule_id": rule.id, "rule_name": rule.name, "segment": matched})
        results.append(outcome)
    return results


def run_schedule(db: Session, *, now: Optional[datetime] = None) -> dict[str, Any]:
    moment = now or shanghai_now()
    today = _today_key(moment)
    run = db.scalar(select(WechatMiniSegmentRun).where(WechatMiniSegmentRun.run_date == today))
    if run is not None and run.status == "done":
        return {"run_date": today, "status": "done", "skipped": True}
    if run is None:
        run = WechatMiniSegmentRun(run_date=today, started_at=moment, status="running")
        db.add(run)
        db.flush()
    else:
        run.status = "running"
        run.started_at = moment

    rules = db.scalars(
        select(WechatMiniSegmentRule)
        .where(
            WechatMiniSegmentRule.trigger_mode == "schedule",
            WechatMiniSegmentRule.enabled.is_(True),
        )
        .order_by(WechatMiniSegmentRule.priority.desc(), WechatMiniSegmentRule.id.asc())
    ).all()

    scanned = granted = skipped = failed = 0
    detail: dict[str, Any] = {}
    for rule in rules:
        if not _rule_active(rule, moment):
            continue
        user_ids: list[int] = []
        seen: set[int] = set()
        for segment in rule.segments or []:
            for user_id in mini_segments.segment_user_ids(db, segment):
                if user_id not in seen:
                    seen.add(user_id)
                    user_ids.append(user_id)
        rule_stats = {"scanned": len(user_ids), "granted": 0, "skipped": 0, "failed": 0}
        for user_id in user_ids:
            scanned += 1
            matched = _match_segment(
                db, user_id, list(rule.segments or []), moment, int(rule.return_days or 7)
            ) or (rule.segments[0] if rule.segments else "")
            outcome = _try_grant(db, rule, user_id, matched, moment, is_schedule=True)
            status = outcome.get("status")
            if status == "granted":
                granted += 1
                rule_stats["granted"] += 1
                if rule.notify_enabled:
                    try:
                        notify_comeback(db, rule, user_id)
                    except Exception:  # noqa: BLE001
                        pass
            elif status == "failed":
                failed += 1
                rule_stats["failed"] += 1
            else:
                skipped += 1
                rule_stats["skipped"] += 1
                if outcome.get("cap"):
                    break
        detail[str(rule.id)] = rule_stats

    run.scanned = scanned
    run.granted = granted
    run.skipped = skipped
    run.failed = failed
    run.detail = detail
    run.status = "done"
    run.finished_at = shanghai_now()
    db.commit()
    return {
        "run_date": today,
        "status": "done",
        "scanned": scanned,
        "granted": granted,
        "skipped": skipped,
        "failed": failed,
        "detail": detail,
    }


def _ensure_default_bindings(db: Session, account_id: int) -> None:
    count = db.scalar(
        select(func.count()).select_from(WechatMiniNotifyBinding).where(
            WechatMiniNotifyBinding.account_id == account_id
        )
    )
    if int(count or 0) > 0:
        return
    for item in DEFAULT_BINDINGS:
        db.add(
            WechatMiniNotifyBinding(
                account_id=account_id,
                button_key=item["button_key"],
                label=item["label"],
                channel=item["channel"],
                sort=item["sort"],
                enabled=True,
            )
        )
    db.commit()


def list_bindings(db: Session, *, account_id: int = 0) -> dict[str, Any]:
    _ensure_default_bindings(db, account_id)
    rows = db.scalars(
        select(WechatMiniNotifyBinding)
        .where(WechatMiniNotifyBinding.account_id == account_id)
        .order_by(WechatMiniNotifyBinding.sort.asc(), WechatMiniNotifyBinding.id.asc())
    ).all()
    return {"items": [_binding_dict(row) for row in rows]}


def save_binding(
    db: Session, payload: dict[str, Any], *, binding_id: Optional[int] = None
) -> dict[str, Any]:
    button_key = str(payload.get("button_key") or "").strip()
    if not button_key or not button_key.replace("_", "").isalnum():
        raise ValueError("按钮标识需为字母、数字或下划线")
    channel = str(payload.get("channel") or "mini").strip()
    if channel not in ("mini", "official", "both"):
        raise ValueError("渠道不支持")
    account_id = int(payload.get("account_id") or 0)
    if binding_id:
        row = db.get(WechatMiniNotifyBinding, binding_id)
        if row is None:
            raise ValueError("绑定不存在")
    else:
        row = WechatMiniNotifyBinding(account_id=account_id)
        duplicate = db.scalar(
            select(WechatMiniNotifyBinding.id).where(
                WechatMiniNotifyBinding.account_id == account_id,
                WechatMiniNotifyBinding.button_key == button_key,
            )
        )
        if duplicate:
            raise ValueError("按钮标识已存在")
        db.add(row)
    row.button_key = button_key[:32]
    row.label = str(payload.get("label") or "")[:64]
    row.channel = channel
    row.mini_template_id = str(payload.get("mini_template_id") or "")[:128]
    row.official_template_id = str(payload.get("official_template_id") or "")[:128]
    row.page = str(payload.get("page") or "")[:255]
    row.title = str(payload.get("title") or "")[:128]
    row.content = str(payload.get("content") or "")
    row.data_json = payload.get("data_json") if isinstance(payload.get("data_json"), dict) else {}
    row.enabled = bool(payload.get("enabled", True))
    row.sort = int(payload.get("sort") or 0)
    db.commit()
    db.refresh(row)
    return _binding_dict(row)


def toggle_binding(db: Session, binding_id: int) -> dict[str, Any]:
    row = db.get(WechatMiniNotifyBinding, binding_id)
    if row is None:
        raise ValueError("绑定不存在")
    row.enabled = not bool(row.enabled)
    db.commit()
    db.refresh(row)
    return _binding_dict(row)


def resolve_binding(db: Session, button_key: str, *, account_id: int = 0) -> Optional[dict[str, Any]]:
    if not button_key:
        return None
    _ensure_default_bindings(db, account_id)
    row = db.scalar(
        select(WechatMiniNotifyBinding).where(
            WechatMiniNotifyBinding.account_id == account_id,
            WechatMiniNotifyBinding.button_key == button_key,
        )
    )
    return _binding_dict(row) if row is not None else None


def binding_map(db: Session, *, account_id: int = 0) -> dict[str, Any]:
    _ensure_default_bindings(db, account_id)
    rows = db.scalars(
        select(WechatMiniNotifyBinding).where(
            WechatMiniNotifyBinding.account_id == account_id,
            WechatMiniNotifyBinding.enabled.is_(True),
        )
    ).all()
    return {
        row.button_key: {
            "label": row.label,
            "channel": row.channel,
            "mini_template_id": row.mini_template_id or "",
            "official_template_id": row.official_template_id or "",
            "page": row.page or "",
        }
        for row in rows
    }


def comeback_subscribe(db: Session, session: dict[str, Any], *, base_url: str) -> dict[str, Any]:
    from backend.app.services.wechat import album_links as link_service
    from backend.app.services.wechat import notifications as notify_service

    binding = resolve_binding(db, "comeback")
    mini_template_id = (binding or {}).get("mini_template_id") or ""
    if not mini_template_id:
        templates = notify_service.list_templates(db, channel="mini", account_id=0)
        primaries = [item for item in templates if item.get("is_primary")]
        mini_template_id = (primaries[0] if primaries else templates[0])["template_id"] if templates else ""
    title = str((binding or {}).get("label") or "").strip() or "订阅到货提醒"
    result: dict[str, Any] = {
        "button_key": "comeback",
        "title": title,
        "mini_template_id": mini_template_id,
        "official_url": "",
        "official_hint": "",
    }
    unionid_hash = str(session.get("uh") or "")
    if not unionid_hash:
        result["official_hint"] = "绑定服务号后可订阅服务号提醒"
        return result
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.unionid_hash == unionid_hash,
            WechatSubscriber.subscribed.is_(True),
        )
    )
    if subscriber is None:
        result["official_hint"] = "关注服务号后可订阅服务号提醒"
        return result
    templates = [
        item
        for item in notify_service.list_templates(
            db, channel="official", account_id=subscriber.account_id
        )
        if item.get("is_primary")
    ]
    template_ids = [str(item["template_id"]) for item in templates if item.get("template_id")]
    if not template_ids:
        result["official_hint"] = "服务号暂未同步订阅模板"
        return result
    target = str((binding or {}).get("page") or "pages/index/index")
    token = link_service.sign_state(
        {
            "k": "mini_official_subscribe",
            "a": subscriber.account_id,
            "h": subscriber.openid_hash,
            "u": target,
            "tpl": template_ids,
            "exp": _state_exp(),
        }
    )
    result["official_url"] = f"{base_url.rstrip('/')}/api/wechat/mini/notify/official-subscribe?token={token}"
    return result


def official_subscribe_page(db: Session, token: str) -> tuple[str, int]:
    from backend.app.services.wechat import album_entry as entry_service
    from backend.app.services.wechat import album_links as link_service
    from backend.app.services.wechat import notifications as notify_service

    parsed = link_service.parse_state(token)
    if not parsed or parsed.get("k") != "mini_official_subscribe":
        return ("<html><body>授权链接已过期，请返回小程序重新订阅</body></html>", 400)
    account_id = int(parsed.get("a") or 0)
    templates = [
        item
        for item in notify_service.list_templates(db, channel="official", account_id=account_id)
        if str(item.get("template_id")) in {str(t) for t in (parsed.get("tpl") or [])}
    ]
    if not templates:
        return ("<html><body>服务号暂未配置订阅模板</body></html>", 400)
    state = link_service.sign_state(
        {
            "k": "subscribe",
            "a": account_id,
            "h": str(parsed.get("h") or ""),
            "u": str(parsed.get("u") or "/"),
            "tpl": [str(item.get("template_id")) for item in templates],
            "exp": _state_exp(),
        }
    )
    return entry_service.subscribe_page(
        state=state, target=str(parsed.get("u") or "/"), templates=templates
    )


def notify_comeback(db: Session, rule: WechatMiniSegmentRule, user_id: int) -> dict[str, Any]:
    from backend.app.services.wechat import notifications as notify_service

    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return {"status": "skipped", "reason": "用户不存在"}
    binding = resolve_binding(db, rule.notify_button_key or "comeback")
    if not binding:
        return {"status": "skipped", "reason": "未配置通知绑定"}

    mini_template_id = binding.get("mini_template_id") or ""
    official_template_id = binding.get("official_template_id") or ""
    page = binding.get("page") or "pages/index/index"
    data_json = binding.get("data_json") or {}

    mini_subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == (user.mini_openid_hash or ""),
        )
    )
    official_subscriber = None
    if user.unionid_hash:
        official_subscriber = db.scalar(
            select(WechatSubscriber).where(
                WechatSubscriber.channel == "official",
                WechatSubscriber.unionid_hash == user.unionid_hash,
                WechatSubscriber.subscribed.is_(True),
            )
        )

    channel = ""
    subscriber = None
    template_id = ""
    template = None
    if mini_template_id and mini_subscriber is not None:
        consent = db.scalar(
            select(WechatSubscribeConsent).where(
                WechatSubscribeConsent.subscriber_id == mini_subscriber.id,
                WechatSubscribeConsent.template_id == mini_template_id,
                WechatSubscribeConsent.status == "accept",
            )
        )
        if consent is not None and int(consent.quota or 0) > 0:
            channel = "mini"
            subscriber = mini_subscriber
            template_id = mini_template_id
    if not channel and official_template_id and official_subscriber is not None:
        consent = db.scalar(
            select(WechatSubscribeConsent).where(
                WechatSubscribeConsent.subscriber_id == official_subscriber.id,
                WechatSubscribeConsent.template_id == official_template_id,
                WechatSubscribeConsent.status == "accept",
            )
        )
        if consent is not None:
            channel = "official"
            subscriber = official_subscriber
            template_id = official_template_id
    if not channel or subscriber is None:
        return {"status": "skipped", "reason": "无可用订阅授权"}

    template = db.scalar(
        select(WechatSubscribeTemplate).where(
            WechatSubscribeTemplate.channel == channel,
            WechatSubscribeTemplate.account_id == (subscriber.account_id if channel == "official" else 0),
            WechatSubscribeTemplate.template_id == template_id,
        )
    )
    if template is None:
        return {"status": "skipped", "reason": "通知模板不存在"}
    keys = notify_service._fields(template.content)
    labels = notify_service.field_label_map(template.content)
    payload = {key: data_json.get(key, "") for key in keys}
    try:
        normalized = notify_service._normalize_data(payload, labels)
    except Exception as exc:  # noqa: BLE001
        return {"status": "skipped", "reason": f"通知字段不完整: {exc}"}

    account = db.get(WechatAccount, subscriber.account_id) if channel == "official" else None
    from backend.app.models import WechatNotification, WechatNotificationDelivery

    notification = WechatNotification(
        channel=channel,
        account_id=subscriber.account_id if channel == "official" else 0,
        source="comeback",
        template_id=template_id,
        title=(binding.get("title") or template.title)[:128],
        audience_type="selected",
        audience_json={"subscriber_ids": [subscriber.id]},
        data_json=normalized,
        page=page,
        status="sending",
        total=1,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)
    try:
        msgid = notify_service._send_one(
            db,
            channel=channel,
            account=account,
            template_id=template_id,
            openid=subscriber.openid,
            data=normalized,
            page=page,
        )
        notify_service._consume_consent(db, subscriber.id, template_id)
        db.add(
            WechatNotificationDelivery(
                notification_id=notification.id,
                subscriber_id=subscriber.id,
                openid_masked=f"{subscriber.openid[:6]}****{subscriber.openid[-4:]}" if subscriber.openid else "",
                status="sent",
                msgid=msgid,
            )
        )
        notification.sent = 1
        notification.status = "done"
        notification.sent_at = shanghai_now()
        db.commit()
        return {"status": "sent", "channel": channel, "template_id": template_id}
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        notification = db.get(WechatNotification, notification.id)
        if notification is not None:
            notification.failed = 1
            notification.status = "failed"
            notification.error = str(exc)[:500]
            notification.sent_at = shanghai_now()
            db.add(
                WechatNotificationDelivery(
                    notification_id=notification.id,
                    subscriber_id=subscriber.id,
                    openid_masked=f"{subscriber.openid[:6]}****{subscriber.openid[-4:]}" if subscriber.openid else "",
                    status="failed",
                    errcode=-1,
                    errmsg=str(exc)[:500],
                )
            )
            db.commit()
        return {"status": "failed", "reason": str(exc)}


def redeem_album_code(db: Session, session: dict[str, Any], code: str) -> dict[str, Any]:
    from backend.app.services.wechat import album_links as link_service

    user_id = int(session.get("uid") or 0)
    if user_id <= 0:
        raise ValueError("请先登录")
    subject = str(session.get("sh") or "")
    openid_hash = str(session.get("moh") or "")
    value = (code or "").strip().upper()
    if not value:
        raise ValueError("请输入相册解锁码")
    row = db.scalar(
        select(WechatMiniAlbumUnlockCode).where(WechatMiniAlbumUnlockCode.code == value)
    )
    if row is None:
        raise ValueError("相册解锁码不存在")
    if int(row.user_id) != user_id:
        raise ValueError("该解锁码不属于当前账号")
    if row.used_at is not None:
        raise ValueError("相册解锁码已使用")
    now = shanghai_now()
    if row.expires_at is not None and row.expires_at < now:
        raise ValueError("相册解锁码已过期")
    binding = db.get(WechatAlbumBinding, int(row.binding_id or 0))
    if binding is None:
        raise ValueError("相册不存在或已下线")
    day_key = link_service.day_key()
    existing = db.scalar(
        select(WechatMiniUnlock.id).where(
            WechatMiniUnlock.subject_hash == subject,
            WechatMiniUnlock.binding_id == binding.id,
            WechatMiniUnlock.day_key == day_key,
        )
    )
    if existing is None:
        db.add(
            WechatMiniUnlock(
                subject_hash=subject,
                unionid_hash=str(session.get("uh") or ""),
                mini_openid_hash=openid_hash,
                binding_id=binding.id,
                day_key=day_key,
                ad_unit_id="album_code",
                channel="album_code",
            )
        )
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
    row = db.scalar(
        select(WechatMiniAlbumUnlockCode).where(WechatMiniAlbumUnlockCode.code == value)
    )
    if row is None:
        raise ValueError("相册解锁码状态异常，请重试")
    row.used_at = now
    row.used_subject_hash = subject
    db.commit()
    return {
        "ok": True,
        "binding_id": binding.id,
        "album_id": binding.id,
        "album_name": getattr(binding, "album_name", "") or "",
    }


_scheduler_lock = False


def _run_once_guarded() -> None:
    global _scheduler_lock
    if _scheduler_lock:
        return
    _scheduler_lock = True
    try:
        from loguru import logger

        from backend.app.core.database import SessionLocal

        db = SessionLocal()
        try:
            run_schedule(db)
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001
        try:
            from loguru import logger

            logger.error(f"SegmentOpsScheduler run failed: {exc}")
        except Exception:  # noqa: BLE001
            pass
    finally:
        _scheduler_lock = False


def start_segment_ops_scheduler(interval_seconds: int = 60):
    import threading

    from loguru import logger

    stop = threading.Event()

    def _loop() -> None:
        while not stop.is_set():
            try:
                now = shanghai_now()
                if now.hour >= DEFAULT_RUN_HOUR:
                    from backend.app.core.database import SessionLocal

                    db = SessionLocal()
                    try:
                        done = db.scalar(
                            select(WechatMiniSegmentRun.id).where(
                                WechatMiniSegmentRun.run_date == _today_key(now),
                                WechatMiniSegmentRun.status == "done",
                            )
                        )
                    finally:
                        db.close()
                    if done is None:
                        _run_once_guarded()
            except Exception as exc:  # noqa: BLE001
                logger.error(f"SegmentOpsScheduler loop error: {exc}")
            stop.wait(max(30, int(interval_seconds or 60)))

    thread = threading.Thread(target=_loop, name="segment-ops-scheduler", daemon=True)
    thread.start()
    logger.info("SegmentOpsScheduler started")
    return stop


def shutdown_segment_ops_scheduler(stop) -> None:
    if stop is not None:
        stop.set()
