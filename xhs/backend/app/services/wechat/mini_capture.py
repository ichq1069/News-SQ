from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatMiniCapturePolicy,
    WechatMiniUser,
    WechatMiniUserGroupMember,
)
from backend.app.services.wechat import mini as mini_service


def _clean_ids(raw: Any, *, limit: int = 200) -> list[int]:
    values: list[int] = []
    for item in raw or []:
        try:
            value = int(item)
        except (TypeError, ValueError):
            continue
        if value > 0 and value not in values:
            values.append(value)
    return values[:limit]


def _clean_uids(raw: Any, *, limit: int = 200) -> list[str]:
    values: list[str] = []
    for item in raw or []:
        value = str(item or "").strip()[:32]
        if value and value not in values:
            values.append(value)
    return values[:limit]


def get_config(db: Session, account_id: int) -> dict[str, Any]:
    row = db.scalar(
        select(WechatMiniCapturePolicy).where(
            WechatMiniCapturePolicy.account_id == account_id
        )
    )
    if row is None:
        return {"allow_reviewer": True, "group_ids": [], "uids": []}
    return {
        "allow_reviewer": bool(row.allow_reviewer),
        "group_ids": _clean_ids(row.group_ids),
        "uids": _clean_uids(row.uids),
    }


def set_config(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    allow_reviewer = bool(payload.get("allow_reviewer", True))
    group_ids = _clean_ids(payload.get("group_ids"))
    uids = _clean_uids(payload.get("uids"))
    row = db.scalar(
        select(WechatMiniCapturePolicy).where(
            WechatMiniCapturePolicy.account_id == account_id
        )
    )
    if row is None:
        row = WechatMiniCapturePolicy(
            account_id=account_id,
            allow_reviewer=allow_reviewer,
            group_ids=group_ids,
            uids=uids,
        )
        db.add(row)
    else:
        row.allow_reviewer = allow_reviewer
        row.group_ids = group_ids
        row.uids = uids
    db.commit()
    db.refresh(row)
    return get_config(db, account_id)


def _group_allowed(db: Session, user: WechatMiniUser, group_ids: list[int]) -> bool:
    if not group_ids:
        return False
    if user.active_group_id and int(user.active_group_id) in group_ids:
        return True
    now = shanghai_now()
    rows = db.scalars(
        select(WechatMiniUserGroupMember).where(
            WechatMiniUserGroupMember.user_id == user.id,
            WechatMiniUserGroupMember.group_id.in_(group_ids),
        )
    ).all()
    return any(row.expires_at is None or row.expires_at > now for row in rows)


def is_allowed(
    db: Session,
    user: Optional[WechatMiniUser],
    *,
    account_id: int,
) -> bool:
    config = get_config(db, account_id)
    if user is None:
        return False
    if config["allow_reviewer"] and bool(user.is_reviewer):
        return True
    uids = set(config["uids"])
    if uids and (str(user.uid or "") in uids or str(user.id) in uids):
        return True
    return _group_allowed(db, user, config["group_ids"])


def public_policy(db: Session, session: dict[str, Any], *, app_id: str = "") -> dict[str, Any]:
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        return {"allowed": False}
    user_id = int(session.get("uid") or 0)
    user = db.get(WechatMiniUser, user_id) if user_id > 0 else None
    return {"allowed": is_allowed(db, user, account_id=account.id)}
