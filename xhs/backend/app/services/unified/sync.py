from __future__ import annotations

from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.models import (
    UnifiedUser,
    UnifiedUserLink,
    WechatMiniUser,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.unified import links

SYNC_INTERVAL_MINUTES = 10
SYNC_LIMIT = 1000


def _unionid_map(db: Session) -> dict[tuple[int, str], str]:
    """公众号 OpenID 补 UnionID 的映射，来自既有绑定表。"""
    rows = db.scalars(select(WechatUnionidBinding)).all()
    return {
        (int(row.account_id or 0), row.openid_hash): row.unionid_hash
        for row in rows
        if row.unionid_hash
    }


def _counts(db: Session) -> tuple[int, int]:
    users = db.scalar(select(func.count()).select_from(UnifiedUser)) or 0
    link_count = db.scalar(select(func.count()).select_from(UnifiedUserLink)) or 0
    return int(users), int(link_count)


def _sync_subscriber(
    db: Session,
    subscriber: WechatSubscriber,
    unionid_map: dict[tuple[int, str], str],
) -> None:
    unionid_hash = subscriber.unionid_hash or ""
    source = links.SOURCE_MINI if subscriber.channel == "mini" else links.SOURCE_OFFICIAL
    account_id = 0 if source == links.SOURCE_MINI else int(subscriber.account_id or 0)
    if not unionid_hash and source == links.SOURCE_OFFICIAL:
        unionid_hash = unionid_map.get((account_id, subscriber.openid_hash), "")
    links.ensure_identity(
        db,
        source=source,
        account_id=account_id,
        openid_hash=subscriber.openid_hash,
        unionid_hash=unionid_hash,
        username=subscriber.nickname or "",
        meta={"account_id": account_id, "openid_masked": links.mask_identity(subscriber.openid_hash)},
        last_seen_at=subscriber.last_seen_at,
        commit=True,
    )


def _sync_mini_user(db: Session, mini_user: WechatMiniUser) -> None:
    links.ensure_mini_user_identity(db, mini_user, commit=True)


def _load_rows(db: Session, limit: int) -> tuple[list[WechatSubscriber], list[WechatMiniUser]]:
    subscribers_stmt = select(WechatSubscriber).order_by(
        WechatSubscriber.last_seen_at.desc(), WechatSubscriber.id.desc()
    )
    mini_stmt = select(WechatMiniUser).order_by(
        WechatMiniUser.last_login_at.desc(), WechatMiniUser.id.desc()
    )
    if limit and limit > 0:
        subscribers_stmt = subscribers_stmt.limit(limit)
    subscribers = list(db.scalars(subscribers_stmt).all())
    # 小程序登录也会写入 wechat_subscribers，因此优先同步订阅者；剩余额度再兜底 mini_users。
    remaining = limit - len(subscribers) if limit and limit > 0 else 0
    if limit and limit > 0:
        if remaining <= 0:
            return subscribers, []
        mini_stmt = mini_stmt.limit(remaining)
    return subscribers, list(db.scalars(mini_stmt).all())


def sync_audience(db: Optional[Session] = None, limit: int = SYNC_LIMIT) -> dict:
    """全量/增量同步微信观众身份；limit<=0 表示全量，重复执行幂等。"""
    own_session = db is None
    session = db or SessionLocal()
    try:
        unionid_map = _unionid_map(session)
        subscribers, mini_users = _load_rows(session, limit)
        errors = 0
        for subscriber in subscribers:
            try:
                _sync_subscriber(session, subscriber, unionid_map)
            except Exception as exc:  # pragma: no cover - 兜底日志
                session.rollback()
                errors += 1
                logger.warning(f"unified sync subscriber {subscriber.id} failed: {exc}")
        for mini_user in mini_users:
            try:
                _sync_mini_user(session, mini_user)
            except Exception as exc:  # pragma: no cover - 兜底日志
                session.rollback()
                errors += 1
                logger.warning(f"unified sync mini_user {mini_user.id} failed: {exc}")
        users, link_count = _counts(session)
        return {
            "subscribers": len(subscribers),
            "mini_users": len(mini_users),
            "users": users,
            "links": link_count,
            "errors": errors,
            "limit": limit,
        }
    finally:
        if own_session:
            session.close()


def backfill_audience(db: Optional[Session] = None) -> dict:
    """首次上线手动执行的全量回填。"""
    return sync_audience(db, limit=0)


def sync_unionid(db: Optional[Session] = None, unionid_hash: str = "") -> dict:
    """绑定码拿到 UnionID 后立即把同 UnionID 的身份归并，避免等待定时任务。"""
    if not unionid_hash:
        return {"unionid_bound": 0, "identified": 0}
    own_session = db is None
    session = db or SessionLocal()
    try:
        subscribers = list(
            session.scalars(
                select(WechatSubscriber).where(WechatSubscriber.unionid_hash == unionid_hash)
            ).all()
        )
        mini_users = list(
            session.scalars(
                select(WechatMiniUser).where(WechatMiniUser.unionid_hash == unionid_hash)
            ).all()
        )
        processed = 0
        for subscriber in subscribers:
            try:
                links.ensure_subscriber_identity(session, subscriber, commit=True)
                processed += 1
            except Exception as exc:  # pragma: no cover - 兜底日志
                session.rollback()
                logger.warning(f"unified unionid subscriber {subscriber.id} failed: {exc}")
        for mini_user in mini_users:
            try:
                links.ensure_mini_user_identity(session, mini_user, commit=True)
                processed += 1
            except Exception as exc:  # pragma: no cover - 兜底日志
                session.rollback()
                logger.warning(f"unified unionid mini_user {mini_user.id} failed: {exc}")
        return {"unionid_bound": len(subscribers) + len(mini_users), "identified": processed}
    finally:
        if own_session:
            session.close()


def run_unified_sync_once() -> None:
    stats = sync_audience(limit=SYNC_LIMIT)
    logger.info(f"unified audience sync completed: {stats}")


def start_unified_sync_scheduler(interval_minutes: int = SYNC_INTERVAL_MINUTES) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_unified_sync_once,
        "interval",
        minutes=interval_minutes,
        id="unified_audience_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("unified audience sync scheduler started")
    return scheduler


def shutdown_unified_sync_scheduler(scheduler: Optional[BackgroundScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
