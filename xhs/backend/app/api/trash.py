from __future__ import annotations

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.core.time import shanghai_now
from backend.app.models import Note, NoteAsset, User
from backend.app.services.asset_reaper import reaper_reap_asset, reaper_reap_note
from backend.app.services.note_exclusions import (
    clear_note_exclusion,
    record_note_exclusion,
)

router = APIRouter(prefix="/trash", tags=["trash"])


def _serialize_trash_note(note: Note, asset_count: int) -> dict:
    return {
        "kind": "note",
        "id": note.id,
        "platform": note.platform,
        "title": note.title,
        "author_name": note.author_name,
        "asset_count": asset_count,
        "deleted_at": note.deleted_at.isoformat() if note.deleted_at else "",
    }


def _serialize_trash_asset(asset: NoteAsset, note: Note) -> dict:
    return {
        "kind": "asset",
        "id": asset.id,
        "note_id": asset.note_id,
        "platform": note.platform if note else "",
        "note_title": note.title if note else "",
        "asset_type": asset.asset_type,
        "url": asset.url,
        "local_path": asset.local_path,
        "cloud_marked": asset.cloud_marked_at is not None,
        "deleted_at": asset.deleted_at.isoformat() if asset.deleted_at else "",
    }


@router.get("")
def list_trash(
    kind: str = Query("note", pattern="^(note|asset)$"),
    platform: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if kind == "note":
        q = select(Note).where(
            Note.user_id == current_user.id,
            Note.deleted_at.is_not(None),
        )
        if platform:
            q = q.where(Note.platform == platform)
        total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = db.scalars(
            q.order_by(Note.deleted_at.desc(), Note.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = []
        for note in rows:
            asset_count = (
                db.scalar(
                    select(func.count())
                    .select_from(NoteAsset)
                    .where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_not(None))
                )
                or 0
            )
            items.append(_serialize_trash_note(note, asset_count))
    else:
        q = (
            select(NoteAsset, Note)
            .join(Note, NoteAsset.note_id == Note.id)
            .where(
                Note.user_id == current_user.id,
                NoteAsset.deleted_at.is_not(None),
                Note.deleted_at.is_(None),
            )
        )
        if platform:
            q = q.where(Note.platform == platform)
        total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = db.execute(
            q.order_by(NoteAsset.deleted_at.desc(), NoteAsset.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [_serialize_trash_asset(asset, note) for asset, note in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/note/{note_id}/restore")
def restore_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.get(Note, note_id)
    if note is None or note.user_id != current_user.id or note.deleted_at is None:
        raise HTTPException(status_code=404, detail="回收站中未找到该笔记")
    trashed_at = note.deleted_at
    note.deleted_at = None
    # 级联恢复与笔记同批软删的资产；单独软删的资产保持在回收站
    db.execute(
        update(NoteAsset)
        .where(
            NoteAsset.note_id == note.id,
            NoteAsset.deleted_at == trashed_at,
        )
        .values(deleted_at=None)
    )
    # 恢复后允许后台抓取再次采集该笔记
    clear_note_exclusion(
        db,
        user_id=note.user_id,
        note_id=note.note_id,
        platform=note.platform,
    )
    db.commit()
    return {"id": note_id, "status": "restored"}


@router.post("/asset/{asset_id}/restore")
def restore_asset(
    asset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(NoteAsset, Note)
        .join(Note, NoteAsset.note_id == Note.id)
        .where(NoteAsset.id == asset_id, Note.user_id == current_user.id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="回收站中未找到该资产")
    asset, note = row
    if asset.deleted_at is None:
        raise HTTPException(status_code=400, detail="该资产不在回收站中")
    if note.deleted_at is not None:
        raise HTTPException(status_code=400, detail="所属笔记仍在回收站，请先恢复笔记")
    asset.deleted_at = None
    db.commit()
    return {"id": asset_id, "status": "restored"}


@router.delete("/note/{note_id}")
def purge_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.get(Note, note_id)
    if note is None or note.user_id != current_user.id or note.deleted_at is None:
        raise HTTPException(status_code=404, detail="回收站中未找到该笔记")
    record_note_exclusion(
        db,
        user_id=note.user_id,
        platform=note.platform,
        note_id=note.note_id,
        reason="purged",
    )
    result = reaper_reap_note(db, note, remove_row=True)
    db.commit()
    return {"id": note_id, "status": "purged", "result": asdict(result)}


@router.delete("/asset/{asset_id}")
def purge_asset(
    asset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(NoteAsset, Note)
        .join(Note, NoteAsset.note_id == Note.id)
        .where(NoteAsset.id == asset_id, Note.user_id == current_user.id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="回收站中未找到该资产")
    asset, _note = row
    if asset.deleted_at is None:
        raise HTTPException(status_code=400, detail="该资产不在回收站中")
    result = reaper_reap_asset(db, asset, remove_row=True)
    db.commit()
    return {"id": asset_id, "status": "purged", "result": asdict(result)}


@router.post("/clear")
def clear_trash(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    succeeded = 0
    failed = 0
    reasons: list[str] = []

    notes = db.scalars(
        select(Note).where(
            Note.user_id == current_user.id,
            Note.deleted_at.is_not(None),
        )
    ).all()
    for note in notes:
        record_note_exclusion(
            db,
            user_id=note.user_id,
            platform=note.platform,
            note_id=note.note_id,
            reason="purged",
        )
        result = reaper_reap_note(db, note, remove_row=True)
        if result.ok:
            succeeded += 1
        else:
            failed += 1
            reasons.extend(result.failed)

    orphan_assets = db.execute(
        select(NoteAsset, Note)
        .join(Note, NoteAsset.note_id == Note.id)
        .where(
            Note.user_id == current_user.id,
            NoteAsset.deleted_at.is_not(None),
            Note.deleted_at.is_(None),
        )
    ).all()
    for asset, _note in orphan_assets:
        result = reaper_reap_asset(db, asset, remove_row=True)
        if result.ok:
            succeeded += 1
        else:
            failed += 1
            reasons.extend(result.failed)

    db.commit()
    return {
        "succeeded": succeeded,
        "failed": failed,
        "reasons": reasons[:20],
        "cleared_at": shanghai_now().isoformat(),
    }
