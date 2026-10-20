from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.ai import AiDraft
from backend.app.models.job import DownloadJob
from backend.app.models.note import Note, NoteAsset, NoteComment, note_tags


@dataclass
class CleanupResult:
    db_removed: int = 0
    local_removed: int = 0
    r2_removed: int = 0
    r2_skipped_shared: int = 0
    tele_removed: int = 0
    failed: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failed

    def merge(self, other: "CleanupResult") -> "CleanupResult":
        self.db_removed += other.db_removed
        self.local_removed += other.local_removed
        self.r2_removed += other.r2_removed
        self.r2_skipped_shared += other.r2_skipped_shared
        self.tele_removed += other.tele_removed
        self.failed.extend(other.failed)
        return self


def reaper_r2_key_from_url(url: str) -> str | None:
    """R2 公网 URL 的 path 即 object key；非 http(s) 或空 path 返回 None。"""
    if not url or not url.startswith(("http://", "https://")):
        return None
    parsed = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(parsed.path).lstrip("/")
    return path or None


def reaper_is_r2_object_shared(db: Session, asset: NoteAsset) -> bool:
    """md5 相同且仍存活（未删、已云存）的其他资产存在时，视为共享对象。"""
    if not asset.md5:
        return False
    stmt = (
        select(NoteAsset.id)
        .where(
            NoteAsset.md5 == asset.md5,
            NoteAsset.id != asset.id,
            NoteAsset.deleted_at.is_(None),
            NoteAsset.cloud_marked_at.is_not(None),
        )
        .limit(1)
    )
    return db.scalars(stmt).first() is not None


def reaper_delete_local_media(local_path: str) -> bool:
    """Delete storage/media/<local_path> with the same safety checks as cloud_poller."""
    if not local_path or "/" in local_path or ".." in local_path:
        return False
    base = Path(get_settings().storage_dir) / "media"
    target = base / local_path
    try:
        if target.is_file():
            target.unlink()
            return True
    except Exception as exc:
        logger.warning(f"reaper local delete failed {local_path}: {exc}")
    return False


def reaper_reap_asset(db: Session, asset: NoteAsset, *, remove_row: bool = True) -> CleanupResult:
    """按形态清理资产：本地文件、R2 对象、Telegram 消息，可选删除 DB 行。

    清理失败仅记入 failed，不抛出；DB 行删除照常进行（design 正确性 1）。
    """
    result = CleanupResult()

    if asset.local_path:
        if reaper_delete_local_media(asset.local_path):
            result.local_removed += 1
        asset.local_path = ""

    if asset.cloud_marked_at is not None:
        key = reaper_r2_key_from_url(asset.url or "")
        if not key:
            result.failed.append(f"r2:key_parse_failed asset={asset.id}")
        elif reaper_is_r2_object_shared(db, asset):
            result.r2_skipped_shared += 1
        else:
            from backend.app.services.r2_direct import delete_object

            if delete_object(key):
                result.r2_removed += 1
            else:
                result.failed.append(f"r2:delete_failed asset={asset.id}")

    try:
        from backend.app.services.telegram_sync import delete_telegram_messages

        result.tele_removed += delete_telegram_messages(db, asset.id)
    except Exception as exc:
        result.failed.append(f"tele:{exc}")
        logger.warning(f"reaper telegram cleanup asset={asset.id}: {exc}")

    if remove_row:
        db.delete(asset)
        result.db_removed += 1
    return result


def reaper_reap_note(db: Session, note: Note, *, remove_row: bool = True) -> CleanupResult:
    """彻底删除笔记：级联清理全部资产，删除关联行（tags/comments/AiDraft 引用）。"""
    result = CleanupResult()
    assets = db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id)).all()
    for asset in assets:
        result.merge(reaper_reap_asset(db, asset, remove_row=True))
    # 先落子表删除，避免 MySQL FK 约束（notes 先删会 1451）
    db.flush()

    if remove_row:
        db.execute(delete(note_tags).where(note_tags.c.note_id == note.id))
        db.execute(delete(NoteComment).where(NoteComment.note_id == note.id))
        # download_jobs.note_id 有 FK 约束，先删任务历史避免 1451
        db.execute(delete(DownloadJob).where(DownloadJob.note_id == note.id))
        db.execute(
            update(AiDraft)
            .where(AiDraft.source_note_id == note.id)
            .values(source_note_id=None)
        )
        db.delete(note)
        result.db_removed += 1
    return result
