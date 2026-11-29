from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db, SessionLocal
from backend.app.core.deps import get_current_user
from backend.app.models import UnifiedPublishJob, UnifiedPublishTarget, User, WechatDraft
from backend.app.services import unified_publish as up_service

router = APIRouter(prefix="/unified-publish", tags=["unified-publish"])


class TargetPayload(BaseModel):
    platform: str
    account_id: str = Field(default="", max_length=64)
    account_ref: str = Field(default="", max_length=64)


class JobPayload(BaseModel):
    source_type: str = Field(default="manual")
    source_id: str = Field(default="", max_length=64)
    title: str = Field(default="", max_length=256)
    body: str = Field(default="")
    body_html: str = Field(default="")
    body_markdown: str = Field(default="")
    media_urls: list[str] = Field(default_factory=list)
    targets: list[TargetPayload] = Field(default_factory=list)


class SourcePrefillPayload(BaseModel):
    source_type: str
    source_id: str


@router.get("/capabilities")
def capabilities(current_user: User = Depends(get_current_user)):
    return {"items": up_service.list_capabilities(), "engine": "social-auto-upload"}


@router.post("/prefill")
def prefill(
    payload: SourcePrefillPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.source_type == "wechat_draft":
        try:
            return up_service.seed_wechat_draft_source(db, int(payload.source_id), current_user)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail="暂不支持该统发源")


@router.post("/jobs")
def create_job(
    payload: JobPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.model_dump()
    data["targets"] = [
        {
            "platform": t.platform,
            "account_id": t.account_id or t.account_ref,
            "account_ref": t.account_ref or t.account_id,
        }
        for t in payload.targets
    ]
    try:
        job = up_service.create_job(db, current_user, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # run asynchronously in background thread
    import threading

    def _run() -> None:
        session = SessionLocal()
        try:
            up_service.run_job(session, job.id)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"unified job run failed id={job.id}: {exc}")
        finally:
            session.close()

    threading.Thread(target=_run, name=f"unified-{job.id}", daemon=True).start()
    return up_service.serialize_job(db, job)


@router.get("/jobs")
def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(UnifiedPublishJob)
    if current_user.role != "admin":
        stmt = stmt.where(UnifiedPublishJob.user_id == current_user.id)
    from sqlalchemy import func

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(UnifiedPublishJob.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [up_service.serialize_job(db, row) for row in rows],
    }


@router.get("/jobs/{job_id}")
def get_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(UnifiedPublishJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="统发任务不存在")
    if current_user.role != "admin" and job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权查看该任务")
    return up_service.serialize_job(db, job)


@router.post("/jobs/{job_id}/targets/{target_id}/retry")
def retry_target(
    job_id: int,
    target_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(UnifiedPublishJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="统发任务不存在")
    if current_user.role != "admin" and job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权操作该任务")
    target = db.get(UnifiedPublishTarget, target_id)
    if target is None or target.job_id != job.id:
        raise HTTPException(status_code=404, detail="目标不存在")
    import threading

    def _run() -> None:
        session = SessionLocal()
        try:
            up_service.retry_target(session, target)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"unified retry failed target={target_id}: {exc}")
        finally:
            session.close()

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True}
