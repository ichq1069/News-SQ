from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.core.time import shanghai_now
from backend.app.models import AppLog, User

router = APIRouter(prefix="/admin/app-logs", tags=["app-logs"])

DEFAULT_WINDOW_SECONDS = 60


class AppLogRecord(BaseModel):
    category: str = "operation"
    content: str = ""
    time_window: Optional[str] = None


class UploadAppLogsRequest(BaseModel):
    app_id: str = ""
    app_name: str = ""
    records: list[AppLogRecord] = []


def _serialize(row: AppLog) -> dict:
    return {
        "id": row.id,
        "app_id": row.app_id,
        "app_name": row.app_name,
        "category": row.category,
        "content": row.content,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "time_window": row.time_window,
    }


def _default_window_seconds(start: datetime, until: Optional[datetime]) -> int:
    if until is not None:
        return max(0, int((until - start).total_seconds()))
    return DEFAULT_WINDOW_SECONDS


@router.post("/upload")
def upload_app_logs(
    payload: UploadAppLogsRequest,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    records = []
    for record in payload.records:
        category = record.category or "operation"
        content = (record.content or "").strip()
        if not content:
            continue
        time_window = record.time_window or "recent_1m"
        db.add(AppLog(
            app_id=payload.app_id or current_user.username,
            app_name=payload.app_name or current_user.username,
            category=category,
            content=content,
            created_at=shanghai_now(),
            time_window=time_window,
        ))
    db.commit()
    return {"uploaded": len(payload.records)}


@router.get("")
def list_app_logs(
    window: str = Query("recent_1m", description="采集窗口描述，如 recent_1m"),
    category: Optional[str] = Query(None, description="operation|runtime|crash，子串匹配"),
    app_id: Optional[str] = Query(None, description="APP 标识，子串匹配"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = shanghai_now()
    start = now - timedelta(seconds=DEFAULT_WINDOW_SECONDS)
    until = now
    q = select(AppLog)
    if category:
        q = q.where(AppLog.category.contains(category))
    if app_id:
        q = q.where(AppLog.app_id.contains(app_id))
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(
        q.order_by(AppLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize(r) for r in rows],
        "window": {
            "window": window,
            "start": start.isoformat(),
            "until": until.isoformat(),
        },
    }


@router.get("/export")
def export_app_logs(
    window: str = Query("recent_1m", description="采集窗口描述"),
    category: Optional[str] = Query(None, description="operation|runtime|crash，子串匹配"),
    app_id: Optional[str] = Query(None, description="APP 标识，子串匹配"),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = shanghai_now()
    start = now - timedelta(seconds=DEFAULT_WINDOW_SECONDS)
    until = now
    q = select(AppLog)
    if category:
        q = q.where(AppLog.category.contains(category))
    if app_id:
        q = q.where(AppLog.app_id.contains(app_id))
    rows = db.scalars(q.order_by(AppLog.id.desc())).all()

    data = {
        "app_id": app_id or "",
        "category": category or "",
        "window": {
            "window": window,
            "start": start.isoformat(),
            "until": until.isoformat(),
        },
        "items": [_serialize(r) for r in rows],
    }
    body = json.dumps(data, ensure_ascii=False, indent=2)
    return JSONResponse(
        content=body,
        headers={
            "Content-Disposition": 'attachment; filename="app-logs.json"',
            "Content-Type": "application/json; charset=utf-8",
        },
    )
