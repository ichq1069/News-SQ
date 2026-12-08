from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import HTTPException, status as http_status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.core.security import decrypt_text
from backend.app.core.time import shanghai_now
from backend.app.services import crawl_guard
from backend.app.services.note_filter import split_new_pairs
from backend.app.models import AccountCookieVersion, InsCrawlItem, InsCrawlJob, InsSetting, PlatformAccount, User
from backend.app.platforms.ins.adapter import (
    InsAdapterError,
    InsApiAdapter,
    canonical_work_url,
    parse_shortcode,
    parse_username,
)
from backend.app.platforms.ins.ingest import upsert_works
from backend.app.platforms.ins.normalize import normalize_ins_work

logger = logging.getLogger(__name__)

_CONCURRENCY = max(1, int(os.getenv("INS_CRAWL_CONCURRENCY", "3")))
_STALE_SECONDS = max(120, int(os.getenv("INS_CRAWL_STALE_SECONDS", "600")))
_SEMAPHORE = threading.Semaphore(_CONCURRENCY)
_CANCEL_LOCK = threading.Lock()
_CANCEL_REQUESTED: set[int] = set()
_STATE_LOCK = threading.Lock()
_RUN_TOKENS: dict[int, str] = {}
_RUN_PROGRESS: dict[int, float] = {}


def get_setting(db: Session, create: bool = True) -> Optional[InsSetting]:
    row = db.scalars(select(InsSetting).order_by(InsSetting.id.asc())).first()
    if row is None and create:
        row = InsSetting(proxy="")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def serialize_setting(row: Optional[InsSetting]) -> dict[str, Any]:
    return {
        "proxy": (row.proxy if row else "") or "",
        "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
    }


def save_setting(db: Session, proxy: str) -> InsSetting:
    row = get_setting(db, create=True)
    assert row is not None
    row.proxy = (proxy or "").strip()
    db.commit()
    db.refresh(row)
    return row


def load_account_cookie(db: Session, account: PlatformAccount) -> str:
    version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if version is None:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="账号尚未导入 Cookie")
    try:
        return decrypt_text(version.encrypted_cookies)
    except Exception as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="账号 Cookie 已损坏") from exc


def owned_ins_account(db: Session, current_user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != current_user.id or account.platform != "ins":
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="账号不存在")
    return account


def _adapter_for(db: Session, account: PlatformAccount) -> tuple[InsApiAdapter, str]:
    cookie_str = load_account_cookie(db, account)
    setting = get_setting(db, create=False)
    proxy = setting.proxy if setting else ""
    return InsApiAdapter(cookie_str, proxy=proxy), cookie_str


def preview_profile(db: Session, current_user: User, account_id: int, username: str) -> dict[str, Any]:
    account = owned_ins_account(db, current_user, account_id)
    adapter, _ = _adapter_for(db, account)
    name = parse_username(username)
    if not name:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="请输入 Instagram 用户名或主页链接")
    try:
        info = adapter.get_info(name)
        urls = adapter.get_all_work_urls(info.get("user_id", ""), info.get("HomeDocID", ""))
    except InsAdapterError as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"获取作品列表失败: {exc}") from exc
    pairs, duplicates = split_new_pairs(db, current_user.id, "ins", _normalize_urls(urls))
    fresh_urls = [url for _, url in pairs]
    return {
        "username": info.get("user_name") or name,
        "user_id": str(info.get("user_id") or ""),
        "total": len(fresh_urls),
        "duplicates": duplicates,
        "urls": fresh_urls,
    }


def _serialize_job(job: InsCrawlJob, *, items: list[InsCrawlItem] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": job.id,
        "account_id": job.account_id,
        "display_platform": "ins",
        "note_db_id": next((item.note_id for item in (items or []) if item.note_id), None),
        "username": job.username,
        "status": job.status,
        "total": job.total,
        "succeeded": job.succeeded,
        "failed": job.failed,
        "skipped": job.skipped,
        "error": job.error or "",
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }
    if items is not None:
        payload["items"] = [
            {
                "id": item.id,
                "shortcode": item.shortcode,
                "url": item.url,
                "status": item.status,
                "note_id": item.note_id,
                "error": item.error or "",
            }
            for item in items
        ]
    return payload


def list_jobs(db: Session, current_user: User, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    from sqlalchemy import func

    base = select(InsCrawlJob).where(InsCrawlJob.user_id == current_user.id)
    total = int(db.scalar(select(func.count()).select_from(InsCrawlJob).where(InsCrawlJob.user_id == current_user.id)) or 0)
    rows = db.scalars(
        base.order_by(InsCrawlJob.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    by_job: dict[int, list] = {}
    if rows:
        for item in db.scalars(
            select(InsCrawlItem).where(InsCrawlItem.job_id.in_([row.id for row in rows])).order_by(InsCrawlItem.id.asc())
        ).all():
            by_job.setdefault(item.job_id, []).append(item)
    from backend.app.services.note_media import attach_note_media

    items = [_serialize_job(row, items=by_job.get(row.id, [])) for row in rows]
    attach_note_media(db, items)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
    }


def get_job_detail(db: Session, current_user: User, job_id: int) -> dict[str, Any]:
    job = db.get(InsCrawlJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    items = db.scalars(
        select(InsCrawlItem).where(InsCrawlItem.job_id == job.id).order_by(InsCrawlItem.id.asc())
    ).all()
    return _serialize_job(job, items=list(items))


def _normalize_urls(urls: list[str]) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in urls:
        text = str(raw or "").strip()
        if not text:
            continue
        shortcode = parse_shortcode(text)
        if not shortcode or shortcode in seen:
            continue
        seen.add(shortcode)
        result.append((shortcode, canonical_work_url(shortcode)))
    return result


def create_job(
    db: Session,
    current_user: User,
    *,
    account_id: int,
    username: str = "",
    urls: Optional[list[str]] = None,
) -> dict[str, Any]:
    account = owned_ins_account(db, current_user, account_id)
    adapter, _ = _adapter_for(db, account)
    name = parse_username(username)
    target_urls: list[str] = []

    if urls:
        target_urls = [str(url) for url in urls if str(url or "").strip()]
    else:
        if not name:
            raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="请输入 Instagram 用户名或主页链接")
        try:
            info = adapter.get_info(name)
            target_urls = adapter.get_all_work_urls(info.get("user_id", ""), info.get("HomeDocID", ""))
        except InsAdapterError as exc:
            raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"获取作品列表失败: {exc}") from exc

    normalized = _normalize_urls(target_urls)
    if not normalized:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="没有可采集的作品")

    normalized, filtered = split_new_pairs(db, current_user.id, "ins", normalized)
    if not normalized:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"没有需要采集的新作品：{filtered} 条均已采集过",
        )

    limit = crawl_guard.max_batch_items()
    chunks = [normalized[index : index + limit] for index in range(0, len(normalized), limit)]
    base_name = name or account.nickname or ""
    jobs: list[InsCrawlJob] = []
    for batch_index, chunk in enumerate(chunks, start=1):
        job = InsCrawlJob(
            user_id=current_user.id,
            account_id=account.id,
            username=(
                f"{base_name}（{batch_index}/{len(chunks)}）"
                if len(chunks) > 1
                else base_name
            ),
            status="pending",
            total=len(chunk),
            succeeded=0,
            failed=0,
            skipped=0,
            created_at=shanghai_now(),
        )
        db.add(job)
        db.flush()
        for shortcode, url in chunk:
            db.add(
                InsCrawlItem(
                    job_id=job.id,
                    shortcode=shortcode,
                    url=url,
                    status="pending",
                    created_at=shanghai_now(),
                )
            )
        jobs.append(job)
    db.commit()
    for job in jobs:
        db.refresh(job)
    for job in jobs:
        _start_worker(job.id)
    payload = _serialize_job(jobs[0])
    if filtered:
        payload["filtered"] = filtered
    if len(jobs) > 1:
        payload["batch_count"] = len(jobs)
        payload["batch_jobs"] = [
            {"id": job.id, "total": job.total, "username": job.username} for job in jobs
        ]
    return payload


def _start_worker(job_id: int) -> None:
    token = uuid.uuid4().hex
    with _STATE_LOCK:
        _RUN_TOKENS[job_id] = token
        _RUN_PROGRESS[job_id] = time.monotonic()
    threading.Thread(
        target=_worker, args=(job_id, token), name=f"ins-crawl-{job_id}", daemon=True
    ).start()


def _token_valid(job_id: int, token: str) -> bool:
    with _STATE_LOCK:
        return _RUN_TOKENS.get(job_id) == token


def _touch(job_id: int, token: str) -> None:
    with _STATE_LOCK:
        if _RUN_TOKENS.get(job_id) == token:
            _RUN_PROGRESS[job_id] = time.monotonic()


def _release(job_id: int, token: str) -> None:
    with _STATE_LOCK:
        if _RUN_TOKENS.get(job_id) == token:
            _RUN_TOKENS.pop(job_id, None)
            _RUN_PROGRESS.pop(job_id, None)


def _invalidate(job_id: int) -> None:
    with _STATE_LOCK:
        _RUN_TOKENS.pop(job_id, None)
        _RUN_PROGRESS.pop(job_id, None)


def _is_cancel_requested(job_id: int) -> bool:
    with _CANCEL_LOCK:
        return job_id in _CANCEL_REQUESTED


def cancel_job(db: Session, current_user: User, job_id: int) -> dict[str, Any]:
    job = db.get(InsCrawlJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if job.status in ("completed", "partial", "failed", "cancelled"):
        return _serialize_job(job)
    with _CANCEL_LOCK:
        _CANCEL_REQUESTED.add(job_id)
    job.status = "cancelled"
    job.error = job.error or "cancelled_by_user"
    job.finished_at = shanghai_now()
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


def retry_failed(
    db: Session, current_user: User, job_id: int, force: bool = False
) -> dict[str, Any]:
    job = db.get(InsCrawlJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if job.status in ("pending", "running") and not force:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="任务仍在运行，可先取消，或使用“强制重试”",
        )
    if force:
        _invalidate(job.id)
        job = db.get(InsCrawlJob, job_id)
        if job is None:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    retry_statuses = ["failed", "pending"]
    if force or job.status not in ("pending", "running"):
        # watchdog 标 failed 后，进行中的 item 可能仍停在 running，需一并重置
        retry_statuses.append("running")
    retryable = db.scalars(
        select(InsCrawlItem).where(
            InsCrawlItem.job_id == job.id, InsCrawlItem.status.in_(retry_statuses)
        )
    ).all()
    if not retryable:
        return _serialize_job(job)
    for item in retryable:
        item.status = "pending"
        item.error = None
    counts = dict(
        db.execute(
            select(InsCrawlItem.status, func.count())
            .where(InsCrawlItem.job_id == job.id)
            .group_by(InsCrawlItem.status)
        ).all()
    )
    job.succeeded = int(counts.get("success", 0) or 0)
    job.skipped = int(counts.get("skipped", 0) or 0)
    job.failed = 0
    job.status = "pending"
    job.error = None
    job.started_at = None
    job.finished_at = None
    db.commit()
    db.refresh(job)
    with _CANCEL_LOCK:
        _CANCEL_REQUESTED.discard(job.id)
    _start_worker(job.id)
    return _serialize_job(job)


def _worker(job_id: int, token: str) -> None:
    with _SEMAPHORE:
        _run_job(job_id, token)


def _run_job(job_id: int, token: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(InsCrawlJob, job_id)
        if job is None:
            return
        if job.status in ("cancelled", "completed", "partial", "failed"):
            return
        with _CANCEL_LOCK:
            _CANCEL_REQUESTED.discard(job_id)
        job.status = "running"
        job.started_at = shanghai_now()
        db.commit()

        account = db.get(PlatformAccount, job.account_id)
        if account is None:
            _finish(db, job, "failed", "账号不存在")
            return
        try:
            adapter, _ = _adapter_for(db, account)
        except HTTPException as exc:
            _finish(db, job, "failed", str(exc.detail))
            return

        item_ids = [
            row.id
            for row in db.scalars(
                select(InsCrawlItem).where(InsCrawlItem.job_id == job.id).order_by(InsCrawlItem.id.asc())
            ).all()
        ]
        auto_note_ids: set[int] = set()
        for item_id in item_ids:
            if not _token_valid(job_id, token):
                return
            _touch(job_id, token)
            db.expire_all()
            job = db.get(InsCrawlJob, job_id)
            item = db.get(InsCrawlItem, item_id)
            if job is None or item is None:
                return
            if job.status == "cancelled" or _is_cancel_requested(job_id):
                _finish(db, job, "cancelled", job.error or "cancelled_by_user")
                return
            if item.status in ("success", "skipped"):
                continue
            try:
                data = adapter.get_work_info(item.url)
                row = normalize_ins_work(data, item.url)
                result = upsert_works(db, job.user_id, account, [row], source="ins_crawl")
                if result["created"]:
                    item.status = "success"
                    item.note_id = result["note_ids"][0] if result["note_ids"] else None
                    if item.note_id:
                        auto_note_ids.add(int(item.note_id))
                    job.succeeded += 1
                else:
                    item.status = "skipped"
                    job.skipped += 1
                item.error = None
            except Exception as exc:
                db.rollback()
                job = db.get(InsCrawlJob, job_id)
                item = db.get(InsCrawlItem, item_id)
                if job is None or item is None:
                    return
                item.status = "failed"
                item.error = str(exc)[:1000]
                job.failed += 1
                text = str(exc)
                if crawl_guard.is_blocked(text) or crawl_guard.is_rate_limited(text):
                    db.commit()
                    _finish(db, job, "failed", f"触发平台风控或限流，已自动停止：{text[:300]}")
                    return
            db.commit()
            _touch(job_id, token)

        if auto_note_ids:
            try:
                from backend.app.services.telegram_sync import maybe_auto_sync

                maybe_auto_sync(job.user_id, note_ids=sorted(auto_note_ids))
            except Exception as exc:
                logger.warning("telegram auto sync after crawl skipped: %s", exc)
            try:
                from backend.app.services.yike_sync import maybe_auto_sync as yike_auto_sync

                yike_auto_sync(job.user_id, note_ids=sorted(auto_note_ids))
            except Exception as exc:
                logger.warning("yike auto sync after crawl skipped: %s", exc)

        if not _token_valid(job_id, token):
            return
        job = db.get(InsCrawlJob, job_id)
        if job is None:
            return
        if job.status == "cancelled" or _is_cancel_requested(job_id):
            _finish(db, job, "cancelled", job.error or "cancelled_by_user")
        elif job.failed == 0:
            _finish(db, job, "completed", None)
        elif job.succeeded + job.skipped > 0:
            _finish(db, job, "partial", f"{job.failed} 条作品采集失败")
        else:
            _finish(db, job, "failed", f"{job.failed} 条作品采集失败")
    except Exception as exc:
        logger.exception("ins crawl job %s failed", job_id)
        try:
            job = db.get(InsCrawlJob, job_id)
            if job is not None and job.status not in ("cancelled",):
                _finish(db, job, "failed", str(exc)[:1000])
        except Exception:
            pass
    finally:
        with _CANCEL_LOCK:
            _CANCEL_REQUESTED.discard(job_id)
        _release(job_id, token)
        db.close()


def _finish(db: Session, job: InsCrawlJob, status: str, error: Optional[str]) -> None:
    job.status = status
    job.error = error
    job.finished_at = shanghai_now()
    db.commit()


def recover_stale_jobs() -> int:
    now_mono = time.monotonic()
    recovered = 0
    db = SessionLocal()
    try:
        jobs = db.scalars(
            select(InsCrawlJob).where(InsCrawlJob.status.in_(["pending", "running"]))
        ).all()
        for job in jobs:
            with _STATE_LOCK:
                token = _RUN_TOKENS.get(job.id)
                last = _RUN_PROGRESS.get(job.id)
            if token is None:
                if job.status == "pending":
                    _start_worker(job.id)
                    continue
                base = job.started_at or job.created_at
                if base is None or (shanghai_now() - base).total_seconds() <= _STALE_SECONDS:
                    continue
                job.status = "failed"
                job.error = "任务已中断（服务重启或线程退出），可重试"
            elif last is not None and now_mono - last > _STALE_SECONDS:
                _invalidate(job.id)
                job.status = "failed"
                job.error = f"超过 {_STALE_SECONDS} 秒无进展，已自动终止，可重试"
            else:
                continue
            job.finished_at = shanghai_now()
            recovered += 1
        if recovered:
            db.commit()
            logger.warning("ins crawl watchdog recovered %s stale job(s)", recovered)
    except Exception:
        db.rollback()
        logger.exception("ins crawl watchdog failed")
    finally:
        db.close()
    return recovered


def start_ins_job_watchdog(interval_seconds: int = 60) -> threading.Event:
    stop = threading.Event()

    def _loop() -> None:
        while not stop.is_set():
            try:
                recover_stale_jobs()
            except Exception:
                logger.exception("ins crawl watchdog loop error")
            stop.wait(interval_seconds)

    threading.Thread(target=_loop, name="ins-crawl-watchdog", daemon=True).start()
    logger.info("INS crawl watchdog started")
    return stop


def shutdown_ins_job_watchdog(stop: threading.Event | None) -> None:
    if stop is not None:
        stop.set()
