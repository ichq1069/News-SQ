from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import decrypt_text
from backend.app.models import AccountCookieVersion, PlatformAccount, User
from backend.app.platforms.douyin import adapter


def owned_douyin_account(db: Session, current_user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if (
        account is None
        or account.user_id != current_user.id
        or account.platform != "douyin"
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


def load_account_bundle(db: Session, account: PlatformAccount) -> dict[str, Any]:
    cookie_version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if cookie_version is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account has no cookies")
    try:
        return json.loads(decrypt_text(cookie_version.encrypted_cookies))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Stored cookies are corrupted"
        ) from exc


def account_auth(db: Session, account: PlatformAccount):
    bundle = load_account_bundle(db, account)
    return adapter.auth_from_bundle(bundle)


def serialize_account(account: PlatformAccount) -> dict[str, Any]:
    return {
        "id": account.id,
        "platform": account.platform,
        "sub_type": account.sub_type,
        "external_user_id": account.external_user_id,
        "nickname": account.nickname,
        "avatar_url": account.avatar_url,
        "status": account.status,
        "status_message": account.status_message,
        "created_at": account.created_at.isoformat() if account.created_at else None,
        "updated_at": account.updated_at.isoformat() if account.updated_at else None,
    }


def serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: row.get(key) for key in (
        "note_id", "title", "content", "author_name", "author_id", "author_avatar",
        "user_url", "work_url", "work_type", "cover_url", "video_url", "image_urls",
        "topics", "create_time", "digg_count", "comment_count", "collect_count",
        "share_count", "follower_count",
    )}
