from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.core.login_throttle import client_ip_from_request
from backend.app.models import MatrixAccount, MatrixBinding, MatrixEvent, User
from backend.app.services import matrix as matrix_service
from backend.app.services.web_vitals import SlidingWindowLimiter

router = APIRouter(prefix="/matrix", tags=["matrix"])
_EVENT_LIMITER = SlidingWindowLimiter(limit=120, window_seconds=60.0)


class AccountPayload(BaseModel):
    platform: str = Field(min_length=1, max_length=32)
    name: str = Field(default="", max_length=128)
    bio: str = Field(default="", max_length=1000)
    avatar_url: str = Field(default="", max_length=1024)
    home_url: str = Field(default="", max_length=1024)
    qr_url: str = Field(default="", max_length=1024)
    sort_order: int = 0
    enabled: bool = True
    external_id: str = Field(default="", max_length=64)
    meta: Optional[dict[str, Any]] = None


class BindingPayload(BaseModel):
    a_platform: str
    a_ref_id: str
    a_label: str = ""
    b_platform: str
    b_ref_id: str
    b_label: str = ""
    enabled: bool = True


class EventPayload(BaseModel):
    event_type: str
    account_id: Optional[int] = None
    visitor_key: str = Field(default="", max_length=64)
    qrcode_id: Optional[int] = None


class ExtractPayload(BaseModel):
    source_keys: list[str] = Field(default_factory=list, max_length=200)


class ImportUrlPayload(BaseModel):
    url: str = Field(min_length=3, max_length=1024)
    platform: str = Field(default="", max_length=32)
    name: str = Field(default="", max_length=128)
    enabled: bool = True


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")


@router.get("/accounts")
def admin_list_accounts(
    platform: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    rows = matrix_service.list_admin_accounts(db, platform=platform)
    return {"items": [matrix_service.serialize_account(r) for r in rows]}


@router.post("/accounts")
def admin_create_account(
    payload: AccountPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    if payload.platform not in matrix_service.PLATFORM_CHOICES:
        raise HTTPException(status_code=400, detail="不支持的平台")
    row = matrix_service.create_account(db, payload.model_dump())
    return {"id": row.id}


@router.get("/sources")
def admin_list_sources(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    return {"items": matrix_service.list_sources(db)}


@router.post("/extract")
def admin_extract_sources(
    payload: ExtractPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    try:
        result = matrix_service.extract_sources(db, payload.source_keys)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@router.post("/import-url")
def admin_import_home_url(
    payload: ImportUrlPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    try:
        return matrix_service.import_from_home_url(
            db,
            payload.url,
            platform=payload.platform,
            name=payload.name,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/accounts/{account_id}")
def admin_update_account(
    account_id: int,
    payload: AccountPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    row = db.get(MatrixAccount, account_id)
    if row is None:
        raise HTTPException(status_code=404, detail="矩阵账户不存在")
    if payload.platform not in matrix_service.PLATFORM_CHOICES:
        raise HTTPException(status_code=400, detail="不支持的平台")
    matrix_service.update_account(db, row, payload.model_dump())
    return {"id": row.id}


@router.delete("/accounts/{account_id}")
def admin_delete_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    row = db.get(MatrixAccount, account_id)
    if row is None:
        raise HTTPException(status_code=404, detail="矩阵账户不存在")
    matrix_service.delete_account(db, row)
    return {"ok": True}


@router.get("/public")
def public_matrix(request: Request, db: Session = Depends(get_db)):
    rows = matrix_service.list_public_accounts(db)
    visitor = matrix_service._visitor_key(request)
    matrix_service.record_event(db, event_type="page_view", visitor_key=visitor)
    grouped: dict[str, list[dict[str, Any]]] = {}
    items = []
    for row in rows:
        data = matrix_service.serialize_account(row, public=True)
        data["related"] = matrix_service.related_for_public(db, row)
        items.append(data)
        grouped.setdefault(row.platform, []).append(data)
    return {"items": items, "groups": grouped, "visitor_key": visitor}


@router.post("/events")
def push_events(
    payload: EventPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    if not _EVENT_LIMITER.allow(client_ip_from_request(request)):
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试", headers={"Retry-After": "60"})
    visitor = matrix_service._visitor_key(request, payload.visitor_key)
    matrix_service.record_event(
        db,
        event_type=payload.event_type,
        account_id=payload.account_id,
        visitor_key=visitor,
        qrcode_id=payload.qrcode_id,
    )
    return {"ok": True}


@router.get("/stats")
def stats(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    return matrix_service.stats_overview(db, days=days)


@router.get("/bindings")
def list_bindings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    rows = matrix_service.list_bindings(db)
    return {"items": [matrix_service.serialize_binding(r) for r in rows]}


@router.post("/bindings")
def create_binding(
    payload: BindingPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    try:
        row = matrix_service.create_binding(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": row.id}


@router.delete("/bindings/{binding_id}")
def delete_binding(
    binding_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    row = db.get(MatrixBinding, binding_id)
    if row is None:
        raise HTTPException(status_code=404, detail="绑定不存在")
    matrix_service.delete_binding(db, row)
    return {"ok": True}
