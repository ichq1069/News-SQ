from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User, WechatAlbumBinding
from backend.app.services.wechat import mini_activities as activity_service
from backend.app.services.wechat import mini_growth
from backend.app.services.wechat import mini_ops as ops_service
from backend.app.services.wechat import mini_segments as segment_service

router = APIRouter(prefix="/wechat", tags=["wechat-mini-ops"])


class RulePayload(BaseModel):
    account_id: int = 0
    name: str = Field(min_length=1, max_length=64)
    segments: list[str] = Field(default_factory=list)
    trigger_mode: str = "login"
    reward_type: str = "points"
    reward_payload: dict[str, Any] = Field(default_factory=dict)
    return_days: int = 7
    cooldown_days: int = 0
    daily_cap: int = 0
    notify_enabled: bool = False
    notify_button_key: str = ""
    start_at: Optional[str] = None
    end_at: Optional[str] = None
    priority: int = 0
    enabled: bool = True


class BindingPayload(BaseModel):
    account_id: int = 0
    button_key: str = Field(min_length=1, max_length=32)
    label: str = ""
    channel: str = "mini"
    mini_template_id: str = ""
    official_template_id: str = ""
    page: str = ""
    title: str = ""
    content: str = ""
    data_json: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    sort: int = 0


@router.get("/mini-admin/ops/meta")
def ops_meta(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    groups = segment_service.list_gift_groups(db).get("items", [])
    items = [
        {"id": item["id"], "name": item.get("name") or item["id"], "category": item.get("category") or ""}
        for item in mini_growth.DEFAULT_SPEND_BY_ID.values()
        if (item.get("category") or "") in ("unlock", "checkin")
    ]
    albums = db.scalars(
        select(WechatAlbumBinding)
        .where(WechatAlbumBinding.enabled.is_(True))
        .order_by(WechatAlbumBinding.id.desc())
        .limit(200)
    ).all()
    return {
        "login_segments": [
            {"key": key, "label": label}
            for key, label in segment_service.SEGMENT_LABELS.items()
            if key in ops_service.LOGIN_SEGMENTS
        ],
        "schedule_segments": [
            {"key": key, "label": label}
            for key, label in segment_service.SEGMENT_LABELS.items()
            if key in ops_service.SCHEDULE_SEGMENTS
        ],
        "reward_types": [
            {"key": "points", "label": "积分"},
            {"key": "unlock", "label": "解锁次数"},
            {"key": "makeup", "label": "补签卡"},
            {"key": "group", "label": "试用用户组"},
            {"key": "item", "label": "积分商品"},
            {"key": "group_code", "label": "用户组兑换码"},
            {"key": "album_code", "label": "相册解锁码"},
        ],
        "groups": groups,
        "items": items,
        "albums": [
            {
                "id": row.id,
                "album_id": row.album_id,
                "album_name": row.album_name or row.album_id,
                "account_id": row.account_id,
            }
            for row in albums
        ],
        "bindings": ops_service.list_bindings(db).get("items", []),
    }


@router.get("/mini-admin/ops/rules")
def list_rules(account_id: int = 0, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return ops_service.list_rules(db, account_id=account_id)


@router.post("/mini-admin/ops/rules")
def create_rule(
    payload: RulePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return ops_service.save_rule(
            db, payload.model_dump(), operator_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/mini-admin/ops/rules/{rule_id}")
def update_rule(
    rule_id: int,
    payload: RulePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return ops_service.save_rule(
            db, payload.model_dump(), operator_id=current_user.id, rule_id=rule_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/mini-admin/ops/rules/{rule_id}/toggle")
def toggle_rule(
    rule_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return ops_service.toggle_rule(db, rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/mini-admin/ops/rules/{rule_id}")
def delete_rule(
    rule_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        ops_service.delete_rule(db, rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


@router.get("/mini-admin/ops/grants")
def list_grants(
    rule_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return ops_service.list_grants(db, rule_id=rule_id, page=page, page_size=page_size)


@router.get("/mini-admin/ops/bindings")
def list_bindings(
    account_id: int = 0,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return ops_service.list_bindings(db, account_id=account_id)


@router.post("/mini-admin/ops/bindings")
def create_binding(
    payload: BindingPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return ops_service.save_binding(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/mini-admin/ops/bindings/{binding_id}")
def update_binding(
    binding_id: int,
    payload: BindingPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return ops_service.save_binding(db, payload.model_dump(), binding_id=binding_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/mini-admin/ops/bindings/{binding_id}/toggle")
def toggle_binding(
    binding_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return ops_service.toggle_binding(db, binding_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ActivityPayload(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    effect: str = "ad_free"
    album_ids: list[str] = Field(default_factory=list)
    album_names: list[str] = Field(default_factory=list)
    banner_text: str = ""
    start_at: str = ""
    end_at: str = ""
    enabled: bool = True


@router.get("/mini-admin/activities")
def list_activities(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {"items": activity_service.list_activities(db)}


@router.post("/mini-admin/activities")
def create_activity(
    payload: ActivityPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return activity_service.create_activity(db, payload.model_dump(), user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/mini-admin/activities/{activity_id}")
def update_activity(
    activity_id: int,
    payload: ActivityPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return activity_service.update_activity(db, activity_id, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/mini-admin/activities/{activity_id}/toggle")
def toggle_activity(
    activity_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return activity_service.toggle_activity(db, activity_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/mini-admin/activities/{activity_id}")
def delete_activity(
    activity_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if not activity_service.delete_activity(db, activity_id):
        raise HTTPException(status_code=404, detail="活动不存在")
    return {"ok": True}
