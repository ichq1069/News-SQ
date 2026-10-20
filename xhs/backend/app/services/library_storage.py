from __future__ import annotations

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import DownloadJob, Note, NoteAsset


def enqueue_note_storage(db: Session, note_id: int, user_id: int) -> bool:
    """内容库任意入库路径统一排队：下载空 local_path + 提交 r2-down 云存。

    DownloadScheduler 会消费 pending DownloadJob 并调用 _run_note_jobs。
    """
    note = db.get(Note, note_id)
    if note is None:
        return False
    assets = db.scalars(select(NoteAsset).where(NoteAsset.note_id == note_id, NoteAsset.deleted_at.is_(None))).all()
    if not assets:
        return False
    need = any(
        (not a.local_path) or (a.asset_type == "image" and a.cloud_marked_at is None)
        for a in assets
    )
    if not need:
        return False
    existing = db.scalars(
        select(DownloadJob).where(
            DownloadJob.note_id == note_id,
            DownloadJob.status.in_(["pending", "running"]),
        )
    ).first()
    if existing is not None:
        if existing.status == "pending":
            return True
        existing.status = "pending"
        existing.total_assets = len(assets)
        existing.downloaded = 0
        existing.failed_count = 0
        existing.error = None
        db.commit()
        return True
    db.add(
        DownloadJob(
            user_id=user_id,
            note_id=note_id,
            status="pending",
            total_assets=len(assets),
        )
    )
    db.commit()
    logger.info(f"enqueue_note_storage note={note_id} user={user_id} assets={len(assets)}")
    return True


def enqueue_notes_storage(db: Session, note_ids: list[int], user_id: int) -> int:
    count = 0
    for nid in note_ids:
        try:
            if enqueue_note_storage(db, int(nid), user_id):
                count += 1
        except Exception as exc:
            logger.warning(f"enqueue_note_storage failed note={nid}: {exc}")
            db.rollback()
    return count
