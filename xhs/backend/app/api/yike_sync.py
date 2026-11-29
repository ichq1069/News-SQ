from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.services import yike_sync as ys

router = APIRouter(prefix="/yike-sync", tags=["yike-sync"])
settings_router = APIRouter(prefix="/settings", tags=["settings"])


class YikeConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    auto_sync: Optional[bool] = None
    sync_stb: Optional[bool] = None
    sync_sq: Optional[bool] = None
    cookie: Optional[str] = Field(default=None, max_length=8192)
    album_id: Optional[str] = Field(default=None, max_length=64)


class RunYikeRequest(BaseModel):
    force: bool = False
    limit: int = Field(default=30, ge=1, le=200)


@settings_router.get("/yike")
def get_yike_config(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = ys.get_setting_row(db, user_id=current_user.id, create=True)
    payload = ys.serialize_setting(row)
    payload["counts"] = ys.pending_count(db, row)
    return payload


@settings_router.put("/yike")
def update_yike_config(
    payload: YikeConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        row = ys.save_setting(
            db,
            user_id=current_user.id,
            enabled=payload.enabled,
            auto_sync=payload.auto_sync,
            sync_stb=payload.sync_stb,
            sync_sq=payload.sync_sq,
            cookie=payload.cookie,
            album_id=payload.album_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    out = ys.serialize_setting(row)
    out["counts"] = ys.pending_count(db, row)
    return out


@router.post("/run")
def run_yike_sync(
    payload: RunYikeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = ys.run_sync(
        db,
        user_id=current_user.id,
        trigger="manual",
        force=payload.force,
        limit=payload.limit,
    )
    if not result.get("ok") and result.get("error") in {
        "disabled",
        "no cookie",
        "no album_id",
        "no setting",
    }:
        raise HTTPException(status_code=400, detail=str(result.get("error")))
    return result


@router.get("/status")
def yike_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = ys.get_setting_row(db, user_id=current_user.id, create=True)
    out = ys.serialize_setting(row)
    out["counts"] = ys.pending_count(db, row)
    return out
