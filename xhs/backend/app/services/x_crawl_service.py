from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from typing import Any, Optional

from fastapi import HTTPException, status as http_status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.core.security import decrypt_text
from backend.app.core.time import shanghai_now
from backend.app.services import crawl_guard
from backend.app.services.note_filter import existing_note_ids, split_new_pairs
from backend.app.models import AccountCookieVersion, PlatformAccount, User, XCrawlItem, XCrawlJob, XSetting
from backend.app.platforms.x.adapter import (
    XAdapterError,
    XApiAdapter,
    canonical_work_url,
    parse_screen_name,
    parse_tweet_id,
)
from backend.app.platforms.x.ingest import upsert_works
from backend.app.platforms.x.normalize import normalize_x_work

logger = logging.getLogger(__name__)

# 并发上限：同一账号的请求仍由 crawl_guard 串行节流，不同任务可并行推进，避免队头阻塞。
_CONCURRENCY = max(1, int(os.getenv("X_CRAWL_CONCURRENCY", "3")))
_STALE_SECONDS = max(120, int(os.getenv("X_CRAWL_STALE_SECONDS", "600")))
_SEMAPHORE = threading.Semaphore(_CONCURRENCY)
_CANCEL_LOCK = threading.Lock()
_CANCEL_REQUESTED: set[int] = set()
_STATE_LOCK = threading.Lock()
_RUN_TOKENS: dict[int, str] = {}
_RUN_PROGRESS: dict[int, float] = {}

# 预览 / 整号解析：CDN 会 524，必须后台执行后由前端轮询。
_PREVIEW_TASKS: dict[str, dict[str, Any]] = {}
_RESOLVE_TASKS: dict[str, dict[str, Any]] = {}
_TASK_LOCK = threading.Lock()
_TASK_TTL_SECONDS = 3600


def _prune_tasks(store: dict[str, dict[str, Any]]) -> None:
    now = time.time()
    expired = [key for key, value in store.items() if now - float(value.get("created_at") or 0) > _TASK_TTL_SECONDS]
    for key in expired:
        store.pop(key, None)


def _task_snapshot(store: dict[str, dict[str, Any]], task_id: str, user_id: int) -> dict[str, Any]:
    with _TASK_LOCK:
        task = store.get(task_id)
        if task is None or int(task.get("user_id") or 0) != user_id:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在或已过期")
        return {
            "task_id": task_id,
            "status": str(task.get("status") or "running"),
            "result": task.get("result"),
            "error": str(task.get("error") or ""),
        }


def start_preview_task(current_user_id: int, account_id: int, username: str) -> str:
    task_id = uuid.uuid4().hex
    with _TASK_LOCK:
        _prune_tasks(_PREVIEW_TASKS)
        _PREVIEW_TASKS[task_id] = {
            "task_id": task_id,
            "user_id": current_user_id,
            "status": "running",
            "created_at": time.time(),
            "result": None,
            "error": "",
        }
    threading.Thread(
        target=_run_preview_task,
        args=(task_id, current_user_id, account_id, username),
        name=f"x-preview-{task_id[:8]}",
        daemon=True,
    ).start()
    return task_id


def get_preview_task(task_id: str, user_id: int) -> dict[str, Any]:
    return _task_snapshot(_PREVIEW_TASKS, task_id, user_id)


def _run_preview_task(task_id: str, user_id: int, account_id: int, username: str) -> None:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="用户不存在")
        result = preview_profile(db, user, account_id, username)
        covers = [str(item.get("cover_url") or "") for item in (result.get("items") or [])]
        if covers:
            try:
                from backend.app.api.notes import warm_thumbs

                warm_thumbs(covers, None, "x")
            except Exception as exc:
                logger.warning("x preview warm thumbs skipped: %s", exc)
        with _TASK_LOCK:
            if task_id in _PREVIEW_TASKS:
                _PREVIEW_TASKS[task_id].update(status="done", result=result, error="")
    except HTTPException as exc:
        with _TASK_LOCK:
            if task_id in _PREVIEW_TASKS:
                _PREVIEW_TASKS[task_id].update(status="failed", error=str(exc.detail or exc))
    except Exception as exc:
        logger.exception("x preview task %s failed", task_id)
        with _TASK_LOCK:
            if task_id in _PREVIEW_TASKS:
                _PREVIEW_TASKS[task_id].update(status="failed", error=f"获取作品列表失败: {exc}")
    finally:
        db.close()


def start_crawl_resolve_task(current_user_id: int, account_id: int, username: str) -> str:
    task_id = uuid.uuid4().hex
    with _TASK_LOCK:
        _prune_tasks(_RESOLVE_TASKS)
        _RESOLVE_TASKS[task_id] = {
            "task_id": task_id,
            "user_id": current_user_id,
            "status": "running",
            "created_at": time.time(),
            "result": None,
            "error": "",
        }
    threading.Thread(
        target=_run_crawl_resolve_task,
        args=(task_id, current_user_id, account_id, username),
        name=f"x-resolve-{task_id[:8]}",
        daemon=True,
    ).start()
    return task_id


def get_crawl_resolve_task(task_id: str, user_id: int) -> dict[str, Any]:
    return _task_snapshot(_RESOLVE_TASKS, task_id, user_id)


def _run_crawl_resolve_task(task_id: str, user_id: int, account_id: int, username: str) -> None:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="用户不存在")
        job = create_job(db, user, account_id=account_id, username=username, urls=[])
        with _TASK_LOCK:
            if task_id in _RESOLVE_TASKS:
                _RESOLVE_TASKS[task_id].update(status="done", result=job, error="")
    except HTTPException as exc:
        with _TASK_LOCK:
            if task_id in _RESOLVE_TASKS:
                _RESOLVE_TASKS[task_id].update(status="failed", error=str(exc.detail or exc))
    except Exception as exc:
        logger.exception("x crawl resolve task %s failed", task_id)
        with _TASK_LOCK:
            if task_id in _RESOLVE_TASKS:
                _RESOLVE_TASKS[task_id].update(status="failed", error=f"创建采集任务失败: {exc}")
    finally:
        db.close()


def get_setting(db: Session, create: bool = True) -> Optional[XSetting]:
    row = db.scalars(select(XSetting).order_by(XSetting.id.asc())).first()
    if row is None and create:
        row = XSetting(proxy="")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def serialize_setting(row: Optional[XSetting]) -> dict[str, Any]:
    return {
        "proxy": (row.proxy if row else "") or "",
        "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
    }


def save_setting(db: Session, proxy: str) -> XSetting:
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


def owned_x_account(db: Session, current_user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != current_user.id or account.platform != "x":
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="账号不存在")
    return account


def _adapter_for(db: Session, account: PlatformAccount) -> tuple[XApiAdapter, str]:
    cookie_str = load_account_cookie(db, account)
    setting = get_setting(db, create=False)
    proxy = setting.proxy if setting else ""
    return XApiAdapter(cookie_str, proxy=proxy), cookie_str


def preview_profile(db: Session, current_user: User, account_id: int, username: str) -> dict[str, Any]:
    account = owned_x_account(db, current_user, account_id)
    adapter, _ = _adapter_for(db, account)
    name = parse_screen_name(username)
    if not name:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="请输入 X 用户名或主页链接")
    try:
        rows = adapter.get_user_posts(name)
    except XAdapterError as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"获取作品列表失败: {exc}") from exc
    existing = existing_note_ids(
        db,
        current_user.id,
        "x",
        (str(row.get("work_id") or "") for row in rows),
    )
    new_rows = [row for row in rows if str(row.get("work_id") or "") not in existing]
    duplicates = len(rows) - len(new_rows)

    items = []
    for row in new_rows:
        text = str(row.get("title") or "").strip()
        images = [str(url) for url in (row.get("image_urls") or []) if url]
        videos = [str(url) for url in (row.get("video_urls") or []) if url]
        items.append(
            {
                "work_id": str(row.get("work_id") or ""),
                "url": str(row.get("work_url") or ""),
                "title": text.splitlines()[0][:160] if text else "",
                "text": text[:600],
                "work_type": str(row.get("work_type") or ""),
                "create_time": str(row.get("create_time") or ""),
                "cover_url": images[0] if images else "",
                "image_urls": images[:4],
                "video_urls": videos[:1],
                "like_count": int(row.get("like_count") or 0),
                "reply_count": int(row.get("reply_count") or 0),
                "retweet_count": int(row.get("retweet_count") or 0),
            }
        )
    return {
        "username": name,
        "user_id": str(rows[0].get("user_id") or "") if rows else "",
        "total": len(items),
        "duplicates": duplicates,
        "urls": [item["url"] for item in items if item["url"]],
        "items": items,
    }


def _serialize_job(job: XCrawlJob, *, items: list[XCrawlItem] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": job.id,
        "account_id": job.account_id,
        "display_platform": "x",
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
    total = int(
        db.scalar(select(func.count()).select_from(XCrawlJob).where(XCrawlJob.user_id == current_user.id)) or 0
    )
    rows = db.scalars(
        select(XCrawlJob)
        .where(XCrawlJob.user_id == current_user.id)
        .order_by(XCrawlJob.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    by_job: dict[int, list] = {}
    if rows:
        for item in db.scalars(
            select(XCrawlItem).where(XCrawlItem.job_id.in_([row.id for row in rows])).order_by(XCrawlItem.id.asc())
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
    job = db.get(XCrawlJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    items = db.scalars(
        select(XCrawlItem).where(XCrawlItem.job_id == job.id).order_by(XCrawlItem.id.asc())
    ).all()
    return _serialize_job(job, items=list(items))


def _normalize_urls(urls: list[str]) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in urls:
        text = str(raw or "").strip()
        if not text:
            continue
        tweet_id = parse_tweet_id(text)
        if not tweet_id or tweet_id in seen:
            continue
        seen.add(tweet_id)
        url = text if "/status/" in text else canonical_work_url("", tweet_id)
        result.append((tweet_id, url))
    return result


def create_job(
    db: Session,
    current_user: User,
    *,
    account_id: int,
    username: str = "",
    urls: Optional[list[str]] = None,
) -> dict[str, Any]:
    account = owned_x_account(db, current_user, account_id)
    adapter, _ = _adapter_for(db, account)
    name = parse_screen_name(username)
    target_urls: list[str] = []

    if urls:
        target_urls = [str(url) for url in urls if str(url or "").strip()]
    else:
        if not name:
            raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="请输入 X 用户名或主页链接")
        try:
            rows = adapter.get_user_posts(name)
            target_urls = [str(row.get("work_url") or "") for row in rows]
        except XAdapterError as exc:
            raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"获取作品列表失败: {exc}") from exc

    normalized = _normalize_urls(target_urls)
    if not normalized:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="没有可采集的作品")

    normalized, filtered = split_new_pairs(db, current_user.id, "x", normalized)
    if not normalized:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"没有需要采集的新作品：{filtered} 条均已采集过",
        )

    limit = crawl_guard.max_batch_items()
    chunks = [normalized[index : index + limit] for index in range(0, len(normalized), limit)]
    base_name = name or account.nickname or ""
    jobs: list[XCrawlJob] = []
    for batch_index, chunk in enumerate(chunks, start=1):
        job = XCrawlJob(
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
        for tweet_id, url in chunk:
            db.add(
                XCrawlItem(
                    job_id=job.id,
                    shortcode=tweet_id,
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
        target=_worker, args=(job_id, token), name=f"x-crawl-{job_id}", daemon=True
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
    job = db.get(XCrawlJob, job_id)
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
    job = db.get(XCrawlJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if job.status in ("pending", "running") and not force:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="任务仍在运行，可先取消，或使用“强制重试”",
        )
    if force:
        with _CANCEL_LOCK:
            _CANCEL_REQUESTED.add(job.id)
        _invalidate(job.id)
        job = db.get(XCrawlJob, job_id)
        if job is None:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="任务不存在")
    retry_statuses = ["failed", "pending"]
    if force or job.status not in ("pending", "running"):
        # watchdog 标 failed 后，进行中的 item 可能仍停在 running，需一并重置
        retry_statuses.append("running")
    retryable = db.scalars(
        select(XCrawlItem).where(
            XCrawlItem.job_id == job.id, XCrawlItem.status.in_(retry_statuses)
        )
    ).all()
    if not retryable:
        return _serialize_job(job)
    for item in retryable:
        item.status = "pending"
        item.error = None
    counts = dict(
        db.execute(
            select(XCrawlItem.status, func.count())
            .where(XCrawlItem.job_id == job.id)
            .group_by(XCrawlItem.status)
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
        job = db.get(XCrawlJob, job_id)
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
                select(XCrawlItem).where(XCrawlItem.job_id == job.id).order_by(XCrawlItem.id.asc())
            ).all()
        ]
        auto_note_ids: set[int] = set()
        for item_id in item_ids:
            if not _token_valid(job_id, token):
                return
            _touch(job_id, token)
            db.expire_all()
            job = db.get(XCrawlJob, job_id)
            item = db.get(XCrawlItem, item_id)
            if job is None or item is None:
                return
            if job.status == "cancelled" or _is_cancel_requested(job_id):
                _finish(db, job, "cancelled", job.error or "cancelled_by_user")
                return
            if item.status in ("success", "skipped"):
                continue
            try:
                data = adapter.get_work_info(item.url)
                row = normalize_x_work(data, item.url)
                result = upsert_works(db, job.user_id, account, [row], source="x_crawl")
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
                job = db.get(XCrawlJob, job_id)
                item = db.get(XCrawlItem, item_id)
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
        job = db.get(XCrawlJob, job_id)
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
        logger.exception("x crawl job %s failed", job_id)
        try:
            job = db.get(XCrawlJob, job_id)
            if job is not None and job.status not in ("cancelled",):
                _finish(db, job, "failed", str(exc)[:1000])
        except Exception:
            pass
    finally:
        with _CANCEL_LOCK:
            _CANCEL_REQUESTED.discard(job_id)
        _release(job_id, token)
        db.close()


def _finish(db: Session, job: XCrawlJob, status: str, error: Optional[str]) -> None:
    job.status = status
    job.error = error
    job.finished_at = shanghai_now()
    db.commit()


def recover_stale_jobs() -> int:
    """终止长时间无进展或进程重启后遗留的任务，使其可以手动重试。"""
    now_mono = time.monotonic()
    recovered = 0
    db = SessionLocal()
    try:
        jobs = db.scalars(
            select(XCrawlJob).where(XCrawlJob.status.in_(["pending", "running"]))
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
            logger.warning("x crawl watchdog recovered %s stale job(s)", recovered)
    except Exception:
        db.rollback()
        logger.exception("x crawl watchdog failed")
    finally:
        db.close()
    return recovered


def start_x_job_watchdog(interval_seconds: int = 60) -> threading.Event:
    stop = threading.Event()

    def _loop() -> None:
        while not stop.is_set():
            try:
                recover_stale_jobs()
            except Exception:
                logger.exception("x crawl watchdog loop error")
            stop.wait(interval_seconds)

    threading.Thread(target=_loop, name="x-crawl-watchdog", daemon=True).start()
    logger.info("X crawl watchdog started")
    return stop


def shutdown_x_job_watchdog(stop: threading.Event | None) -> None:
    if stop is not None:
        stop.set()
