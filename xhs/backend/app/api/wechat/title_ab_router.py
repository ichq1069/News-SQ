from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User
from backend.app.services.wechat import title_ab

router = APIRouter(prefix="/wechat", tags=["wechat-title-ab"])


class ExperimentPayload(BaseModel):
    name: str = Field(default="", max_length=128)
    note: str = Field(default="", max_length=500)
    metric: str = Field(default="read", max_length=16)


class ExperimentUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=128)
    note: Optional[str] = Field(default=None, max_length=500)
    metric: Optional[str] = Field(default=None, max_length=16)
    status: Optional[str] = Field(default=None, max_length=16)


class VariantPayload(BaseModel):
    draft_id: Optional[int] = None
    title: str = Field(default="", max_length=255)
    is_control: bool = False


@router.get("/titles/ab")
def list_experiments(
    _: User = Depends(get_current_admin), db: Session = Depends(get_db)
):
    return {"items": title_ab.list_experiments(db)}


@router.post("/titles/ab")
def create_experiment(
    payload: ExperimentPayload,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return title_ab.create_experiment(
        db, name=payload.name, note=payload.note, metric=payload.metric
    )


@router.get("/titles/ab/{exp_id}")
def get_experiment(
    exp_id: int, _: User = Depends(get_current_admin), db: Session = Depends(get_db)
):
    row = title_ab.get_experiment(db, exp_id)
    if row is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    return row


@router.put("/titles/ab/{exp_id}")
def update_experiment(
    exp_id: int,
    payload: ExperimentUpdatePayload,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    row = title_ab.update_experiment(db, exp_id, payload.model_dump(exclude_none=True))
    if row is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    return row


@router.delete("/titles/ab/{exp_id}")
def delete_experiment(
    exp_id: int, _: User = Depends(get_current_admin), db: Session = Depends(get_db)
):
    if not title_ab.delete_experiment(db, exp_id):
        raise HTTPException(status_code=404, detail="实验不存在")
    return {"ok": True}


@router.post("/titles/ab/{exp_id}/variants")
def add_variant(
    exp_id: int,
    payload: VariantPayload,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    variant, err = title_ab.add_variant(
        db, exp_id, draft_id=payload.draft_id, title=payload.title, is_control=payload.is_control
    )
    if variant is None:
        code = 404 if err == "实验不存在" else 400
        raise HTTPException(status_code=code, detail=err)
    return title_ab.get_experiment(db, exp_id)


@router.delete("/titles/ab/{exp_id}/variants/{variant_id}")
def delete_variant(
    exp_id: int,
    variant_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if not title_ab.delete_variant(db, exp_id, variant_id):
        raise HTTPException(status_code=404, detail="变体不存在")
    return title_ab.get_experiment(db, exp_id)


@router.post("/titles/ab/{exp_id}/refresh")
def refresh_results(
    exp_id: int, _: User = Depends(get_current_admin), db: Session = Depends(get_db)
):
    row = title_ab.refresh_results(db, exp_id)
    if row is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    return row


@router.post("/titles/ab/{exp_id}/finish")
def finish_experiment(
    exp_id: int, _: User = Depends(get_current_admin), db: Session = Depends(get_db)
):
    row = title_ab.finish_experiment(db, exp_id)
    if row is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    return row
