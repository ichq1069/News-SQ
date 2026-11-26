from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import ApiLog, User


def _is_admin(user: User) -> bool:
    return (user.role or "user") == "admin"

router = APIRouter(prefix="/logs", tags=["logs"])


def _serialize(row: ApiLog) -> dict:
    meta = row.meta if isinstance(row.meta, dict) else {}
    return {
        "id": row.id,
        "endpoint": row.endpoint,
        "status": row.status,
        "duration_ms": meta.get("duration_ms"),
        "status_code": meta.get("status_code"),
        "user_id": row.user_id,
        "platform": row.platform,
        "ip": meta.get("ip"),
        "user_agent": meta.get("user_agent"),
        "query": meta.get("query"),
        "error": meta.get("error"),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "meta": meta,
    }


@router.get("")
def list_api_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status: Optional[str] = Query(None, description="success|error"),
    endpoint: Optional[str] = Query(None, description="子串匹配"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(ApiLog)
    if not _is_admin(current_user):
        q = q.where(ApiLog.user_id == current_user.id)
    if status:
        q = q.where(ApiLog.status == status)
    if endpoint:
        q = q.where(ApiLog.endpoint.contains(endpoint))
    total = int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)
    rows = db.scalars(q.order_by(ApiLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize(r) for r in rows],
    }
