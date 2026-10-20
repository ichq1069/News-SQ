from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.core.time import shanghai_now
from backend.app.models import BloggerNote, Note, NoteAsset, PlatformAccount, User

router = APIRouter(prefix="/blogger", tags=["blogger"])


class AddToLibraryRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class CollectAuthorRequest(BaseModel):
    account_id: int
    author_id: str = ""
    author_name: str = ""
    user_url: str = Field(min_length=1)
    max_notes: int = Field(default=50, ge=1, le=200)
    channel: str = Field(default="", description="api|headless，空则用全局配置")


def _serialize(b: BloggerNote) -> dict[str, Any]:
    return {
        "id": b.id,
        "blogger_note_id": b.blogger_note_id,
        "author_id": b.author_id or "",
        "author_name": b.author_name or "",
        "title": b.title,
        "content": b.content,
        "cover_url": b.cover_url or "",
        "image_urls": b.image_urls or [],
        "video_url": b.video_url or "",
        "note_url": b.note_url or "",
        "in_content_library": bool(b.in_content_library),
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


@router.get("/notes")
def list_blogger_notes(
    author_id: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(BloggerNote).where(BloggerNote.user_id == current_user.id)
    if author_id:
        q = q.where(BloggerNote.author_id == author_id)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(BloggerNote.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "total": int(total),
        "page": max(page, 1),
        "page_size": page_size,
        "items": [_serialize(r) for r in rows],
    }


@router.post("/notes/add-to-library")
def add_blogger_notes_to_library(
    payload: AddToLibraryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """快照复制到内容库 notes，按 note_id 去重。"""
    rows = db.scalars(
        select(BloggerNote).where(BloggerNote.id.in_(payload.ids), BloggerNote.user_id == current_user.id)
    ).all()
    created = skipped = 0
    created_ids: set[int] = set()
    for b in rows:
        existing = db.scalars(
            select(Note).where(Note.user_id == current_user.id, Note.note_id == b.blogger_note_id, Note.deleted_at.is_(None))
        ).first()
        if existing is not None:
            if not b.in_content_library:
                b.in_content_library = True
            skipped += 1
            continue
        note = Note(
            user_id=current_user.id,
            platform_account_id=b.platform_account_id,
            platform=b.platform,
            note_id=b.blogger_note_id,
            title=b.title,
            content=b.content,
            author_name=b.author_name or "",
            author_id=b.author_id or "",
            source="hall_save",
            raw_json=b.raw_json or {},
        )
        db.add(note)
        db.flush()
        created_ids.add(note.id)
        for url in (b.image_urls or []):
            if url:
                db.add(NoteAsset(note_id=note.id, asset_type="image", url=str(url), local_path=""))
        if b.video_url:
            db.add(NoteAsset(note_id=note.id, asset_type="video", url=b.video_url, local_path=""))
        b.in_content_library = True
        created += 1
    db.commit()
    try:
        from backend.app.services.library_storage import enqueue_notes_storage

        created_note_ids = list(created_ids)
        if created_note_ids:
            enqueue_notes_storage(db, created_note_ids, current_user.id)
    except Exception as exc:
        logger.warning(f"blogger enqueue storage: {exc}")
        db.rollback()
    return {"created": created, "skipped": skipped}


@router.delete("/notes/{blogger_note_id}")
def delete_blogger_note(
    blogger_note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(BloggerNote, blogger_note_id)
    if row is None or row.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(row)
    db.commit()
    return {"id": blogger_note_id, "status": "deleted"}


@router.post("/authors/collect")
def collect_author_to_blogger(
    payload: CollectAuthorRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """名人大厅/博主库：作者主页采集 → blogger_notes（不进内容库）。"""
    account = db.get(PlatformAccount, payload.account_id)
    if account is None or account.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Account not found")

    from backend.app.api.notes import _get_latest_account_cookies
    from backend.app.api.platforms.xhs.crawl import _normalize_search_item
    from backend.app.api.platforms.xhs.pc import get_xhs_pc_api_adapter_factory, is_note_card
    from backend.app.core.config import get_settings

    cookies = _get_latest_account_cookies(db, account)
    adapter = get_xhs_pc_api_adapter_factory()(cookies)
    settings = get_settings()
    channel = (payload.channel or "").strip() or "api"
    saved = 0
    skipped = 0
    cursor = ""
    max_notes = payload.max_notes
    pages = 0
    while saved + skipped < max_notes and pages < 20:
        pages += 1
        if channel == "headless":
            # worker-compatible inline headless fetch via playwright request
            from backend.app.services.browser_transfer import fetch_bytes_via_browser
            # headless page scrape returns JSON string embedded; fallback to API if fails
            raw_payload = None
            # Prefer API list under headless if full DOM scrape not configured yet:
            # use API to keep schema stable; browser_transfer used for assets.
            ok, message, raw_payload = adapter.get_user_notes_page(payload.user_url, cursor=cursor)
        else:
            ok, message, raw_payload = adapter.get_user_notes_page(payload.user_url, cursor=cursor)
        if not ok or not isinstance(raw_payload, dict):
            logger.warning(f"blogger collect failed: {message}")
            break
        data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else {}
        raw_notes = data.get("notes") or []
        if not raw_notes:
            break
        for item in raw_notes:
            if saved + skipped >= max_notes:
                break
            if not is_note_card(item):
                continue
            norm = _normalize_search_item(item)
            nid = str(norm.get("note_id") or "").strip()
            if not nid:
                continue
            exists = db.scalars(
                select(BloggerNote).where(BloggerNote.user_id == current_user.id, BloggerNote.blogger_note_id == nid)
            ).first()
            if exists:
                skipped += 1
                continue
            # 列表页直存；缺图时尝试详情
            image_urls = list(norm.get("image_urls") or [])
            video_url = str(norm.get("video_url") or "")
            note_url = str(norm.get("note_url") or "")
            if not image_urls and not video_url and note_url:
                try:
                    okd, _md, detail = adapter.get_note_info(note_url)
                    if okd:
                        from backend.app.api.platforms.xhs.pc import _normalize_detail_payload
                        dnorm = _normalize_detail_payload(detail or {}, source_url=note_url)
                        image_urls = list(dnorm.get("image_urls") or [])
                        video_url = str(dnorm.get("video_url") or "")
                        if dnorm.get("title"):
                            norm["title"] = dnorm["title"]
                        if dnorm.get("content"):
                            norm["content"] = dnorm["content"]
                except Exception as exc:
                    logger.info(f"blogger detail skip: {exc}")
            db.add(
                BloggerNote(
                    user_id=current_user.id,
                    platform_account_id=account.id,
                    platform=account.platform,
                    blogger_note_id=nid,
                    author_id=str(norm.get("author_id") or payload.author_id or ""),
                    author_name=str(norm.get("author_name") or payload.author_name or ""),
                    title=str(norm.get("title") or ""),
                    content=str(norm.get("content") or ""),
                    cover_url=str(norm.get("cover_url") or ""),
                    image_urls=image_urls,
                    video_url=video_url,
                    note_url=note_url,
                    in_content_library=False,
                    raw_json=norm.get("raw") or {},
                )
            )
            db.commit()
            saved += 1
        if not data.get("has_more"):
            break
        cursor = str(data.get("cursor") or "")
        if not cursor:
            break

    # 同步 tracked_users
    if payload.author_name or payload.author_id:
        try:
            from backend.app.api.notes import _track_author
            _track_author(db, current_user.id, payload.author_name or "", payload.author_id or "")
            db.commit()
        except Exception as exc:
            logger.info(f"track author skip: {exc}")
    return {"saved": saved, "skipped": skipped, "channel": channel}
