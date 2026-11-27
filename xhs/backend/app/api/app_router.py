from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User, WechatMiniUnlock
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.mini import _session_subject, _today_unlock

router = APIRouter(prefix="/app", tags=["user-app"])


def _fail(exc: WechatError) -> HTTPException:
    return HTTPException(status_code=400, detail=exc.as_dict())


def app_session(user: User) -> dict[str, Any]:
    subject = link_service.hmac_hex(f"app:{user.id}", "app_subject")
    return {
        "uid": int(user.id),
        "uh": "",
        "moh": "",
        "sh": subject,
        "sub": "app",
    }


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "role": current_user.role or "user",
    }


@router.get("/albums")
def albums(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = app_session(current_user)
    items = mini_service.list_albums(db, session, client="app")
    return {"albums": items}


@router.get("/albums/{binding_id}/images")
def album_images(
    binding_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    type: str = Query("image", pattern="^(image|video|all)$"),
    sort: str = Query("desc", pattern="^(asc|desc)$"),
    sort_field: str = Query("capturedAt", pattern="^(capturedAt|createdAt)$"),
    day: str = Query(default="", max_length=10),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = app_session(current_user)
    try:
        return mini_service.list_album_images(
            db,
            session,
            binding_id,
            page=page,
            page_size=page_size,
            media_type=type,
            sort=sort,
            sort_field=sort_field,
            day=day,
            client="app",
        )
    except WechatError as exc:
        raise _fail(exc)


class AppUnlockPayload(BaseModel):
    binding_id: int = Field(ge=1)


@router.post("/albums/{binding_id}/unlock")
def unlock_album(
    binding_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """用户端当日解锁：P2 无微信激励广告，直接写入同 subject 当日 unlock。"""
    session = app_session(current_user)
    try:
        binding = mini_service._binding(
            db, binding_id, allow_app_only=True
        )
        mini_service._require_group(db, binding, session)
    except WechatError as exc:
        raise _fail(exc)

    subject = _session_subject(session)
    existing = _today_unlock(db, subject, binding.id)
    if existing is not None:
        return {
            "already": True,
            "binding_id": binding.id,
            "album_name": binding.album_name,
            "day_key": existing.day_key,
        }

    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            binding_id=binding.id,
            day_key=link_service.day_key(),
            ad_unit_id="app",
        )
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        existing = _today_unlock(db, subject, binding.id)
        if existing is None:
            raise HTTPException(status_code=400, detail="解锁失败，请重试")
        return {
            "already": True,
            "binding_id": binding.id,
            "album_name": binding.album_name,
            "day_key": existing.day_key,
        }
    return {
        "already": False,
        "binding_id": binding.id,
        "album_name": binding.album_name,
        "day_key": link_service.day_key(),
    }


@router.get("/albums/{binding_id}/unlock-status")
def unlock_status(
    binding_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = app_session(current_user)
    try:
        binding = mini_service._binding(db, binding_id, allow_app_only=True)
    except WechatError as exc:
        raise _fail(exc)
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    return {
        "binding_id": binding.id,
        "album_name": binding.album_name,
        "app_only": bool(binding.app_only),
        "unlocked": unlock is not None,
        "day_key": unlock.day_key if unlock else None,
        "ad_enabled": bool(binding.ad_enabled),
        "direct": mini_service._direct_access(db, binding, session),
    }
