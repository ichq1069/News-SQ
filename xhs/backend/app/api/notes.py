from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from urllib.parse import parse_qs, quote, unquote, urlsplit, urlunsplit
from pathlib import Path
from typing import Any, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, union, update
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api.platforms.xhs.pc import (
    _cookies_to_string,
    get_xhs_pc_api_adapter_factory,
    normalize_comment_payload,
)
import threading
import time

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.signed_url import sign_media_url, verify_media_sig
from backend.app.core.deps import get_current_user
from backend.app.core.time import shanghai_now
from backend.app.core.security import decrypt_text
from backend.app.models import (
    AccountCookieVersion,
    AiDraft,
    CloudAssetBatch,
    DraftAsset,
    DownloadJob,
    KeywordCollectRun,
    KeywordCollectTask,
    Note,
    NoteAsset,
    NoteComment,
    PlatformAccount,
    PushRecord,
    Tag,
    TrackedUser,
    User,
    YikeSyncItem,
    note_tags,
)
from backend.app.schemas.common import paginated
from backend.app.services.note_exclusions import (
    clear_note_exclusion,
    record_note_exclusion,
)

_WRITE_LOCK = threading.RLock()


def _sleep_between_requests(seconds: float) -> None:
    import time as _time
    if seconds > 0:
        _time.sleep(min(seconds, 60))


router = APIRouter(prefix="/notes", tags=["notes"])


class BatchSaveNoteItem(BaseModel):
    note_id: str = Field(min_length=1, max_length=128)
    note_url: str = ""
    title: str = ""
    content: str = ""
    author_id: str = ""
    author_name: str = ""
    cover_url: str = ""
    video_url: str = ""
    video_addr: str = ""
    image_urls: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class BatchSaveNotesRequest(BaseModel):
    account_id: int
    fetch_comments: bool = False
    notes: list[BatchSaveNoteItem] = Field(min_length=1)


class BatchTagNotesRequest(BaseModel):
    note_ids: list[int] = Field(min_length=1)
    tag_ids: list[int] = Field(default_factory=list)
    mode: Literal["replace", "add", "remove"] = "replace"


class BatchCreateDraftsRequest(BaseModel):
    note_ids: list[int] = Field(min_length=1)
    intent: str = Field(default="rewrite", max_length=32)


class ExportNotesRequest(BaseModel):
    note_ids: list[int] = Field(min_length=1)
    format: Literal["json", "csv"] = "json"


def _serialize_tag(tag: Tag) -> dict:
    return {
        "id": tag.id,
        "name": tag.name,
        "color": tag.color,
    }


def _get_note_tags(db: Session, note_id: int) -> list[dict]:
    tags = db.scalars(
        select(Tag)
        .join(note_tags, Tag.id == note_tags.c.tag_id)
        .where(note_tags.c.note_id == note_id)
        .order_by(Tag.id.asc())
    ).all()
    return [_serialize_tag(tag) for tag in tags]


def _get_note_assets(db: Session, note: Note) -> list[NoteAsset]:
    return db.scalars(
        select(NoteAsset)
        .where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
        .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
    ).all()


def _preload_note_assets(db: Session, note_ids: list[int]) -> dict[int, list[NoteAsset]]:
    """批量预取资产，避免列表页逐条查询。"""
    if not note_ids:
        return {}
    rows = db.scalars(
        select(NoteAsset)
        .where(NoteAsset.note_id.in_(note_ids), NoteAsset.deleted_at.is_(None))
        .order_by(NoteAsset.note_id.asc(), NoteAsset.sort_order.asc(), NoteAsset.id.asc())
    ).all()
    grouped: dict[int, list[NoteAsset]] = {}
    for asset in rows:
        grouped.setdefault(asset.note_id, []).append(asset)
    return grouped


def _preload_note_tags(db: Session, note_ids: list[int]) -> dict[int, list[dict]]:
    """批量预取标签，避免列表页逐条查询。"""
    if not note_ids:
        return {}
    rows = db.execute(
        select(note_tags.c.note_id, Tag)
        .join(Tag, Tag.id == note_tags.c.tag_id)
        .where(note_tags.c.note_id.in_(note_ids))
        .order_by(note_tags.c.note_id.asc(), Tag.id.asc())
    ).all()
    grouped: dict[int, list[dict]] = {}
    for note_id, tag in rows:
        grouped.setdefault(note_id, []).append(_serialize_tag(tag))
    return grouped


_HOTLINK_PROTECTED_HOST_SUFFIXES = (
    ".sinaimg.cn",
    ".sinaimg.com",
    ".weibo.com",
    ".weibocdn.com",
    ".mwfb.cn",
)


def _is_hotlink_protected(url: str) -> bool:
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    return any(host.endswith(suffix) for suffix in _HOTLINK_PROTECTED_HOST_SUFFIXES)


_XHS_WEBPIC_RE = re.compile(
    r"^https?://sns-webpic-[a-z0-9.-]+\.xhscdn\.com/\d+/[0-9a-f]+/(.+)$",
    re.IGNORECASE,
)


def _recover_xhs_cdn_url(url: str) -> str:
    """把已过期的 webpic 签名链还原为同 key 的公开 sns-img 链。"""
    if not url:
        return url
    match = _XHS_WEBPIC_RE.match(url)
    if not match:
        return url
    return "https://sns-img-qc.xhscdn.com/" + match.group(1)


def _is_avatar_url(url: str) -> bool:
    """头像链接（sns-avatar-* / /avatar/）为公开且不过期的资源，无需刷新。"""
    if not url:
        return False
    try:
        parts = urlsplit(url)
    except Exception:
        return False
    host = (parts.hostname or "").lower()
    if host.startswith("sns-avatar") or ".avatar." in host:
        return True
    return "/avatar/" in (parts.path or "").lower()


def _local_media_exists(local_path: str) -> bool:
    if not local_path:
        return False
    name = Path(local_path).name
    if not name or ".." in name:
        return False
    return (Path(get_settings().storage_dir) / "media" / name).is_file()


def _asset_display_url(asset: NoteAsset) -> str:
    if asset.local_path and _local_media_exists(asset.local_path):
        return sign_media_url(asset.local_path)
    url = _recover_xhs_cdn_url(asset.url or "")
    if asset.asset_type == "image" and url and _is_hotlink_protected(url):
        from backend.app.core.signed_url import sign_remote_image_url

        return sign_remote_image_url(url)
    if asset.asset_type == "image" and url:
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
        proxy_platform = ""
        if any(host == suffix or host.endswith("." + suffix) for suffix in ("twimg.com",)):
            proxy_platform = "x"
        elif any(host == suffix or host.endswith("." + suffix) for suffix in ("cdninstagram.com", "fbcdn.net")):
            proxy_platform = "ins"
        if proxy_platform:
            from urllib.parse import quote

            return f"/api/media/proxy?url={quote(url, safe='')}&platform={proxy_platform}"
    return url


def _xhs_asset_original_url(note: Note, asset: NoteAsset, image_count: int) -> str:
    """xhs 图片资产的原图直链（小红书原图，按需直取，不落 R2）。

    优先使用资产自带的 xhs_token（入库/云化时固化，与 sort_order 解耦，杜绝错位）；
    历史资产无 token 时，回退到 raw_json.image_list 顺序 token，
    仅当「本篇图片数 == image_list 长度」时生效。
    """
    if asset.asset_type != "image" or str(note.platform or "") not in ("xhs", "xiaohongshu"):
        return ""
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    if not api_base:
        return ""
    token = (asset.xhs_token or "").strip()
    if not token:
        raw = note.raw_json if isinstance(note.raw_json, dict) else None
        if not isinstance(raw, dict):
            return ""
        from backend.app.services.wechat.sources import _xhs_image_list_tokens

        tokens = _xhs_image_list_tokens(raw)
        if not tokens or image_count <= 0 or len(tokens) != image_count:
            return ""
        idx = int(asset.sort_order or 0)
        if not (0 <= idx < len(tokens)) or not tokens[idx]:
            return ""
        token = tokens[idx]
    return f"{api_base}/api/media/xhs-original?token={quote(token, safe='')}"


def _yike_synced_asset_ids(db: Session, asset_ids: list[int]) -> set[int]:
    """返回已成功同步到一刻相册的 SQ 素材 id 集合。"""
    if not asset_ids:
        return set()
    keys = [f"asset:{asset_id}" for asset_id in asset_ids]
    rows = db.scalars(
        select(YikeSyncItem.source_key).where(
            YikeSyncItem.source_type == "note",
            YikeSyncItem.source_key.in_(keys),
            YikeSyncItem.status == "synced",
        )
    ).all()
    result: set[int] = set()
    for key in rows:
        if not key or not str(key).startswith("asset:"):
            continue
        try:
            result.add(int(str(key).split(":", 1)[1]))
        except (TypeError, ValueError):
            continue
    return result


def _serialize_note(db: Session, note: Note, assets: list[NoteAsset] | None = None) -> dict:
    assets = _get_note_assets(db, note) if assets is None else assets
    assets = [asset for asset in assets if asset.private_at is None]
    yike_synced_ids = _yike_synced_asset_ids(db, [asset.id for asset in assets])
    image_assets = [asset for asset in assets if asset.asset_type == "image"]
    video_assets = [asset for asset in assets if asset.asset_type == "video"]
    image_count = len(image_assets)
    asset_urls = [_asset_display_url(asset) for asset in assets if asset.url or asset.local_path]
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    raw_cover = raw.get("cover_url") if isinstance(raw.get("cover_url"), str) else ""
    return {
        "id": note.id,
        "platform": note.platform,
        "platform_account_id": note.platform_account_id,
        "note_id": note.note_id,
        "title": note.title,
        "content": note.content,
        "author_name": note.author_name,
        "author_id": getattr(note, "author_id", "") or "",
        "raw_json": note.raw_json,
        "asset_urls": asset_urls,
        "assets": [
            {
                "id": asset.id,
                "asset_type": asset.asset_type,
                "url": _asset_display_url(asset),
                "original_url": _xhs_asset_original_url(note, asset, image_count),
                "cloud_marked": asset.cloud_marked_at is not None,
                "telegram_synced": asset.telegram_synced_at is not None,
                "yike_synced": asset.id in yike_synced_ids,
            }
            for asset in assets
            if asset.url or asset.local_path
        ],
        "cover_url": _asset_display_url(image_assets[0]) if image_assets else raw_cover,
        "video_url": _asset_display_url(video_assets[0]) if video_assets else "",
        "video_addr": _asset_display_url(video_assets[0]) if video_assets else "",
        "cloud_marked": note.cloud_marked_at is not None,
        "cloud_marked_at": note.cloud_marked_at.isoformat() if note.cloud_marked_at else None,
        "stb_pushed": note.stb_pushed_at is not None,
        "stb_pushed_at": note.stb_pushed_at.isoformat() if note.stb_pushed_at else None,
        "created_at": note.created_at.isoformat(),
    }


def _serialize_note_with_tags(
    db: Session,
    note: Note,
    *,
    assets: list[NoteAsset] | None = None,
    tags: list[dict] | None = None,
) -> dict:
    serialized = _serialize_note(db, note, assets=assets)
    serialized["tags"] = _get_note_tags(db, note.id) if tags is None else tags
    return serialized


def _build_notes_csv(db: Session, notes: list[Note]) -> str:
    output = io.StringIO()
    fieldnames = ["platform", "note_id", "title", "author_name", "content", "tags", "created_at"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for note in notes:
        tags = ",".join(tag["name"] for tag in _get_note_tags(db, note.id))
        writer.writerow(
            {
                "platform": note.platform,
                "note_id": note.note_id,
                "title": note.title,
                "author_name": note.author_name,
                "content": note.content,
                "tags": tags,
                "created_at": note.created_at.isoformat(),
            }
        )
    return output.getvalue()


def _serialize_asset(asset: NoteAsset) -> dict:
    return {
        "id": asset.id,
        "note_id": asset.note_id,
        "asset_type": asset.asset_type,
        "url": _asset_display_url(asset),
        "local_path": asset.local_path,
        "download_url": sign_media_url(asset.local_path) if asset.local_path else "",
        "sort_order": asset.sort_order,
        "cloud_marked": asset.cloud_marked_at is not None,
        "cloud_marked_at": asset.cloud_marked_at.isoformat() if asset.cloud_marked_at else None,
        "telegram_synced": asset.telegram_synced_at is not None,
        "telegram_synced_at": asset.telegram_synced_at.isoformat() if asset.telegram_synced_at else None,
    }


def _serialize_comment(comment: NoteComment) -> dict:
    return {
        "id": comment.id,
        "note_id": comment.note_id,
        "comment_id": comment.comment_id,
        "user_name": comment.user_name,
        "user_id": comment.user_id,
        "content": comment.content,
        "like_count": comment.like_count,
        "parent_comment_id": comment.parent_comment_id,
        "created_at_remote": comment.created_at_remote,
        "raw_json": comment.raw_json,
    }


def _serialize_draft(draft: AiDraft) -> dict:
    return {
        "id": draft.id,
        "platform": draft.platform,
        "title": draft.title,
        "body": draft.body,
        "source_note_id": draft.source_note_id,
        "created_at": draft.created_at.isoformat(),
    }


def _get_owned_account(db: Session, current_user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != current_user.id or account.platform != "xhs":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


def _get_latest_account_cookies(db: Session, account: PlatformAccount) -> str:
    cookie_version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if cookie_version is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account has no cookies")
    return _cookies_to_string(decrypt_text(cookie_version.encrypted_cookies))


def _get_owned_note(db: Session, current_user: User, note_id: int, *, include_deleted: bool = False) -> Note:
    note = db.get(Note, note_id)
    if note is None or note.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if not include_deleted and note.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    return note


def _get_unique_owned_notes(db: Session, current_user: User, note_ids: list[int]) -> list[Note]:
    return [_get_owned_note(db, current_user, note_id) for note_id in dict.fromkeys(note_ids)]


@router.get("/ids")
def get_note_ids(
    platform: Optional[str] = None,
    platforms: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = (
        select(Note.note_id)
        .where(Note.user_id == current_user.id, Note.deleted_at.is_(None))
    )
    if platform:
        statement = statement.where(Note.platform == platform)
    if platforms:
        platform_values = [item.strip() for item in platforms.split(",") if item.strip()]
        if platform_values:
            statement = statement.where(Note.platform.in_(platform_values))
    note_ids = db.scalars(statement).all()
    return {"items": list(note_ids)}


@router.get("")
def get_notes(
    background_tasks: BackgroundTasks,
    platform: Optional[str] = None,
    platforms: Optional[str] = None,
    q: Optional[str] = None,
    tag_id: Optional[int] = None,
    has_assets: Optional[bool] = None,
    has_comments: Optional[bool] = None,
    cloud_marked: Optional[bool] = None,
    stb_pushed: Optional[bool] = None,
    source: Optional[str] = None,
    order: Optional[str] = Query(None, pattern="^(newest|oldest)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_user_id = current_user.id
    if user_id is not None and (current_user.role or "user") == "admin":
        target_user_id = user_id
    statement = (
        select(Note)
        .where(Note.user_id == target_user_id, Note.deleted_at.is_(None))
    )
    if platform:
        statement = statement.where(Note.platform == platform)
    if source:
        statement = statement.where(Note.source == source)
    if platforms:
        platform_values = [item.strip() for item in platforms.split(",") if item.strip()]
        if platform_values:
            statement = statement.where(Note.platform.in_(platform_values))
    if q:
        keyword = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Note.title.ilike(keyword),
                Note.content.ilike(keyword),
                Note.author_name.ilike(keyword),
                Note.note_id.ilike(keyword),
            )
        )
    if tag_id is not None:
        tag = db.get(Tag, tag_id)
        if tag is None or tag.user_id != target_user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tag not found")
        statement = statement.where(Note.id.in_(select(note_tags.c.note_id).where(note_tags.c.tag_id == tag_id)))
    if has_assets is True:
        statement = statement.where(Note.id.in_(select(NoteAsset.note_id)))
    elif has_assets is False:
        statement = statement.where(Note.id.not_in(select(NoteAsset.note_id)))
    if has_comments is True:
        statement = statement.where(Note.id.in_(select(NoteComment.note_id)))
    elif has_comments is False:
        statement = statement.where(Note.id.not_in(select(NoteComment.note_id)))
    if cloud_marked is True:
        statement = statement.where(Note.cloud_marked_at.is_not(None))
    elif cloud_marked is False:
        statement = statement.where(Note.cloud_marked_at.is_(None))
    if stb_pushed is True:
        statement = statement.where(Note.stb_pushed_at.is_not(None))
    elif stb_pushed is False:
        statement = statement.where(Note.stb_pushed_at.is_(None))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    offset = (page - 1) * page_size
    if order == "oldest":
        statement = statement.order_by(Note.created_at.asc(), Note.id.asc())
    else:
        statement = statement.order_by(Note.created_at.desc(), Note.id.desc())
    notes = db.scalars(statement.offset(offset).limit(page_size)).all()
    note_ids = [note.id for note in notes]
    assets_by_note = _preload_note_assets(db, note_ids)
    tags_by_note = _preload_note_tags(db, note_ids)
    items = [
        _serialize_note_with_tags(
            db,
            note,
            assets=assets_by_note.get(note.id, []),
            tags=tags_by_note.get(note.id, []),
        )
        for note in notes
    ]
    # 缩略图由浏览器进入可视区后按需请求生成，避免列表接口每次加载都启动后台预热线程占用 CPU/上游连接。
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("/batch-create-drafts")
def batch_create_drafts(
    payload: BatchCreateDraftsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notes = _get_unique_owned_notes(db, current_user, payload.note_ids)
    drafts: list[AiDraft] = []
    for note in notes:
        draft = AiDraft(
            user_id=current_user.id,
            platform=note.platform,
            title=note.title,
            body=note.content,
            source_note_id=note.id,
        )
        db.add(draft)
        db.flush()
        source_assets = db.scalars(
            select(NoteAsset)
            .where(NoteAsset.note_id == note.id)
            .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
        ).all()
        for idx, na in enumerate(source_assets):
            db.add(DraftAsset(
                draft_id=draft.id,
                asset_type=na.asset_type,
                url=na.url,
                local_path=na.local_path,
                sort_order=idx,
            ))
        drafts.append(draft)

    db.commit()
    for draft in drafts:
        db.refresh(draft)

    return {
        "created_count": len(drafts),
        "items": [_serialize_draft(draft) for draft in drafts],
    }


@router.get("/download-jobs")
def list_download_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    status_filter: Optional[str] = Query(None, alias="status"),
    platform: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """下载队列列表。platform 按所属笔记平台过滤（隔离小红书/抖音）；source 按笔记来源过滤。"""
    q = (
        select(DownloadJob, Note)
        .join(Note, DownloadJob.note_id == Note.id, isouter=True)
        .where(DownloadJob.user_id == current_user.id)
    )
    if status_filter:
        q = q.where(DownloadJob.status == status_filter)
    if platform:
        q = q.where(Note.platform == platform)
    if source:
        q = q.where(Note.source == source)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    offset = (page - 1) * page_size
    rows = db.execute(
        q.order_by(DownloadJob.id.desc()).offset(offset).limit(page_size)
    ).all()
    result = []
    for job, note in rows:
        result.append({
            "id": job.id,
            "note_id": job.note_id,
            "note_title": ((note.title if note else "") or ""),
            "platform": ((note.platform if note else "") or ""),
            "source": ((note.source if note else "") or ""),
            "status": job.status,
            "total_assets": job.total_assets,
            "downloaded": job.downloaded,
            "failed_count": job.failed_count,
            "attempt_count": job.attempt_count or 0,
            "error": job.error or "",
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        })
    return {"total": total, "page": page, "page_size": page_size, "items": result}


@router.post("/download-jobs/{job_id}/retry")
def retry_download_job(
    job_id: int,
    background_tasks: BackgroundTasks,
    force: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """重试失败的下载任务：清空未落盘资产 local_path 并重新入队。"""
    job = db.scalars(
        select(DownloadJob).where(
            DownloadJob.id == job_id,
            DownloadJob.user_id == current_user.id,
        )
    ).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Download job not found")
    if job.status == "running" and not force:
        return {"ok": True, "job_id": job.id, "status": "running", "already": True}
    note = db.get(Note, job.note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    account = db.get(PlatformAccount, note.platform_account_id)
    assets = db.scalars(
        select(NoteAsset).where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
    ).all()
    # 置为 pending 由下载调度器统一串行领取，避免多入口并发重复下载
    from backend.app.services.download_runtime import clear_active

    clear_active(job.id)
    job.status = "pending"
    job.downloaded = 0
    job.failed_count = 0
    job.attempt_count = 0
    job.error = None
    job.finished_at = None
    job.total_assets = len(assets)
    db.commit()
    return {"ok": True, "job_id": job.id}


@router.get("/push-records")
def list_push_records(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """XHS -> STB 推送记录。"""
    q = select(PushRecord).where(PushRecord.user_id == current_user.id)
    items = db.scalars(q.order_by(PushRecord.id.desc())).all()
    rows = [{
        "id": r.id,
        "target_url": r.target_url,
        "note_ids": r.note_ids or [],
        "album_id": r.album_id,
        "created": r.created,
        "skipped": r.skipped,
        "failed": r.failed,
        "error": r.error or "",
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in items]
    return paginated(rows, page, page_size)


@router.get("/user-hall")
def user_hall_of_fame(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    q: Optional[str] = Query(None),
    platform: Optional[str] = Query(None),
):
    """采集用户名人堂：按作者聚合（可选 platform 过滤隔离小红书/抖音）+ 自动追踪记录。"""
    from sqlalchemy import func
    name_cond = Note.author_name != ""
    if q and q.strip():
        name_cond = name_cond and Note.author_name.ilike(f"%{q.strip()}%")
    note_cond = [Note.user_id == current_user.id, name_cond]
    if platform:
        note_cond.append(Note.platform == platform)
    agg = db.execute(
        select(
            Note.author_name,
            func.count(Note.id).label("note_count"),
            func.max(Note.created_at).label("last_note_at"),
        )
        .where(*note_cond)
        .group_by(Note.author_name)
        .order_by(func.count(Note.id).desc(), func.max(Note.created_at).desc())
    ).all()
    covered_names = {row[0] for row in agg}
    # 自动追踪目前仅小红书可执行；追踪记录按 platform 隔离，其他平台不会串入。
    tracked_platform = platform or "xhs"
    include_tracked = tracked_platform in ("xhs",)
    if include_tracked:
        for t in db.scalars(
            select(TrackedUser).where(
                TrackedUser.user_id == current_user.id,
                TrackedUser.platform == tracked_platform,
            )
        ).all():
            if t.author_name and t.author_name not in covered_names:
                if q and q.strip() and q.strip().lower() not in t.author_name.lower():
                    continue
                agg = list(agg) + [(t.author_name, 0, None)]
                covered_names.add(t.author_name)
    rows = []
    for name, count, last_at in agg:
        tracked = db.scalars(
            select(TrackedUser).where(
                TrackedUser.user_id == current_user.id,
                TrackedUser.platform == tracked_platform,
                TrackedUser.author_name == name,
            )
        ).first()
        author_id = (tracked.author_id if tracked and tracked.author_id else "") or ""
        avatar = ""
        sample_cond = [Note.user_id == current_user.id, Note.author_name == name]
        if platform:
            sample_cond.append(Note.platform == platform)
        samples = db.scalars(
            select(Note).where(*sample_cond, Note.deleted_at.is_(None)).order_by(Note.id.desc()).limit(3)
        ).all()
        for sn in samples:
            if not author_id:
                author_id = (getattr(sn, "author_id", "") or "") or _extract_author_id(sn.raw_json)
            if not avatar:
                avatar = _extract_author_avatar(sn.raw_json)
            if author_id and avatar:
                break
        rows.append({
            "author_name": name,
            "author_id": author_id,
            "author_avatar": avatar,
            "note_count": int(count),
            "home_total": tracked.home_total if tracked and tracked.home_total is not None else None,
            "last_note_at": last_at.isoformat() if last_at else None,
            "tracked": tracked is not None,
            "tracked_at": tracked.created_at.isoformat() if tracked and tracked.created_at else None,
            "auto_track": bool(tracked and tracked.auto_track),
            "auto_track_account_id": tracked.auto_track_account_id if tracked else None,
            "last_auto_pickup_at": (
                tracked.last_auto_pickup_at.isoformat()
                if tracked and tracked.last_auto_pickup_at
                else None
            ),
            "last_auto_error": tracked.last_auto_error if tracked and tracked.last_auto_error else "",
        })
    return paginated(rows, page, page_size)


class AutoTrackRequest(BaseModel):
    author_name: str = Field(min_length=1, max_length=128)
    enabled: bool
    account_id: Optional[int] = None
    platform: str = Field(default="xhs", pattern="^(xhs|douyin|weibo|ins|x)$")


@router.post("/user-hall/auto-track")
def set_user_hall_auto_track(
    payload: AutoTrackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """开启/关闭名人堂作者的自动追踪抓取（开启时绑定抓取账号）。"""
    name = payload.author_name.strip()
    tracked = db.scalars(
        select(TrackedUser).where(
            TrackedUser.user_id == current_user.id,
            TrackedUser.platform == payload.platform,
            TrackedUser.author_name == name,
        )
    ).first()
    if tracked is None:
        tracked = TrackedUser(
            user_id=current_user.id,
            platform=payload.platform,
            author_name=name,
            note_count=0,
        )
        db.add(tracked)
    if payload.enabled:
        if payload.account_id is not None:
            account = db.get(PlatformAccount, payload.account_id)
            if account is None or account.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="账号不属于当前用户")
            tracked.auto_track_account_id = payload.account_id
        tracked.auto_track = 1
    else:
        tracked.auto_track = 0
    db.commit()
    db.refresh(tracked)
    return {
        "author_name": tracked.author_name,
        "auto_track": bool(tracked.auto_track),
        "auto_track_account_id": tracked.auto_track_account_id,
        "last_auto_pickup_at": (
            tracked.last_auto_pickup_at.isoformat() if tracked.last_auto_pickup_at else None
        ),
        "last_auto_error": tracked.last_auto_error or "",
    }




def _extract_user_xsec(raw: object) -> str:
    """从笔记 raw 中挖作者主页 xsec_token（user.xsec_token）。"""
    if not isinstance(raw, dict):
        return ""
    for key in ("user", "author"):
        obj = raw.get(key)
        if isinstance(obj, dict):
            tok = obj.get("xsec_token")
            if isinstance(tok, str) and tok.strip():
                return tok.strip()
    data = raw.get("data")
    if isinstance(data, dict):
        items = data.get("items") or data.get("notes") or []
        if isinstance(items, list) and items:
            card = items[0]
            if isinstance(card, dict):
                return _extract_user_xsec(card.get("note_card") or card.get("note") or card)
    card = raw.get("note_card") or raw.get("note")
    if isinstance(card, dict):
        return _extract_user_xsec(card)
    return ""


def _extract_author_avatar(raw: object) -> str:
    if not isinstance(raw, dict):
        return ""
    for key in ("author_avatar", "avatar", "head_photo"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for key in ("user", "author"):
        obj = raw.get(key)
        if isinstance(obj, dict):
            for k in ("avatar", "head_photo", "image"):
                val = obj.get(k)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    data = raw.get("data")
    if isinstance(data, dict):
        items = data.get("items") or data.get("notes") or []
        if isinstance(items, list) and items:
            return _extract_author_avatar(items[0])
    card = raw.get("note_card") or raw.get("note")
    if isinstance(card, dict):
        return _extract_author_avatar(card)
    return ""


def _extract_author_id(raw: object) -> str:
    """从 raw_json 任意层级挖出小红书 user_id。"""
    if not isinstance(raw, dict):
        return ""
    for key in ("author_id", "user_id"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for key in ("user", "author"):
        obj = raw.get(key)
        if isinstance(obj, dict):
            for k in ("user_id", "id", "userId"):
                val = obj.get(k)
                if isinstance(val, (str, int)) and str(val).strip() and str(val) != "0":
                    return str(val).strip()
    data = raw.get("data")
    if isinstance(data, dict):
        for list_key in ("items", "notes"):
            arr = data.get(list_key)
            if isinstance(arr, list) and arr:
                return _extract_author_id(arr[0])
    card = raw.get("note_card") or raw.get("note")
    if isinstance(card, dict):
        return _extract_author_id(card)
    return ""


class CollectAuthorNotesRequest(BaseModel):
    max_notes: int = Field(default=100, ge=1, le=200)
    time_sleep: float = Field(default=0.4, ge=0, le=5)
    user_id: str = Field(default="", max_length=64)
    user_url: str = Field(default="", max_length=512)


@router.post("/authors/{author_name}/collect")
def collect_author_notes(
    author_name: str,
    payload: CollectAuthorNotesRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    """自动抓取作者主页全部笔记并保存到内容库（名人堂一键追踪）。"""
    from backend.app.api.platforms.xhs.pc import (
        _normalize_detail_payload,
        _normalize_search_item,
        _get_owned_pc_account_cookies,
    )
    from backend.app.api.platforms.xhs.crawl import _save_normalized_notes
    max_notes = payload.max_notes if payload else 100
    time_sleep = payload.time_sleep if payload else 0.4

    account = db.scalars(
        select(PlatformAccount).where(
            PlatformAccount.user_id == current_user.id,
            PlatformAccount.platform == "xhs",
            PlatformAccount.sub_type == "pc",
            PlatformAccount.status != "deleted",
        ).order_by(PlatformAccount.id.asc())
    ).first()
    if account is None:
        raise HTTPException(status_code=400, detail="需要先绑定 PC 类型小红书账号")

    tracked = db.scalars(
        select(TrackedUser).where(
            TrackedUser.user_id == current_user.id,
            TrackedUser.platform == "xhs",
            TrackedUser.author_name == author_name,
        )
    ).first()
    author_id = ((payload.user_id.strip() if payload and payload.user_id else "") or (tracked.author_id if tracked and tracked.author_id else "") or "")
    if not author_id:
        sample = db.scalars(
            select(Note).where(
                Note.user_id == current_user.id,
                Note.author_name == author_name,
                Note.deleted_at.is_(None),
            ).order_by(Note.id.desc()).limit(5)
        ).all()
        for sample_note in sample:
            raw = sample_note.raw_json if isinstance(sample_note.raw_json, dict) else {}
            author_id = _extract_author_id(raw)
            if not author_id and getattr(sample_note, "author_id", ""):
                author_id = str(sample_note.author_id)
            if author_id:
                break
    if not author_id:
        raise HTTPException(status_code=404, detail="缺少该作者的用户 ID，请先通过搜索/主页抓取一条该作者笔记")

    user_url = f"https://www.xiaohongshu.com/user/profile/{author_id}"
    if payload and payload.user_url:
        candidate = payload.user_url.strip()
        if candidate.startswith("https://www.xiaohongshu.com/user/profile/") and author_id in candidate:
            user_url = candidate
    if "xsec_token=" not in user_url:
        xsec = ""
        samples = db.scalars(
            select(Note).where(
                Note.user_id == current_user.id,
                Note.author_name == author_name,
                Note.deleted_at.is_(None),
            ).order_by(Note.id.desc()).limit(5)
        ).all()
        for sn in samples:
            xsec = _extract_user_xsec(sn.raw_json)
            if xsec:
                break
        if xsec:
            sep = "&" if "?" in user_url else "?"
            user_url = f"{user_url}{sep}xsec_token={quote(xsec, safe='=&')}&xsec_source=pc_user"
        else:
            user_url = f"{user_url}?xsec_source=pc_user"
    cookies = _get_owned_pc_account_cookies(db, current_user, account.id)
    adapter = adapter_factory(cookies)

    normalized: list[dict[str, Any]] = []
    cursor = ""
    page_idx = 0
    last_error = ""
    while len(normalized) < max_notes:
        page_idx += 1
        ok, message, raw_payload = adapter.get_user_notes_page(user_url, cursor=cursor)
        if not ok or not isinstance(raw_payload, dict):
            last_error = message or "user notes page failed"
            break
        data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else {}
        raw_notes = data.get("notes") or []
        if not raw_notes:
            break
        for raw_item in raw_notes:
            if len(normalized) >= max_notes:
                break
            if not isinstance(raw_item, dict):
                continue
            search_note = _normalize_search_item(raw_item)
            note_url = search_note.get("note_url") or ""
            detail_note = search_note
            if note_url:
                ds, _dm, dp = adapter.get_note_info(note_url)
                if ds:
                    detail_note = _normalize_detail_payload(dp or {}, source_url=note_url)
                    detail_note["note_url"] = detail_note.get("note_url") or note_url
                    if not detail_note.get("author_id"):
                        detail_note["author_id"] = search_note.get("author_id") or ""
                    if not detail_note.get("author_name"):
                        detail_note["author_name"] = search_note.get("author_name") or author_name
                else:
                    continue
            if not detail_note.get("author_name"):
                detail_note["author_name"] = author_name
            if not detail_note.get("author_id"):
                detail_note["author_id"] = author_id
            normalized.append(detail_note)
            if time_sleep > 0:
                _sleep_between_requests(time_sleep)
        if len(normalized) >= max_notes:
            break
        if not data.get("has_more"):
            break
        cursor = str(data.get("cursor") or "")
        if not cursor:
            break
        if time_sleep > 0:
            _sleep_between_requests(time_sleep)

    saved = _save_normalized_notes(db, account, normalized) if normalized else []
    # track author with id
    _track_author(db, current_user.id, author_name, author_id)
    # also track authors from saved notes
    for n in saved:
        _track_author(db, current_user.id, n.author_name or author_name, author_id)
    db.commit()

    if tracked is None:
        tracked = db.scalars(
            select(TrackedUser).where(
                TrackedUser.user_id == current_user.id,
                TrackedUser.platform == "xhs",
                TrackedUser.author_name == author_name,
            )
        ).first()
    if tracked is not None and author_id:
        tracked.author_id = author_id
        db.commit()

    return {
        "author_name": author_name,
        "author_id": author_id,
        "user_url": user_url,
        "fetched": len(normalized),
        "saved_count": len(saved),
        "pages": page_idx,
        "error": last_error,
    }


@router.get("/authors/{author_name}/notes")
def list_author_notes(
    author_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """按作者过滤内容库笔记（名人堂点击跳转）。"""
    q = select(Note).where(
        Note.user_id == current_user.id,
        (Note.author_name == author_name) | (Note.author_id == author_name),
        Note.deleted_at.is_(None),
    )
    notes = db.scalars(q.order_by(Note.id.desc())).all()
    return paginated([_serialize_note_with_tags(db, n) for n in notes], page, page_size)

class BatchDeleteAssetsRequest(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=500)


class BatchPrivateAssetsRequest(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=500)
    private: bool = True


class BatchTidyAssetsRequest(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=500)


_THUMB_HOST_SUFFIXES = (
    "wo58.cn",
    "dhso.top",
    "xhscdn.com",
    "xiaohongshu.com",
    "weibocdn.com",
    "sinaimg.cn",
    "sinaimg.com",
    "douyinpic.com",
    "douyincdn.com",
    "byteimg.com",
    "twimg.com",
    "cdninstagram.com",
    "fbcdn.net",
    "hdslb.com",
    "mmbiz.qpic.cn",
    "mmbiz.qpic.com",
    "tiktokcdn.com",
    "tiktokcdn-us.com",
    "postimg.cc",
    "googleusercontent.com",
    "gstatic.com",
)


def _thumb_dir() -> Path:
    path = Path(os.environ.get("THUMB_CACHE_DIR", "/opt/xhs/data/thumbs"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _thumb_allowed(url: str) -> bool:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in _THUMB_HOST_SUFFIXES)


def _thumb_referer(host: str) -> str:
    if host.endswith("xhscdn.com") or host.endswith("xiaohongshu.com"):
        return "https://www.xiaohongshu.com/"
    if host.endswith("weibocdn.com") or host.endswith("sinaimg.cn") or host.endswith("sinaimg.com"):
        return "https://weibo.com/"
    if host.endswith("douyinpic.com") or host.endswith("douyincdn.com") or host.endswith("byteimg.com"):
        return "https://www.douyin.com/"
    if host.endswith("twimg.com"):
        return "https://x.com/"
    if host.endswith("cdninstagram.com") or host.endswith("fbcdn.net"):
        return "https://www.instagram.com/"
    if host.endswith("hdslb.com"):
        return "https://www.bilibili.com/"
    if host.endswith("mmbiz.qpic.cn") or host.endswith("mmbiz.qpic.com"):
        return "https://mp.weixin.qq.com/"
    if host.endswith("tiktokcdn.com") or host.endswith("tiktokcdn-us.com"):
        return "https://www.tiktok.com/"
    if host.endswith("postimg.cc"):
        return "https://postimages.org/"
    if host.endswith("googleusercontent.com") or host.endswith("gstatic.com"):
        return "https://photos.google.com/"
    return ""


def _read_local_media(url: str) -> bytes | None:
    parsed = urlsplit(url)
    if parsed.scheme:
        return None
    prefix = "/api/files/media/"
    if not parsed.path.startswith(prefix):
        return None
    name = unquote(parsed.path[len(prefix):])
    if not name or Path(name).name != name or ".." in name:
        raise HTTPException(status_code=400, detail="invalid media path")
    params = parse_qs(parsed.query)
    try:
        exp = int((params.get("exp") or ["0"])[0])
    except ValueError:
        exp = 0
    sig = (params.get("sig") or [""])[0]
    if not verify_media_sig(name, exp, sig):
        raise HTTPException(status_code=403, detail="invalid media signature")
    path = Path(get_settings().storage_dir) / "media" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="media not found")
    if path.stat().st_size > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="media too large")
    return path.read_bytes()


_media_session_local = threading.local()


def _media_session():
    """按线程复用 HTTP 连接，避免每条缩略图都重新做 TLS 握手。"""
    import requests

    session = getattr(_media_session_local, "session", None)
    if session is None:
        session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=32,
            pool_maxsize=32,
            pool_block=False,
        )
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        _media_session_local.session = session
    return session


_THUMB_REDIRECT_STATUSES = (301, 302, 303, 307, 308)
_THUMB_MAX_REDIRECTS = 3
_MAX_IMAGE_BYTES = 30 * 1024 * 1024
_MAX_VIDEO_BYTES = 160 * 1024 * 1024


def _resolve_thumb_redirect(current: str, location: str) -> str:
    """校验缩略图/视频抓取的每一跳跳转：只允许白名单域名，且禁止 https 降级为 http。"""
    from urllib.parse import urljoin

    next_url = urljoin(current, (location or "").strip())
    if not _thumb_allowed(next_url):
        raise ValueError("redirect host not allowed")
    if urlsplit(current).scheme == "https" and urlsplit(next_url).scheme == "http":
        raise ValueError("redirect downgrade not allowed")
    return next_url


def _fetch_remote_media(url: str, platform: str) -> bytes:
    from backend.app.api.media_proxy import _proxy_for

    current = url
    for hop in range(_THUMB_MAX_REDIRECTS + 1):
        if not _thumb_allowed(current):
            raise ValueError("unsupported thumb host")
        host = (urlsplit(current).hostname or "").lower()
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        }
        referer = _thumb_referer(host)
        if referer:
            headers["Referer"] = referer
        with _media_session().get(
            current,
            timeout=(4, 10),
            headers=headers,
            proxies=_proxy_for(platform),
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code in _THUMB_REDIRECT_STATUSES:
                location = response.headers.get("location") or ""
                if not location:
                    raise ValueError("redirect without location")
                if hop >= _THUMB_MAX_REDIRECTS:
                    raise ValueError("too many redirects")
                current = _resolve_thumb_redirect(current, location)
                continue
            if response.status_code >= 400:
                raise ValueError(f"upstream {response.status_code}")
            declared = int(response.headers.get("content-length") or 0)
            if declared > _MAX_IMAGE_BYTES:
                raise ValueError("image too large")
            buffer = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                buffer.extend(chunk)
                if len(buffer) > _MAX_IMAGE_BYTES:
                    raise ValueError("image too large")
            return bytes(buffer)
    raise ValueError("too many redirects")


@router.get("/thumb-settings")
def public_thumb_settings():
    """展示缩略图设置，供前端按配置宽度请求压缩图。"""
    from backend.app.services.thumb_settings import load_thumb_settings

    settings = load_thumb_settings()
    return {
        "enabled": settings.get("enabled", True),
        "smallWidth": settings.get("smallWidth"),
        "selectWidth": settings.get("selectWidth"),
        "listWidth": settings.get("listWidth"),
        "coverWidth": settings.get("coverWidth"),
        "detailWidth": settings.get("detailWidth"),
        "largeWidth": settings.get("largeWidth"),
    }


_thumb_locks: dict[str, threading.Lock] = {}
_thumb_locks_guard = threading.Lock()


def _thumb_lock(key: str) -> threading.Lock:
    with _thumb_locks_guard:
        lock = _thumb_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            if len(_thumb_locks) > 4096:
                _thumb_locks.clear()
            _thumb_locks[key] = lock
        return lock


_THUMB_FAIL_TTL_SECONDS = 120.0
_thumb_fail_cache: dict[str, float] = {}
_thumb_fail_guard = threading.Lock()
_THUMB_CPU_SEMAPHORE = threading.Semaphore(max(2, min(4, os.cpu_count() or 2)))
_REMOTE_FETCH_SEMAPHORE = threading.Semaphore(12)


def _thumb_failed_recently(key: str) -> bool:
    now = time.time()
    with _thumb_fail_guard:
        expires = _thumb_fail_cache.get(key)
        if expires is None:
            return False
        if expires <= now:
            _thumb_fail_cache.pop(key, None)
            return False
        return True


def _mark_thumb_failed(key: str) -> None:
    now = time.time()
    with _thumb_fail_guard:
        if len(_thumb_fail_cache) > 4096:
            for stale in [name for name, expires in _thumb_fail_cache.items() if expires <= now]:
                _thumb_fail_cache.pop(stale, None)
        _thumb_fail_cache[key] = now + _THUMB_FAIL_TTL_SECONDS


def _clear_thumb_failed(key: str) -> None:
    with _thumb_fail_guard:
        _thumb_fail_cache.pop(key, None)


def _unwrap_media_url(url: str) -> str:
    """把 /api/media/proxy 与 /api/files/remote-image 包装地址还原成真实远端链接。"""
    if not url:
        return ""
    parsed = urlsplit(url)
    path = parsed.path or ""
    if path.startswith("/api/media/proxy") or path.startswith("/api/files/remote-image"):
        inner = (parse_qs(parsed.query).get("url") or [""])[0]
        if inner.startswith("http://") or inner.startswith("https://"):
            return inner
    return url


def _thumb_platform(url: str, fallback: str = "") -> str:
    """按图片域名（或代理链接的 platform 参数）判断 x/ins 代理线路。"""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if host.endswith("twimg.com"):
        return "x"
    if host.endswith("cdninstagram.com") or host.endswith("fbcdn.net"):
        return "ins"
    params = parse_qs(parsed.query)
    value = ((params.get("platform") or [""])[0] or "").strip().lower()
    if value not in ("x", "ins") and not host and fallback in ("x", "ins"):
        value = fallback
    return value if value in ("x", "ins") else ""


def _thumb_remote_url(url: str, width: int) -> str:
    """支持尺寸参数的源站直接请求接近缩略图宽度的变体，避免下载数 MB 原图再压缩。"""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    query = parsed.query or ""
    if (host.endswith("xhscdn.com") or host.endswith("xiaohongshu.com")) and "imageview2" in query.lower():
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, f"imageView2/2/w/{int(width)}/format/jpg", ""))
    return url


def _thumb_cache_source(url: str) -> str:
    """缓存键归一化：去掉每次签名都会变的 exp/sig，避免本地图永远未命中。"""
    parsed = urlsplit(url)
    path = parsed.path or ""
    if path.startswith("/api/files/media/"):
        return path
    if path.startswith("/api/files/remote-image"):
        from urllib.parse import parse_qs

        inner = (parse_qs(parsed.query).get("url") or [""])[0]
        return inner or url
    # 去掉易变 query（exp/sig/token），保留真正区分资源的参数
    from urllib.parse import parse_qsl, urlencode

    kept = [(k, v) for k, v in parse_qsl(parsed.query) if k not in ("exp", "sig", "token")]
    base = urlunsplit((parsed.scheme, parsed.netloc, path, urlencode(kept), ""))
    return base or url


def _thumb_cache_path(url: str, width: int, quality: int) -> Path:
    key = hashlib.sha256(f"{_thumb_cache_source(url)}|{width}|q{quality}|v3".encode("utf-8")).hexdigest()
    return _thumb_dir() / f"{key}.jpg"


_THUMB_CACHE_MAX_BYTES = max(0, int(os.environ.get("THUMB_CACHE_MAX_BYTES", str(2 * 1024 * 1024 * 1024))))
_THUMB_CACHE_TTL_SECONDS = max(3600.0, float(os.environ.get("THUMB_CACHE_TTL_SECONDS", str(30 * 86400))))
_THUMB_PRUNE_INTERVAL_SECONDS = 6 * 3600.0
_THUMB_PRUNE_MIN_AGE_SECONDS = 3600.0
_thumb_prune_guard = threading.Lock()
_thumb_prune_state = {"last": 0.0}


def _prune_thumb_cache(*, force: bool = False, now: float | None = None) -> int:
    """节流清理缩略图缓存：删除过期/临时文件，超容量时按最久未用淘汰；跳过最近 1 小时写入的文件。"""
    current = time.time() if now is None else float(now)
    if not force and current - _thumb_prune_state["last"] < _THUMB_PRUNE_INTERVAL_SECONDS:
        return 0
    if not _thumb_prune_guard.acquire(blocking=False):
        return 0
    try:
        _thumb_prune_state["last"] = current
        cache_dir = _thumb_dir()
        entries: list[tuple[float, Path, int]] = []
        total = 0
        removed = 0
        for path in cache_dir.iterdir():
            if not path.is_file():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            age = current - stat.st_mtime
            if age < _THUMB_PRUNE_MIN_AGE_SECONDS:
                continue
            if age > _THUMB_CACHE_TTL_SECONDS or ".tmp" in path.name:
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    pass
                continue
            entries.append((stat.st_mtime, path, int(stat.st_size)))
            total += int(stat.st_size)
        if _THUMB_CACHE_MAX_BYTES > 0 and total > _THUMB_CACHE_MAX_BYTES:
            entries.sort(key=lambda item: item[0])
            for _mtime, path, size in entries:
                if total <= _THUMB_CACHE_MAX_BYTES:
                    break
                try:
                    path.unlink()
                    total -= size
                    removed += 1
                except OSError:
                    continue
        return removed
    finally:
        _thumb_prune_guard.release()


def _warm_thumb_quietly(url: str, width: int, quality: int, platform: str) -> None:
    try:
        _ensure_thumb(url, width, quality, platform)
    except Exception as exc:
        logger.debug(f"thumb warm skipped: {exc}")


def _ensure_thumb(url: str, width: int, quality: int, platform: str) -> Path:
    target = _thumb_cache_path(url, width, quality)
    if target.exists() and target.stat().st_size > 0:
        return target
    key = target.stem
    if _thumb_failed_recently(key):
        raise HTTPException(status_code=502, detail="thumb recently failed")
    local = _read_local_media(url)
    if local is None and not _thumb_allowed(url):
        raise HTTPException(status_code=400, detail="unsupported thumb host")

    from PIL import Image, ImageOps

    # 单飞：同一张图并发请求（列表页 + 后台预热）只生成一次，避免重复下载与写坏临时文件
    with _thumb_lock(key):
        if target.exists() and target.stat().st_size > 0:
            return target
        if _thumb_failed_recently(key):
            raise HTTPException(status_code=502, detail="thumb recently failed")
        try:
            fetch_url = url if local is not None else _thumb_remote_url(url, width)
            if local is not None:
                data = local
            else:
                with _REMOTE_FETCH_SEMAPHORE:
                    data = _fetch_remote_media(fetch_url, platform)
            with _THUMB_CPU_SEMAPHORE:
                image = Image.open(io.BytesIO(data))
                if image.format == "JPEG":
                    # JPEG 直接按 1/2、1/4、1/8 降采样解码，避免大原图整张解入内存
                    image.draft("RGB", (width, width))
                image = ImageOps.exif_transpose(image)
                image.thumbnail((width, width), Image.LANCZOS)
                if image.mode not in ("RGB", "L"):
                    background = Image.new("RGB", image.size, (255, 255, 255))
                    rgba = image.convert("RGBA")
                    background.paste(rgba, mask=rgba.getchannel("A"))
                    image = background
                tmp = target.with_name(f"{target.stem}.{uuid4().hex}.tmp")
                image.save(tmp, format="JPEG", quality=quality, optimize=True, progressive=True)
                tmp.replace(target)
            _prune_thumb_cache()
            _clear_thumb_failed(key)
        except HTTPException:
            raise
        except Exception as exc:
            _mark_thumb_failed(key)
            logger.warning(f"thumb failed: {exc}")
            raise HTTPException(status_code=502, detail="thumb generation failed")
    return target


def warm_thumbs(urls: list[str], width: int | None = None, platform: str = "", workers: int = 6) -> None:
    """后台预生成缩略图；自动还原代理包装链接并按域名选择 x/ins 代理线路。"""
    from concurrent.futures import ThreadPoolExecutor

    from backend.app.services.thumb_settings import load_thumb_settings

    settings = load_thumb_settings()
    if not settings.get("enabled", True):
        return
    target_width = int(width or settings.get("coverWidth") or 640)
    target_width = max(96, min(1600, target_width))
    quality = max(50, min(85, int(settings.get("quality") or 80)))
    unique = list(dict.fromkeys(url for url in urls if url))
    if not unique:
        return

    def run(url: str) -> None:
        try:
            target = _unwrap_media_url(url)
            resolved_platform = _thumb_platform(target, platform) if target.startswith("http") else ""
            _ensure_thumb(target, target_width, quality, resolved_platform)
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=max(1, min(4, workers))) as pool:
        list(pool.map(run, unique[:600]))


@router.get("/assets/thumb")
def asset_thumb(
    url: str = Query(..., max_length=4096),
    w: int | None = Query(None, ge=96, le=1600),
    platform: str = Query("", max_length=16),
):
    """按展示位宽度生成并缓存缩略图；兼容代理包装链接，冷缓存同步生成小图，失败再回退代理/原图。"""
    target_url = _unwrap_media_url(url)
    if not target_url.startswith("/api/files/media/") and not _thumb_allowed(target_url):
        raise HTTPException(status_code=400, detail="unsupported thumb host")
    from backend.app.services.thumb_settings import load_thumb_settings

    settings = load_thumb_settings()
    if not settings.get("enabled", True):
        return RedirectResponse(url=url, status_code=302)
    width = int(w or settings.get("listWidth") or 480)
    width = max(96, min(1600, width))
    quality = int(settings.get("quality") or 80)
    quality = max(50, min(85, quality))
    platform_value = (platform or "").strip().lower()
    if platform_value not in ("x", "ins"):
        platform_value = _thumb_platform(target_url) or _thumb_platform(url)
    target = _thumb_cache_path(target_url, width, quality)
    if target.exists() and target.stat().st_size > 0:
        return FileResponse(target, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})

    # 本地媒体与远端 CDN 都在服务端同步生成：_fetch_remote_media 会带站点 Referer 和对应代理，
    # 小红书等支持尺寸参数的源站直接拉小图变体，避免把数 MB 原图传给客户端。
    try:
        target = _ensure_thumb(target_url, width, quality, platform_value)
        return FileResponse(target, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})
    except HTTPException:
        pass
    except Exception as exc:
        logger.debug(f"sync thumb failed: {exc}")

    # 生成失败兜底：需要 Referer 的 CDN 走 media/proxy（自带 yike 回源与缓存），否则直连原图
    parsed = urlsplit(target_url)
    host = (parsed.hostname or "").lower()
    if _thumb_referer(host):
        from urllib.parse import quote

        proxy_path = f"/api/media/proxy?url={quote(target_url, safe='')}"
        if platform_value:
            proxy_path += f"&platform={quote(platform_value, safe='')}"
        return RedirectResponse(
            url=proxy_path,
            status_code=302,
            headers={"Cache-Control": "public, max-age=120"},
        )
    return RedirectResponse(
        url=target_url,
        status_code=302,
        headers={"Cache-Control": "public, max-age=120"},
    )


def _download_remote_video(url: str, temp) -> int:
    """按白名单逐跳校验下载远端视频到临时文件，返回字节数。"""
    current = url
    downloaded = 0
    with _REMOTE_FETCH_SEMAPHORE:
        for hop in range(_THUMB_MAX_REDIRECTS + 1):
            if not _thumb_allowed(current):
                raise ValueError("unsupported thumb host")
            host = (urlsplit(current).hostname or "").lower()
            headers = {
                "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
                "Accept": "video/*,*/*;q=0.8",
            }
            referer = _thumb_referer(host)
            if referer:
                headers["Referer"] = referer
            with _media_session().get(
                current,
                timeout=(4, 20),
                headers=headers,
                allow_redirects=False,
                stream=True,
            ) as response:
                if response.status_code in _THUMB_REDIRECT_STATUSES:
                    location = response.headers.get("location") or ""
                    if not location:
                        raise ValueError("redirect without location")
                    if hop >= _THUMB_MAX_REDIRECTS:
                        raise ValueError("too many redirects")
                    current = _resolve_thumb_redirect(current, location)
                    continue
                if response.status_code >= 400:
                    raise ValueError(f"upstream {response.status_code}")
                declared = int(response.headers.get("content-length") or 0)
                if declared > _MAX_VIDEO_BYTES:
                    raise ValueError("video too large")
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    downloaded += len(chunk)
                    if downloaded > _MAX_VIDEO_BYTES:
                        raise ValueError("video too large")
                    temp.write(chunk)
                return downloaded
    raise ValueError("too many redirects")


@router.get("/assets/video-thumb")
def asset_video_thumb(url: str = Query(..., max_length=2048), w: int = Query(480, ge=160, le=1200)):
    """Extract and cache a JPEG poster frame from a remote video asset."""
    if not _thumb_allowed(url):
        raise HTTPException(status_code=400, detail="unsupported thumb host")
    cache_dir = _thumb_dir()
    key = hashlib.sha256(f"{url}|video|{w}".encode("utf-8")).hexdigest()
    target = cache_dir / f"{key}.jpg"
    if target.exists() and target.stat().st_size > 0:
        return FileResponse(target, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000"})

    import tempfile

    temp_path = ""
    try:
        import cv2

        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as temp:
            temp_path = temp.name
            _download_remote_video(url, temp)
        capture = cv2.VideoCapture(temp_path)
        if not capture.isOpened():
            raise ValueError("video not decodable")
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        for position in (1, max(0, total // 10), 0):
            capture.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, frame = capture.read()
            if ok and frame is not None and frame.size:
                height, width = frame.shape[:2]
                if width > w:
                    frame = cv2.resize(frame, (w, max(1, int(height * w / width))), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(target) + ".tmp.jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                break
        else:
            raise ValueError("no frame extracted")
        capture.release()
        Path(str(target) + ".tmp.jpg").replace(target)
        _prune_thumb_cache()
    except Exception as exc:
        logger.warning(f"video thumb failed: {exc}")
        raise HTTPException(status_code=502, detail="video thumb generation failed")
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
    return FileResponse(target, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000"})


@router.get("/assets/wall")
def get_asset_wall(
    background_tasks: BackgroundTasks,
    platform: Optional[str] = None,
    platforms: Optional[str] = None,
    q: Optional[str] = None,
    cloud_marked: Optional[bool] = None,
    telegram_synced: Optional[bool] = None,
    stb_pushed: Optional[bool] = None,
    media: Optional[str] = Query(None, pattern="^(image|video)$"),
    exclude_tidied: bool = False,
    tidied: Optional[bool] = None,
    order: Optional[str] = Query(None, pattern="^(newest|oldest)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(60, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """图片墙：跨笔记返回图片资产，支持云存/推送状态筛选。"""
    filters = [
        Note.user_id == current_user.id,
        Note.deleted_at.is_(None),
        NoteAsset.deleted_at.is_(None),
        NoteAsset.asset_type == "image",
        NoteAsset.private_at.is_(None),
    ]
    # 含视频的笔记集合：有视频资产，或作品类型标记为 video（抖音等不落视频资产、仅存封面图）。
    # IN/NOT IN 子查询比逐行相关 EXISTS 快 3-4 倍
    video_note_ids = union(
        select(NoteAsset.note_id).where(
            NoteAsset.asset_type == "video",
            NoteAsset.deleted_at.is_(None),
        ),
        select(Note.id).where(
            Note.deleted_at.is_(None),
            Note.raw_json["work_type"].as_string() == "video",
        ),
    )
    if platform:
        filters.append(Note.platform == platform)
    if platforms:
        platform_values = [item.strip() for item in platforms.split(",") if item.strip()]
        if platform_values:
            filters.append(Note.platform.in_(platform_values))
    if q:
        keyword = f"%{q.strip()}%"
        filters.append(
            or_(
                Note.title.ilike(keyword),
                Note.content.ilike(keyword),
                Note.author_name.ilike(keyword),
                Note.note_id.ilike(keyword),
            )
        )
    if cloud_marked is not None:
        filters.append(
            NoteAsset.cloud_marked_at.is_not(None) if cloud_marked else NoteAsset.cloud_marked_at.is_(None)
        )
    if telegram_synced is not None:
        filters.append(
            NoteAsset.telegram_synced_at.is_not(None) if telegram_synced else NoteAsset.telegram_synced_at.is_(None)
        )
    if stb_pushed is not None:
        filters.append(Note.stb_pushed_at.is_not(None) if stb_pushed else Note.stb_pushed_at.is_(None))
    if media == "video":
        filters.append(NoteAsset.note_id.in_(video_note_ids))
    elif media == "image":
        filters.append(NoteAsset.note_id.notin_(video_note_ids))
    if exclude_tidied:
        filters.append(NoteAsset.tidied_at.is_(None))
    if tidied is not None:
        filters.append(NoteAsset.tidied_at.is_not(None) if tidied else NoteAsset.tidied_at.is_(None))
    # 直接 count(NoteAsset.id)，避免把整段分页查询包成 subquery 重复排序
    total = int(
        db.scalar(
            select(func.count(NoteAsset.id))
            .select_from(NoteAsset)
            .join(Note, Note.id == NoteAsset.note_id)
            .where(*filters)
        )
        or 0
    )
    created_order = Note.created_at.asc() if order == "oldest" else Note.created_at.desc()
    note_order = Note.id.asc() if order == "oldest" else Note.id.desc()
    # 只取渲染所需列并截断正文，避免分页 60 行整表 ORM 实体与全文内容反复水合/传输
    rows = db.execute(
        select(
            NoteAsset.id.label("asset_id"),
            NoteAsset.local_path.label("local_path"),
            NoteAsset.url.label("url"),
            NoteAsset.asset_type.label("asset_type"),
            NoteAsset.sort_order.label("sort_order"),
            NoteAsset.cloud_marked_at.label("cloud_marked_at"),
            NoteAsset.telegram_synced_at.label("telegram_synced_at"),
            NoteAsset.tidied_at.label("tidied_at"),
            Note.id.label("note_db_id"),
            Note.note_id.label("note_id"),
            Note.platform.label("platform"),
            Note.title.label("title"),
            func.substr(Note.content, 1, 400).label("content_head"),
            Note.author_name.label("author_name"),
            Note.stb_pushed_at.label("stb_pushed_at"),
            Note.created_at.label("created_at"),
        )
        .select_from(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(*filters)
        .order_by(
            created_order,
            note_order,
            NoteAsset.sort_order.asc(),
            NoteAsset.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    from types import SimpleNamespace

    # 视频笔记的播放地址：优先视频资产直链，其次作品 raw_json 的视频地址（抖音等仅存封面）。
    # 统一以笔记库内主键 Note.id 为键：NoteAsset.note_id 是 Note.id 的外键，而 row.note_id 是平台作品 id。
    note_db_ids = {row.note_db_id for row in rows}
    video_url_by_note: dict[int, str] = {}
    page_video_ids: set[int] = set()
    if note_db_ids:
        video_rows = db.execute(
            select(NoteAsset.note_id.label("note_id"), NoteAsset.local_path, NoteAsset.url)
            .where(
                NoteAsset.note_id.in_(note_db_ids),
                NoteAsset.asset_type == "video",
                NoteAsset.deleted_at.is_(None),
            )
            .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
        ).all()
        for vrow in video_rows:
            page_video_ids.add(vrow.note_id)
            if vrow.note_id not in video_url_by_note:
                playback = _asset_display_url(
                    SimpleNamespace(local_path=vrow.local_path, url=vrow.url, asset_type="video")
                )
                video_url_by_note[vrow.note_id] = playback or ""
        # 作品类型标记为 video 的笔记（抖音等仅存封面）：只在本页笔记范围内查，避免把 SQL 子查询当集合遍历
        work_type_video_ids = set(
            db.scalars(
                select(Note.id).where(
                    Note.id.in_(note_db_ids),
                    Note.raw_json["work_type"].as_string() == "video",
                )
            ).all()
        )
        page_video_ids |= work_type_video_ids
        missing_db_ids = {note_db_id for note_db_id in page_video_ids if not video_url_by_note.get(note_db_id)}
        if missing_db_ids:
            raw_rows = db.execute(
                select(Note.id.label("note_db_id"), Note.raw_json).where(Note.id.in_(missing_db_ids))
            ).all()
            for rrow in raw_rows:
                raw = rrow.raw_json if isinstance(rrow.raw_json, dict) else {}
                for key in ("video_url", "video_download_url", "play_url"):
                    value = raw.get(key)
                    if isinstance(value, str) and value.strip():
                        video_url_by_note[rrow.note_db_id] = value.strip()
                        break

    items = [
        {
            "id": row.asset_id,
            "note_db_id": row.note_db_id,
            "note_id": row.note_id,
            "platform": row.platform,
            "title": row.title or _first_content_line(row.content_head or ""),
            "author_name": row.author_name or "",
            "url": _asset_display_url(
                SimpleNamespace(local_path=row.local_path, url=row.url, asset_type=row.asset_type)
            ),
            "media_type": "video" if row.note_db_id in page_video_ids else "image",
            "video_url": video_url_by_note.get(row.note_db_id, ""),
            "sort_order": row.sort_order,
            "cloud_marked": row.cloud_marked_at is not None,
            "telegram_synced": row.telegram_synced_at is not None,
            "stb_pushed": row.stb_pushed_at is not None,
            "tidied": row.tidied_at is not None,
            "created_at": row.created_at.isoformat() if row.created_at else "",
        }
        for row in rows
    ]
    wall_urls = [
        item["url"]
        for item in items
        if item.get("url") and not item["url"].endswith((".mp4", ".mov", ".m4v", ".webm"))
    ]
    if wall_urls:
        from backend.app.services.thumb_settings import load_thumb_settings

        thumb_settings = load_thumb_settings()
        list_width = max(96, min(1600, int(thumb_settings.get("listWidth") or 480)))
        background_tasks.add_task(warm_thumbs, wall_urls, list_width, "", 4)
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def _trash_notes_without_images(db: Session, note_ids: set[int]) -> set[int]:
    """图片被删光后，把笔记与剩余资产一并移入回收站，返回被清空的笔记 ID。"""
    if not note_ids:
        return set()
    now = shanghai_now()
    trashed: set[int] = set()
    for note_id in note_ids:
        note = db.get(Note, note_id)
        if note is None or note.deleted_at is not None:
            continue
        remaining = db.scalar(
            select(func.count(NoteAsset.id)).where(
                NoteAsset.note_id == note_id,
                NoteAsset.asset_type == "image",
                NoteAsset.deleted_at.is_(None),
            )
        )
        if int(remaining or 0) > 0:
            continue
        note.deleted_at = now
        db.execute(
            update(NoteAsset)
            .where(NoteAsset.note_id == note_id, NoteAsset.deleted_at.is_(None))
            .values(deleted_at=now)
        )
        record_note_exclusion(
            db,
            user_id=note.user_id,
            platform=note.platform,
            note_id=note.note_id,
            reason="assets_deleted",
        )
        db.query(AiDraft).filter(AiDraft.source_note_id == note_id).update({"source_note_id": None})
        trashed.add(note_id)
    return trashed


@router.post("/assets/batch-delete")
def batch_delete_assets(
    payload: BatchDeleteAssetsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量软删除图片/视频资产，进入回收站。"""
    rows = db.scalars(
        select(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            NoteAsset.id.in_(payload.asset_ids),
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
            NoteAsset.deleted_at.is_(None),
        )
    ).all()
    now = shanghai_now()
    image_note_ids = {asset.note_id for asset in rows if asset.asset_type == "image"}
    for asset in rows:
        asset.deleted_at = now
    db.flush()
    trashed_ids = _trash_notes_without_images(db, image_note_ids)
    db.commit()
    return {
        "deleted": len(rows),
        "notes_deleted": len(trashed_ids),
        "trashed_note_ids": sorted(trashed_ids),
        "asset_ids": [asset.id for asset in rows],
        "status": "trashed",
    }


@router.post("/assets/batch-private")
def batch_set_assets_private(
    payload: BatchPrivateAssetsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量把图片/视频加入或移出私密库。"""
    rows = db.scalars(
        select(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            NoteAsset.id.in_(payload.asset_ids),
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
            NoteAsset.deleted_at.is_(None),
        )
    ).all()
    private_at = shanghai_now() if payload.private else None
    changed = 0
    for asset in rows:
        if (asset.private_at is not None) == payload.private:
            continue
        asset.private_at = private_at
        changed += 1
    db.commit()
    return {"updated": changed, "matched": len(rows), "private": payload.private}


@router.post("/assets/batch-tidy")
def batch_tidy_assets(
    payload: BatchTidyAssetsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量标记资产为已整理，整理过的不再出现在图片墙整理列表。"""
    rows = db.scalars(
        select(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            NoteAsset.id.in_(payload.asset_ids),
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
            NoteAsset.deleted_at.is_(None),
        )
    ).all()
    now = shanghai_now()
    changed = 0
    for asset in rows:
        if asset.tidied_at is not None:
            continue
        asset.tidied_at = now
        changed += 1
    db.commit()
    return {"updated": changed, "matched": len(rows)}


def _first_content_line(value: str, limit: int = 80) -> str:
    for line in (value or "").splitlines():
        text = line.strip()
        if text:
            return text[:limit]
    return ""


class AssetPrivateRequest(BaseModel):
    private: bool = True


@router.get("/private-assets")
def list_private_assets(
    page: int = Query(1, ge=1),
    page_size: int = Query(60, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """私密库：仅作者可见的资产，默认不进入内容库列表。"""
    base = (
        select(NoteAsset, Note)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
            NoteAsset.deleted_at.is_(None),
            NoteAsset.private_at.is_not(None),
        )
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(NoteAsset.private_at.desc(), NoteAsset.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": asset.id,
            "note_id": asset.note_id,
            "asset_type": asset.asset_type,
            "url": _asset_display_url(asset),
            "note_title": note.title or _first_content_line(note.content or ""),
            "private_at": asset.private_at.isoformat() if asset.private_at else None,
            "telegram_synced": asset.telegram_synced_at is not None,
        }
        for asset, note in rows
    ]
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("/assets/{asset_id}/private")
def set_asset_private(
    asset_id: int,
    payload: AssetPrivateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = db.scalar(
        select(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(NoteAsset.id == asset_id, Note.user_id == current_user.id)
    )
    if asset is None or asset.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    asset.private_at = shanghai_now() if payload.private else None
    db.commit()
    return {"id": asset.id, "private": asset.private_at is not None}


@router.get("/{note_id}")
def get_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _serialize_note_with_tags(db, _get_owned_note(db, current_user, note_id))


class BatchDeleteNotesRequest(BaseModel):
    note_ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/batch-delete")
def batch_delete_notes(
    payload: BatchDeleteNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量软删除笔记及其资产，一次事务完成。"""
    notes = db.scalars(
        select(Note).where(
            Note.id.in_(payload.note_ids),
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
        )
    ).all()
    if not notes:
        raise HTTPException(status_code=404, detail="No matching notes found")
    now = shanghai_now()
    ids = [note.id for note in notes]
    for note in notes:
        note.deleted_at = now
        record_note_exclusion(
            db,
            user_id=note.user_id,
            platform=note.platform,
            note_id=note.note_id,
            reason="deleted",
        )
    db.execute(
        update(NoteAsset)
        .where(NoteAsset.note_id.in_(ids), NoteAsset.deleted_at.is_(None))
        .values(deleted_at=now)
    )
    db.query(AiDraft).filter(AiDraft.source_note_id.in_(ids)).update({"source_note_id": None})
    db.commit()
    return {"deleted": len(ids), "ids": ids, "status": "trashed"}


@router.delete("/{note_id}")
def delete_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """软删除：笔记及其资产移入回收站，保留 tags/comments 以支持恢复。"""
    note = _get_owned_note(db, current_user, note_id, include_deleted=True)
    now = shanghai_now()
    note.deleted_at = now
    db.execute(
        update(NoteAsset)
        .where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
        .values(deleted_at=now)
    )
    record_note_exclusion(
        db,
        user_id=note.user_id,
        platform=note.platform,
        note_id=note.note_id,
        reason="deleted",
    )
    db.query(AiDraft).filter(AiDraft.source_note_id == note.id).update({"source_note_id": None})
    db.commit()
    return {"id": note_id, "status": "trashed"}


@router.get("/{note_id}/assets")
def get_note_assets(
    note_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = _get_owned_note(db, current_user, note_id)
    assets = db.scalars(
        select(NoteAsset).where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None)).order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
    ).all()
    return paginated([_serialize_asset(asset) for asset in assets], page, page_size)


class AddNoteAssetRequest(BaseModel):
    asset_type: str = Field(pattern="^(image|video)$")
    url: str = Field(default="", max_length=2048)
    local_path: str = Field(default="", max_length=512)


@router.post("/{note_id}/resubmit-cloud")
def resubmit_note_cloud(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """把仍留在本地、尚未 cloud_marked 的资产重新提交 r2-down。"""
    note = _get_owned_note(db, current_user, note_id)
    pending = list(db.scalars(
        select(NoteAsset).where(
            NoteAsset.note_id == note.id,
            NoteAsset.cloud_marked_at.is_(None),
            NoteAsset.local_path != "",
        )
    ).all())
    if not pending:
        return {"submitted": False, "pending": 0, "reason": "无待云转存本地资产"}
    submitted = _submit_cloud_assets(db, pending, current_user.id)
    db.commit()
    return {"submitted": submitted, "pending": len(pending)}


@router.post("/{note_id}/assets")
def add_note_asset(
    note_id: int,
    payload: AddNoteAssetRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = _get_owned_note(db, current_user, note_id)
    if not payload.url and not payload.local_path:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="url or local_path is required")
    asset = NoteAsset(
        note_id=note.id,
        asset_type=payload.asset_type,
        url=payload.url,
        local_path=payload.local_path,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return _serialize_asset(asset)


@router.delete("/{note_id}/assets/{asset_id}")
def delete_note_asset(
    note_id: int,
    asset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """软删除：单个资产移入回收站。"""
    note = _get_owned_note(db, current_user, note_id)
    asset = db.scalars(
        select(NoteAsset).where(NoteAsset.id == asset_id, NoteAsset.note_id == note.id)
    ).first()
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    asset.deleted_at = shanghai_now()
    db.flush()
    trashed_ids = _trash_notes_without_images(db, {note.id} if asset.asset_type == "image" else set())
    db.commit()
    return {"id": asset_id, "notes_deleted": len(trashed_ids), "status": "trashed"}


class ReorderAssetsRequest(BaseModel):
    asset_ids: list[int] = Field(min_length=1)


@router.put("/{note_id}/assets/reorder")
def reorder_note_assets(
    note_id: int,
    payload: ReorderAssetsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = _get_owned_note(db, current_user, note_id)
    assets = db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id)).all()
    asset_map = {a.id: a for a in assets}
    for idx, aid in enumerate(payload.asset_ids):
        if aid in asset_map:
            asset_map[aid].sort_order = idx
    db.commit()
    return {"ok": True}


@router.get("/{note_id}/comments")
def get_note_comments(
    note_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = _get_owned_note(db, current_user, note_id)
    comments = db.scalars(
        select(NoteComment).where(NoteComment.note_id == note.id).order_by(NoteComment.id.asc())
    ).all()
    return paginated([_serialize_comment(comment) for comment in comments], page, page_size)


def _download_asset(url: str, user_id: int, asset_type: str, platform: str = "xhs") -> str | None:
    from backend.app.services.asset_downloader import download_asset_to_local
    return download_asset_to_local(url, user_id, asset_type, platform=platform)


def _submit_cloud_assets(db: Session, pending_assets: list[NoteAsset], user_id: int) -> bool:
    """云存入口：优先 B2 直传，其次 R2 直传；都不可用时回退把公网 URL 提交 r2-down。"""
    from backend.app.services.b2_direct import b2_direct_enabled, put_local_media as b2_put_local_media
    from backend.app.services.r2_direct import r2_direct_enabled, put_local_media as r2_put_local_media
    from backend.app.services.r2down import r2_enabled, submit_batch

    uploader = None
    backend = ""
    if b2_direct_enabled():
        uploader, backend = b2_put_local_media, "b2"
    elif r2_direct_enabled():
        uploader, backend = r2_put_local_media, "r2"
    if uploader is not None:
        direct_ok, fallback = _submit_cloud_assets_direct(
            db, pending_assets, uploader=uploader, backend=backend
        )
        if direct_ok:
            if fallback:
                logger.warning(f"{backend} direct: {len(fallback)} assets left for r2-down fallback")
                return _submit_cloud_via_r2down(db, fallback, user_id)
            return True
        # 直传整体不可用（凭证/桶问题以外的全失败）时走 r2-down 兜底
        if fallback:
            return _submit_cloud_via_r2down(db, fallback, user_id)
        return False
    if not r2_enabled():
        return False
    return _submit_cloud_via_r2down(db, pending_assets, user_id)


def _submit_cloud_assets_direct(
    db: Session,
    pending_assets: list[NoteAsset],
    uploader=None,
    backend: str = "r2",
) -> tuple[bool, list[NoteAsset]]:
    """逐个本地文件直传对象存储（默认 B2，可传 uploader 指定 R2）；成功即刻标记 asset/note 并清 local_path。
    返回 (是否有成功, 失败待回退列表)。"""
    from backend.app.core.time import shanghai_now
    from backend.app.services.cloud_poller import mark_notes_cloud_ready, _delete_local_media

    if uploader is None:
        from backend.app.services.r2_direct import put_local_media as uploader
    label = backend or "r2"

    seen: set[str] = set()
    touched: set[int] = set()
    failed: list[NoteAsset] = []
    any_ok = False
    for asset in pending_assets:
        if not asset.local_path or asset.local_path in seen:
            continue
        seen.add(asset.local_path)
        try:
            import hashlib

            md5_hex = ""
            fp = None
            try:
                from backend.app.core.config import get_settings
                import pathlib

                fp = pathlib.Path(get_settings().storage_dir) / "media" / pathlib.Path(asset.local_path).name
                if fp.is_file():
                    md5_hex = hashlib.md5(fp.read_bytes()).hexdigest()
            except Exception:
                pass
            old_url = asset.url
            stored_url = uploader(asset.local_path)
            old_local = asset.local_path
            asset.url = stored_url
            asset.local_path = ""
            asset.cloud_marked_at = shanghai_now()
            if md5_hex:
                asset.md5 = md5_hex
            if not (asset.xhs_token or "").strip() and old_url:
                try:
                    from backend.app.services.url_clean import extract_xhs_token

                    token = extract_xhs_token(old_url)
                    if token:
                        asset.xhs_token = token
                except Exception:
                    pass
            any_ok = True
            touched.add(asset.note_id)
            try:
                _delete_local_media(old_local)
            except Exception as del_exc:
                logger.warning(f"{label} direct: delete local failed {old_local}: {del_exc}")
            db.commit()
        except Exception as exc:
            logger.error(f"{label} direct upload failed asset={asset.id}: {exc}")
            failed.append(asset)
            db.rollback()
    if touched:
        try:
            mark_notes_cloud_ready(db, touched)
            db.commit()
        except Exception as exc:
            logger.warning(f"{label} direct: mark note cloud failed: {exc}")
            db.rollback()
    return any_ok, failed


def _submit_cloud_via_r2down(db: Session, pending_assets: list[NoteAsset], user_id: int) -> bool:
    from backend.app.core.config import get_settings
    from backend.app.services.r2down import r2_enabled, submit_batch

    if not r2_enabled():
        return False
    settings = get_settings()
    media_base = settings.public_media_base.rstrip("/")
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for asset in pending_assets:
        if not asset.local_path or asset.local_path in seen:
            continue
        seen.add(asset.local_path)
        entries.append(
            {
                "asset_id": asset.id,
                "source_url": asset.url,
                "submit_url": f"{media_base}{sign_media_url(asset.local_path)}",
            }
        )
    if not entries:
        return True
    try:
        batch_id = submit_batch([entry["submit_url"] for entry in entries])
    except Exception as exc:
        logger.error(f"r2-down submit failed, keep local assets: {exc}")
        return False
    db.add(
        CloudAssetBatch(
            batch_id=batch_id,
            user_id=user_id,
            status="pending",
            urls=entries,
            failed_urls=[],
        )
    )
    logger.info(f"r2-down batch {batch_id} submitted with {len(entries)} urls")
    return True



def _track_author(
    db: Session, user_id: int, author_name: str, author_id: str = "", platform: str = "xhs"
) -> None:
    """自动追踪保存笔记作者（内容库聚合用）。"""
    name = (author_name or "").strip()
    if not name:
        return
    row = db.scalars(
        select(TrackedUser).where(
            TrackedUser.user_id == user_id,
            TrackedUser.platform == platform,
            TrackedUser.author_name == name,
        )
    ).first()
    if row is None:
        row = TrackedUser(user_id=user_id, platform=platform, author_name=name, note_count=0)
        db.add(row)
    aid = (author_id or "").strip()
    if aid:
        row.author_id = aid
    row.note_count = int(row.note_count or 0) + 1
    row.last_seen_at = shanghai_now()


def _run_note_jobs(
    jobs: list[dict[str, Any]],
    adapter_factory=None,
    session_factory=None,
) -> None:
    """保存后的后台队列：串行下载素材、拉取评论，保存请求立即返回不被拒绝"""
    from backend.app.core.database import SessionLocal

    if not jobs:
        return
    db = (session_factory or SessionLocal)()
    active_ids: set[int] = set()
    try:
        for job in jobs:
            note = db.get(Note, job["note_id"])
            if note is None:
                orphan = db.scalars(
                    select(DownloadJob).where(
                        DownloadJob.note_id == job["note_id"],
                        DownloadJob.status.in_(["pending", "running"]),
                    )
                ).first()
                if orphan is not None:
                    orphan.status = "failed"
                    orphan.error = "所属笔记已被删除，下载任务终止"
                    orphan.finished_at = shanghai_now()
                    db.commit()
                continue
            from backend.app.services.download_runtime import (
                clear_active,
                heartbeat,
                mark_active,
            )

            dj = db.scalars(
                select(DownloadJob).where(
                    DownloadJob.note_id == note.id,
                    DownloadJob.status.in_(["pending", "running"]),
                )
            ).first()
            need_dl = db.scalars(
                select(NoteAsset).where(
                    NoteAsset.note_id == note.id,
                    NoteAsset.local_path == "",
                    NoteAsset.deleted_at.is_(None),
                )
            ).all()
            open_submitted: set[int] = set()
            try:
                from backend.app.models import CloudAssetBatch as _CAB

                for ob in db.scalars(select(_CAB).where(_CAB.status.in_(["pending", "processing"]))).all():
                    for e in ob.urls or []:
                        if isinstance(e, dict) and e.get("asset_id"):
                            try:
                                open_submitted.add(int(e["asset_id"]))
                            except Exception:
                                pass
            except Exception:
                pass
            need_cloud = db.scalars(
                select(NoteAsset).where(
                    NoteAsset.note_id == note.id,
                    NoteAsset.local_path != "",
                    NoteAsset.cloud_marked_at.is_(None),
                    NoteAsset.deleted_at.is_(None),
                )
            ).all()
            # 下载/云提交均为 HTTP：期间不得持有 SQLite 写事务，先短事务标记 running
            base_downloaded = int(dj.downloaded or 0) if dj is not None else 0
            base_failed = int(dj.failed_count or 0) if dj is not None else 0
            if dj is not None:
                dj.status = "running"
                db.commit()
                mark_active(dj.id)
                active_ids.add(dj.id)
            ok_count = 0
            fail_count = 0
            for asset in need_dl:
                if dj is not None:
                    heartbeat(dj.id)
                local_name = _download_asset(asset.url, job["user_id"], asset.asset_type, note.platform)
                if local_name:
                    asset.local_path = local_name
                    ok_count += 1
                else:
                    fail_count += 1
                # 每处理完一个素材就提交并刷新 updated_at，供调度器判断任务是否仍存活
                if dj is not None:
                    dj = db.get(DownloadJob, dj.id)
                    if dj is not None:
                        dj.downloaded = base_downloaded + ok_count
                        dj.failed_count = base_failed + fail_count
                db.commit()
            cloud_candidates = [a for a in need_dl if a.local_path] + [
                a for a in need_cloud if a.id not in open_submitted
            ]
            _submit_cloud_assets(db, cloud_candidates, job["user_id"])
            if job.get("fetch_comments") and job.get("note_url"):
                account = db.get(PlatformAccount, job["account_id"])
                if account is not None:
                    try:
                        factory = adapter_factory or get_xhs_pc_api_adapter_factory
                        adapter = factory(_get_latest_account_cookies(db, account))
                        success, message, raw_payload = adapter.get_note_comments(job["note_url"])
                        if success:
                            db.execute(delete(NoteComment).where(NoteComment.note_id == note.id))
                            for comment in normalize_comment_payload(raw_payload):
                                db.add(
                                    NoteComment(
                                        note_id=note.id,
                                        comment_id=comment["comment_id"],
                                        user_name=comment["user_name"],
                                        user_id=comment["user_id"],
                                        content=comment["content"],
                                        like_count=comment["like_count"],
                                        parent_comment_id=comment["parent_comment_id"],
                                        created_at_remote=comment["created_at_remote"],
                                        raw_json=comment["raw_json"],
                                    )
                                )
                        else:
                            logger.warning(
                                f"batch-save queued comments failed for note {note.id}: {message}"
                            )
                    except Exception as exc:
                        logger.warning(
                            f"batch-save queued comments error for note {note.id}: {exc}"
                        )
            if dj is not None:
                dj = db.get(DownloadJob, dj.id)
                if dj is not None:
                    fresh = db.scalars(
                        select(NoteAsset).where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))
                    ).all()
                    ok_total = sum(1 for a in fresh if a.local_path or a.cloud_marked_at is not None)
                    total = len(fresh) or int(dj.total_assets or 0)
                    dj.total_assets = total
                    dj.downloaded = ok_total
                    dj.failed_count = max(total - ok_total, 0)
                    if total and ok_total >= total:
                        dj.status = "done"
                        dj.error = None
                    elif ok_total > 0:
                        dj.status = "partial"
                        if not dj.error:
                            dj.error = f"{total - ok_total} asset(s) missing"
                    else:
                        dj.status = "failed"
                        if not dj.error:
                            dj.error = fail_count and f"{fail_count} asset(s) download failed" or "no asset downloaded"
                    dj.finished_at = shanghai_now()
            db.commit()
            if dj is not None:
                clear_active(dj.id)
    except Exception as exc:
        db.rollback()
        logger.error(f"batch-save background jobs failed: {exc}")
    finally:
        from backend.app.services.download_runtime import clear_active

        for active_id in active_ids:
            clear_active(active_id)
        db.close()


@router.post("/batch-save")
def batch_save_notes(
    payload: BatchSaveNotesRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    adapter_factory=Depends(get_xhs_pc_api_adapter_factory),
):
    with _WRITE_LOCK:
        return _batch_save_notes_locked(
            payload, background_tasks, current_user, db, adapter_factory
        )


def _batch_save_notes_locked(
    payload: BatchSaveNotesRequest,
    background_tasks: BackgroundTasks,
    current_user: User,
    db: Session,
    adapter_factory=None,
):
    account = _get_owned_account(db, current_user, payload.account_id)
    if payload.fetch_comments and account.sub_type != "pc":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PC account is required to fetch comments")
    saved_notes: list[Note] = []
    jobs: list[dict[str, Any]] = []

    rejected: list[dict[str, Any]] = []
    for note_payload in payload.notes:
        raw_mt = ""
        if isinstance(note_payload.raw, dict):
            raw_mt = str(note_payload.raw.get("model_type") or "")
        if raw_mt in ("hot_query", "rec_query") or (
            isinstance(note_payload.raw, dict) and "hot_query" in note_payload.raw and not (note_payload.raw.get("note_card") or note_payload.raw.get("note"))
        ):
            rejected.append({"note_id": note_payload.note_id, "reason": "hot_query_card"})
            continue
        existing = db.scalars(
            select(Note).where(
                Note.user_id == current_user.id,
                Note.note_id == note_payload.note_id,
            )
        ).first()
        if existing is None:
            existing = Note(
                user_id=current_user.id,
                platform_account_id=account.id,
                platform=account.platform,
                note_id=note_payload.note_id,
                source="batch_save",
            )
            db.add(existing)
        elif not existing.source:
            existing.source = "batch_save"

        existing.title = note_payload.title
        existing.content = note_payload.content
        existing.author_name = note_payload.author_name
        # 手动重新保存时解除删除排除并复活
        existing.deleted_at = None
        clear_note_exclusion(
            db,
            user_id=current_user.id,
            note_id=note_payload.note_id,
            platform=account.platform,
        )
        merged_raw = dict(note_payload.raw) if note_payload.raw else {}
        if note_payload.note_url:
            merged_raw["note_url"] = note_payload.note_url
        if note_payload.author_id:
            merged_raw["author_id"] = note_payload.author_id
        existing.raw_json = merged_raw
        db.flush()
        # 覆盖旧资产前经 AssetReaper 清理本地/R2/TG（requirements R1.6）
        stale_assets = db.scalars(
            select(NoteAsset).where(NoteAsset.note_id == existing.id)
        ).all()
        from backend.app.services.asset_reaper import reaper_reap_asset

        for stale in stale_assets:
            reaper_reap_asset(db, stale, remove_row=True)
        db.flush()
        image_candidates = [*note_payload.image_urls] or ([note_payload.cover_url] if note_payload.cover_url else [])
        from backend.app.services.url_clean import clean_media_url

        unique_image_urls: list[str] = []
        for url in image_candidates:
            cleaned = clean_media_url(url) if url else ""
            if cleaned and cleaned not in unique_image_urls:
                unique_image_urls.append(cleaned)
        for image_url in unique_image_urls:
            db.add(NoteAsset(note_id=existing.id, asset_type="image", url=image_url, local_path=""))
        video_url = clean_media_url(note_payload.video_url or note_payload.video_addr or "")
        if video_url:
            db.add(NoteAsset(note_id=existing.id, asset_type="video", url=video_url, local_path=""))
        jobs.append(
            {
                "note_id": existing.id,
                "account_id": account.id,
                "user_id": current_user.id,
                "fetch_comments": bool(payload.fetch_comments),
                "note_url": note_payload.note_url or "",
            }
        )
        pending_count = len(unique_image_urls) + (1 if video_url else 0)
        existing_job = db.scalars(
            select(DownloadJob).where(
                DownloadJob.note_id == existing.id,
                DownloadJob.status.in_(["pending", "running"]),
            )
        ).first()
        if existing_job is None:
            db.add(
                DownloadJob(
                    user_id=current_user.id,
                    note_id=existing.id,
                    status="pending",
                    total_assets=pending_count,
                )
            )
        else:
            existing_job.status = "pending"
            existing_job.total_assets = pending_count
            existing_job.downloaded = 0
            existing_job.failed_count = 0
            existing_job.error = None
        _track_author(db, current_user.id, note_payload.author_name, note_payload.author_id)
        saved_notes.append(existing)

    db.commit()
    for note in saved_notes:
        db.refresh(note)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind())
    background_tasks.add_task(_run_note_jobs, jobs, adapter_factory, session_factory)

    return {
        "saved_count": len(saved_notes),
        "queued_count": len(jobs),
        "rejected": rejected,
        "items": [_serialize_note_with_tags(db, note) for note in saved_notes],
    }


@router.post("/batch-tag")
def batch_tag_notes(
    payload: BatchTagNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notes: list[Note] = []
    for note_id in dict.fromkeys(payload.note_ids):
        notes.append(_get_owned_note(db, current_user, note_id))

    tag_ids = list(dict.fromkeys(payload.tag_ids))
    for tag_id in tag_ids:
        tag = db.get(Tag, tag_id)
        if tag is None or tag.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tag not found")

    for note in notes:
        if payload.mode == "replace":
            db.execute(delete(note_tags).where(note_tags.c.note_id == note.id))
            for tag_id in tag_ids:
                db.execute(note_tags.insert().values(note_id=note.id, tag_id=tag_id))
            continue

        if payload.mode == "add":
            existing_tag_ids = set(
                db.scalars(select(note_tags.c.tag_id).where(note_tags.c.note_id == note.id)).all()
            )
            for tag_id in tag_ids:
                if tag_id not in existing_tag_ids:
                    db.execute(note_tags.insert().values(note_id=note.id, tag_id=tag_id))
            continue

        if tag_ids:
            db.execute(
                delete(note_tags).where(
                    note_tags.c.note_id == note.id,
                    note_tags.c.tag_id.in_(tag_ids),
                )
            )

    db.commit()
    return {
        "updated_count": len(notes),
        "items": [_serialize_note_with_tags(db, note) for note in notes],
    }


@router.post("/export")
def export_notes(
    payload: ExportNotesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notes = _get_unique_owned_notes(db, current_user, payload.note_ids)
    export_dir = Path(get_settings().storage_dir) / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    exported_at = shanghai_now()
    file_name = f"xhs-notes-u{current_user.id}-{exported_at.strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8]}.{payload.format}"
    file_path = export_dir / file_name
    if payload.format == "csv":
        file_path.write_text("﻿" + _build_notes_csv(db, notes), encoding="utf-8")
    else:
        platforms = sorted({note.platform for note in notes})
        export_payload = {
            "platforms": platforms,
            "format": payload.format,
            "exported_at": exported_at.isoformat(),
            "total": len(notes),
            "items": [_serialize_note_with_tags(db, note) for note in notes],
        }
        file_path.write_text(json.dumps(export_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "exported_count": len(notes),
        "file_name": file_name,
        "file_path": str(file_path.resolve()),
        "download_url": f"/api/files/exports/{file_name}",
    }


class DownloadJobRetryRequest(BaseModel):
    pass


class BrowserTransferRequest(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=100)


class CloudMarkRequest(BaseModel):
    asset_ids: list[int] = Field(default_factory=list)
    note_ids: list[int] = Field(default_factory=list)


@router.post("/assets/browser-transfer")
def browser_transfer_assets(
    payload: BrowserTransferRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """返回待浏览器转存的素材列表；前端优先 fetch+ingest，失败可请求服务端浏览器通道。"""
    assets = db.scalars(
        select(NoteAsset).where(NoteAsset.id.in_(payload.asset_ids))
    ).all()
    owned = []
    for a in assets:
        note = db.get(Note, a.note_id)
        if note and note.user_id == current_user.id:
            owned.append(a)
    pending = []
    for a in owned:
        if a.cloud_marked_at is not None:
            continue
        pending.append({
            "asset_id": a.id,
            "note_id": a.note_id,
            "url": a.url,
            "asset_type": a.asset_type,
            "local_path": a.local_path or "",
            "ingest_url": f"/api/notes/assets/ingest?asset_id={a.id}",
        })
    return {"total": len(pending), "items": pending}


@router.post("/assets/ingest")
async def ingest_asset_bytes(
    asset_id: int,
    file: UploadFile = File(...),
    submit_cloud: bool = Query(True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """用户浏览器上传已下载的字节流：落盘 + 可选提交 r2-down。"""
    from backend.app.services.browser_transfer import save_media_bytes

    asset = db.get(NoteAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    note = db.get(Note, asset.note_id)
    if note is None or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Asset not found")
    content = await file.read()
    if len(content) < 50:
        raise HTTPException(status_code=400, detail="Empty upload")
    name = save_media_bytes(
        content,
        asset.url or file.filename or "",
        current_user.id,
        asset.asset_type,
        file.content_type or "",
    )
    if not name:
        raise HTTPException(status_code=500, detail="Save failed")
    asset.local_path = name
    db.commit()
    submitted = False
    if submit_cloud:
        submitted = _submit_cloud_assets(db, [asset], current_user.id)
        db.commit()
    return {"ok": True, "asset_id": asset.id, "local_path": name, "cloud_submitted": bool(submitted)}


@router.post("/assets/browser-fetch")
def browser_fetch_asset(
    payload: BrowserTransferRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """服务端浏览器（Playwright）拉流并转存 R2 —— CORS/403 回退通道。"""
    assets = db.scalars(select(NoteAsset).where(NoteAsset.id.in_(payload.asset_ids))).all()
    targets = []
    for a in assets:
        note = db.get(Note, a.note_id)
        if not note or note.user_id != current_user.id:
            continue
        if a.cloud_marked_at is not None:
            continue
        targets.append({"asset_id": a.id, "url": a.url, "asset_type": a.asset_type})
    if not targets:
        return {"queued": 0, "items": []}

    def _worker(rows: list[dict]) -> None:
        from backend.app.core.database import SessionLocal
        from backend.app.services.browser_transfer import fetch_bytes_via_browser, save_media_bytes

        wdb = SessionLocal()
        results = []
        saved_assets = []
        uid = current_user.id
        try:
            for row in rows:
                asset = wdb.get(NoteAsset, row["asset_id"])
                if asset is None:
                    continue
                note = wdb.get(Note, asset.note_id)
                uid = note.user_id if note else current_user.id
                content = fetch_bytes_via_browser(asset.url or row["url"])
                if not content:
                    results.append({"asset_id": asset.id, "ok": False, "error": "fetch_failed"})
                    continue
                name = save_media_bytes(content, asset.url or row["url"], uid, asset.asset_type)
                if not name:
                    results.append({"asset_id": asset.id, "ok": False, "error": "save_failed"})
                    continue
                asset.local_path = name
                wdb.commit()
                saved_assets.append(asset)
                results.append({"asset_id": asset.id, "ok": True, "local_path": name})
            if saved_assets:
                _submit_cloud_assets(wdb, saved_assets, uid)
                wdb.commit()
            logger.info(f"browser-fetch done: results={len(results)} cloud_batch_assets={len(saved_assets)}")
        except Exception as exc:
            logger.error(f"browser-fetch worker: {exc}")
            wdb.rollback()
        finally:
            wdb.close()

    background_tasks.add_task(_worker, targets)
    return {"queued": len(targets), "items": targets}


@router.post("/assets/cloud-mark")
def cloud_mark_assets(
    payload: CloudMarkRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """手动云存储：按 asset 或 note 勾选未云存素材提交 r2-down。"""
    assets: list[NoteAsset] = []
    if payload.asset_ids:
        rows = db.scalars(select(NoteAsset).where(NoteAsset.id.in_(payload.asset_ids))).all()
        assets.extend(rows)
    if payload.note_ids:
        for nid in payload.note_ids:
            note = _get_owned_note(db, current_user, nid)
            assets.extend(db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id)).all())
    owned = []
    seen = set()
    for a in assets:
        if a.id in seen:
            continue
        seen.add(a.id)
        note = db.get(Note, a.note_id)
        if note and note.user_id == current_user.id:
            owned.append(a)
    pending = [a for a in owned if a.cloud_marked_at is None]
    if not pending:
        return {"submitted": False, "pending": 0, "reason": "无待云存素材"}
    ok = _submit_cloud_assets(db, pending, current_user.id)
    db.commit()
    try:
        from backend.app.services.library_storage import enqueue_notes_storage
        enqueue_notes_storage(db, list({a.note_id for a in pending}), current_user.id)
    except Exception as exc:
        logger.debug(f"enqueue storage after cloud-mark: {exc}")
    return {"submitted": bool(ok), "pending": len(pending)}


def _fresh_note_image_urls(db: Session, note: Note, timeout=None) -> tuple[list[str], dict[str, Any]]:
    """重新抓取笔记详情，返回按展示顺序排列的新签名图链及新版 raw_json。"""
    from backend.app.services.url_clean import clean_media_url

    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    account = db.get(PlatformAccount, note.platform_account_id)
    if account is None:
        return [], raw
    try:
        from backend.app.api.platforms.xhs.pc import (
            _cookies_to_string,
            get_xhs_pc_api_adapter_factory,
        )
        from backend.app.core.security import decrypt_text
        from backend.app.models import AccountCookieVersion

        cv = db.scalars(
            select(AccountCookieVersion)
            .where(AccountCookieVersion.platform_account_id == account.id)
            .order_by(AccountCookieVersion.created_at.desc())
        ).first()
        if cv is None:
            return [], raw
        note_url = (raw.get("note_url") if isinstance(raw.get("note_url"), str) else "") or (
            f"https://www.xiaohongshu.com/explore/{note.note_id}"
        )
        ok_d, _msg_d, raw_d = get_xhs_pc_api_adapter_factory()(
            _cookies_to_string(decrypt_text(cv.encrypted_cookies))
        ).get_note_info(note_url, timeout=timeout)
        if not ok_d or not isinstance(raw_d, dict):
            return [], raw
        data_d = raw_d.get("data") if isinstance(raw_d.get("data"), dict) else {}
        inner_d = data_d.get("data") if isinstance(data_d.get("data"), dict) else {}
        images_d = inner_d.get("image_list") if isinstance(inner_d, dict) else None
        fresh_urls: list[str] = []
        if isinstance(images_d, list):
            for img in images_d:
                u = ""
                if isinstance(img, dict):
                    u = img.get("url_default") or img.get("url") or img.get("original") or ""
                    if not u and isinstance(img.get("info_list"), list) and img.get("info_list"):
                        first = img["info_list"][0]
                        if isinstance(first, dict):
                            u = first.get("url", "")
                elif isinstance(img, str):
                    u = img
                if u:
                    fresh_urls.append(clean_media_url(str(u)))
        return fresh_urls, raw_d
    except Exception as exc:
        logger.info(f"detail refetch skipped: {exc}")
        return [], raw


_PROBE_HOST_SUFFIXES = (
    ".xhscdn.com",
    ".xiaohongshu.com",
    ".douyinpic.com",
    ".douyincdn.com",
    ".sinaimg.cn",
    ".sinaimg.com",
    ".weibocdn.com",
    ".twimg.com",
    ".cdninstagram.com",
    ".fbcdn.net",
)


def _probe_media_url(url: str) -> tuple[bool, int | None, str]:
    """以流式 GET 首字节判断远程图片是否可用，避免整图下载。"""
    import requests

    host = (urlsplit(url).hostname or "").lower()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/*,*/*;q=0.8",
    }
    referer = _thumb_referer(host)
    if referer:
        headers["Referer"] = referer
    try:
        response = requests.get(
            url,
            stream=True,
            timeout=(3, 8),
            headers=headers,
        )
    except Exception as exc:
        return False, None, str(exc)[:120]
    try:
        status_code = response.status_code
        content_type = (response.headers.get("content-type") or "").lower()
        if status_code >= 400:
            return False, status_code, ""
        if content_type and not (
            content_type.startswith("image/")
            or content_type.startswith("video/")
            or content_type.startswith("application/octet-stream")
        ):
            return False, status_code, content_type[:60]
        next(response.iter_content(64), b"")
        return True, status_code, ""
    except Exception as exc:
        return False, None, str(exc)[:120]
    finally:
        response.close()


class RepairExpiredRequest(BaseModel):
    note_ids: list[int] = Field(default_factory=list)


_EXPIRED_SCAN_JOBS: dict[str, dict[str, Any]] = {}
_REPAIR_JOBS: dict[str, dict[str, Any]] = {}
_expired_scan_lock = threading.Lock()
_EXPIRED_SCAN_TTL_SECONDS = 600
_REPAIR_TTL_SECONDS = 1800
_REPAIR_STUCK_SECONDS = 15 * 60


def _expired_scan_cleanup_locked(now: float) -> None:
    stale = [
        key
        for key, job in _EXPIRED_SCAN_JOBS.items()
        if now - float(job.get("started_at") or 0) > _EXPIRED_SCAN_TTL_SECONDS
    ]
    for key in stale:
        _EXPIRED_SCAN_JOBS.pop(key, None)
    stale_repair = [
        key
        for key, job in _REPAIR_JOBS.items()
        if now - float(job.get("started_at") or 0) > _REPAIR_TTL_SECONDS
    ]
    for key in stale_repair:
        _REPAIR_JOBS.pop(key, None)


def _update_repair_job(task_id: str, **fields: Any) -> None:
    with _expired_scan_lock:
        job = _REPAIR_JOBS.get(task_id)
        if job is not None:
            job.update(fields)


def _repair_note_assets(db: Session, note: Note, siblings: list[NoteAsset]) -> tuple[int, bool]:
    """按平台回填一篇笔记的失效图链。返回 (更新张数, 是否算修复成功)。"""
    recovered = 0
    for sibling in siblings:
        if sibling.cloud_marked_at is not None or sibling.local_path:
            continue
        fixed = _recover_xhs_cdn_url(sibling.url or "")
        if fixed and fixed != sibling.url:
            sibling.url = fixed
            recovered += 1
    if recovered:
        db.commit()
        return recovered, True

    platform = (note.platform or "").lower()
    if platform == "xhs":
        fresh_urls, raw_d = _fresh_note_image_urls(db, note)
        if not fresh_urls:
            return 0, False
        note.raw_json = raw_d
    else:
        raw = note.raw_json if isinstance(note.raw_json, dict) else {}
        fresh_urls = _collect_image_candidates(note, raw)
        if not fresh_urls:
            return 0, False

    updated_here = 0
    for index, sibling in enumerate(siblings):
        if index >= len(fresh_urls):
            break
        if sibling.cloud_marked_at is not None or sibling.local_path:
            continue
        current_url = sibling.url or ""
        fresh = fresh_urls[index] if index < len(fresh_urls) else ""
        if not fresh:
            continue
        if platform == "xhs":
            is_stale = (
                current_url.startswith("http://sns-webpic")
                or "xhscdn.com" in current_url
                or "xiaohongshu.com" in current_url
                or not current_url
            )
        else:
            is_stale = not current_url or fresh != current_url
        if is_stale and fresh != current_url:
            sibling.url = fresh
            updated_here += 1
    db.commit()
    return updated_here, True


def _run_repair_job(task_id: str, user_id: int, note_ids: list[int]) -> None:
    """后台执行图链修复，按篇更新进度，避免同步长请求触发网关 5xx。"""
    from backend.app.core.database import SessionLocal

    db = SessionLocal()
    total = len(note_ids)
    repaired_notes = 0
    updated = 0
    failed: list[int] = []
    payload: dict[str, Any] = {
        "status": "failed",
        "task_id": task_id,
        "error": "修复任务失败，请稍后重试",
        "notes": 0,
        "updated": 0,
        "failed_notes": [],
        "remaining": total,
        "total": total,
        "processed": 0,
        "progress": 0,
    }
    _update_repair_job(
        task_id,
        status="running",
        total=total,
        processed=0,
        notes=0,
        updated=0,
        failed_notes=[],
        remaining=total,
        progress=0,
        error="",
    )
    try:
        for index, note_id in enumerate(note_ids):
            note = db.get(Note, note_id)
            if note is None or note.user_id != user_id or note.deleted_at is not None:
                failed.append(note_id)
                _update_repair_job(
                    task_id,
                    processed=index + 1,
                    remaining=max(0, total - index - 1),
                    failed_notes=list(failed),
                    progress=int(((index + 1) / total) * 100) if total else 100,
                )
                continue
            siblings = db.scalars(
                select(NoteAsset)
                .where(
                    NoteAsset.note_id == note.id,
                    NoteAsset.asset_type == "image",
                    NoteAsset.deleted_at.is_(None),
                )
                .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
            ).all()
            try:
                recovered, ok = _repair_note_assets(db, note, siblings)
            except Exception as exc:
                db.rollback()
                logger.warning(f"repair note {note_id} failed: {exc}")
                recovered, ok = 0, False
            if ok:
                repaired_notes += 1
                updated += recovered
            else:
                failed.append(note_id)
            fields: dict[str, Any] = {
                "processed": index + 1,
                "notes": repaired_notes,
                "updated": updated,
                "failed_notes": list(failed),
                "remaining": max(0, total - index - 1),
                "progress": int(((index + 1) / total) * 100) if total else 100,
            }
            if index + 1 >= total:
                # 末篇与终态同拍写入，避免客户端停在 100% + running
                fields["status"] = "done"
                fields["error"] = ""
            _update_repair_job(task_id, **fields)
        payload = {
            "status": "done",
            "task_id": task_id,
            "error": "",
            "notes": repaired_notes,
            "updated": updated,
            "failed_notes": failed,
            "remaining": max(0, total - repaired_notes),
            "total": total,
            "processed": total,
            "progress": 100,
        }
    except Exception as exc:
        logger.warning(f"repair background failed task={task_id}: {exc}")
        payload = {
            "status": "failed",
            "task_id": task_id,
            "error": "修复任务失败，请稍后重试",
            "notes": repaired_notes,
            "updated": updated,
            "failed_notes": failed,
            "remaining": max(0, total - repaired_notes),
            "total": total,
            "processed": total,
            "progress": 100 if total else 0,
        }
    finally:
        try:
            db.close()
        except Exception as close_exc:
            logger.warning(f"repair db close failed task={task_id}: {close_exc}")
    # 终态必须写出：即使 close 失败也不能让任务停在 running
    payload.pop("task_id", None)
    _update_repair_job(task_id, **payload, finished_at=time.time())


def _run_expired_scan_job(task_id: str, user_id: int, limit: int) -> None:
    """后台执行失效探测，避免网关超时把 5xx 抛给客户端。"""
    from concurrent.futures import ThreadPoolExecutor
    from urllib.parse import urlsplit

    from backend.app.core.database import SessionLocal

    db = SessionLocal()
    try:
        host_filters = [NoteAsset.url.like(f"%{suffix}%") for suffix in _PROBE_HOST_SUFFIXES]
        assets = db.scalars(
            select(NoteAsset)
            .join(Note, Note.id == NoteAsset.note_id)
            .where(
                Note.user_id == user_id,
                Note.deleted_at.is_(None),
                NoteAsset.deleted_at.is_(None),
                NoteAsset.asset_type == "image",
                NoteAsset.private_at.is_(None),
                NoteAsset.cloud_marked_at.is_(None),
                func.coalesce(NoteAsset.local_path, "") == "",
                NoteAsset.url.like("http%"),
                or_(*host_filters),
            )
            .order_by(NoteAsset.id.asc())
            .limit(limit)
        ).all()
        candidates = []
        for asset in assets:
            url = _recover_xhs_cdn_url(asset.url or "")
            host = (urlsplit(url).hostname or "").lower()
            if any(host.endswith(suffix) for suffix in _PROBE_HOST_SUFFIXES):
                candidates.append((asset, url))

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=12) as pool:
            probe_results = list(pool.map(lambda item: _probe_media_url(item[1]), candidates))

        titles = {
            note.id: (note.title or note.note_id or "")
            for note in db.scalars(
                select(Note).where(Note.id.in_([asset.note_id for asset, _ in candidates]))
            ).all()
        } if candidates else {}

        broken_items: list[dict[str, Any]] = []
        broken_note_ids: set[int] = set()
        for (asset, url), (ok, status_code, reason) in zip(candidates, probe_results):
            if ok:
                continue
            broken_note_ids.add(asset.note_id)
            if len(broken_items) < 50:
                broken_items.append(
                    {
                        "asset_id": asset.id,
                        "note_id": asset.note_id,
                        "note_title": titles.get(asset.note_id, ""),
                        "url": url,
                        "status": status_code,
                        "reason": reason,
                    }
                )

        payload = {
            "status": "done",
            "task_id": task_id,
            "scanned": len(candidates),
            "broken": sum(1 for ok, _, _ in probe_results if not ok),
            "notes": len(broken_note_ids),
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "note_ids": sorted(broken_note_ids),
            "items": broken_items,
        }
    except Exception as exc:
        logger.warning(f"expired scan background failed task={task_id}: {exc}")
        payload = {
            "status": "failed",
            "task_id": task_id,
            "error": "检测任务失败，请稍后重试",
            "scanned": 0,
            "broken": 0,
            "notes": 0,
            "elapsed_ms": 0,
            "note_ids": [],
            "items": [],
        }
    finally:
        db.close()
    with _expired_scan_lock:
        job = _EXPIRED_SCAN_JOBS.get(task_id)
        if job is not None:
            job.update(payload)
            job["finished_at"] = time.time()


@router.get("/assets/expired-scan")
def scan_expired_assets(
    background_tasks: BackgroundTasks,
    limit: int = Query(300, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
):
    """启动后台失效检测，立即返回 task_id，客户端轮询结果。"""
    task_id = uuid4().hex
    now = time.time()
    with _expired_scan_lock:
        _expired_scan_cleanup_locked(now)
        _EXPIRED_SCAN_JOBS[task_id] = {
            "status": "running",
            "task_id": task_id,
            "user_id": current_user.id,
            "started_at": now,
            "scanned": 0,
            "broken": 0,
            "notes": 0,
            "elapsed_ms": 0,
            "note_ids": [],
            "items": [],
        }
    background_tasks.add_task(_run_expired_scan_job, task_id, current_user.id, limit)
    return {
        "status": "running",
        "task_id": task_id,
        "scanned": 0,
        "broken": 0,
        "notes": 0,
        "elapsed_ms": 0,
        "note_ids": [],
        "items": [],
    }


@router.get("/assets/expired-scan/{task_id}")
def expired_scan_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
):
    with _expired_scan_lock:
        job = _EXPIRED_SCAN_JOBS.get(task_id)
        if job is None or job.get("user_id") != current_user.id:
            raise HTTPException(status_code=404, detail="检测任务不存在或已过期")
        return dict(job)


@router.post("/assets/repair-expired")
def repair_expired_assets(
    background_tasks: BackgroundTasks,
    payload: RepairExpiredRequest | None = Body(default=None),
    limit: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """启动后台修复任务并立即返回 task_id；客户端轮询进度。覆盖小红书失效链与抖音无本地副本图链。"""
    # 小红书过期签名链 + 抖音/微博等远链无本地副本（客户端缺 Referer 会 403 空白）
    stale = or_(
        NoteAsset.url.like("http://sns-webpic%"),
        NoteAsset.url.like("https://sns-webpic%"),
        NoteAsset.url.like("https://ci.xiaohongshu.com/%"),
        NoteAsset.url.like("%.douyinpic.com%"),
        NoteAsset.url.like("%.douyincdn.com%"),
        NoteAsset.url.like("%.byteimg.com%"),
        NoteAsset.url.like("%.weibocdn.com%"),
        NoteAsset.url.like("%.sinaimg.cn%"),
    )
    requested_ids: list[int] = []
    if payload is not None:
        requested_ids = [int(item) for item in payload.note_ids][:500]
    if requested_ids:
        note_ids = list(
            db.scalars(
                select(Note.id)
                .where(
                    Note.user_id == current_user.id,
                    Note.deleted_at.is_(None),
                    Note.id.in_(requested_ids),
                )
                .order_by(Note.id.desc())
            ).all()
        )
    else:
        note_ids = list(
            db.scalars(
                select(NoteAsset.note_id)
                .join(Note, Note.id == NoteAsset.note_id)
                .where(
                    Note.user_id == current_user.id,
                    Note.deleted_at.is_(None),
                    NoteAsset.deleted_at.is_(None),
                    NoteAsset.asset_type == "image",
                    NoteAsset.private_at.is_(None),
                    NoteAsset.cloud_marked_at.is_(None),
                    func.coalesce(NoteAsset.local_path, "") == "",
                    stale,
                )
                .distinct()
                .limit(limit)
            ).all()
        )
    total_notes = len(note_ids)
    task_id = uuid4().hex
    now = time.time()
    with _expired_scan_lock:
        _expired_scan_cleanup_locked(now)
        _REPAIR_JOBS[task_id] = {
            "status": "running" if total_notes else "done",
            "task_id": task_id,
            "user_id": current_user.id,
            "started_at": now,
            "total": total_notes,
            "processed": 0,
            "notes": 0,
            "updated": 0,
            "failed_notes": [],
            "remaining": total_notes,
            "progress": 0 if total_notes else 100,
            "error": "",
        }
    if total_notes:
        background_tasks.add_task(_run_repair_job, task_id, current_user.id, note_ids)
    else:
        _update_repair_job(
            task_id,
            finished_at=now,
            remaining=0,
            progress=100,
            processed=0,
            status="done",
            error="",
        )
    return {
        "status": "running" if total_notes else "done",
        "task_id": task_id,
        "total": total_notes,
        "processed": 0,
        "notes": 0,
        "updated": 0,
        "failed_notes": [],
        "remaining": total_notes,
        "progress": 0 if total_notes else 100,
        "error": "",
    }


@router.get("/assets/repair-expired/{task_id}")
def repair_expired_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
):
    with _expired_scan_lock:
        job = _REPAIR_JOBS.get(task_id)
        if job is None or job.get("user_id") != current_user.id:
            raise HTTPException(status_code=404, detail="修复任务不存在或已过期")
        # 卡死兜底：running 超时直接标失败，避免前端永远转圈
        if job.get("status") == "running":
            started = float(job.get("started_at") or 0)
            if time.time() - started > _REPAIR_STUCK_SECONDS:
                job.update(
                    status="failed",
                    error="修复超时，请缩小范围后重试",
                    finished_at=time.time(),
                )
        return dict(job)


@router.post("/assets/{asset_id}/refresh-url")
def refresh_asset_url(
    asset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """过期图刷新：优先本地还原（头像/签名链/raw_json），网络回退受总时限约束。

    该端点位于 EdgeOne 反向代理之后，同步耗时一旦过长会被网关截断为 524。
    因此按「零网络 → 有界网络」顺序处理，整体控制在约 10s 内返回。
    """
    asset = db.get(NoteAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    note = db.get(Note, asset.note_id)
    if note is None or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Asset not found")

    start = time.monotonic()
    budget = 10.0  # 秒；低于 EdgeOne 网关超时，避免 524
    current_url = asset.url or ""

    # 0) 头像公开不过期：直接返回，零网络
    if _is_avatar_url(current_url):
        return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "avatar"}

    # 1) 本地签名链还原（webpic → sns-img），零网络
    fixed = _recover_xhs_cdn_url(current_url)
    if fixed and fixed != current_url:
        asset.url = fixed
        db.commit()
        return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "cdn"}

    # 2) raw_json 本地候选（排除头像），零网络
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    candidates = _collect_image_candidates(note, raw)
    for url in candidates:
        if url and url != current_url and not _is_avatar_url(url):
            asset.url = url
            db.commit()
            return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "raw"}

    # 3) 有界重拉笔记详情（短超时，受剩余预算约束）
    remaining = budget - (time.monotonic() - start)
    if remaining > 2:
        fresh_urls, raw_d = _fresh_note_image_urls(db, note, timeout=min(8.0, remaining - 1))
        if fresh_urls:
            note.raw_json = raw_d
            siblings = db.scalars(
                select(NoteAsset)
                .where(NoteAsset.note_id == note.id, NoteAsset.asset_type == "image")
                .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
            ).all()
            idx = next((i for i, a in enumerate(siblings) if a.id == asset.id), None)
            new_url = fresh_urls[idx] if idx is not None and idx < len(fresh_urls) else fresh_urls[0]
            if new_url:
                asset.url = new_url
                db.commit()
                return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "detail"}

    # 4) 有界浏览器兜底（仅当仍有预算，避免超时）
    remaining = budget - (time.monotonic() - start)
    if remaining > 3:
        try:
            from backend.app.services.browser_transfer import fetch_bytes_via_browser, save_media_bytes
            data_b = fetch_bytes_via_browser(current_url, timeout=int(min(8, remaining - 1)))
            if data_b:
                file_name = save_media_bytes(
                    content=data_b,
                    source_url=current_url,
                    user_id=current_user.id,
                    asset_type=asset.asset_type or "image",
                )
                if file_name:
                    asset.local_path = file_name
                    db.commit()
                    return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "browser"}
        except Exception as exc:
            logger.warning(f"refresh-url browser fallback failed: {exc}")

    return {"ok": False, "error": "no_alternate_url", "asset_id": asset.id}


class RefreshByUrlRequest(BaseModel):
    url: str = Field(min_length=4, max_length=2048)


def _url_tail(url: str) -> str:
    try:
        from urllib.parse import urlsplit
        parts = [x for x in urlsplit(url).path.split("/") if x]
        if not parts:
            return url[-40:]
        return "/".join(parts[-2:]) if len(parts) >= 2 else parts[-1]
    except Exception:
        return url[-40:]


def _collect_image_candidates(note: Note, raw: Any) -> list[str]:
    """从笔记 raw_json 收集可替换的图片候选链（小红书按 xhscdn 递归，抖音按归一化字段）。"""
    candidates: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, str) and obj.startswith("http") and ("xhscdn" in obj or "xiaohongshu" in obj):
            candidates.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for v in obj:
                _walk(v)

    if isinstance(raw, dict):
        if note.platform == "douyin":
            image_urls = raw.get("image_urls")
            if isinstance(image_urls, list):
                for u in image_urls:
                    if isinstance(u, str) and u.startswith("http"):
                        candidates.append(u)
            cover_url = raw.get("cover_url")
            if isinstance(cover_url, str) and cover_url.startswith("http"):
                candidates.append(cover_url)
        else:
            for key in ("image_urls", "images", "cover_url"):
                value = raw.get(key)
                if isinstance(value, str) and value.startswith("http"):
                    candidates.append(value)
                elif isinstance(value, list):
                    for u in value:
                        if isinstance(u, str) and u.startswith("http"):
                            candidates.append(u)
    _walk(raw)
    from backend.app.services.url_clean import clean_media_url

    seen: set[str] = set()
    ordered: list[str] = []
    for url in candidates:
        cleaned = clean_media_url(url)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return ordered


def _refresh_note_asset_core(db: Session, asset: NoteAsset, note: Note, current_user: User) -> dict:
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    candidates: list[str] = _collect_image_candidates(note, raw)

    fixed = _recover_xhs_cdn_url(asset.url or "")
    if fixed and fixed != asset.url:
        asset.url = fixed
        db.commit()
        return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "cdn"}

    current = asset.url or ""
    # 头像公开不过期：直接返回，避免进入慢速重拉/浏览器兜底
    if _is_avatar_url(current):
        return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "avatar"}
    imageish = [u for u in candidates if u and u != current and "avatar" not in u]
    if not imageish:
        imageish = [u for u in candidates if u and u != current and not _is_avatar_url(u)]
    for url in imageish:
        if url:
            asset.url = url
            if asset.local_path:
                pass
            db.commit()
            return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id}
    try:
        from backend.app.services.browser_transfer import fetch_bytes_via_browser, save_media_bytes
        data_b = fetch_bytes_via_browser(asset.url or current, timeout=12)
        if data_b:
            file_name = save_media_bytes(
                content=data_b,
                source_url=asset.url or current,
                user_id=current_user.id,
                asset_type=asset.asset_type or "image",
            )
            if file_name:
                asset.local_path = file_name
                db.commit()
                return {"ok": True, "url": _asset_display_url(asset), "asset_id": asset.id, "via": "browser"}
        return {"ok": False, "error": "no_alternate_url", "asset_id": asset.id}
    except Exception as exc:
        logger.warning(f"refresh-by-url browser fallback failed: {exc}")
        return {"ok": False, "error": f"no_alternate_url: {exc}", "asset_id": asset.id}


class AssetSourceResolveRequest(BaseModel):
    source: str = Field(pattern="^(dynamic|r2|tele)$")


@router.post("/assets/{asset_id}/resolve-source")
def resolve_asset_source(
    asset_id: int,
    payload: AssetSourceResolveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """内容库切源：返回指定源的可访问图片地址。

    dynamic = 动态解析（从 raw_json 重取图链/浏览器重拉）；r2 = 云存储 R2 链接；
    tele = Telegram 同步文件地址（按 message_id 反查）。
    """
    asset = db.get(NoteAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    note = db.get(Note, asset.note_id)
    if note is None or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Asset not found")

    source = payload.source
    if source == "dynamic":
        result = _refresh_note_asset_core(db, asset, note, current_user)
        if not result.get("ok"):
            return result
        if result.get("via") == "browser":
            return {"ok": True, "url": str(result.get("url") or ""), "source": "dynamic", "via": "browser"}
        db.refresh(asset)
        return {"ok": True, "url": asset.url or str(result.get("url") or ""), "source": "dynamic"}

    if source == "r2":
        from backend.app.services.r2down import query_hash, query_r2_url, r2_enabled

        if asset.cloud_marked_at is not None and (asset.url or "").startswith(("http://", "https://")):
            return {"ok": True, "url": asset.url, "source": "r2"}
        if not r2_enabled():
            return {"ok": False, "error": "R2 服务未配置", "source": "r2"}
        url = ""
        try:
            if asset.url:
                url = query_r2_url(asset.url) or ""
        except Exception as exc:
            logger.warning(f"resolve r2 asset={asset.id} by url failed: {exc}")
        if not url and (asset.md5 or asset.sha1 or asset.sha256):
            try:
                info = query_hash(md5=asset.md5 or "", sha1=asset.sha1 or "", sha256=asset.sha256 or "")
                url = str(info.get("r2_url") or "")
            except Exception as exc:
                logger.warning(f"resolve r2 asset={asset.id} by hash failed: {exc}")
        if not url:
            return {"ok": False, "error": "该素材尚未云存到 R2，可先用「云存储所选」上传", "source": "r2"}
        return {"ok": True, "url": url, "source": "r2"}

    from backend.app.core.signed_url import media_sig

    file_key = f"telegram:{asset.id}"
    exp = int(time.time()) + 24 * 3600
    return {
        "ok": True,
        "url": f"/api/notes/assets/{asset.id}/telegram-stream?exp={exp}&sig={media_sig(file_key, exp)}",
        "source": "tele",
    }


@router.get("/assets/{asset_id}/telegram-stream")
def stream_telegram_asset(
    asset_id: int,
    request: Request,
    exp: int = Query(...),
    sig: str = Query(...),
    db: Session = Depends(get_db),
):
    """Proxy a Telegram-stored asset without exposing the bot token to clients."""
    from backend.app.core.signed_url import verify_media_sig
    from backend.app.services.telegram_sync import resolve_telegram_file_url
    import requests

    if not verify_media_sig(f"telegram:{asset_id}", exp, sig):
        raise HTTPException(status_code=403, detail="invalid signature")
    asset = db.get(NoteAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    resolved = resolve_telegram_file_url(db, asset_id)
    if not resolved.get("ok"):
        raise HTTPException(status_code=404, detail=str(resolved.get("error") or "telegram source unavailable"))
    range_header = request.headers.get("range")
    headers = {"Range": range_header} if range_header else {}
    upstream = _media_session().get(str(resolved["url"]), headers=headers, stream=True, timeout=60)
    passthrough = {
        key: upstream.headers[key]
        for key in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges")
        if key in upstream.headers
    }
    if asset.asset_type == "video":
        passthrough["Content-Type"] = "video/mp4"
    return StreamingResponse(
        upstream.iter_content(chunk_size=256 * 1024),
        status_code=upstream.status_code,
        headers=passthrough,
        media_type=passthrough.get("Content-Type", "application/octet-stream"),
    )


@router.post("/assets/refresh-by-url")
def refresh_asset_url_by_url(
    payload: RefreshByUrlRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """按旧图链刷新 NoteAsset，并回写 DraftAsset/PublishAsset 中的失效引用。"""
    from backend.app.models import DraftAsset, PublishAsset, PublishJob

    old_url = (payload.url or "").strip()
    if not old_url.startswith("http") and not old_url.startswith("/"):
        raise HTTPException(status_code=400, detail="invalid url")
    tail = _url_tail(old_url)

    url_cond = NoteAsset.url == old_url
    if tail:
        url_cond = or_(url_cond, NoteAsset.url.like(f"%{tail}%"))
    asset = db.scalars(
        select(NoteAsset).join(Note, NoteAsset.note_id == Note.id).where(
            Note.user_id == current_user.id,
            url_cond,
        )
    ).first()

    draft_assets = []
    if asset is None and tail:
        draft_assets = list(db.scalars(
            select(DraftAsset).join(AiDraft, DraftAsset.draft_id == AiDraft.id).where(
                AiDraft.user_id == current_user.id,
                DraftAsset.url.like(f"%{tail}%"),
            )
        ).all())
        if draft_assets:
            src_draft = db.get(AiDraft, draft_assets[0].draft_id)
            source_note_id = src_draft.source_note_id if src_draft else None
            if source_note_id:
                asset = db.scalars(
                    select(NoteAsset).join(Note, NoteAsset.note_id == Note.id).where(
                        Note.user_id == current_user.id,
                        NoteAsset.note_id == source_note_id,
                        NoteAsset.asset_type == "image",
                    ).order_by(NoteAsset.id.asc())
                ).first()

    if asset is None:
        return {"ok": False, "error": "asset_not_found"}

    note = db.get(Note, asset.note_id)
    if note is None or note.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Asset not found")

    old_display = _asset_display_url(asset)
    result = _refresh_note_asset_core(db, asset, note, current_user)
    new_display = result.get("url") or old_display
    if result.get("ok"):
        if not draft_assets and tail:
            draft_assets = list(db.scalars(
                select(DraftAsset).where(DraftAsset.url.like(f"%{tail}%"))
            ).all())
        for da in draft_assets:
            if da.url and (da.url == old_display or (tail and tail in da.url)):
                da.url = new_display
        pub_rows = db.execute(
            select(PublishAsset.id).join(PublishJob, PublishAsset.publish_job_id == PublishJob.id).where(
                PublishJob.user_id == current_user.id,
                PublishAsset.file_path.like(f"%{tail}%") if tail else PublishAsset.file_path == old_url,
            )
        ).all()
        for (pid,) in pub_rows:
            pa = db.get(PublishAsset, pid)
            if pa is not None:
                pa.file_path = new_display
        db.commit()
    result["draft_assets_updated"] = len(draft_assets) if result.get("ok") else 0
    return result
