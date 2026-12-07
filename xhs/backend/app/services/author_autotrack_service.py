"""名人堂作者自动追踪抓取服务。

每 5 分钟由 BackgroundScheduler 调用 check_due_authors()，对 auto_track=1
且距上次抓取超过 60 分钟的作者抓取主页第一页，将未入库、未忽略的新笔记入库。
"""
from __future__ import annotations

import threading
from datetime import timedelta
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import or_, select

from backend.app.api.platforms.xhs.pc import _cookies_to_string, get_xhs_pc_api_adapter_factory
from backend.app.api.platforms.xhs.crawl import (
    _normalize_search_item,
    _save_normalized_notes,
    _split_filtered_notes,
)
from backend.app.core.database import SessionLocal
from backend.app.core.security import decrypt_text
from backend.app.core.time import shanghai_now
from backend.app.models import AccountCookieVersion, PlatformAccount, TrackedUser

AUTO_PICKUP_INTERVAL = timedelta(hours=1)
MAX_EMPTY_PAGES_PER_RUN = 3


def _resolve_account(db, tracked: TrackedUser) -> Optional[PlatformAccount]:
    """绑定账号优先，失效则回退该用户名下第一个可用 PC 账号。"""
    if tracked.auto_track_account_id:
        account = db.get(PlatformAccount, tracked.auto_track_account_id)
        if account is not None and account.user_id == tracked.user_id and account.platform == "xhs":
            return account
    return db.scalars(
        select(PlatformAccount).where(
            PlatformAccount.user_id == tracked.user_id,
            PlatformAccount.platform == "xhs",
            PlatformAccount.sub_type == "pc",
            PlatformAccount.status != "deleted",
        ).order_by(PlatformAccount.id.asc())
    ).first()


def _account_cookies(db, account: PlatformAccount) -> str:
    cookie_version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if cookie_version is None:
        raise RuntimeError("账号无 Cookie")
    return _cookies_to_string(decrypt_text(cookie_version.encrypted_cookies))


def _pickup_author(db, tracked: TrackedUser) -> None:
    """抓取单个作者主页首页并入库（已完成过滤：已入库/已忽略）。"""
    author_id = (tracked.author_id or "").strip()
    if not author_id:
        tracked.last_auto_error = "缺少作者主页 ID（author_id），无法抓取"
        tracked.last_auto_pickup_at = shanghai_now()
        db.commit()
        return
    account = _resolve_account(db, tracked)
    if account is None:
        tracked.last_auto_error = "无可用抓取账号"
        tracked.last_auto_pickup_at = shanghai_now()
        db.commit()
        return

    user_url = f"https://www.xiaohongshu.com/user/profile/{author_id}"
    try:
        cookies = _account_cookies(db, account)
        adapter = get_xhs_pc_api_adapter_factory()(cookies)
        cursor = ""
        kept: list[dict] = []
        home_total: Optional[int] = None
        pages = 0
        while pages < MAX_EMPTY_PAGES_PER_RUN:
            success, message, raw_payload = adapter.get_user_notes_page(user_url, cursor=cursor)
            if not success or not isinstance(raw_payload, dict):
                raise RuntimeError(message or "主页抓取失败")
            pages += 1
            data = raw_payload.get("data") if isinstance(raw_payload.get("data"), dict) else {}
            normalized = [
                _normalize_search_item(item)
                for item in (data.get("notes") or [])
                if isinstance(item, dict)
            ]
            page_items, _, _ = _split_filtered_notes(db, tracked.user_id, normalized)
            kept.extend(page_items)
            if kept or not data.get("has_more") or not data.get("cursor"):
                break
            cursor = str(data.get("cursor") or "")

        try:
            home_total = adapter.get_user_total_notes(user_url)
        except Exception:
            home_total = None
        if kept:
            _save_normalized_notes(db, account, kept, source="autotrack")
        if home_total is not None:
            tracked.home_total = home_total
            tracked.home_total_at = shanghai_now()
        tracked.last_auto_error = ""
        tracked.last_auto_pickup_at = shanghai_now()
        db.commit()
        if kept:
            logger.info(
                f"autotrack: author={tracked.author_name} user={tracked.user_id} saved={len(kept)}"
            )
    except Exception as exc:
        db.rollback()
        tracked.last_auto_error = str(exc)[:300]
        tracked.last_auto_pickup_at = shanghai_now()
        db.commit()
        logger.warning(f"autotrack failed: author={tracked.author_name} err={exc}")


def check_due_authors() -> int:
    """扫描到期追踪作者并执行，返回处理数量。"""
    db = SessionLocal()
    try:
        threshold = shanghai_now() - AUTO_PICKUP_INTERVAL
        due = db.scalars(
            select(TrackedUser).where(
                TrackedUser.platform == "xhs",
                TrackedUser.auto_track == 1,
                or_(
                    TrackedUser.last_auto_pickup_at.is_(None),
                    TrackedUser.last_auto_pickup_at <= threshold,
                ),
            )
        ).all()
        for tracked in due:
            _pickup_author(db, tracked)
        return len(due)
    finally:
        db.close()


def start_author_autotrack_scheduler(interval_seconds: int = 300) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(check_due_authors, "interval", seconds=interval_seconds, id="author_autotrack")
    scheduler.start()
    logger.info(f"author autotrack scheduler started (every {interval_seconds}s)")
    return scheduler


def shutdown_author_autotrack_scheduler(scheduler: Optional[BackgroundScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
