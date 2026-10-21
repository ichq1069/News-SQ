from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import KeywordCollectRun, KeywordCollectTask, PlatformAccount, User
from backend.app.schemas.common import paginated

router = APIRouter(prefix="/keyword-collect", tags=["keyword-collect"])


class KeywordCollectTaskUpsert(BaseModel):
    name: str = Field(default="", max_length=128)
    platform_account_id: int
    keywords: list[str] = Field(default_factory=list, max_length=50)
    interval_minutes: int = Field(default=60, ge=30, le=1440)
    max_notes_per_keyword: int = Field(default=20, ge=1, le=100)
    fetch_comments: bool = False
    enabled: bool = True


def _serialize_task(t: KeywordCollectTask, db: Session) -> dict:
    last_runs = db.scalars(
        select(KeywordCollectRun)
        .where(KeywordCollectRun.task_id == t.id)
        .order_by(KeywordCollectRun.id.desc())
        .limit(20)
    ).all()
    account = db.get(PlatformAccount, t.platform_account_id)
    return {
        "id": t.id,
        "name": t.name or "",
        "platform_account_id": t.platform_account_id,
        "account": {
            "id": account.id,
            "nickname": account.nickname or "",
            "sub_type": account.sub_type or "",
            "status": account.status or "",
            "status_message": account.status_message or "",
        } if account is not None else None,
        "keywords": t.keywords or [],
        "interval_minutes": t.interval_minutes,
        "max_notes_per_keyword": t.max_notes_per_keyword,
        "fetch_comments": bool(t.fetch_comments),
        "enabled": bool(t.enabled),
        "last_run_at": t.last_run_at.isoformat() if t.last_run_at else None,
        "last_result": t.last_result or None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "runs": [{
            "id": r.id,
            "keyword": r.keyword,
            "added": r.added,
            "skipped": r.skipped,
            "failed": r.failed,
            "error": r.error or "",
            "details": r.details or None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        } for r in last_runs],
    }


def _owned_account(db: Session, user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.get("")
def list_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    q = select(KeywordCollectTask).where(KeywordCollectTask.user_id == current_user.id)
    items = db.scalars(q.order_by(KeywordCollectTask.id.desc())).all()
    return paginated([_serialize_task(t, db) for t in items], page, page_size)


@router.post("")
def create_task(
    payload: KeywordCollectTaskUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _owned_account(db, current_user, payload.platform_account_id)
    keywords = [k.strip() for k in payload.keywords if k and k.strip()]
    if not keywords:
        raise HTTPException(status_code=400, detail="keywords required")
    task = KeywordCollectTask(
        user_id=current_user.id,
        name=payload.name or keywords[0],
        platform_account_id=payload.platform_account_id,
        keywords=keywords,
        interval_minutes=max(payload.interval_minutes, 30),
        max_notes_per_keyword=payload.max_notes_per_keyword,
        fetch_comments=1 if payload.fetch_comments else 0,
        enabled=1 if payload.enabled else 0,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return _serialize_task(task, db)


@router.put("/{task_id}")
def update_task(
    task_id: int,
    payload: KeywordCollectTaskUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    _owned_account(db, current_user, payload.platform_account_id)
    keywords = [k.strip() for k in payload.keywords if k and k.strip()]
    if not keywords:
        raise HTTPException(status_code=400, detail="keywords required")
    task.name = payload.name or keywords[0]
    task.platform_account_id = payload.platform_account_id
    task.keywords = keywords
    task.interval_minutes = max(payload.interval_minutes, 30)
    task.max_notes_per_keyword = payload.max_notes_per_keyword
    task.fetch_comments = 1 if payload.fetch_comments else 0
    task.enabled = 1 if payload.enabled else 0
    db.commit()
    db.refresh(task)
    return _serialize_task(task, db)


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    from sqlalchemy import delete as sa_delete
    db.execute(sa_delete(KeywordCollectRun).where(KeywordCollectRun.task_id == task.id))
    db.delete(task)
    db.commit()
    return {"ok": True}


@router.post("/{task_id}/run-now")
def run_task_now(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """立即执行一轮关键词采集（同步，避免后台任务丢失上下文）。"""
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    from backend.app.services.keyword_collect_service import run_keyword_task_once
    summary = run_keyword_task_once(task_id)
    db.refresh(task)
    return {"ok": True, "summary": summary, "task": _serialize_task(task, db)}
