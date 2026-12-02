from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any, Optional

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatMiniAdView,
    WechatMiniPointLog,
    WechatMiniUnlock,
    WechatMiniUser,
)

KINDS = ("unlock", "login", "points", "ads")
PERIODS = ("today", "7d", "30d", "all")

KIND_LABELS = {
    "unlock": "解锁排行榜",
    "login": "登录排行榜",
    "points": "积分排行榜",
    "ads": "激励广告排行榜",
}
PERIOD_LABELS = {
    "today": "今日",
    "7d": "近 7 天",
    "30d": "近 30 天",
    "all": "累计",
}

_PERIOD_DAYS = {"today": 0, "7d": 6, "30d": 29}


def period_start(period: str) -> Optional[datetime]:
    if period == "all":
        return None
    days = _PERIOD_DAYS.get(period)
    if days is None:
        raise ValueError(f"不支持的排行周期: {period}")
    day = shanghai_now().date() - timedelta(days=days)
    return datetime.combine(day, time.min)


def _display_name(user: Optional[WechatMiniUser], user_id: int = 0) -> tuple[str, str, str]:
    if user is None:
        return "", f"用户 {user_id}" if user_id else "微信用户", ""
    nickname = str(user.nickname or "").strip()
    uid = str(user.uid or "").strip()
    name = nickname or uid or f"用户 {user.id}"
    return uid, name, str(user.avatar_url or "")


def _item(rank: int, user: Optional[WechatMiniUser], value: int, user_id: int = 0) -> dict[str, Any]:
    uid, name, avatar = _display_name(user, user_id)
    return {
        "rank": rank,
        "user_id": int(user.id) if user is not None else int(user_id or 0),
        "uid": uid,
        "nickname": name,
        "avatar_url": avatar,
        "value": int(value or 0),
    }


def _users_by_id(db: Session, ids: list[int]) -> dict[int, WechatMiniUser]:
    if not ids:
        return {}
    rows = db.scalars(select(WechatMiniUser).where(WechatMiniUser.id.in_(ids))).all()
    return {int(row.id): row for row in rows}


def _unlock_ranking(db: Session, start: Optional[datetime], limit: int) -> list[dict[str, Any]]:
    subject_expr = case(
        (WechatMiniUnlock.unionid_hash != "", WechatMiniUnlock.unionid_hash),
        else_=WechatMiniUnlock.mini_openid_hash,
    )
    stmt = select(subject_expr.label("subject"), func.count(WechatMiniUnlock.id).label("value")).where(
        subject_expr != ""
    )
    if start is not None:
        stmt = stmt.where(WechatMiniUnlock.created_at >= start)
    stmt = stmt.group_by(subject_expr).order_by(func.count(WechatMiniUnlock.id).desc()).limit(limit)
    rows = db.execute(stmt).all()
    subjects = [str(row[0]) for row in rows if row[0]]
    by_union: dict[str, WechatMiniUser] = {}
    by_open: dict[str, WechatMiniUser] = {}
    if subjects:
        users = db.scalars(
            select(WechatMiniUser).where(
                or_(
                    WechatMiniUser.unionid_hash.in_(subjects),
                    WechatMiniUser.mini_openid_hash.in_(subjects),
                )
            )
        ).all()
        for user in users:
            if user.unionid_hash:
                by_union[str(user.unionid_hash)] = user
            if user.mini_openid_hash:
                by_open[str(user.mini_openid_hash)] = user
    items: list[dict[str, Any]] = []
    for index, (value_subject, value) in enumerate(rows, start=1):
        subject_key = str(value_subject or "")
        user = by_union.get(subject_key) or by_open.get(subject_key)
        items.append(_item(index, user, int(value or 0)))
    return items


def _user_ranking(db: Session, column: Any, table: Any, start: Optional[datetime], limit: int) -> list[dict[str, Any]]:
    value = func.sum(column).label("value")
    stmt = select(table.user_id, value).where(column > 0)
    if start is not None:
        stmt = stmt.where(table.created_at >= start)
    stmt = stmt.group_by(table.user_id).order_by(value.desc()).limit(limit)
    rows = db.execute(stmt).all()
    users = _users_by_id(db, [int(row[0]) for row in rows if row[0]])
    return [
        _item(index, users.get(int(row[0] or 0)), int(row[1] or 0), int(row[0] or 0))
        for index, row in enumerate(rows, start=1)
    ]


def _login_ranking(db: Session, start: Optional[datetime], limit: int) -> list[dict[str, Any]]:
    stmt = select(WechatMiniUser).where(WechatMiniUser.login_count > 0)
    if start is not None:
        stmt = stmt.where(WechatMiniUser.last_login_at >= start)
    stmt = stmt.order_by(WechatMiniUser.login_count.desc(), WechatMiniUser.id.desc()).limit(limit)
    users = db.scalars(stmt).all()
    return [_item(index, user, int(user.login_count or 0)) for index, user in enumerate(users, start=1)]


def list_leaderboard(
    db: Session,
    kind: str,
    *,
    period: str = "7d",
    limit: int = 20,
) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"不支持的排行榜类型: {kind}")
    start = period_start(period)
    limit = max(1, min(int(limit or 20), 100))
    if kind == "unlock":
        items = _unlock_ranking(db, start, limit)
    elif kind == "login":
        items = _login_ranking(db, start, limit)
    elif kind == "points":
        items = _user_ranking(db, WechatMiniPointLog.delta, WechatMiniPointLog, start, limit)
    else:
        items = _user_ranking(db, WechatMiniAdView.count, WechatMiniAdView, start, limit)
    return {
        "kind": kind,
        "period": period,
        "kind_label": KIND_LABELS.get(kind, kind),
        "period_label": PERIOD_LABELS.get(period, period),
        "items": items,
    }
