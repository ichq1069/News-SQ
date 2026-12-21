from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import UnifiedUserLink, User
from backend.app.services.unified import audience as audience_service
from backend.app.services.unified import links as identity
from backend.app.services.unified import stats as stats_service
from backend.app.services.unified import sync as sync_service

router = APIRouter(prefix="/wechat", tags=["wechat-audience"])


class RenamePayload(BaseModel):
    display_name: str = Field(default="", max_length=128)


class MergePayload(BaseModel):
    source_uid: str = Field(min_length=1, max_length=16)
    target_uid: str = Field(min_length=1, max_length=16)


class LinkPayload(BaseModel):
    external_id: str = Field(min_length=1, max_length=191)


def _require_admin(user: User) -> None:
    if (user.role or "user") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")


@router.get("/stats/overview")
def stats_overview(
    days: int = Query(7),
    refresh: int = Query(0, ge=0, le=1),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return stats_service.overview(db, days=days, refresh=bool(refresh))


@router.get("/audience")
def list_audience(
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = Query("last_seen", pattern="^(last_seen|first_seen)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return audience_service.list_audience(
        db, q=q, page=page, page_size=page_size, sort=sort, order=order
    )


@router.post("/audience/merge")
def merge_audience(
    payload: MergePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    target = identity.merge_users(
        db,
        source_uid=payload.source_uid,
        target_uid=payload.target_uid,
        actor_user_id=current_user.id,
    )
    if target is None:
        raise HTTPException(status_code=404, detail="统一观众不存在")
    return {"uid": target.uid, "merged_from": payload.source_uid}


@router.post("/audience/sync")
def sync_audience(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    return sync_service.sync_audience(db)


@router.get("/audience/{uid}")
def get_audience(
    uid: str,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    payload = audience_service.get_audience(db, uid)
    if payload is None:
        raise HTTPException(status_code=404, detail="统一观众不存在")
    return payload


@router.patch("/audience/{uid}")
def rename_audience(
    uid: str,
    payload: RenamePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    user = identity.set_display_name(
        db,
        uid=uid,
        display_name=payload.display_name,
        actor_user_id=current_user.id,
    )
    if user is None:
        raise HTTPException(status_code=404, detail="统一观众不存在")
    return {"uid": user.uid, "display_name": user.display_name}


@router.post("/audience/{uid}/links")
def attach_audience_link(
    uid: str,
    payload: LinkPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    link = identity.attach_link(
        db,
        uid=uid,
        external_id=payload.external_id,
        actor_user_id=current_user.id,
    )
    if link is None:
        raise HTTPException(status_code=404, detail="身份链接不存在或观众不存在")
    return {"uid": uid, "link_id": link.id, "source": link.source}


@router.delete("/audience/{uid}/links/{link_id}")
def detach_audience_link(
    uid: str,
    link_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    user, _ = identity.resolve_user(db, uid)
    if user is None:
        raise HTTPException(status_code=404, detail="统一观众不存在")
    link = db.get(UnifiedUserLink, link_id)
    if link is None or link.unified_id != user.id:
        raise HTTPException(status_code=404, detail="身份链接不存在")
    result = identity.unlink_identity(
        db,
        link_id=link_id,
        actor_user_id=current_user.id,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="身份链接不存在")
    return result


@router.get("/audience/{uid}/records")
def audience_records(
    uid: str,
    type: str = Query(..., pattern="^(messages|scans|consents|unlocks|bindcodes|albums)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        payload = audience_service.get_records(db, uid, type, page=page, page_size=page_size)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload is None:
        raise HTTPException(status_code=404, detail="统一观众不存在")
    return payload
