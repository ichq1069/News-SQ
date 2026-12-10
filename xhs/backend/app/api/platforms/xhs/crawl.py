from __future__ import annotations

import json
import time
from typing import Any, Generator, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.api.platforms.xhs.pc import (
    _get_owned_pc_account_cookies,
    is_note_card,
    _normalize_detail_payload,
    _normalize_search_item,
    normalize_comment_payload,
    get_xhs_pc_api_adapter_factory,
)
from backend.app.api.notes import _asset_display_url
from backend.app.api.tasks import serialize_task
from backend.app.core.database import get_db
from backend.app.core.signed_url import sign_media_url
from backend.app.core.deps import get_current_user
from backend.app.models import CloudAssetBatch, IgnoredNote, Note, NoteAsset, PlatformAccount, Task, TrackedUser, User, PushRecord, TelegramSyncItem
from backend.app.services.note_exclusions import excluded_note_ids
from backend.app.services.url_clean import extract_xhs_token
router = APIRouter(prefix="/xhs/crawl", tags=["xhs-crawl"])


class CrawlSearchNotesRequest(BaseModel):
    account_id: int
    keyword: str = Field(min_length=1, max_length=120)
    page: int = Field(default=1, ge=1)
    save_to_library: bool = True
    fetch_comments: bool = False


class CrawlNoteUrlsRequest(BaseModel):
    account_id: int
    urls: list[str] = Field(min_length=1, max_length=50)
    save_to_library: bool = True
    fetch_comments: bool = False


class CrawlUserNotesRequest(BaseModel):
    account_id: int
    user_url: str = Field(min_length=1)
    save_to_library: bool = True


class CrawlUserNotesPageRequest(BaseModel):
    account_id: int
    user_url: str = Field(min_length=1)
    cursor: str = ""


class ImportUserNotesRequest(BaseModel):
    account_id: int
    items: list[dict[str, Any]] = Field(min_length=1, max_length=200)


class IgnoreNoteRequest(BaseModel):
    note_id: str = Field(min_length=1, max_length=128)


class DataCrawlRequest(BaseModel):
    account_id: int
    mode: Literal["note_urls", "search", "comments", "user"]
    urls: list[str] = Field(default_factory=list, max_length=100)
    keyword: str = Field(default="", max_length=120)
    pages: int = Field(default=1, ge=1, le=20)
    max_notes: int = Field(default=20, ge=1, le=200)
    time_sleep: float = Field(default=0, ge=0, le=60)
    fetch_comments: bool = False
    sort_type_choice: int = Field(default=0, ge=0, le=4)
    note_type: int = Field(default=0, ge=0, le=2)
    note_time: int = Field(default=0, ge=0, le=3)
    note_range: int = Field(default=0, ge=0, le=3)
    pos_distance: int = Field(default=0, ge=0, le=2)
    geo: str = ""


def _serialize_note(note: Note) -> dict[str, Any]:
    return {
        "id": note.id,
        "platform": note.platform,
        "platform_account_id": note.platform_account_id,
        "note_id": note.note_id,
        "title": note.title,
        "content": note.content,
        "author_name": note.author_name,
        "raw_json": note.raw_json,
        "created_at": note.created_at.isoformat(),
    }


def _create_crawl_task(
    db: Session,
    current_user: User,
    crawl_type: str,
    payload: dict[str, Any],
) -> Task:
    task = Task(
        user_id=current_user.id,
        platform="xhs",
        task_type="crawl",
        status="running",
        progress=10,
        payload={"crawl_type": crawl_type, **payload},
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _complete_task(db: Session, task: Task, payload: dict[str, Any]) -> Task:
    task.status = "completed"
    task.progress = 100
    task.payload = {**(task.payload or {}), **payload}
    db.commit()
    db.refresh(task)
    return task


def _fail_task(db: Session, task: Task, error: str) -> None:
    task.status = "failed"
    task.progress = 100
    task.payload = {**(task.payload or {}), "error": error}
    db.commit()


def _data_items(raw_payload: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_payload, dict):
        return []
    data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else raw_payload
    items = data.get("items") or data.get("notes") or data.get("list") or []
    return [item for item in items if is_note_card(item)]


def _raw_with_metrics(normalized: dict[str, Any]) -> dict[str, Any]:
    raw = normalized.get("raw") if isinstance(normalized.get("raw"), dict) else {}
    merged = {
        **raw,
        "note_url": normalized.get("note_url", ""),
        "tags": normalized.get("tags", []),
        "likes": normalized.get("likes", 0),
        "collects": normalized.get("collects", 0),
        "comments": normalized.get("comments", 0),
        "shares": normalized.get("shares", 0),
    }
    for key in ("cover_url", "image_urls", "video_url", "type"):
        value = normalized.get(key)
        if value and not merged.get(key):
            merged[key] = value
    return merged


def _image_urls(normalized: dict[str, Any]) -> list[str]:
    urls = normalized.get("image_urls")
    if isinstance(urls, list) and urls:
        candidates = [str(url) for url in urls if url]
    else:
        cover_url = normalized.get("cover_url")
        candidates = [str(cover_url)] if cover_url else []
    # 与批量保存路径一致：同一图片的多种尺寸地址只保留首个，避免重复资产与重复下载
    return list(dict.fromkeys(candidates))


def _video_url(normalized: dict[str, Any]) -> str:
    return str(normalized.get("video_url") or normalized.get("video_addr") or "")


def _save_normalized_notes(
    db: Session,
    account: PlatformAccount,
    normalized_items: list[dict[str, Any]],
    source: str = "",
    respect_exclusions: bool = True,
) -> list[Note]:
    saved: list[Note] = []
    excluded = (
        excluded_note_ids(
            db,
            user_id=account.user_id,
            note_ids=[str(item.get("note_id") or "") for item in normalized_items],
            platform=account.platform,
        )
        if respect_exclusions
        else set()
    )
    for normalized in normalized_items:
        note_id = str(normalized.get("note_id") or "").strip()
        if not note_id:
            continue
        if note_id in excluded:
            continue
        note = db.scalars(
            select(Note).where(Note.user_id == account.user_id, Note.note_id == note_id)
        ).first()
        if note is None:
            note = Note(user_id=account.user_id, platform_account_id=account.id, platform=account.platform, note_id=note_id)
            db.add(note)
        if source:
            note.source = source
        note.title = str(normalized.get("title") or "")
        note.content = str(normalized.get("content") or "")
        note.author_name = str(normalized.get("author_name") or "")
        merged_raw = _raw_with_metrics(normalized)
        if isinstance(merged_raw, dict) and normalized.get("author_id"):
            merged_raw["author_id"] = str(normalized.get("author_id") or "")
        note.raw_json = merged_raw
        if normalized.get("author_id"):
            note.author_id = str(normalized.get("author_id") or "")
        if normalized.get("author_name"):
            note.author_name = str(normalized.get("author_name") or note.author_name or "")
        # 重新采集命中回收站笔记时复活
        note.deleted_at = None
        db.flush()
        # 覆盖旧资产前经 AssetReaper 清理本地/R2/TG（requirements R1.6）
        from backend.app.services.asset_reaper import reaper_reap_asset

        stale_assets = db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id)).all()
        for stale in stale_assets:
            reaper_reap_asset(db, stale, remove_row=True)
        db.flush()
        video_url = _video_url(normalized)
        for url in _image_urls(normalized):
            local_name = _download_asset(url, account.user_id, "image")
            db.add(
                NoteAsset(
                    note_id=note.id,
                    asset_type="image",
                    url=url,
                    local_path=local_name or "",
                    xhs_token=extract_xhs_token(url),
                )
            )
        if video_url:
            local_name = _download_asset(video_url, account.user_id, "video")
            db.add(
                NoteAsset(
                    note_id=note.id,
                    asset_type="video",
                    url=video_url,
                    local_path=local_name or "",
                    xhs_token=extract_xhs_token(video_url),
                )
            )
        saved.append(note)

    db.commit()
    for note in saved:
        db.refresh(note)
    try:
        from backend.app.services.library_storage import enqueue_notes_storage
        enqueue_notes_storage(db, [n.id for n in saved], account.user_id)
    except Exception as exc:
        import logging

        logging.getLogger("crawl").warning(f"crawl enqueue storage: {exc}")
    if saved:
        try:
            from backend.app.services.yike_sync import maybe_auto_sync_background

            maybe_auto_sync_background(account.user_id, note_ids=[n.id for n in saved])
        except Exception as exc:
            import logging

            logging.getLogger("crawl").warning(f"crawl yike auto sync: {exc}")
    return saved


def _download_asset(url: str, user_id: int, asset_type: str) -> str | None:
    from backend.app.services.asset_downloader import download_asset_to_local
    return download_asset_to_local(url, user_id, asset_type)


def _sleep_between_requests(seconds: float) -> None:
    if seconds > 0:
        time.sleep(min(seconds, 60))


def _crawl_data_item(
    *,
    source: str,
    status: str,
    note: dict[str, Any] | None = None,
    comments: list[dict[str, Any]] | None = None,
    error: str = "",
) -> dict[str, Any]:
    return {
        "source": source,
        "status": status,
        "error": error,
        "note": note,
        "comments": comments or [],
        "comment_count": len(comments or []),
    }


def _owned_pc_account(db: Session, current_user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if (
        account is None
        or account.user_id != current_user.id
        or account.platform != "xhs"
        or account.sub_type != "pc"
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.post("/search-notes")
def crawl_search_notes(
    payload: CrawlSearchNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    account = _owned_pc_account(db, current_user, payload.account_id)
    cookies = _get_owned_pc_account_cookies(db, current_user, payload.account_id)
    task = _create_crawl_task(
        db,
        current_user,
        "search_notes",
        {"account_id": account.id, "keyword": payload.keyword, "page": payload.page},
    )
    success, message, raw_payload = adapter_factory(cookies).search_note(payload.keyword, page=payload.page)
    if not success:
        _fail_task(db, task, message or "XHS search crawl failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message or "XHS search crawl failed")

    normalized_items = [_normalize_search_item(item) for item in _data_items(raw_payload)]
    saved_notes = _save_normalized_notes(db, account, normalized_items, source="search") if payload.save_to_library else []
    task = _complete_task(
        db,
        task,
        {"result_count": len(normalized_items), "saved_count": len(saved_notes)},
    )
    return {
        "task": serialize_task(task),
        "result_count": len(normalized_items),
        "saved_count": len(saved_notes),
        "items": [_serialize_note(note) for note in saved_notes],
        "raw": raw_payload,
    }


@router.post("/note-urls")
def crawl_note_urls(
    payload: CrawlNoteUrlsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    account = _owned_pc_account(db, current_user, payload.account_id)
    cookies = _get_owned_pc_account_cookies(db, current_user, payload.account_id)
    task = _create_crawl_task(
        db,
        current_user,
        "note_urls",
        {"account_id": account.id, "url_count": len(payload.urls)},
    )
    adapter = adapter_factory(cookies)
    normalized_items: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for url in payload.urls:
        success, message, raw_payload = adapter.get_note_info(url)
        if success:
            normalized_items.append(_normalize_detail_payload(raw_payload or {}))
        else:
            errors.append({"url": url, "error": message or "XHS note detail crawl failed"})

    saved_notes = _save_normalized_notes(db, account, normalized_items, source="note_url") if payload.save_to_library else []
    task = _complete_task(
        db,
        task,
        {"result_count": len(normalized_items), "saved_count": len(saved_notes), "errors": errors},
    )
    return {
        "task": serialize_task(task),
        "result_count": len(normalized_items),
        "saved_count": len(saved_notes),
        "items": [_serialize_note(note) for note in saved_notes],
        "raw": raw_payload,
    }


def _cache_home_total(db: Session, account: PlatformAccount, user_url: str, total: int) -> None:
    """将主页笔记总数缓存到 tracked_users（静默失败）。"""
    import urllib.parse

    try:
        path_parts = [p for p in urllib.parse.urlparse(user_url).path.split("/") if p]
        author_id = path_parts[-1] if path_parts else ""
    except Exception:
        author_id = ""
    if not author_id:
        return
    try:
        tracked = db.scalars(
            select(TrackedUser).where(
                TrackedUser.user_id == account.user_id,
                TrackedUser.platform == "xhs",
                TrackedUser.author_id == author_id,
            )
        ).first()
        if tracked is None:
            return
        from backend.app.core.time import shanghai_now

        tracked.home_total = int(total)
        tracked.home_total_at = shanghai_now()
        db.commit()
    except Exception:
        db.rollback()


MAX_EMPTY_REFETCH_PAGES = 5


def _split_filtered_notes(
    db: Session, user_id: int, items: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], int, int]:
    """按当前用户已入库与已忽略拆分，返回 (保留项, 已入库数, 已忽略数)。"""
    note_ids = [str(i.get("note_id") or "") for i in items]
    valid_ids = [nid for nid in note_ids if nid]
    in_library: set[str] = set()
    ignored: set[str] = set()
    if valid_ids:
        in_library = {
            str(r[0])
            for r in db.execute(
                select(Note.note_id).where(Note.user_id == user_id, Note.note_id.in_(valid_ids), Note.deleted_at.is_(None))
            ).all()
        }
        ignored = {
            str(r[0])
            for r in db.execute(
                select(IgnoredNote.note_id).where(
                    IgnoredNote.user_id == user_id, IgnoredNote.note_id.in_(valid_ids)
                )
            ).all()
        }
    kept: list[dict[str, Any]] = []
    skipped_library = skipped_ignored = 0
    for item in items:
        nid = str(item.get("note_id") or "")
        if not nid:
            continue
        if nid in in_library:
            skipped_library += 1
        elif nid in ignored:
            skipped_ignored += 1
        else:
            kept.append(item)
    return kept, skipped_library, skipped_ignored


@router.post("/user-notes-page")
def crawl_user_notes_page(
    payload: CrawlUserNotesPageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    """Single page of user posted notes, normalized, no library save, no download.

    Filters notes already in the library or ignored by the current user; when the
    filtered page is empty and more pages exist, up to MAX_EMPTY_REFETCH_PAGES
    following pages are fetched automatically.
    """
    cookies = _get_owned_pc_account_cookies(db, current_user, payload.account_id)
    adapter = adapter_factory(cookies)
    cursor = payload.cursor
    kept_items: list[dict[str, Any]] = []
    skipped_in_library = skipped_ignored = 0
    next_cursor = ""
    has_more = False
    home_note_total: int | None = None
    pages_fetched = 0
    while pages_fetched < MAX_EMPTY_REFETCH_PAGES:
        success, message, raw_payload = adapter.get_user_notes_page(
            payload.user_url, cursor=cursor
        )
        if not success or not isinstance(raw_payload, dict):
            if pages_fetched == 0:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=message or "XHS user notes page crawl failed",
                )
            break
        pages_fetched += 1
        data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else {}
        raw_notes = data.get("notes") or []
        normalized_items = [
            _normalize_search_item(item)
            for item in raw_notes
            if isinstance(item, dict)
        ]
        page_items, page_lib, page_ign = _split_filtered_notes(
            db, current_user.id, normalized_items
        )
        kept_items.extend(page_items)
        skipped_in_library += page_lib
        skipped_ignored += page_ign
        next_cursor = str(data.get("cursor") or "")
        has_more = bool(data.get("has_more"))
        if kept_items or not has_more:
            break
        if not next_cursor:
            break
        cursor = next_cursor
    try:
        home_note_total = adapter.get_user_total_notes(payload.user_url)
    except Exception:
        home_note_total = None
    account = db.get(PlatformAccount, payload.account_id)
    if account is not None and home_note_total is not None:
        _cache_home_total(db, account, payload.user_url, home_note_total)
    return {
        "items": kept_items,
        "next_cursor": next_cursor,
        "has_more": has_more,
        "result_count": len(kept_items),
        "home_note_total": home_note_total,
        "skipped_in_library": skipped_in_library,
        "skipped_ignored": skipped_ignored,
    }


@router.post("/user-notes/import")
def import_user_notes(
    payload: ImportUserNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量将主页笔记列表（已勾选）写入内容库，按 note_id 去重。"""
    account = _owned_pc_account(db, current_user, payload.account_id)
    note_ids = [str(item.get("note_id") or "").strip() for item in payload.items]
    valid_ids = [nid for nid in note_ids if nid]
    existing_ids: set[str] = set()
    if valid_ids:
        rows = db.execute(
            select(Note.note_id).where(
                Note.user_id == account.user_id,
                Note.note_id.in_(valid_ids),
                Note.deleted_at.is_(None),
            )
        ).all()
        existing_ids = {str(r[0]) for r in rows}
    created = skipped = failed = 0
    errors: list[dict[str, str]] = []
    for item in payload.items:
        note_id = str(item.get("note_id") or "").strip()
        if not note_id:
            failed += 1
            errors.append({"note_id": "", "error": "missing note_id"})
            continue
        if note_id in existing_ids:
            skipped += 1
            continue
        try:
            _save_normalized_notes(db, account, [item], source="user_crawl")
            db.commit()
            existing_ids.add(note_id)
            created += 1
        except Exception as exc:
            db.rollback()
            failed += 1
            errors.append({"note_id": note_id, "error": str(exc)[:300]})
    return {"created": created, "skipped": skipped, "failed": failed, "errors": errors}


@router.get("/ignored-notes")
def list_ignored_notes(
    page: int = 1,
    page_size: int = 24,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """当前用户已忽略笔记分页列表（尽力关联笔记标题/封面）。"""
    page = max(page, 1)
    page_size = max(1, min(page_size, 100))
    total = db.scalar(
        select(func.count()).select_from(IgnoredNote).where(IgnoredNote.user_id == current_user.id)
    ) or 0
    rows = db.scalars(
        select(IgnoredNote)
        .where(IgnoredNote.user_id == current_user.id)
        .order_by(IgnoredNote.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    note_ids = [r.note_id for r in rows]
    notes_map: dict[str, Note] = {}
    if note_ids:
        for n in db.scalars(
            select(Note).where(Note.user_id == current_user.id, Note.note_id.in_(note_ids), Note.deleted_at.is_(None))
        ).all():
            notes_map[n.note_id] = n
    items = []
    for r in rows:
        n = notes_map.get(r.note_id)
        items.append(
            {
                "id": r.id,
                "note_id": r.note_id,
                "title": (n.title if n else "") or "",
                "cover_url": ((n.cover_url if n else "") or ""),
                "author_name": (n.author_name if n else "") or "",
                "in_library": n is not None,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/ignored-notes")
def ignore_note(
    payload: IgnoreNoteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """忽略一条笔记（幂等）。"""
    exists = db.scalar(
        select(IgnoredNote.id).where(
            IgnoredNote.user_id == current_user.id, IgnoredNote.note_id == payload.note_id
        )
    )
    if exists is None:
        db.add(IgnoredNote(user_id=current_user.id, note_id=payload.note_id))
        db.commit()
    return {"note_id": payload.note_id, "ignored": True}


@router.delete("/ignored-notes/{note_id}")
def unignore_note(
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """取消忽略（幂等）。"""
    db.execute(
        delete(IgnoredNote).where(
            IgnoredNote.user_id == current_user.id, IgnoredNote.note_id == note_id
        )
    )
    db.commit()
    return {"note_id": note_id, "ignored": False}


@router.post("/user-notes")
def crawl_user_notes(
    payload: CrawlUserNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    account = _owned_pc_account(db, current_user, payload.account_id)
    cookies = _get_owned_pc_account_cookies(db, current_user, payload.account_id)
    task = _create_crawl_task(
        db,
        current_user,
        "user_notes",
        {"account_id": account.id, "user_url": payload.user_url},
    )
    success, message, raw_payload = adapter_factory(cookies).get_user_notes(payload.user_url)
    if not success:
        _fail_task(db, task, message or "XHS user notes crawl failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message or "XHS user notes crawl failed")

    normalized_items = [_normalize_search_item(item) for item in _data_items(raw_payload)]
    saved_notes = _save_normalized_notes(db, account, normalized_items, source="user_crawl") if payload.save_to_library else []
    task = _complete_task(
        db,
        task,
        {"result_count": len(normalized_items), "saved_count": len(saved_notes)},
    )
    return {
        "task": serialize_task(task),
        "result_count": len(normalized_items),
        "saved_count": len(saved_notes),
        "items": [_serialize_note(note) for note in saved_notes],
        "raw": raw_payload,
    }


def _sse_event(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/data")
def crawl_data(
    payload: DataCrawlRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    account = _owned_pc_account(db, current_user, payload.account_id)
    cookies = _get_owned_pc_account_cookies(db, current_user, payload.account_id)
    task = _create_crawl_task(
        db,
        current_user,
        f"data_{payload.mode}",
        {
            "account_id": account.id,
            "mode": payload.mode,
            "keyword": payload.keyword,
            "url_count": len(payload.urls),
            "pages": payload.pages,
            "time_sleep": payload.time_sleep,
        },
    )
    task_id = task.id
    adapter = adapter_factory(cookies)

    def generate() -> Generator[str, None, None]:
        items: list[dict[str, Any]] = []
        normalized_for_save: list[dict[str, Any]] = []
        error_occurred = False

        try:
            if payload.mode == "note_urls":
                for index, url in enumerate(payload.urls):
                    success, message, raw_payload = adapter.get_note_info(url)
                    if success:
                        note = _normalize_detail_payload(raw_payload or {})
                        note["note_url"] = note.get("note_url") or url
                        normalized_for_save.append(note)
                        comments_list: list[dict[str, Any]] = []
                        if payload.fetch_comments:
                            cs, cm, cp = adapter.get_note_comments(url)
                            if cs:
                                comments_list = normalize_comment_payload(cp)
                            else:
                                item = _crawl_data_item(source=url, status="failed", note=note, error=cm or "comment crawl failed")
                                items.append(item)
                                yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                                _sleep_between_requests(payload.time_sleep)
                                continue
                        item = _crawl_data_item(source=url, status="success", note=note, comments=comments_list)
                    else:
                        item = _crawl_data_item(source=url, status="failed", error=message or "detail crawl failed")
                    items.append(item)
                    yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                    if index < len(payload.urls) - 1:
                        _sleep_between_requests(payload.time_sleep)

            elif payload.mode == "comments":
                for index, url in enumerate(payload.urls):
                    success, message, raw_payload = adapter.get_note_comments(url)
                    if success:
                        item = _crawl_data_item(source=url, status="success", comments=normalize_comment_payload(raw_payload))
                    else:
                        item = _crawl_data_item(source=url, status="failed", error=message or "comment crawl failed")
                    items.append(item)
                    yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                    if index < len(payload.urls) - 1:
                        _sleep_between_requests(payload.time_sleep)

            elif payload.mode == "user":
                # 用户主页模式：把 urls 当主页 URL，分页循环直到无更多或达到 max_notes
                user_urls = [u.strip() for u in payload.urls if u and u.strip()]
                if not user_urls:
                    yield _sse_event({"type": "error", "message": "User profile URL is required"})
                    return
                for user_url in user_urls:
                    cursor = ""
                    page_idx = 0
                    while True:
                        page_idx += 1
                        if len(items) >= payload.max_notes:
                            break
                        success, message, raw_payload = adapter.get_user_notes_page(user_url, cursor=cursor)
                        if not success:
                            item = _crawl_data_item(source=f"{user_url}#page:{page_idx}", status="failed", error=message or "user notes page failed")
                            items.append(item)
                            yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                            break
                        yield _sse_event({"type": "progress", "message": f"主页第 {page_idx} 页完成，开始获取详情..."})
                        data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else {}
                        raw_notes = data.get("notes") or []
                        if not raw_notes:
                            break
                        for raw_item in raw_notes:
                            if len(items) >= payload.max_notes:
                                break
                            search_note = _normalize_search_item(raw_item if isinstance(raw_item, dict) else {})
                            note_url = search_note.get("note_url") or ""
                            source = note_url or str(search_note.get("note_id") or f"{user_url}#page:{page_idx}")
                            detail_note = search_note
                            if note_url:
                                ds, dm, dp = adapter.get_note_info(note_url)
                                if ds:
                                    detail_note = _normalize_detail_payload(dp or {}, source_url=note_url)
                                    detail_note["note_url"] = detail_note.get("note_url") or note_url
                                else:
                                    item = _crawl_data_item(source=source, status="failed", note=search_note, error=dm or "detail failed")
                                    items.append(item)
                                    yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                                    _sleep_between_requests(payload.time_sleep)
                                    continue
                            normalized_for_save.append(detail_note)
                            item = _crawl_data_item(source=source, status="success", note=detail_note)
                            items.append(item)
                            yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                            _sleep_between_requests(payload.time_sleep)
                        if len(items) >= payload.max_notes:
                            break
                        if not data.get("has_more"):
                            break
                        cursor = str(data.get("cursor") or "")
                        if not cursor:
                            break
                        _sleep_between_requests(payload.time_sleep)
                    if len(items) >= payload.max_notes:
                        break

            else:
                if not payload.keyword.strip():
                    yield _sse_event({"type": "error", "message": "Keyword is required"})
                    return
                seen_urls: list[str] = []
                for page in range(1, payload.pages + 1):
                    success, message, raw_payload = adapter.search_note(
                        payload.keyword, page=page,
                        sort_type_choice=payload.sort_type_choice,
                        note_type=payload.note_type,
                        note_time=payload.note_time,
                        note_range=payload.note_range,
                        pos_distance=payload.pos_distance,
                        geo=payload.geo,
                    )
                    if not success:
                        item = _crawl_data_item(source=f"page:{page}", status="failed", error=message or "search failed")
                        items.append(item)
                        yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                        break
                    yield _sse_event({"type": "progress", "message": f"搜索第 {page} 页完成，开始获取详情..."})
                    for raw_item in _data_items(raw_payload):
                        if len(items) >= payload.max_notes:
                            break
                        search_note = _normalize_search_item(raw_item)
                        note_url = search_note.get("note_url") or ""
                        source = note_url or str(search_note.get("note_id") or f"page:{page}")
                        if source in seen_urls:
                            continue
                        seen_urls.append(source)
                        detail_note = search_note
                        if note_url:
                            ds, dm, dp = adapter.get_note_info(note_url)
                            if ds:
                                detail_note = _normalize_detail_payload(dp or {}, source_url=note_url)
                                detail_note["note_url"] = detail_note.get("note_url") or note_url
                            else:
                                item = _crawl_data_item(source=source, status="failed", note=search_note, error=dm or "detail failed")
                                items.append(item)
                                yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                                _sleep_between_requests(payload.time_sleep)
                                continue
                        comments_list = []
                        if payload.fetch_comments and note_url:
                            cs, cm, cp = adapter.get_note_comments(note_url)
                            if cs:
                                comments_list = normalize_comment_payload(cp)
                            else:
                                item = _crawl_data_item(source=source, status="failed", note=detail_note, error=cm or "comment failed")
                                items.append(item)
                                yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                                _sleep_between_requests(payload.time_sleep)
                                continue
                        normalized_for_save.append(detail_note)
                        item = _crawl_data_item(source=source, status="success", note=detail_note, comments=comments_list)
                        items.append(item)
                        yield _sse_event({"type": "item", "index": len(items) - 1, "item": item})
                        _sleep_between_requests(payload.time_sleep)
                    if len(items) >= payload.max_notes:
                        break
                    data = (raw_payload or {}).get("data") or {}
                    if not data.get("has_more", False):
                        break

        except Exception as exc:
            error_occurred = True
            yield _sse_event({"type": "error", "message": str(exc)})

        success_count = len([i for i in items if i["status"] == "success"])
        failed_count = len(items) - success_count
        saved_count = 0
        try:
            if normalized_for_save:
                saved_notes = _save_normalized_notes(db, account, normalized_for_save, source="data_crawl")
                saved_count = len(saved_notes)
                for n in saved_notes:
                    from backend.app.api.notes import _track_author as _ta
                    _ta(db, account.user_id, n.author_name or "", (n.raw_json or {}).get("author_id", "") if isinstance(n.raw_json, dict) else "")
                db.commit()
            if error_occurred:
                _fail_task(db, task, "partial failure")
            else:
                _complete_task(db, task, {"result_count": success_count, "failed_count": failed_count, "saved_count": saved_count})
        except Exception as exc:
            try:
                db.rollback()
            except Exception:
                pass

        yield _sse_event({
            "type": "done",
            "task_id": task_id,
            "total": len(items),
            "success_count": success_count,
            "failed_count": failed_count,
            "saved_count": saved_count,
        })

    return StreamingResponse(generate(), media_type="text/event-stream")


class SaveResultRequest(BaseModel):
    account_id: int
    note: dict[str, Any]


@router.post("/save-result")
def save_crawl_result(
    payload: SaveResultRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _owned_pc_account(db, current_user, payload.account_id)
    note_id = str(payload.note.get("note_id") or "").strip()
    if not note_id:
        raise HTTPException(status_code=422, detail="抓取结果缺少 note_id")
    existing = db.scalars(
        select(Note).where(
            Note.user_id == current_user.id,
            Note.note_id == note_id,
            Note.deleted_at.is_(None),
        )
    ).first()
    if existing is not None:
        return {"saved": 0, "already": True, "note_id": note_id}
    saved = _save_normalized_notes(db, account, [payload.note], source="data_crawl")
    return {"saved": len(saved), "already": False, "note_id": note_id}


class PushToStbRequest(BaseModel):
    account_id: int
    url: str = Field(min_length=1)
    stb_base_url: str = Field(min_length=1)
    stb_push_secret: str = Field(min_length=1)
    album_name: str = ""
    incremental: bool = False


class PushNotePayload(BaseModel):
    note_id: str
    note_url: str = ""
    title: str = ""
    content: str = ""
    author_name: str = ""
    tags: list[str] = Field(default_factory=list)
    image_urls: list[str] = Field(default_factory=list)


class PushReceiveRequest(BaseModel):
    notes: list[PushNotePayload] = Field(min_length=1)
    album_name: str = ""
    album_id: str = ""
    user_id: str = ""
    secret: str


def _push_notes_to_stb(
    stb_base_url: str,
    stb_push_secret: str,
    notes: list[dict[str, Any]],
    album_name: str = "",
    album_id: str = "",
) -> dict[str, Any]:
    """POST normalized notes to STB receive endpoint."""
    import os
    import urllib.request

    payload = json.dumps(
        {
            "notes": notes,
            "album_name": album_name,
            "album_id": album_id,
            "secret": stb_push_secret,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    url = stb_base_url.rstrip("/") + "/api/parse/xhs-import/receive"
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    # The STB receive endpoint downloads each image synchronously, so large
    # batches can take well over a minute. Default to 5 minutes, overridable.
    timeout = int(os.environ.get("STB_PUSH_TIMEOUT", "300") or "300")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
    return json.loads(body) if body else {}


@router.post("/push")
def push_to_stb(
    payload: PushToStbRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    """Crawl note/user page then push normalized notes to STB receive endpoint."""
    cookies = _get_owned_pc_account_cookies(db, current_user, payload.account_id)
    adapter = adapter_factory(cookies)

    from urllib.parse import urlparse

    parsed = urlparse(payload.url)
    path = parsed.path

    notes: list[dict[str, Any]] = []
    album_name = payload.album_name

    if "/user/profile/" in path or "/user/" in path:
        # User page: crawl all pages (bounded)
        cursor = ""
        page_count = 0
        max_pages = 20
        while page_count < max_pages:
            success, message, raw_payload = adapter.get_user_notes_page(payload.url, cursor=cursor)
            if not success or not isinstance(raw_payload, dict):
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=message or "XHS user notes crawl failed",
                )
            data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else {}
            raw_notes = data.get("notes") or []
            for item in raw_notes:
                if isinstance(item, dict):
                    norm = _normalize_search_item(item)
                    if norm.get("note_id") and norm.get("image_urls"):
                        notes.append(norm)
            cursor = str(data.get("cursor") or "")
            if not data.get("has_more") or not cursor:
                break
            page_count += 1
            time.sleep(1.5)
    else:
        # Single note
        success, message, raw_payload = adapter.get_note_info(payload.url)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=message or "XHS note detail failed",
            )
        norm = _normalize_detail_payload(raw_payload or {}, source_url=payload.url)
        if norm.get("note_id") and norm.get("image_urls"):
            notes.append(norm)

    if not notes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No notes with images found to push",
        )

    from backend.app.services.stb_intermediate import (
        PUBLIC_ALBUM_NAME,
        push_videos_direct,
        queue_items,
        resolve_public_target,
    )

    if not album_name:
        album_name = PUBLIC_ALBUM_NAME

    public_target = resolve_public_target(album_name=album_name)
    if public_target is not None:
        intermediate_items: list[dict[str, Any]] = []
        for note in notes:
            for url in note.get("image_urls") or []:
                intermediate_items.append({
                    "note_id": str(note.get("note_id") or ""),
                    "media_type": "image",
                    "source_url": str(url or ""),
                    "cover_url": str(note.get("cover_url") or ""),
                    "note_url": str(note.get("note_url") or ""),
                    "title": str(note.get("title") or ""),
                    "content": str(note.get("content") or ""),
                    "author_name": str(note.get("author_name") or ""),
                    "tags": note.get("tags") or [],
                })
            for url in note.get("video_urls") or []:
                intermediate_items.append({
                    "note_id": str(note.get("note_id") or ""),
                    "media_type": "video",
                    "source_url": str(url or ""),
                    "cover_url": str(note.get("cover_url") or ""),
                    "note_url": str(note.get("note_url") or ""),
                    "title": str(note.get("title") or ""),
                    "content": str(note.get("content") or ""),
                    "author_name": str(note.get("author_name") or ""),
                    "tags": note.get("tags") or [],
                })
        image_items = [item for item in intermediate_items if item.get("media_type") != "video"]
        video_items = [item for item in intermediate_items if item.get("media_type") == "video"]
        queued = queue_items(
            db,
            user_id=current_user.id,
            items=image_items,
            album_id=public_target.get("id") or "",
            album_name=public_target.get("name") or "",
        )
        video_result = push_videos_direct(
            db,
            user_id=current_user.id,
            items=video_items,
            album_id=public_target.get("id") or "",
            album_name=public_target.get("name") or "",
        )
        return {
            "pushed": int(video_result.get("created") or 0),
            "skipped": int(video_result.get("skipped") or 0),
            "failed": int(video_result.get("failed") or 0),
            "queued": queued,
            "video_direct": video_result,
            "intermediate": True,
            "album_id": public_target.get("id") or "",
            "notes": notes,
        }

    try:
        result = _push_notes_to_stb(
            payload.stb_base_url,
            payload.stb_push_secret,
            notes,
            album_name=album_name,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"STB push failed: {exc}",
        )

    pushed = int(result.get("created") or 0)
    skipped = int(result.get("skipped") or 0)
    failed = int(result.get("failed") or 0)
    return {
        "pushed": pushed,
        "skipped": skipped,
        "failed": failed,
        "album_id": result.get("album_id", ""),
        "notes": notes,
    }


class PushNoteImageSelection(BaseModel):
    note_id: int
    urls: list[str] = Field(default_factory=list, max_length=500)
    asset_ids: list[int] = Field(default_factory=list, max_length=500)


class PushNotesByIdsRequest(BaseModel):
    note_ids: list[int] = Field(default_factory=list, max_length=200)
    images: list[PushNoteImageSelection] = Field(default_factory=list, max_length=500)
    album_name: str = ""
    album_id: str = ""


def _push_asset_display_url(asset: NoteAsset) -> str:
    if asset.local_path:
        return sign_media_url(asset.local_path)
    return _asset_display_url(asset)


def _push_absolute_url(display_url: str) -> str:
    """相对路径拼 XHS_MEDIA_BASE（STB 容器可达地址），已是绝对 URL 时原样返回"""
    if not display_url:
        return ""
    if display_url.startswith(("http://", "https://")):
        return display_url
    import os
    media_base = os.environ.get("XHS_MEDIA_BASE", "").rstrip("/")
    if media_base:
        return f"{media_base}{display_url}"
    return display_url


@router.get("/stb-albums")
def list_stb_albums(
    current_user: User = Depends(get_current_user),
):
    """代理拉取 STB 相册列表，供推送页选择目标相册。"""
    import os
    import urllib.parse
    import urllib.request

    stb_base = os.environ.get("STB_BASE_URL", "").rstrip("/")
    stb_secret = os.environ.get("STB_PUSH_SECRET", "")
    if not stb_base:
        raise HTTPException(status_code=503, detail="STB_BASE_URL not configured on XHS")
    if not stb_secret:
        raise HTTPException(status_code=503, detail="STB_PUSH_SECRET not configured on XHS")

    url = f"{stb_base}/api/parse/xhs-import/albums?secret={urllib.parse.quote(stb_secret)}"
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            body = resp.read().decode("utf-8")
        data = json.loads(body) if body else {}
        return {"albums": data.get("albums") or []}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"STB albums fetch failed: {exc}")


@router.post("/push-notes")
def push_notes_by_ids(
    payload: PushNotesByIdsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Push selected library notes (and/or image subsets) to STB receive endpoint."""
    selected_images = {item.note_id: set(item.urls) for item in payload.images}
    selected_asset_ids = {item.note_id: set(item.asset_ids) for item in payload.images}
    note_ids = list(dict.fromkeys([*payload.note_ids, *selected_images.keys()]))
    if not note_ids:
        raise HTTPException(status_code=400, detail="note_ids or images required")
    notes = db.scalars(
        select(Note).where(Note.user_id == current_user.id, Note.id.in_(note_ids), Note.deleted_at.is_(None))
    ).all()
    if not notes:
        raise HTTPException(status_code=404, detail="No matching notes found")

    push_notes: list[dict[str, Any]] = []
    intermediate_items: list[dict[str, Any]] = []
    album_name = payload.album_name
    for note in notes:
        assets = db.scalars(
            select(NoteAsset).where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
        ).all()
        pick = selected_images.get(note.id)
        pick_ids = selected_asset_ids.get(note.id)
        image_urls: list[str] = []
        video_urls: list[str] = []
        raw = note.raw_json if isinstance(note.raw_json, dict) else {}
        raw_cover = raw.get("cover_url") or raw.get("cover") or ""
        if isinstance(raw_cover, dict):
            raw_cover = raw_cover.get("url") or raw_cover.get("url_default") or ""
        raw_cover = raw_cover if isinstance(raw_cover, str) else ""
        for a in assets:
            if a.asset_type not in ("image", "video"):
                continue
            display = _push_asset_display_url(a)
            if a.asset_type == "video" and not a.local_path:
                tele_ready = db.scalar(
                    select(TelegramSyncItem.id).where(
                        TelegramSyncItem.asset_id == a.id,
                        TelegramSyncItem.status == "success",
                        TelegramSyncItem.file_id.is_not(None),
                        TelegramSyncItem.file_id != "",
                    ).limit(1)
                )
                if tele_ready:
                    import time
                    from backend.app.core.signed_url import media_sig

                    exp = int(time.time()) + 12 * 3600
                    display = (
                        f"/api/notes/assets/{a.id}/telegram-stream"
                        f"?exp={exp}&sig={media_sig(f'telegram:{a.id}', exp)}"
                    )
            if not display:
                continue
            if pick_ids:
                if a.id not in pick_ids:
                    continue
            elif pick is not None and display not in pick and (a.url or "") not in pick:
                continue
            absolute = _push_absolute_url(display)
            if not absolute:
                continue
            bucket = image_urls if a.asset_type == "image" else video_urls
            if absolute not in bucket:
                bucket.append(absolute)
            intermediate_items.append({
                "note_id": note.note_id,
                "asset_id": a.id,
                "media_type": a.asset_type,
                "local_path": a.local_path or "",
                "source_url": (a.url or "") or (absolute if absolute.startswith(("http://", "https://")) else ""),
                "cover_url": raw_cover,
                "note_url": str(raw.get("note_url") or ""),
                "title": note.title or "",
                "content": note.content or "",
                "author_name": note.author_name or "",
                "tags": [],
            })
        if not image_urls and not video_urls:
            continue
        push_notes.append({
            "note_id": note.note_id,
            "note_url": raw.get("note_url", ""),
            "title": note.title or "",
            "content": note.content or "",
            "author_name": note.author_name or "",
            "tags": [],
            "image_urls": image_urls,
            "video_urls": video_urls,
            "cover_url": raw_cover,
        })

    if not push_notes:
        raise HTTPException(status_code=404, detail="No notes with media to push")

    from backend.app.services.stb_intermediate import (
        PUBLIC_ALBUM_NAME,
        push_videos_direct,
        queue_items,
        resolve_public_target,
    )

    if not album_name:
        album_name = PUBLIC_ALBUM_NAME

    public_target = resolve_public_target(
        album_id=str(getattr(payload, "album_id", "") or ""),
        album_name=album_name,
    )
    if public_target is not None:
        image_items = [item for item in intermediate_items if item.get("media_type") != "video"]
        video_items = [item for item in intermediate_items if item.get("media_type") == "video"]
        queued = queue_items(
            db,
            user_id=current_user.id,
            items=image_items,
            album_id=public_target.get("id") or "",
            album_name=public_target.get("name") or "",
        )
        video_result = push_videos_direct(
            db,
            user_id=current_user.id,
            items=video_items,
            album_id=public_target.get("id") or "",
            album_name=public_target.get("name") or "",
        )
        return {
            "pushed": int(video_result.get("created") or 0),
            "skipped": int(video_result.get("skipped") or 0),
            "failed": int(video_result.get("failed") or 0),
            "queued": queued,
            "video_direct": video_result,
            "intermediate": True,
            "album_id": public_target.get("id") or str(getattr(payload, "album_id", "") or ""),
            "notes_count": len(push_notes),
        }

    try:
        import os
        stb_base = os.environ.get("STB_BASE_URL", "").rstrip("/")
        stb_secret = os.environ.get("STB_PUSH_SECRET", "")
        if not stb_base:
            raise HTTPException(status_code=503, detail="STB_BASE_URL not configured on XHS")
        if not stb_secret:
            raise HTTPException(status_code=503, detail="STB_PUSH_SECRET not configured on XHS")
        result = _push_notes_to_stb(
            stb_base,
            stb_secret,
            push_notes,
            album_name=album_name,
            album_id=getattr(payload, "album_id", "") or "",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"STB push failed: {exc}")

    from backend.app.core.time import shanghai_now

    if int(result.get("failed") or 0) == 0:
        for note in notes:
            note.stb_pushed_at = shanghai_now()

    import os as _os
    db.add(
        PushRecord(
            user_id=current_user.id,
            target_url=_os.environ.get("STB_BASE_URL", ""),
            note_ids=[n.get("note_id", "") for n in push_notes],
            album_id=str(result.get("album_id") or ""),
            created=int(result.get("created") or 0),
            skipped=int(result.get("skipped") or 0),
            failed=int(result.get("failed") or 0),
            error="" if int(result.get("failed") or 0) == 0 else f"{result.get('failed')} image(s) failed",
        )
    )
    db.commit()

    return {
        "pushed": int(result.get("created") or 0),
        "skipped": int(result.get("skipped") or 0),
        "failed": int(result.get("failed") or 0),
        "album_id": result.get("album_id", ""),
        "notes_count": len(push_notes),
    }


@router.post("/cloud-batch/{batch_id}/retry")
def retry_cloud_batch(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """重新提交批次内失败的 URL 到 r2-down"""
    from backend.app.services.r2down import r2_enabled, submit_batch

    if not r2_enabled():
        raise HTTPException(status_code=503, detail="R2_DOWN_SECRET not configured")
    batch = db.scalars(
        select(CloudAssetBatch).where(
            CloudAssetBatch.batch_id == batch_id,
            CloudAssetBatch.user_id == current_user.id,
        )
    ).first()
    if batch is None:
        raise HTTPException(status_code=404, detail="Cloud batch not found")
    failed_set = set(batch.failed_urls or [])
    retry_entries = [
        entry
        for entry in (batch.urls or [])
        if isinstance(entry, dict) and str(entry.get("submit_url") or "") in failed_set
    ]
    if not retry_entries:
        raise HTTPException(status_code=400, detail="No failed urls to retry")
    try:
        new_batch_id = submit_batch([entry["submit_url"] for entry in retry_entries])
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"r2-down resubmit failed: {exc}")
    db.add(
        CloudAssetBatch(
            batch_id=new_batch_id,
            user_id=current_user.id,
            status="pending",
            urls=retry_entries,
            failed_urls=[],
        )
    )
    db.commit()
    return {"batch_id": new_batch_id, "resubmitted": len(retry_entries)}
