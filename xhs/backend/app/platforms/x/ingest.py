from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import Note, NoteAsset, PlatformAccount
from backend.app.services.note_exclusions import excluded_note_ids

_X_REFERER = {"Referer": "https://x.com/"}
_VIDEO_URL_RE = re.compile(r"\.(?:mp4|m3u8|webm|mov|flv)(?:\?|$)", re.IGNORECASE)


def _is_image_url(url: str) -> bool:
    value = str(url or "").strip()
    if not value.startswith(("http://", "https://")):
        return False
    return not _VIDEO_URL_RE.search(value)


def _download_asset(url: str, user_id: int, asset_type: str) -> str:
    from backend.app.services.asset_downloader import download_asset_to_local

    return (
        download_asset_to_local(
            url,
            user_id,
            asset_type,
            extra_headers=_X_REFERER,
            platform="x",
        )
        or ""
    )


def upsert_works(
    db: Session,
    user_id: int,
    account: PlatformAccount,
    rows: list[dict[str, Any]],
    *,
    download_media: bool = False,
    source: str = "x_crawl",
    respect_exclusions: bool = True,
) -> dict[str, Any]:
    created = 0
    skipped = 0
    assets_failed = 0
    saved_ids: list[int] = []
    excluded = (
        excluded_note_ids(
            db,
            user_id=user_id,
            note_ids=[str(row.get("note_id") or "") for row in rows],
            platform="x",
        )
        if respect_exclusions
        else set()
    )

    for row in rows:
        note_id = str(row.get("note_id") or "").strip()
        if not note_id:
            skipped += 1
            continue
        if note_id in excluded:
            skipped += 1
            continue
        existing = db.scalars(
            select(Note).where(
                Note.user_id == user_id,
                Note.platform == "x",
                Note.note_id == note_id,
                Note.deleted_at.is_(None),
            )
        ).first()
        if existing is not None:
            skipped += 1
            continue

        raw = dict(row.get("raw") or {})
        raw.setdefault("work_url", str(row.get("work_url") or ""))
        raw.setdefault("author_username", str(row.get("author_name") or ""))
        note = Note(
            user_id=user_id,
            platform_account_id=account.id,
            platform="x",
            note_id=note_id,
            title=str(row.get("title") or "")[:512],
            content=str(row.get("content") or ""),
            author_name=str(row.get("author_name") or "")[:128],
            author_id=str(row.get("author_id") or "")[:64],
            source=source,
            raw_json=raw or None,
        )
        try:
            with db.begin_nested():
                db.add(note)
                db.flush()
        except IntegrityError:
            skipped += 1
            continue
        created += 1
        saved_ids.append(note.id)

        image_urls: list[str] = []
        for url in row.get("image_urls") or []:
            if url and url not in image_urls:
                image_urls.append(str(url))
        # 纯视频推文没有配图：把视频封面（poster）作为图片资产入库，图片墙才能展示
        cover_url = str(row.get("cover_url") or "").strip()
        if cover_url and _is_image_url(cover_url) and cover_url not in image_urls:
            image_urls.insert(0, cover_url)
        for index, url in enumerate(image_urls):
            local_path = ""
            if download_media:
                local_path = _download_asset(url, user_id, "image")
                if not local_path:
                    assets_failed += 1
            db.add(
                NoteAsset(
                    note_id=note.id,
                    asset_type="image",
                    url=url,
                    local_path=local_path,
                    sort_order=index,
                )
            )

        video_urls: list[str] = []
        for url in row.get("video_urls") or []:
            if url and url not in video_urls:
                video_urls.append(str(url))
        if not video_urls and row.get("video_url"):
            video_urls.append(str(row.get("video_url")))
        for index, url in enumerate(video_urls):
            db.add(
                NoteAsset(
                    note_id=note.id,
                    asset_type="video",
                    url=url,
                    local_path="",
                    sort_order=index,
                )
            )

    db.commit()
    if saved_ids:
        try:
            from backend.app.services.library_storage import enqueue_notes_storage

            enqueue_notes_storage(db, saved_ids, user_id)
        except Exception:
            db.rollback()
    return {
        "created": created,
        "skipped": skipped,
        "assets_failed": assets_failed,
        "note_ids": saved_ids,
    }
