from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.api.notes import _asset_display_url
from backend.app.models import Note, NoteAsset, User

router = APIRouter(prefix="/hub", tags=["hub"])


@router.get("/assets")
def hub_assets(
    platform: Optional[str] = None,
    asset_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    cloud_marked: Optional[bool] = None,
    stb_pushed: Optional[bool] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        select(NoteAsset, Note)
        .join(Note, NoteAsset.note_id == Note.id)
        .where(
            Note.user_id == current_user.id,
            NoteAsset.deleted_at.is_(None),
            Note.deleted_at.is_(None),
        )
    )
    if platform:
        q = q.where(Note.platform == platform)
    if asset_type:
        q = q.where(NoteAsset.asset_type == asset_type)
    if cloud_marked is not None:
        if cloud_marked:
            q = q.where(NoteAsset.cloud_marked_at.is_not(None))
        else:
            q = q.where(NoteAsset.cloud_marked_at.is_(None))
    if stb_pushed is not None:
        if stb_pushed:
            q = q.where(Note.stb_pushed_at.is_not(None))
        else:
            q = q.where(Note.stb_pushed_at.is_(None))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.execute(
        q.order_by(NoteAsset.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": asset.id,
            "note_id": asset.note_id,
            "platform": note.platform,
            "note_title": note.title or "",
            "author_name": note.author_name or "",
            "asset_type": asset.asset_type,
            "url": _asset_display_url(asset),
            "local_path": asset.local_path or "",
            "cloud_marked": asset.cloud_marked_at is not None,
            "telegram_synced": asset.telegram_synced_at is not None,
            "stb_pushed": note.stb_pushed_at is not None,
            "created_at": asset.id,
        }
        for asset, note in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/notes")
def hub_notes(
    platform: Optional[str] = None,
    q: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = select(Note).where(
        Note.user_id == current_user.id,
        Note.deleted_at.is_(None),
    )
    if platform:
        base = base.where(Note.platform == platform)
    if q:
        like = f"%{q.strip()}%"
        base = base.where((Note.title.like(like)) | (Note.author_name.like(like)))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    notes = db.scalars(
        base.order_by(Note.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = []
    for note in notes:
        asset_count = (
            db.scalar(
                select(func.count())
                .select_from(NoteAsset)
                .where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
            )
            or 0
        )
        items.append(
            {
                "id": note.id,
                "platform": note.platform,
                "title": note.title or "",
                "author_name": note.author_name or "",
                "source": note.source or "",
                "asset_count": asset_count,
                "cloud_marked": note.cloud_marked_at is not None,
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}
