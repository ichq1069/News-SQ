from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniCheckin,
    WechatMiniGroupCode,
    WechatMiniGrowthConfig,
    WechatMiniInvite,
    WechatMiniPointAccount,
    WechatMiniPointLog,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatMiniUserGroupMember,
)

CHECKIN_POINTS = 1
DEFAULT_GROWTH_CONFIG = {
    "checkin_points": 1,
    "streak_bonus": 1,
    "streak_bonus_max_days": 7,
    "upload_points": 2,
    "invite_points": 5,
}
SPEND_ITEMS = [
    {"id": "extra_unlock", "name": "额外解锁次数", "cost": 50, "unit": "次",
     "desc": "消耗 50 积分获得今日额外 1 次解锁机会", "category": "unlock"},
    {"id": "mockup_hd", "name": "样机高清导出", "cost": 20, "unit": "次",
     "desc": "消耗 20 积分导出无水印高清样机图", "category": "mockup"},
    {"id": "group_trial_7d", "name": "用户组体验 7 天", "cost": 200, "unit": "天",
     "desc": "消耗 200 积分体验专属用户组 7 天", "category": "group"},
]


def _scope_account(db: Session, account_id: int) -> Optional[int]:
    account = db.get(WechatAccount, account_id)
    if account is not None and account.account_type == "mini":
        return None
    return account_id
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


def _fail(message: str) -> None:
    raise ValueError(message)


def _mini_account_id(db: Session, account_id: int = 0) -> int:
    account = db.get(WechatAccount, account_id) if account_id else None
    if account is not None and account.account_type == "mini":
        return account.id
    row = db.scalar(
        select(WechatAccount.id)
        .where(WechatAccount.account_type == "mini", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )
    return int(row or account_id or 0)


def get_config(db: Session, account_id: int = 0) -> dict[str, Any]:
    key = _mini_account_id(db, account_id)
    row = db.scalar(select(WechatMiniGrowthConfig).where(WechatMiniGrowthConfig.account_id == key))
    saved = row.config if row is not None and isinstance(row.config, dict) else {}
    merged = dict(DEFAULT_GROWTH_CONFIG)
    for name in DEFAULT_GROWTH_CONFIG:
        if name in saved:
            try:
                merged[name] = max(0, int(saved[name]))
            except (TypeError, ValueError):
                continue
    return merged


def update_config(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    key = _mini_account_id(db, account_id)
    row = db.scalar(select(WechatMiniGrowthConfig).where(WechatMiniGrowthConfig.account_id == key))
    if row is None:
        row = WechatMiniGrowthConfig(account_id=key, config={})
        db.add(row)
    current = dict(row.config or {})
    for name in DEFAULT_GROWTH_CONFIG:
        if name in payload:
            try:
                current[name] = max(0, int(payload[name]))
            except (TypeError, ValueError):
                continue
    row.config = current
    db.commit()
    return get_config(db, key)


def add_points(db: Session, user_id: int, delta: int, reason: str) -> None:
    if user_id <= 0 or delta <= 0:
        return
    account = _point_account(db, user_id)
    account.balance += delta
    account.total_earned += delta
    db.add(
        WechatMiniPointLog(
            user_id=user_id,
            delta=delta,
            balance_after=account.balance,
            reason=reason[:64],
        )
    )


def _uid(session: Optional[dict[str, Any]]) -> int:
    return int(session.get("uid") or 0) if session else 0


def _group(db: Session, account_id: int, group_id: int) -> WechatMiniUserGroup:
    row = db.scalar(
        select(WechatMiniUserGroup).where(
            WechatMiniUserGroup.id == group_id,
            WechatMiniUserGroup.account_id == account_id,
        )
    )
    if row is None:
        _fail("用户组不存在")
    return row


def list_groups(db: Session, account_id: int, keyword: str = "") -> dict[str, Any]:
    statement = select(WechatMiniUserGroup).where(WechatMiniUserGroup.account_id == account_id)
    if keyword.strip():
        statement = statement.where(WechatMiniUserGroup.name.ilike(f"%{keyword.strip()}%"))
    groups = db.scalars(statement.order_by(WechatMiniUserGroup.id.desc())).all()
    counts = dict(
        db.execute(
            select(
                WechatMiniUserGroupMember.group_id,
                func.count(WechatMiniUserGroupMember.id),
            ).group_by(WechatMiniUserGroupMember.group_id)
        ).all()
    )
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "remark": row.remark or "",
                "member_count": int(counts.get(row.id) or 0),
                "created_at": row.created_at,
            }
            for row in groups
        ]
    }


def create_group(db: Session, account_id: int, name: str, remark: str = "") -> dict[str, Any]:
    value = (name or "").strip()[:64]
    if not value:
        _fail("请填写用户组名称")
    exists = db.scalar(
        select(WechatMiniUserGroup.id).where(
            WechatMiniUserGroup.account_id == account_id,
            WechatMiniUserGroup.name == value,
        )
    )
    if exists:
        _fail("同名用户组已存在")
    row = WechatMiniUserGroup(account_id=account_id, name=value, remark=(remark or "").strip()[:255])
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "remark": row.remark, "member_count": 0, "created_at": row.created_at}


def delete_group(db: Session, account_id: int, group_id: int) -> None:
    row = _group(db, account_id, group_id)
    db.query(WechatMiniUserGroupMember).filter(WechatMiniUserGroupMember.group_id == row.id).delete()
    db.query(WechatMiniGroupCode).filter(WechatMiniGroupCode.group_id == row.id).delete()
    db.delete(row)
    db.commit()


def list_members(db: Session, account_id: int, group_id: int) -> dict[str, Any]:
    _group(db, account_id, group_id)
    rows = db.execute(
        select(WechatMiniUser, WechatMiniUserGroupMember.created_at)
        .join(WechatMiniUserGroupMember, WechatMiniUserGroupMember.user_id == WechatMiniUser.id)
        .where(WechatMiniUserGroupMember.group_id == group_id)
        .order_by(WechatMiniUserGroupMember.id.desc())
    ).all()
    return {
        "items": [
            {
                "id": user.id,
                "nickname": user.nickname or "",
                "avatar_url": user.avatar_url or "",
                "subject": (user.unionid_hash or user.mini_openid_hash)[:10],
                "joined_at": joined_at,
            }
            for user, joined_at in rows
        ]
    }


def add_members(db: Session, account_id: int, group_id: int, user_ids: list[int]) -> dict[str, Any]:
    _group(db, account_id, group_id)
    valid = set(
        db.scalars(select(WechatMiniUser.id).where(WechatMiniUser.id.in_(set(user_ids or [])))).all()
    )
    existing = set(
        db.scalars(
            select(WechatMiniUserGroupMember.user_id).where(
                WechatMiniUserGroupMember.group_id == group_id
            )
        ).all()
    )
    added = 0
    for user_id in sorted(valid - existing):
        db.add(WechatMiniUserGroupMember(group_id=group_id, user_id=user_id))
        added += 1
    db.commit()
    return {"added": added}


def remove_member(db: Session, account_id: int, group_id: int, user_id: int) -> None:
    _group(db, account_id, group_id)
    db.query(WechatMiniUserGroupMember).filter(
        WechatMiniUserGroupMember.group_id == group_id,
        WechatMiniUserGroupMember.user_id == user_id,
    ).delete()
    db.commit()


def _generate_code(db: Session) -> str:
    for _ in range(12):
        value = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not db.scalar(select(WechatMiniGroupCode.id).where(WechatMiniGroupCode.code == value)):
            return value
    _fail("生成兑换码失败，请重试")


def create_code(
    db: Session,
    account_id: int,
    group_id: int,
    *,
    max_uses: int = 1,
    expires_days: int = 0,
) -> dict[str, Any]:
    _group(db, account_id, group_id)
    code = _generate_code(db)
    days = max(0, int(expires_days or 0))
    row = WechatMiniGroupCode(
        group_id=group_id,
        code=code,
        max_uses=max(1, int(max_uses or 1)),
        expires_at=shanghai_now() + timedelta(days=days) if days else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _code_payload(row, group_id)


def _code_payload(row: WechatMiniGroupCode, group_id: int, group_name: str = "") -> dict[str, Any]:
    return {
        "id": row.id,
        "group_id": group_id,
        "group_name": group_name,
        "code": row.code,
        "max_uses": row.max_uses,
        "used_count": row.used_count,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_codes(db: Session, account_id: int, group_id: Optional[int] = None) -> dict[str, Any]:
    statement = (
        select(WechatMiniGroupCode, WechatMiniUserGroup.name)
        .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniGroupCode.group_id)
        .where(WechatMiniUserGroup.account_id == account_id)
    )
    if group_id:
        statement = statement.where(WechatMiniGroupCode.group_id == group_id)
    rows = db.execute(statement.order_by(WechatMiniGroupCode.id.desc()).limit(200)).all()
    return {"items": [_code_payload(code, code.group_id, name) for code, name in rows]}


def redeem(db: Session, account_id: int, session: Optional[dict[str, Any]], code: str) -> dict[str, Any]:
    user_id = _uid(session)
    if not user_id:
        _fail("请先登录后再兑换")
    value = (code or "").strip().upper()
    if not value:
        _fail("请输入兑换码")
    row = db.execute(
        select(WechatMiniGroupCode, WechatMiniUserGroup)
        .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniGroupCode.group_id)
        .where(
            WechatMiniGroupCode.code == value,
            WechatMiniUserGroup.account_id == account_id,
        )
    ).first()
    if row is None:
        _fail("兑换码不存在")
    code_row, group = row
    if code_row.expires_at is not None and code_row.expires_at < shanghai_now():
        _fail("兑换码已过期")
    existing = db.scalar(
        select(WechatMiniUserGroupMember.id).where(
            WechatMiniUserGroupMember.group_id == group.id,
            WechatMiniUserGroupMember.user_id == user_id,
        )
    )
    if existing:
        return {"group_id": group.id, "group_name": group.name, "already_member": True}
    if code_row.used_count >= code_row.max_uses:
        _fail("兑换码已被使用完")
    code_row.used_count = (code_row.used_count or 0) + 1
    db.add(WechatMiniUserGroupMember(group_id=group.id, user_id=user_id))
    db.commit()
    return {"group_id": group.id, "group_name": group.name, "already_member": False}


def _point_account(db: Session, user_id: int) -> WechatMiniPointAccount:
    row = db.scalar(select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user_id))
    if row is None:
        row = WechatMiniPointAccount(user_id=user_id, balance=0, total_earned=0)
        db.add(row)
        db.flush()
    return row


def _streak(db: Session, user_id: int) -> int:
    rows = db.scalars(
        select(WechatMiniCheckin.checkin_date)
        .where(WechatMiniCheckin.user_id == user_id)
        .order_by(WechatMiniCheckin.checkin_date.desc())
        .limit(60)
    ).all()
    if not rows:
        return 0
    from datetime import date, timedelta as td

    streak = 0
    cursor = date.fromisoformat(rows[0])
    if cursor < shanghai_now().date() - td(days=1):
        return 0
    dates = set(rows)
    while cursor.isoformat() in dates:
        streak += 1
        cursor -= td(days=1)
    return streak


def point_state(db: Session, user_id: int) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    streak = _streak(db, user_id)
    today_points = int(config["checkin_points"]) + int(config["streak_bonus"]) * max(
        0, min(streak + 1, int(config["streak_bonus_max_days"])) - 1
    )
    account = _point_account(db, user_id)
    db.commit()
    today = shanghai_now().strftime("%Y-%m-%d")
    checked = db.scalar(
        select(WechatMiniCheckin.id).where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date == today,
        )
    )
    logs = db.scalars(
        select(WechatMiniPointLog)
        .where(WechatMiniPointLog.user_id == user_id)
        .order_by(WechatMiniPointLog.id.desc())
        .limit(20)
    ).all()
    return {
        "balance": account.balance,
        "total_earned": account.total_earned,
        "today_checked": checked is not None,
        "streak": streak,
        "checkin_points": today_points,
        "logs": [
            {
                "id": log.id,
                "delta": log.delta,
                "balance_after": log.balance_after,
                "reason": log.reason,
                "created_at": log.created_at,
            }
            for log in logs
        ],
    }


def checkin(db: Session, user_id: int) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    current_streak = _streak(db, user_id)
    points = int(config["checkin_points"]) + int(config["streak_bonus"]) * max(
        0, min(current_streak + 1, int(config["streak_bonus_max_days"])) - 1
    )
    today = shanghai_now().strftime("%Y-%m-%d")
    exists = db.scalar(
        select(WechatMiniCheckin.id).where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date == today,
        )
    )
    if exists:
        _fail("今天已经签到过了")
    account = _point_account(db, user_id)
    account.balance += points
    account.total_earned += points
    db.add(WechatMiniCheckin(user_id=user_id, checkin_date=today, points=points))
    db.add(
        WechatMiniPointLog(
            user_id=user_id,
            delta=points,
            balance_after=account.balance,
            reason="每日签到",
        )
    )
    db.commit()
    return point_state(db, user_id)


def adjust_points(db: Session, user_id: int, delta: int, reason: str = "") -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    account = _point_account(db, user_id)
    change = int(delta)
    account.balance = max(0, account.balance + change)
    if change > 0:
        account.total_earned += change
    db.add(
        WechatMiniPointLog(
            user_id=user_id,
            delta=change,
            balance_after=account.balance,
            reason=(reason or "后台调整")[:64],
        )
    )
    db.commit()
    return point_state(db, user_id)


def list_spend_items(db: Session, user_id: int) -> dict[str, Any]:
    account = _point_account(db, user_id)
    db.commit()
    return {
        "balance": account.balance,
        "items": [
            dict(item, affordable=account.balance >= item["cost"])
            for item in SPEND_ITEMS
        ],
    }


def spend_points(db: Session, user_id: int, item_id: str, quantity: int = 1) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    item = next((s for s in SPEND_ITEMS if s["id"] == item_id), None)
    if item is None:
        _fail("兑换项不存在")
    qty = max(1, min(int(quantity or 1), 10))
    cost = item["cost"] * qty
    account = _point_account(db, user_id)
    if account.balance < cost:
        _fail(f"积分不足，需要 {cost} 积分，当前 {account.balance}")
    account.balance -= cost
    reason_map = {
        "extra_unlock": "兑换额外解锁次数",
        "mockup_hd": "兑换样机高清导出",
        "group_trial_7d": "兑换用户组体验",
    }
    db.add(
        WechatMiniPointLog(
            user_id=user_id,
            delta=-cost,
            balance_after=account.balance,
            reason=(reason_map.get(item_id, "积分兑换") + f" x{qty}")[:64],
        )
    )
    db.commit()
    result = point_state(db, user_id)
    result["redeemed"] = {"item_id": item_id, "quantity": qty, "cost": cost}
    return result


def list_point_accounts(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = (
        select(WechatMiniUser, WechatMiniPointAccount)
        .outerjoin(WechatMiniPointAccount, WechatMiniPointAccount.user_id == WechatMiniUser.id)
    )
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    if keyword.strip():
        statement = statement.where(
            WechatMiniUser.nickname.ilike(f"%{keyword.strip()}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniUser.last_login_at.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "user_id": user.id,
                "nickname": user.nickname or "",
                "avatar_url": user.avatar_url or "",
                "subject": (user.unionid_hash or user.mini_openid_hash)[:10],
                "balance": account.balance if account else 0,
                "total_earned": account.total_earned if account else 0,
            }
            for user, account in rows
        ],
    }


def _mini_user_uid(user: WechatMiniUser) -> str:
    return user.uid or f"XM{int(user.id):05d}"


def _mini_user_channel(user: WechatMiniUser) -> str:
    return "GZ" if user.unionid_hash else "XM"


def list_users(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = select(WechatMiniUser)
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    keyword = keyword.strip()
    if keyword:
        statement = statement.where(
            func.coalesce(WechatMiniUser.nickname, "").ilike(f"%{keyword}%")
            | func.coalesce(WechatMiniUser.uid, "").ilike(f"%{keyword}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    users = db.scalars(
        statement.order_by(WechatMiniUser.last_login_at.desc(), WechatMiniUser.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    user_ids = [user.id for user in users]
    accounts = {
        row.user_id: row
        for row in db.scalars(
            select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id.in_(user_ids))
        ).all()
    } if user_ids else {}
    group_rows = db.execute(
        select(WechatMiniUserGroupMember.user_id, WechatMiniUserGroup.name)
        .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniUserGroupMember.group_id)
        .where(WechatMiniUserGroupMember.user_id.in_(user_ids))
    ).all() if user_ids else []
    group_map: dict[int, list[str]] = {}
    for user_id, name in group_rows:
        group_map.setdefault(user_id, []).append(name)
    checkin_counts = dict(
        db.execute(
            select(WechatMiniCheckin.user_id, func.count(WechatMiniCheckin.id))
            .where(WechatMiniCheckin.user_id.in_(user_ids))
            .group_by(WechatMiniCheckin.user_id)
        ).all()
    ) if user_ids else {}
    items = []
    for user in users:
        account = accounts.get(user.id)
        items.append(
            {
                "id": user.id,
                "uid": _mini_user_uid(user),
                "channel": _mini_user_channel(user),
                "nickname": user.nickname or "",
                "avatar_url": user.avatar_url or "",
                "login_count": int(user.login_count or 0),
                "is_reviewer": bool(user.is_reviewer),
                "last_login_at": user.last_login_at,
                "created_at": user.created_at,
                "balance": account.balance if account else 0,
                "total_earned": account.total_earned if account else 0,
                "streak": _streak(db, user.id),
                "checkin_count": int(checkin_counts.get(user.id) or 0),
                "groups": group_map.get(user.id, []),
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def get_user_detail(db: Session, account_id: int, user_id: int) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = select(WechatMiniUser).where(WechatMiniUser.id == user_id)
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    user = db.scalar(statement)
    if user is None:
        _fail("小程序用户不存在")
    account = _point_account(db, user_id)
    db.commit()
    checkins = db.scalars(
        select(WechatMiniCheckin)
        .where(WechatMiniCheckin.user_id == user_id)
        .order_by(WechatMiniCheckin.checkin_date.desc())
        .limit(30)
    ).all()
    logs = db.scalars(
        select(WechatMiniPointLog)
        .where(WechatMiniPointLog.user_id == user_id)
        .order_by(WechatMiniPointLog.id.desc())
        .limit(50)
    ).all()
    groups = db.execute(
        select(WechatMiniUserGroup.id, WechatMiniUserGroup.name)
        .join(WechatMiniUserGroupMember, WechatMiniUserGroupMember.group_id == WechatMiniUserGroup.id)
        .where(WechatMiniUserGroupMember.user_id == user_id)
        .order_by(WechatMiniUserGroup.id.desc())
    ).all()
    unlock_rows = db.execute(
        select(WechatMiniUnlock.day_key, WechatMiniUnlock.created_at, WechatAlbumBinding.album_name)
        .outerjoin(WechatAlbumBinding, WechatAlbumBinding.id == WechatMiniUnlock.binding_id)
        .where(WechatMiniUnlock.mini_openid_hash == user.mini_openid_hash)
        .order_by(WechatMiniUnlock.created_at.desc())
        .limit(30)
    ).all()
    return {
        "id": user.id,
        "uid": _mini_user_uid(user),
        "channel": _mini_user_channel(user),
        "nickname": user.nickname or "",
        "avatar_url": user.avatar_url or "",
        "login_count": int(user.login_count or 0),
        "is_reviewer": bool(user.is_reviewer),
        "last_login_at": user.last_login_at,
        "created_at": user.created_at,
        "points": {
            "balance": account.balance,
            "total_earned": account.total_earned,
            "streak": _streak(db, user_id),
            "today_checked": any(item.checkin_date == shanghai_now().strftime("%Y-%m-%d") for item in checkins),
        },
        "groups": [{"id": group_id, "name": name} for group_id, name in groups],
        "checkins": [
            {"id": item.id, "date": item.checkin_date, "points": item.points, "created_at": item.created_at}
            for item in checkins
        ],
        "logs": [
            {"id": item.id, "delta": item.delta, "balance_after": item.balance_after, "reason": item.reason, "created_at": item.created_at}
            for item in logs
        ],
        "unlocks": [
            {"day_key": day_key, "created_at": created_at, "album_name": album_name or ""}
            for day_key, created_at, album_name in unlock_rows
        ],
    }


def list_checkins(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = (
        select(WechatMiniCheckin, WechatMiniUser)
        .join(WechatMiniUser, WechatMiniUser.id == WechatMiniCheckin.user_id)
    )
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    keyword = keyword.strip()
    if keyword:
        statement = statement.where(
            func.coalesce(WechatMiniUser.nickname, "").ilike(f"%{keyword}%")
            | func.coalesce(WechatMiniUser.uid, "").ilike(f"%{keyword}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniCheckin.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": checkin.id,
                "user_id": user.id,
                "uid": _mini_user_uid(user),
                "nickname": user.nickname or "",
                "date": checkin.checkin_date,
                "points": int(checkin.points or 0),
                "created_at": checkin.created_at,
            }
            for checkin, user in rows
        ],
    }


def list_point_logs(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = (
        select(WechatMiniPointLog, WechatMiniUser)
        .join(WechatMiniUser, WechatMiniUser.id == WechatMiniPointLog.user_id)
    )
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    keyword = keyword.strip()
    if keyword:
        statement = statement.where(
            func.coalesce(WechatMiniUser.nickname, "").ilike(f"%{keyword}%")
            | func.coalesce(WechatMiniUser.uid, "").ilike(f"%{keyword}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniPointLog.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": log.id,
                "user_id": user.id,
                "uid": _mini_user_uid(user),
                "nickname": user.nickname or "",
                "delta": int(log.delta or 0),
                "balance_after": int(log.balance_after or 0),
                "reason": log.reason or "",
                "created_at": log.created_at,
            }
            for log, user in rows
        ],
    }


def claim_invite(db: Session, user_id: int, inviter_uid: str) -> dict[str, Any]:
    value = (inviter_uid or "").strip()
    if not value or user_id <= 0:
        return {"ok": True, "awarded": 0}
    inviter = db.scalar(select(WechatMiniUser).where(WechatMiniUser.uid == value))
    if inviter is None:
        return {"ok": True, "awarded": 0}
    if inviter.id == user_id:
        return {"ok": True, "awarded": 0}
    exists = db.scalar(
        select(WechatMiniInvite.id).where(WechatMiniInvite.invitee_id == user_id)
    )
    if exists is not None:
        return {"ok": True, "awarded": 0}
    invitee = db.get(WechatMiniUser, user_id)
    config = get_config(db, invitee.account_id if invitee else 0)
    points = int(config["invite_points"])
    db.add(
        WechatMiniInvite(
            inviter_id=inviter.id,
            invitee_id=user_id,
            points=points,
        )
    )
    add_points(db, inviter.id, points, "邀请好友奖励")
    db.commit()
    return {"ok": True, "awarded": points, "inviter_uid": inviter.uid}
