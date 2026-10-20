from __future__ import annotations

import os
import threading
from datetime import timedelta

from loguru import logger
from sqlalchemy import select

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import DownloadJob, Note
from backend.app.services.download_runtime import active_since

# 单个下载任务允许的“无进展”时长；每下载完一个素材会刷新 updated_at。
_STALE_SECONDS = int(os.getenv("DOWNLOAD_JOB_STALE_SECONDS", "300"))
# 自动领取 + 自动重启的总尝试次数，超过后标记失败，等待人工重试。
_MAX_ATTEMPTS = int(os.getenv("DOWNLOAD_JOB_MAX_ATTEMPTS", "3"))


def _recover_stale_jobs(db) -> int:
    """把长时间没有心跳的 running 任务重新排队或判定失败。

    服务重启、线程阻塞、底层请求卡死都可能留下 running 残留。这里只处理
    updated_at 超过阈值的任务，避免误伤仍在正常下载的任务。
    """
    cutoff = shanghai_now() - timedelta(seconds=max(_STALE_SECONDS, 60))
    jobs = list(db.scalars(
        select(DownloadJob)
        .where(DownloadJob.status == "running", DownloadJob.updated_at < cutoff)
        .order_by(DownloadJob.id.asc())
        .limit(20)
    ).all())
    recovered = 0
    for job in jobs:
        if active_since(job.id) is not None:
            continue
        attempts = int(job.attempt_count or 0) + 1
        job.attempt_count = attempts
        if attempts >= _MAX_ATTEMPTS:
            job.status = "failed"
            job.error = f"下载任务长时间无进展，自动重试 {attempts} 次后停止，可手动重试"
            job.finished_at = shanghai_now()
        else:
            job.status = "pending"
            job.error = f"任务长时间无进展，已自动重新排队（{attempts}/{_MAX_ATTEMPTS}）"
            job.finished_at = None
        recovered += 1
    if recovered:
        db.commit()
        logger.warning(f"DownloadScheduler recovered {recovered} stale running job(s)")
    return recovered


_worker_lock = threading.Lock()
_worker_thread: threading.Thread | None = None


def _worker_alive() -> bool:
    thread = _worker_thread
    return bool(thread is not None and thread.is_alive())


def _run_worker(payloads: list[dict]) -> None:
    try:
        from backend.app.api.notes import _run_note_jobs

        _run_note_jobs(payloads)
    except Exception as exc:
        logger.error(f"DownloadScheduler worker failed: {exc}")


def drain_pending_background() -> None:
    global _worker_thread
    with _worker_lock:
        if _worker_alive():
            return
        db = SessionLocal()
        payloads: list[dict] = []
        try:
            _recover_stale_jobs(db)
            # _run_note_jobs 是同步串行执行的，一次领取一个即可，避免后续任务被误判为卡死。
            jobs = list(db.scalars(
                select(DownloadJob)
                .where(DownloadJob.status == "pending")
                .order_by(DownloadJob.id.asc())
                .limit(1)
            ).all())
            for j in jobs:
                j.status = "running"
                j.attempt_count = int(j.attempt_count or 0) + 1
                if j.attempt_count > 1:
                    j.error = f"自动重试中（{j.attempt_count}/{_MAX_ATTEMPTS}）"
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
            _worker_thread = threading.Thread(
                target=_run_worker,
                args=(payloads,),
                name="download-worker",
                daemon=True,
            )
            _worker_thread.start()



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
