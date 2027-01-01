from __future__ import annotations

import logging
import threading
from datetime import date, datetime, timedelta
from typing import Any, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatAccountStatsDaily,
    WechatArticleStatsDaily,
    WechatDailyReportLog,
    WechatDraft,
    WechatSubscriber,
)
from backend.app.services.wechat.alert_mailer import alert_recipient, send_alert
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError

logger = logging.getLogger(__name__)

_PERMISSION_CODES = {48001, 48002, 50001, 50002}

_scheduler_lock = threading.Lock()
_scheduler: Optional[BackgroundScheduler] = None


def _num(value: Any) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def _is_permission_error(exc: WechatError) -> bool:
    message = str(exc.message or "").lower()
    return exc.code in _PERMISSION_CODES or "unauthorized" in message or "权限" in message


def resolve_day(day_key: str = "") -> str:
    """默认取昨天（数据 T+1）；传合法 YYYY-MM-DD 则用传入日期。"""
    text = str(day_key or "").strip()
    if len(text) == 10:
        try:
            date.fromisoformat(text)
            return text
        except ValueError:
            pass
    return (shanghai_now().date() - timedelta(days=1)).isoformat()


def _fetch_datacube(
    db: Session, account: WechatAccount, day_str: str
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    client = WechatClient(db, account)
    summary = client.post(
        "/datacube/getusersummary", {"begin_date": day_str, "end_date": day_str}
    )
    rows = [r for r in (summary.get("list") or []) if isinstance(r, dict)]
    new_fans = sum(_num(r.get("new_user")) for r in rows)
    cancel_fans = sum(_num(r.get("cancel_user")) for r in rows)
    fans_total = 0
    try:
        cum = client.post(
            "/datacube/getusercumulate", {"begin_date": day_str, "end_date": day_str}
        )
        cum_rows = [r for r in (cum.get("list") or []) if isinstance(r, dict)]
        if cum_rows:
            fans_total = _num(cum_rows[-1].get("cumulate_user"))
    except WechatError as exc:
        if not _is_permission_error(exc):
            raise
    articles: list[dict[str, Any]] = []
    arts = client.post(
        "/datacube/getarticlesummary", {"begin_date": day_str, "end_date": day_str}
    )
    for item in arts.get("list") or []:
        if not isinstance(item, dict):
            continue
        articles.append(
            {
                "msg_id": str(item.get("msgid") or ""),
                "title": str(item.get("title") or "")[:255],
                "read_count": _num(item.get("int_page_read_count")),
                "share_count": _num(item.get("share_count")),
                "like_count": _num(item.get("like_count")),
                "fav_count": _num(item.get("add_to_fav_count")),
                "comment_count": _num(item.get("comment_count")),
            }
        )
    stats = {
        "fans_total": fans_total,
        "new_fans": new_fans,
        "cancel_fans": cancel_fans,
        "net_fans": new_fans - cancel_fans,
    }
    return stats, articles


def _local_fallback(
    db: Session, account: WechatAccount, day_str: str
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    """无 datacube 权限时的降级：本地订阅者数 + 当日已发布草稿。"""
    start = datetime.strptime(day_str, "%Y-%m-%d")
    end = start + timedelta(days=1)
    fans_total = int(
        db.scalar(
            select(func.count())
            .select_from(WechatSubscriber)
            .where(
                WechatSubscriber.channel == "official",
                WechatSubscriber.account_id == account.id,
                WechatSubscriber.subscribed.is_(True),
            )
        )
        or 0
    )
    new_fans = int(
        db.scalar(
            select(func.count())
            .select_from(WechatSubscriber)
            .where(
                WechatSubscriber.channel == "official",
                WechatSubscriber.account_id == account.id,
                WechatSubscriber.first_seen_at >= start,
                WechatSubscriber.first_seen_at < end,
            )
        )
        or 0
    )
    articles: list[dict[str, Any]] = []
    drafts = db.scalars(
        select(WechatDraft).where(
            WechatDraft.account_id == account.id,
            WechatDraft.deleted_at.is_(None),
            WechatDraft.published_at >= start,
            WechatDraft.published_at < end,
        )
    ).all()
    for draft in drafts:
        articles.append(
            {
                "msg_id": str(draft.media_id or ""),
                "title": str(draft.title or "未命名")[:255],
                "read_count": 0,
                "share_count": 0,
                "like_count": 0,
                "fav_count": 0,
                "comment_count": 0,
            }
        )
    stats = {
        "fans_total": fans_total,
        "new_fans": new_fans,
        "cancel_fans": 0,
        "net_fans": new_fans,
    }
    return stats, articles


def _sync_account_day(db: Session, account: WechatAccount, day_str: str) -> tuple[str, str]:
    source = "datacube"
    error = ""
    try:
        stats, articles = _fetch_datacube(db, account, day_str)
    except WechatError as exc:
        stats, articles = _local_fallback(db, account, day_str)
        source = "local"
        if _is_permission_error(exc):
            error = f"无数据分析权限({exc.code})，使用本地数据"
        else:
            error = f"datacube 拉取失败: {exc.message or exc.code}"
    row = db.scalar(
        select(WechatAccountStatsDaily).where(
            WechatAccountStatsDaily.account_id == account.id,
            WechatAccountStatsDaily.stat_date == day_str,
        )
    )
    if row is None:
        row = WechatAccountStatsDaily(account_id=account.id, stat_date=day_str)
        db.add(row)
    row.fans_total = int(stats.get("fans_total") or 0)
    row.new_fans = int(stats.get("new_fans") or 0)
    row.cancel_fans = int(stats.get("cancel_fans") or 0)
    row.net_fans = int(stats.get("net_fans") or 0)
    row.source = source
    row.error = error
    db.execute(
        delete(WechatArticleStatsDaily).where(
            WechatArticleStatsDaily.account_id == account.id,
            WechatArticleStatsDaily.stat_date == day_str,
        )
    )
    for item in articles:
        db.add(
            WechatArticleStatsDaily(
                account_id=account.id,
                stat_date=day_str,
                msg_id=str(item.get("msg_id") or ""),
                title=str(item.get("title") or ""),
                read_count=int(item.get("read_count") or 0),
                share_count=int(item.get("share_count") or 0),
                like_count=int(item.get("like_count") or 0),
                fav_count=int(item.get("fav_count") or 0),
                comment_count=int(item.get("comment_count") or 0),
                source=source,
            )
        )
    db.commit()
    return source, error


def sync_day(
    db: Session, day_key: str = "", account_ids: Optional[list[int]] = None
) -> dict[str, Any]:
    day = resolve_day(day_key)
    accounts = db.scalars(select(WechatAccount).order_by(WechatAccount.id.asc())).all()
    wanted = set(account_ids or [])
    results: list[dict[str, Any]] = []
    for account in accounts:
        if not account.enabled:
            continue
        if wanted and account.id not in wanted:
            continue
        try:
            source, error = _sync_account_day(db, account, day)
            results.append(
                {
                    "account_id": account.id,
                    "name": account.name or account.app_id,
                    "source": source,
                    "error": error,
                }
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "wechat daily sync failed account=%s day=%s err=%s", account.id, day, exc
            )
            db.rollback()
            results.append(
                {
                    "account_id": account.id,
                    "name": account.name or account.app_id,
                    "source": "error",
                    "error": str(exc)[:200],
                }
            )
    return {"date": day, "accounts": results}


def sync_recent(db: Session, days: int = 3) -> list[dict[str, Any]]:
    days = max(1, min(30, int(days or 3)))
    today = shanghai_now().date()
    out: list[dict[str, Any]] = []
    for offset in range(days, 0, -1):
        day = (today - timedelta(days=offset)).isoformat()
        out.append(sync_day(db, day))
    return out


def _article_payload(row: WechatArticleStatsDaily) -> dict[str, Any]:
    return {
        "msg_id": row.msg_id or "",
        "title": row.title or "",
        "read_count": int(row.read_count or 0),
        "share_count": int(row.share_count or 0),
        "like_count": int(row.like_count or 0),
        "fav_count": int(row.fav_count or 0),
        "comment_count": int(row.comment_count or 0),
        "source": row.source or "",
    }


def get_daily(
    db: Session, day_key: str = "", account_id: Optional[int] = None
) -> dict[str, Any]:
    day = resolve_day(day_key)
    accounts = db.scalars(select(WechatAccount).order_by(WechatAccount.id.asc())).all()
    if account_id:
        accounts = [a for a in accounts if a.id == int(account_id)]
    stats_rows = {
        row.account_id: row
        for row in db.scalars(
            select(WechatAccountStatsDaily).where(WechatAccountStatsDaily.stat_date == day)
        ).all()
    }
    article_rows = db.scalars(
        select(WechatArticleStatsDaily)
        .where(WechatArticleStatsDaily.stat_date == day)
        .order_by(WechatArticleStatsDaily.id.asc())
    ).all()
    articles_by_account: dict[int, list[WechatArticleStatsDaily]] = {}
    for row in article_rows:
        articles_by_account.setdefault(row.account_id, []).append(row)
    out_accounts: list[dict[str, Any]] = []
    totals = {
        "fans_total": 0,
        "new_fans": 0,
        "cancel_fans": 0,
        "net_fans": 0,
        "read_count": 0,
        "share_count": 0,
        "fav_count": 0,
        "like_count": 0,
        "article_count": 0,
    }
    synced = bool(stats_rows or article_rows)
    for account in accounts:
        row = stats_rows.get(account.id)
        articles = [_article_payload(a) for a in articles_by_account.get(account.id, [])]
        read_total = sum(a["read_count"] for a in articles)
        share_total = sum(a["share_count"] for a in articles)
        fav_total = sum(a["fav_count"] for a in articles)
        like_total = sum(a["like_count"] for a in articles)
        item = {
            "account_id": account.id,
            "name": account.name or account.app_id,
            "account_type": account.account_type or "",
            "enabled": bool(account.enabled),
            "source": row.source if row else "",
            "error": row.error if row else "",
            "fans_total": int(row.fans_total or 0) if row else 0,
            "new_fans": int(row.new_fans or 0) if row else 0,
            "cancel_fans": int(row.cancel_fans or 0) if row else 0,
            "net_fans": int(row.net_fans or 0) if row else 0,
            "read_total": read_total,
            "share_total": share_total,
            "fav_total": fav_total,
            "like_total": like_total,
            "articles": articles,
        }
        out_accounts.append(item)
        totals["fans_total"] += item["fans_total"]
        totals["new_fans"] += item["new_fans"]
        totals["cancel_fans"] += item["cancel_fans"]
        totals["net_fans"] += item["net_fans"]
        totals["read_count"] += read_total
        totals["share_count"] += share_total
        totals["fav_count"] += fav_total
        totals["like_count"] += like_total
        totals["article_count"] += len(articles)
    return {
        "date": day,
        "synced": synced,
        "accounts": out_accounts,
        "totals": totals,
        "generated_at": shanghai_now().isoformat(),
    }


def trend(
    db: Session, days: int = 30, account_id: Optional[int] = None
) -> dict[str, Any]:
    days = max(1, min(90, int(days or 30)))
    end = shanghai_now().date() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    start_key = start.isoformat()
    end_key = end.isoformat()
    account_cond = [
        WechatAccountStatsDaily.stat_date >= start_key,
        WechatAccountStatsDaily.stat_date <= end_key,
    ]
    article_cond = [
        WechatArticleStatsDaily.stat_date >= start_key,
        WechatArticleStatsDaily.stat_date <= end_key,
    ]
    if account_id:
        account_cond.append(WechatAccountStatsDaily.account_id == int(account_id))
        article_cond.append(WechatArticleStatsDaily.account_id == int(account_id))
    account_rows = db.execute(
        select(
            WechatAccountStatsDaily.stat_date.label("day"),
            func.coalesce(func.sum(WechatAccountStatsDaily.fans_total), 0).label("fans_total"),
            func.coalesce(func.sum(WechatAccountStatsDaily.new_fans), 0).label("new_fans"),
            func.coalesce(func.sum(WechatAccountStatsDaily.cancel_fans), 0).label("cancel_fans"),
            func.coalesce(func.sum(WechatAccountStatsDaily.net_fans), 0).label("net_fans"),
        )
        .where(*account_cond)
        .group_by(WechatAccountStatsDaily.stat_date)
    ).all()
    article_rows = db.execute(
        select(
            WechatArticleStatsDaily.stat_date.label("day"),
            func.coalesce(func.sum(WechatArticleStatsDaily.read_count), 0).label("read_count"),
            func.coalesce(func.sum(WechatArticleStatsDaily.share_count), 0).label("share_count"),
            func.coalesce(func.sum(WechatArticleStatsDaily.fav_count), 0).label("fav_count"),
        )
        .where(*article_cond)
        .group_by(WechatArticleStatsDaily.stat_date)
    ).all()
    accounts_by_day = {str(r.day): r for r in account_rows}
    articles_by_day = {str(r.day): r for r in article_rows}
    items: list[dict[str, Any]] = []
    cursor = start
    while cursor <= end:
        key = cursor.isoformat()
        a = accounts_by_day.get(key)
        b = articles_by_day.get(key)
        items.append(
            {
                "date": key,
                "fans_total": int(a.fans_total or 0) if a else 0,
                "new_fans": int(a.new_fans or 0) if a else 0,
                "cancel_fans": int(a.cancel_fans or 0) if a else 0,
                "net_fans": int(a.net_fans or 0) if a else 0,
                "read_count": int(b.read_count or 0) if b else 0,
                "share_count": int(b.share_count or 0) if b else 0,
                "fav_count": int(b.fav_count or 0) if b else 0,
            }
        )
        cursor += timedelta(days=1)
    return {"days": days, "start": start_key, "end": end_key, "items": items}


def build_report_text(db: Session, day_key: str = "") -> tuple[str, str]:
    data = get_daily(db, day_key)
    day = data["date"]
    lines: list[str] = [f"【SQ 公众号日报】{day}", ""]
    lines.append("■ 粉丝")
    any_fans = False
    for item in data["accounts"]:
        if not (item["fans_total"] or item["new_fans"] or item["cancel_fans"]):
            continue
        any_fans = True
        lines.append(
            f"- {item['name']}：总粉丝 {item['fans_total']} ｜ 新增 +{item['new_fans']} ｜ 取关 -{item['cancel_fans']} ｜ 净增 {item['net_fans']:+d}"
        )
    if not any_fans:
        lines.append("- 当日无粉丝数据")
    lines.append("")
    lines.append("■ 文章阅读")
    any_article = False
    for item in data["accounts"]:
        for art in item["articles"]:
            any_article = True
            lines.append(
                f"- {item['name']} · 《{art['title'] or '未命名'}》：阅读 {art['read_count']} ｜ 分享 {art['share_count']} ｜ 收藏 {art['fav_count']}"
            )
    if not any_article:
        lines.append("- 当日无发布文章")
    t = data["totals"]
    lines.append("")
    lines.append(
        f"■ 合计：总粉丝 {t['fans_total']} ｜ 新增 +{t['new_fans']} ｜ 取关 -{t['cancel_fans']} ｜ 净增 {t['net_fans']:+d} ｜ 文章阅读 {t['read_count']} ｜ 分享 {t['share_count']} ｜ 收藏 {t['fav_count']}"
    )
    notes = [
        f"{item['name']}：{item['error']}"
        for item in data["accounts"]
        if item.get("error")
    ]
    if notes:
        lines.append("")
        lines.append("■ 备注")
        for note in notes:
            lines.append(f"- {note}")
    lines.append("")
    lines.append("数据来源：微信 datacube（T+1）；无数据分析权限的账号使用本地降级数据。")
    subject = f"SQ 公众号日报 {day}"
    return subject, "\n".join(lines)


def send_daily_report(db: Session, day_key: str = "", to: str = "") -> dict[str, Any]:
    subject, text = build_report_text(db, day_key)
    day = resolve_day(day_key)
    target = (to or "").strip() or alert_recipient()
    ok = False
    error = ""
    try:
        ok = bool(send_alert(subject, text, target))
        if not ok:
            error = "邮件发送失败或 SMTP 未配置"
    except Exception as exc:  # noqa: BLE001
        error = str(exc)[:200]
    db.add(
        WechatDailyReportLog(
            report_date=day,
            to_addr=target[:128],
            ok=ok,
            error=error,
        )
    )
    try:
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
    return {"ok": ok, "date": day, "to": target, "subject": subject, "text": text, "error": error}


def report_logs(db: Session, limit: int = 14) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WechatDailyReportLog).order_by(WechatDailyReportLog.id.desc()).limit(limit)
    ).all()
    return [
        {
            "id": row.id,
            "report_date": row.report_date,
            "to": row.to_addr,
            "ok": bool(row.ok),
            "error": row.error or "",
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def run_daily_job() -> None:
    db = SessionLocal()
    try:
        day = (shanghai_now().date() - timedelta(days=1)).isoformat()
        sync_day(db, day)
        send_daily_report(db, day)
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat daily report job failed: %s", exc)
    finally:
        db.close()


def start_wechat_daily_report_scheduler(hour_utc: int = 23, minute: int = 30) -> BackgroundScheduler:
    """默认 UTC 23:30 = 北京时间 07:30，拉取昨天数据并发送日报。"""
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            return _scheduler
        scheduler = BackgroundScheduler(timezone="UTC")
        scheduler.add_job(
            run_daily_job,
            "cron",
            hour=hour_utc,
            minute=minute,
            id="wechat_daily_report",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        _scheduler = scheduler
        return scheduler


def shutdown_wechat_daily_report_scheduler(scheduler: Optional[BackgroundScheduler] = None) -> None:
    global _scheduler
    target = scheduler or _scheduler
    if target is not None:
        try:
            target.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass
    if target is _scheduler:
        _scheduler = None
