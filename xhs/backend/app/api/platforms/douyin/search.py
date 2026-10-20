from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import Note, NoteAsset, User
from backend.app.platforms.douyin import adapter
from backend.app.platforms.douyin.ingest import upsert_works
from backend.app.platforms.douyin.loader import DouyinVendorImportError
from backend.app.platforms.douyin.normalize import work_info_to_row
from backend.app.api.platforms.douyin._common import (
    account_auth,
    owned_douyin_account,
    serialize_row,
)

router = APIRouter(prefix="/douyin/works", tags=["douyin-works"])


class SearchRequest(BaseModel):
    account_id: int
    query: str = Field(min_length=1, max_length=120)
    offset: str = "0"
    sort_type: str = "0"
    publish_time: str = "0"
    filter_duration: str = ""
    search_range: str = ""
    content_type: str = ""


class IngestRequest(BaseModel):
    account_id: int
    rows: list[dict[str, Any]] = Field(default_factory=list)


def _serialize_stored_note(note: Note, cover_by_note: dict[int, str]) -> dict[str, Any]:
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    return {
        "id": note.id,
        "note_id": note.note_id,
        "title": note.title,
        "content": note.content,
        "author_name": note.author_name,
        "author_id": note.author_id,
        "work_url": raw.get("work_url", f"https://www.douyin.com/video/{note.note_id}"),
        "work_type": raw.get("work_type", ""),
        "cover_url": cover_by_note.get(note.id, raw.get("cover_url", "")),
        "image_urls": raw.get("image_urls", []),
        "digg_count": raw.get("digg_count", 0),
        "comment_count": raw.get("comment_count", 0),
        "collect_count": raw.get("collect_count", 0),
        "share_count": raw.get("share_count", 0),
        "create_time": raw.get("create_time", 0),
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


@router.get("")
def list_works(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    work_type: str = Query("", description="Filter by work type: video or images; empty for all"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = select(Note).where(
        Note.user_id == current_user.id,
        Note.platform == "douyin",
        Note.deleted_at.is_(None),
    )
    if work_type in ("video", "images"):
        # work_type is stored in notes.raw_json.work_type; match on the JSON field.
        base = base.where(Note.raw_json["work_type"].as_string() == work_type)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    notes = db.scalars(
        base.order_by(Note.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    note_ids = [note.id for note in notes]
    cover_by_note: dict[int, str] = {}
    if note_ids:
        assets = db.scalars(
            select(NoteAsset)
            .where(NoteAsset.note_id.in_(note_ids), NoteAsset.asset_type == "image")
            .order_by(NoteAsset.sort_order.asc())
        ).all()
        for asset in assets:
            cover_by_note.setdefault(asset.note_id, asset.url)
    return {
        "items": [_serialize_stored_note(note, cover_by_note) for note in notes],
        "page": page,
        "page_size": page_size,
        "total": total,
    }


@router.post("/search")
def search_works(
    payload: SearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, payload.account_id)
    try:
        auth = account_auth(db, account)
        result = adapter.search_works(
            auth,
            payload.query,
            payload.offset,
            sort_type=payload.sort_type,
            publish_time=payload.publish_time,
            filter_duration=payload.filter_duration,
            search_range=payload.search_range,
            content_type=payload.content_type,
        )
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    rows = [work_info_to_row(item) for item in result["items"]]
    return {
        "items": [serialize_row(row) for row in rows],
        "offset": result["offset"],
        "has_more": result["has_more"],
    }


@router.post("/ingest")
def ingest_works(
    payload: IngestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, payload.account_id)
    rows = [row for row in payload.rows if isinstance(row, dict) and row.get("note_id")]
    if not rows:
        return {"created": 0, "skipped": 0, "assets_failed": 0, "note_ids": []}
    try:
        counts = upsert_works(db, current_user.id, account, rows, source="keyword")
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return counts
