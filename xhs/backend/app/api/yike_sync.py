from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import Note, NoteAsset, User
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


def _item_original_url(item: ys.YikeSyncItem) -> str:
    if item.source_type == "note" and item.source_key.startswith("asset:"):
        return f"/api/media/yike-original?asset_id={item.source_key.split(':', 1)[1]}"
    return item.source_url or ""


def _load_item_titles(db: Session, items: list[Any]) -> dict[int, tuple[str, str]]:
    asset_ids: list[int] = []
    for item in items:
        if item.source_type == "note" and item.source_key.startswith("asset:"):
            try:
                asset_ids.append(int(item.source_key.split(":", 1)[1]))
            except (TypeError, ValueError):
                continue
    if not asset_ids:
        return {}
    rows = db.execute(
        select(NoteAsset.id, Note.title, Note.platform)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(NoteAsset.id.in_(asset_ids))
    ).all()
    return {row[0]: (row[1] or "", row[2] or "") for row in rows}


@router.get("/items")
def yike_items(
    status: Optional[str] = Query(None, pattern="^(pending|synced|failed)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = ys.get_setting_row(db, user_id=current_user.id, create=True)
    if row is None:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}
    statement = select(ys.YikeSyncItem).where(ys.YikeSyncItem.setting_id == row.id)
    if status:
        statement = statement.where(ys.YikeSyncItem.status == status)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    offset = (page - 1) * page_size
    items = list(
        db.scalars(
            statement.order_by(ys.YikeSyncItem.updated_at.desc(), ys.YikeSyncItem.id.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
    )
    titles = _load_item_titles(db, items)
    out = []
    for item in items:
        asset_id = 0
        if item.source_type == "note" and item.source_key.startswith("asset:"):
            try:
                asset_id = int(item.source_key.split(":", 1)[1])
            except (TypeError, ValueError):
                asset_id = 0
        title, platform = titles.get(asset_id, ("", ""))
        out.append(
            {
                "id": item.id,
                "source_type": item.source_type,
                "source_key": item.source_key,
                "status": item.status,
                "fsid": item.fsid,
                "source_url": item.source_url or "",
                "attempts": item.attempts or 0,
                "error": item.error or "",
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
                "original_url": _item_original_url(item),
                "title": title,
                "platform": platform,
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": out}


@router.post("/retry-failed")
def yike_retry_failed(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = ys.get_setting_row(db, user_id=current_user.id, create=True)
    if row is None:
        raise HTTPException(status_code=400, detail="no setting")
    failed_rows = list(
        db.scalars(
            select(ys.YikeSyncItem).where(
                ys.YikeSyncItem.setting_id == row.id,
                ys.YikeSyncItem.status == "failed",
            )
        ).all()
    )
    for item in failed_rows:
        item.attempts = 0
        item.error = ""
    db.commit()
    result = ys.run_sync(
        db,
        user_id=current_user.id,
        trigger="retry",
        force=False,
        limit=200,
    )
    if not result.get("ok") and result.get("error") in {
        "disabled",
        "no cookie",
        "no album_id",
        "no setting",
    }:
        raise HTTPException(status_code=400, detail=str(result.get("error")))
    remaining = (
        db.scalar(
            select(func.count())
            .select_from(ys.YikeSyncItem)
            .where(
                ys.YikeSyncItem.setting_id == row.id,
                ys.YikeSyncItem.status == "failed",
            )
        )
        or 0
    )
    result["failed_remaining"] = int(remaining)
    return result
