from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat import notifications as notify_service
from backend.app.services.wechat.errors import WechatError

router = APIRouter(prefix="/wechat/mini", tags=["wechat-mini"])


class LoginPayload(BaseModel):
    code: str = Field(min_length=4, max_length=256)
    app_id: str = Field(default="", max_length=64)


class NoncePayload(BaseModel):
    binding_id: int = Field(ge=1)


class UnlockPayload(BaseModel):
    binding_id: int = Field(ge=1)
    nonce: str = Field(min_length=8, max_length=128)
    ad_unit_id: str = Field(default="", max_length=64)


class SubscribeItem(BaseModel):
    template_id: str = Field(min_length=1, max_length=128)
    status: str = Field(pattern="^(accept|reject|ban)$")


class SubscribePayload(BaseModel):
    items: list[SubscribeItem] = Field(default_factory=list)
    page: str = Field(default="", max_length=255)


def _fail(exc: WechatError) -> HTTPException:
    code = 503 if (exc.code == -1 and "未配置" in exc.message) else 400
    return HTTPException(status_code=code, detail=exc.as_dict())


def _ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _mini_token(
    x_mini_token: str = Header(default="", alias="X-Mini-Token"),
    authorization: str = Header(default=""),
) -> str:
    if x_mini_token:
        return x_mini_token
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def _session(token: str, db: Session) -> dict[str, Any]:
    if not token:
        raise HTTPException(status_code=401, detail="缺少小程序登录凭证")
    payload = mini_service.read_session(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return payload


@router.get("/config")
def config(app_id: str = "", db: Session = Depends(get_db)) -> dict[str, Any]:
    primary_ids = set(notify_service.mini_template_ids(db))
    templates = [
        {
            "template_id": item["template_id"],
            "title": item["title"],
            "fields": item["fields"],
        }
        for item in notify_service.list_templates(db, channel="mini", account_id=0)
        if item.get("enabled") and item["template_id"] in primary_ids
    ]
    return {
        "enabled": mini_service.enabled(db, app_id),
        "app_id": mini_service.appid(db, app_id),
        "ad_unit_id": mini_service.ad_unit_id(),
        "subscribe_templates": templates,
    }


@router.post("/login")
def login(payload: LoginPayload, request: Request, db: Session = Depends(get_db)):
    try:
        return mini_service.login(
            db,
            payload.code,
            ip=_ip(request),
            user_agent=request.headers.get("user-agent", ""),
            app_id=payload.app_id,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.get("/albums")
def albums(token: str = Depends(_mini_token), db: Session = Depends(get_db)):
    session = _session(token, db)
    return {"albums": mini_service.list_albums(db, session)}


@router.get("/status")
def status(token: str = Depends(_mini_token), db: Session = Depends(get_db)):
    session = _session(token, db)
    return mini_service.status(db, session)


@router.post("/subscribe")
def subscribe(
    payload: SubscribePayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return notify_service.record_mini_consent(
            db,
            session,
            [item.model_dump() for item in payload.items],
            page=payload.page,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/unlock/nonce")
def create_nonce(
    payload: NoncePayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.create_nonce(db, session, payload.binding_id)
    except WechatError as exc:
        raise _fail(exc)


@router.post("/unlock")
def unlock(
    payload: UnlockPayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.unlock(
            db,
            session,
            payload.binding_id,
            payload.nonce,
            ad_unit_id_value=payload.ad_unit_id,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.get("/access/{binding_id}")
def access(
    binding_id: int,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.access(db, session, binding_id)
    except WechatError as exc:
        raise _fail(exc)
