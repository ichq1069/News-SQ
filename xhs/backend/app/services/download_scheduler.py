from __future__ import annotations

import threading

from loguru import logger
from sqlalchemy import select

from backend.app.core.database import SessionLocal
from backend.app.models import DownloadJob, Note


def drain_pending_background() -> None:
    db = SessionLocal()
    payloads: list[dict] = []
    try:
        jobs = list(db.scalars(
            select(DownloadJob)
            .where(DownloadJob.status == "pending")
            .order_by(DownloadJob.id.asc())
            .limit(6)
        ).all())
        for j in jobs:
            j.status = "running"
            note = db.get(Note, j.note_id)
            account_id = note.platform_account_id if note else 0
            payloads.append({
                "note_id": j.note_id,
                "account_id": account_id or 0,
                "user_id": j.user_id,
                "fetch_comments": False,
                "note_url": (note.raw_json or {}).get("note_url", "") if note and isinstance(note.raw_json, dict) else "",
            })
        if payloads:
            db.commit()
    except Exception as exc:
        logger.error(f"DownloadScheduler claim failed: {exc}")
        db.rollback()
        db.close()
        return
    db.close()
    if payloads:
        try:
            from backend.app.api.notes import _run_note_jobs
            _run_note_jobs(payloads)
        except Exception as exc:
            logger.error(f"DownloadScheduler run failed: {exc}")


def start_download_scheduler(interval_seconds: int = 8) -> threading.Event:
    stop = threading.Event()

    def _loop() -> None:
        while not stop.is_set():
            try:
                drain_pending_background()
            except Exception as exc:
                logger.error(f"DownloadScheduler loop error: {exc}")
            stop.wait(interval_seconds)

    t = threading.Thread(target=_loop, name="download-scheduler", daemon=True)
    t.start()
    logger.info("DownloadScheduler started")
    return stop


def shutdown_download_scheduler(stop: threading.Event | None) -> None:
    if stop is not None:
        stop.set()
