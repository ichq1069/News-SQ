from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.api.notes import _asset_display_url
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import Note, NoteAsset, PlatformAccount, User
from backend.app.services.thumb_settings import load_thumb_settings, save_thumb_settings

router = APIRouter(prefix="/admin", tags=["admin"])

def _page(items: list, page: int, page_size: int, total: int) -> dict:
    return {"items": items, "total": int(total), "page": page, "page_size": page_size}


def _parse_profile(raw: str) -> dict:
    try:
        data = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


_SENSITIVE_KEYS = ("cookie", "token", "secret", "password", "session")


def _sanitize_profile(value):
    if isinstance(value, dict):
        return {
            key: _sanitize_profile(item)
            for key, item in value.items()
            if not any(flag in key.lower() for flag in _SENSITIVE_KEYS)
        }
    if isinstance(value, list):
        return [_sanitize_profile(item) for item in value]
    return value


def _serialize_account(account: PlatformAccount) -> dict:
    profile = _sanitize_profile(_parse_profile(account.profile_json))
    return {
        "id": account.id,
        "user_id": account.user_id,
        "platform": account.platform,
        "sub_type": account.sub_type,
        "external_user_id": account.external_user_id or "",
        "nickname": account.nickname or "",
        "avatar_url": account.avatar_url or "",
        "status": account.status or "unknown",
        "status_message": account.status_message or "",
        "profile": profile,
        "created_at": account.created_at.isoformat() if account.created_at else None,
        "updated_at": account.updated_at.isoformat() if account.updated_at else None,
    }


def _serialize_user_summary(db: Session, user: User) -> dict:
    note_count = db.scalar(
        select(func.count()).select_from(Note).where(
            Note.user_id == user.id, Note.deleted_at.is_(None)
        )
    ) or 0
    asset_count = db.scalar(
        select(func.count())
        .select_from(NoteAsset)
        .join(Note, NoteAsset.note_id == Note.id)
        .where(
            Note.user_id == user.id,
            Note.deleted_at.is_(None),
            NoteAsset.deleted_at.is_(None),
        )
    ) or 0
    account_count = db.scalar(
        select(func.count())
        .select_from(PlatformAccount)
        .where(PlatformAccount.user_id == user.id, PlatformAccount.status != "deleted")
    ) or 0
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role or "user",
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "note_count": int(note_count),
        "asset_count": int(asset_count),
        "account_count": int(account_count),
    }


@router.get("/overview")
def overview(
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    users_total = db.scalar(select(func.count()).select_from(User)) or 0
    notes_total = db.scalar(
        select(func.count()).select_from(Note).where(Note.deleted_at.is_(None))
    ) or 0
    assets_total = db.scalar(
        select(func.count()).select_from(NoteAsset).where(NoteAsset.deleted_at.is_(None))
    ) or 0
    accounts_total = db.scalar(select(func.count()).select_from(PlatformAccount)) or 0
    platform_rows = db.execute(
        select(Note.platform, func.count(Note.id))
        .where(Note.deleted_at.is_(None))
        .group_by(Note.platform)
        .order_by(func.count(Note.id).desc())
    ).all()
    recent_users = db.scalars(select(User).order_by(User.id.desc()).limit(6)).all()
    return {
        "users": int(users_total),
        "notes": int(notes_total),
        "assets": int(assets_total),
        "accounts": int(accounts_total),
        "platform_notes": [{"platform": row[0] or "unknown", "count": int(row[1])} for row in platform_rows],
        "recent_users": [
            {
                "id": u.id,
                "username": u.username,
                "role": u.role or "user",
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in recent_users
        ],
    }


@router.get("/users")
def list_users(
    q: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    stmt = select(User)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.username.like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(
        stmt.order_by(User.id.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return _page([_serialize_user_summary(db, user) for user in users], page, page_size, total)


@router.get("/library/users")
def library_users(
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    items: list[dict] = []
    for user in users:
        summary = _serialize_user_summary(db, user)
        last_note_at = db.scalar(
            select(func.max(Note.created_at)).where(
                Note.user_id == user.id,
                Note.deleted_at.is_(None),
            )
        )
        summary["last_note_at"] = last_note_at.isoformat() if last_note_at else None
        items.append(summary)
    return {"items": items, "total": len(items), "page": 1, "page_size": len(items)}


@router.get("/users/{user_id}")
def user_detail(
    user_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    accounts = db.scalars(
        select(PlatformAccount)
        .where(PlatformAccount.user_id == user_id, PlatformAccount.status != "deleted")
        .order_by(PlatformAccount.id.asc())
    ).all()
    platform_rows = db.execute(
        select(Note.platform, func.count(Note.id))
        .where(Note.user_id == user_id, Note.deleted_at.is_(None))
        .group_by(Note.platform)
    ).all()
    summary = _serialize_user_summary(db, user)
    summary["platform_notes"] = [
        {"platform": row[0] or "unknown", "count": int(row[1])} for row in platform_rows
    ]
    summary["accounts"] = [_serialize_account(account) for account in accounts]
    return summary


class RoleUpdateRequest(BaseModel):
    role: str = Field(pattern="^(user|admin)$")


@router.put("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.id == current_admin.id and payload.role != "admin":
        raise HTTPException(status_code=400, detail="不能取消自己的管理员权限")
    user.role = payload.role
    db.commit()
    return {"id": user.id, "username": user.username, "role": user.role}


@router.get("/notes")
def list_notes(
    user_id: Optional[int] = None,
    platform: Optional[str] = None,
    q: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Note, User.username).join(User, Note.user_id == User.id).where(
        Note.deleted_at.is_(None)
    )
    if user_id:
        stmt = stmt.where(Note.user_id == user_id)
    if platform:
        stmt = stmt.where(Note.platform == platform)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Note.title.like(like), Note.author_name.like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Note.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = []
    for note, username in rows:
        asset_count = db.scalar(
            select(func.count())
            .select_from(NoteAsset)
            .where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
        ) or 0
        items.append(
            {
                "id": note.id,
                "user_id": note.user_id,
                "username": username or "",
                "platform": note.platform,
                "note_id": note.note_id,
                "title": note.title or "",
                "author_name": note.author_name or "",
                "author_id": note.author_id or "",
                "source": note.source or "",
                "asset_count": int(asset_count),
                "cloud_marked": note.cloud_marked_at is not None,
                "created_at": note.created_at.isoformat() if note.created_at else None,
            }
        )
    return _page(items, page, page_size, total)


@router.get("/notes/{note_id}")
def note_detail(
    note_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    note = db.get(Note, note_id)
    if note is None or note.deleted_at is not None:
        raise HTTPException(status_code=404, detail="笔记不存在")
    owner = db.get(User, note.user_id)
    assets = db.scalars(
        select(NoteAsset)
        .where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
        .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
    ).all()
    return {
        "id": note.id,
        "user_id": note.user_id,
        "username": owner.username if owner else "",
        "platform": note.platform,
        "note_id": note.note_id,
        "title": note.title or "",
        "content": note.content or "",
        "author_name": note.author_name or "",
        "author_id": note.author_id or "",
        "raw": note.raw_json if isinstance(note.raw_json, dict) else {},
        "created_at": note.created_at.isoformat() if note.created_at else None,
        "assets": [
            {
                "id": asset.id,
                "asset_type": asset.asset_type,
                "url": _asset_display_url(asset),
                "local_path": asset.local_path or "",
                "file_size": int(asset.file_size or 0),
                "cloud_marked": asset.cloud_marked_at is not None,
                "telegram_synced": asset.telegram_synced_at is not None,
            }
            for asset in assets
        ],
    }


@router.get("/assets")
def list_assets(
    user_id: Optional[int] = None,
    platform: Optional[str] = None,
    asset_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    exclude_tidied: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    stmt = (
        select(NoteAsset, Note, User.username)
        .join(Note, NoteAsset.note_id == Note.id)
        .join(User, Note.user_id == User.id)
        .where(Note.deleted_at.is_(None), NoteAsset.deleted_at.is_(None))
    )
    if user_id:
        stmt = stmt.where(Note.user_id == user_id)
    if platform:
        stmt = stmt.where(Note.platform == platform)
    if asset_type:
        stmt = stmt.where(NoteAsset.asset_type == asset_type)
    if exclude_tidied:
        stmt = stmt.where(NoteAsset.tidied_at.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(NoteAsset.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [
        {
            "id": asset.id,
            "note_id": asset.note_id,
            "user_id": note.user_id,
            "username": username or "",
            "platform": note.platform,
            "note_title": note.title or "",
            "author_name": note.author_name or "",
            "asset_type": asset.asset_type,
            "url": _asset_display_url(asset),
            "file_size": int(asset.file_size or 0),
            "cloud_marked": asset.cloud_marked_at is not None,
            "telegram_synced": asset.telegram_synced_at is not None,
            "tidied": asset.tidied_at is not None,
        }
        for asset, note, username in rows
    ]
    return _page(items, page, page_size, total)


@router.delete("/assets/{asset_id}")
def delete_asset(
    asset_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    asset = db.get(NoteAsset, asset_id)
    if asset is None or asset.deleted_at is not None:
        raise HTTPException(status_code=404, detail="素材不存在")
    from backend.app.core.time import shanghai_now

    asset.deleted_at = shanghai_now()
    db.commit()
    return {"ok": True, "id": asset.id}


class AdminBatchTidyRequest(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/assets/batch-tidy")
def admin_batch_tidy(
    payload: AdminBatchTidyRequest,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """管理端批量标记素材为已整理，整理过的不再出现在素材列表。"""
    rows = db.scalars(
        select(NoteAsset)
        .where(
            NoteAsset.id.in_(payload.asset_ids),
            NoteAsset.deleted_at.is_(None),
            NoteAsset.tidied_at.is_(None),
        )
    ).all()
    from backend.app.core.time import shanghai_now

    now = shanghai_now()
    for asset in rows:
        asset.tidied_at = now
    db.commit()
    return {"updated": len(rows), "matched": len(rows)}


class ThumbSettingsPayload(BaseModel):
    enabled: Optional[bool] = None
    smallWidth: Optional[int] = Field(default=None, ge=64, le=640)
    selectWidth: Optional[int] = Field(default=None, ge=96, le=640)
    listWidth: Optional[int] = Field(default=None, ge=96, le=1280)
    coverWidth: Optional[int] = Field(default=None, ge=96, le=1600)
    detailWidth: Optional[int] = Field(default=None, ge=160, le=1920)
    largeWidth: Optional[int] = Field(default=None, ge=320, le=1920)
    quality: Optional[int] = Field(default=None, ge=50, le=85)


@router.get("/thumb-settings")
def get_thumb_settings(_: User = Depends(get_current_admin)):
    """展示缩略图设置：仅影响展示层出图，原图与数据库记录保持不变。"""
    return load_thumb_settings()


@router.put("/thumb-settings")
def update_thumb_settings(payload: ThumbSettingsPayload, _: User = Depends(get_current_admin)):
    current = load_thumb_settings()
    current.update({key: value for key, value in payload.model_dump().items() if value is not None})
    return save_thumb_settings(current)
