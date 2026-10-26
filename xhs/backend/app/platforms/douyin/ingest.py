from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import Note, NoteAsset, PlatformAccount
from backend.app.services.note_exclusions import excluded_note_ids

_DOUYIN_REFERER = {"Referer": "https://www.douyin.com/"}


def _download_image(url: str, user_id: int) -> str:
    from backend.app.services.asset_downloader import download_asset_to_local

    return download_asset_to_local(url, user_id, "image", extra_headers=_DOUYIN_REFERER, platform="douyin") or ""


def upsert_works(
    db: Session,
    user_id: int,
    account: PlatformAccount,
    rows: list[dict[str, Any]],
    *,
    download_media: bool = True,
    source: str = "user_crawl",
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
            platform="douyin",
        )
        if respect_exclusions
        else set()
    )

    for row in rows:
        note_id = str(row.get("note_id") or "").strip()
        if not note_id:
            continue
        if note_id in excluded:
            skipped += 1
            continue
        existing = db.scalars(
            select(Note).where(
                Note.user_id == user_id,
                Note.platform == "douyin",
                Note.note_id == note_id,
                Note.deleted_at.is_(None),
            )
        ).first()
        if existing is not None:
            skipped += 1
            continue

        # Store only the normalized fields, dropping the full raw aweme payload
        # (which can be tens of KB per work) to avoid bloating notes.raw_json.
        slim_raw = {key: value for key, value in row.items() if key != "raw"}
        note = Note(
            user_id=user_id,
            platform_account_id=account.id,
            platform="douyin",
            note_id=note_id,
            title=str(row.get("title") or "")[:512],
            content=str(row.get("content") or ""),
            author_name=str(row.get("author_name") or "")[:128],
            author_id=str(row.get("author_id") or "")[:255],
            source=source,
            raw_json=slim_raw if slim_raw else None,
        )
        try:
            with db.begin_nested():
                db.add(note)
                db.flush()
        except IntegrityError:
            # unique index (user_id, platform, note_id) rejected a concurrent duplicate
            skipped += 1
            continue
        created += 1
        saved_ids.append(note.id)

        image_urls: list[str] = []
        cover_url = str(row.get("cover_url") or "")
        for url in row.get("image_urls") or []:
            if url and url not in image_urls:
                image_urls.append(str(url))
        if cover_url and cover_url not in image_urls:
            image_urls.insert(0, cover_url)

        for index, url in enumerate(image_urls):
            local_path = ""
            if download_media:
                local_path = _download_image(url, user_id)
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
        # Douyin video URLs expire quickly, so the video is kept only in raw_json
        # (video_url) and re-resolved on demand via work-media/resolve. No video
        # NoteAsset is created, which keeps the storage/download pipeline image-only.

    db.commit()
    # Align with XHS: enqueue downloaded images for R2/Telegram cloud storage via
    # the shared DownloadScheduler pipeline (douyin assets stay platform-isolated
    # by the douyin-asset filename prefix / douyin/ R2 key).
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
