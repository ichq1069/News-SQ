from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User
from backend.app.services.wechat import daily_stats

router = APIRouter(prefix="/wechat", tags=["wechat-stats"])


@router.get("/stats/daily")
def wechat_stats_daily(
    date: str = Query(default="", max_length=10),
    account_id: Optional[int] = Query(default=None),
    refresh: int = Query(default=0, ge=0, le=1),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if refresh:
        daily_stats.sync_day(db, date, [account_id] if account_id else None)
    return daily_stats.get_daily(db, date, account_id)


@router.get("/stats/trend")
def wechat_stats_trend(
    days: int = Query(default=30, ge=1, le=90),
    account_id: Optional[int] = Query(default=None),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return daily_stats.trend(db, days=days, account_id=account_id)


class SyncPayload(BaseModel):
    date: str = Field(default="", max_length=10)
    days: int = Field(default=1, ge=1, le=30)
    account_id: Optional[int] = None


@router.post("/stats/daily/sync")
def wechat_stats_daily_sync(
    payload: SyncPayload | None = None,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    body = payload or SyncPayload()
    ids = [body.account_id] if body.account_id else None
    if body.days and body.days > 1 and not body.date:
        return {"results": daily_stats.sync_recent(db, body.days)}
    return daily_stats.sync_day(db, body.date, ids)


class ReportPayload(BaseModel):
    date: str = Field(default="", max_length=10)
    to: str = Field(default="", max_length=128)


@router.post("/stats/daily/report")
def wechat_stats_daily_report(
    payload: ReportPayload | None = None,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    body = payload or ReportPayload()
    return daily_stats.send_daily_report(db, body.date, body.to)


@router.get("/stats/daily/report-preview")
def wechat_stats_daily_report_preview(
    date: str = Query(default="", max_length=10),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    subject, text = daily_stats.build_report_text(db, date)
    return {"subject": subject, "text": text}


@router.get("/stats/daily/report-logs")
def wechat_stats_daily_report_logs(
    limit: int = Query(default=14, ge=1, le=100),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {"items": daily_stats.report_logs(db, limit)}
