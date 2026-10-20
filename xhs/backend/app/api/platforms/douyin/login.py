from __future__ import annotations

import json
import threading
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import PlatformAccount, User
from backend.app.platforms.douyin import adapter
from backend.app.platforms.douyin.loader import DouyinVendorImportError
from backend.app.services.account_service import upsert_platform_account_from_login
from backend.app.api.platforms.douyin._common import serialize_account

router = APIRouter(prefix="/douyin/login", tags=["douyin-login"])

_SESSION_TTL_SECONDS = 600
_qr_sessions: dict[str, dict[str, Any]] = {}
_sms_sessions: dict[str, dict[str, Any]] = {}
_sessions_lock = threading.Lock()


def _qr_to_data_url(qr_url: str) -> str:
    """Render a QR code PNG (data URL) from the douyin login QR URL."""
    import base64
    import io

    import qrcode

    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(qr_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


class SmsSendRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=20)


class SmsLoginRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=20)
    code: str = Field(min_length=4, max_length=12)
    session_id: str = Field(min_length=1)


def _prune_expired(sessions: dict[str, dict[str, Any]]) -> None:
    now = time.time()
    expired = [key for key, value in sessions.items() if now - value.get("created_at", 0) > _SESSION_TTL_SECONDS]
    for key in expired:
        sessions.pop(key, None)


def _persist_login(db: Session, user_id: int, auth) -> PlatformAccount:
    DouyinAPI, _, _ = adapter._apis()
    sec_uid = DouyinAPI.get_my_sec_uid(auth)
    user_url = f"https://www.douyin.com/user/{sec_uid}"
    info = DouyinAPI.get_user_info(auth, user_url).get("user") or {}
    bundle = adapter.bundle_from_auth(auth)
    account, _ = upsert_platform_account_from_login(
        db=db,
        user_id=user_id,
        platform="douyin",
        sub_type="web",
        user_info={
            "external_user_id": sec_uid,
            "nickname": str(info.get("nickname") or ""),
            "avatar_url": adapter._first_url(info.get("avatar_thumb") or info.get("avatar_medium")),
        },
        cookies_text=json.dumps(bundle, ensure_ascii=False, separators=(",", ":")),
    )
    db.commit()
    db.refresh(account)
    return account


@router.post("/qr")
def start_qr(
    current_user: User = Depends(get_current_user),
):
    try:
        adapter._apis()
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    session_id = uuid.uuid4().hex
    session: dict[str, Any] = {
        "status": "pending",
        "qr_url": "",
        "qr_image_data_url": "",
        "error": "",
        "bundle": None,
        "user_id": current_user.id,
        "created_at": time.time(),
    }
    with _sessions_lock:
        _prune_expired(_qr_sessions)
        _qr_sessions[session_id] = session

    def on_qrcode(qr_url: str) -> None:
        session["qr_url"] = qr_url
        try:
            session["qr_image_data_url"] = _qr_to_data_url(qr_url)
        except Exception:
            session["qr_image_data_url"] = ""

    def on_success(_auth, bundle: dict[str, Any]) -> None:
        session["bundle"] = bundle
        session["status"] = "confirmed"

    def on_error(message: str) -> None:
        session["status"] = "error"
        session["error"] = message

    thread = threading.Thread(
        target=adapter.run_qr_login,
        kwargs={"on_qrcode": on_qrcode, "on_success": on_success, "on_error": on_error},
        daemon=True,
    )
    thread.start()
    return {"session_id": session_id}


@router.get("/qr/{session_id}/status")
def qr_status(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    with _sessions_lock:
        session = _qr_sessions.get(session_id)
    if session is None or session.get("user_id") != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found or expired")

    payload: dict[str, Any] = {
        "status": session.get("status", "pending"),
        "qr_url": session.get("qr_url", ""),
        "qr_image_data_url": session.get("qr_image_data_url", ""),
        "error": session.get("error", ""),
    }
    if session.get("status") == "confirmed" and session.get("bundle"):
        if session.get("account_id") is None:
            auth = adapter.auth_from_bundle(session["bundle"])
            account = _persist_login(db, current_user.id, auth)
            session["account_id"] = account.id
            session["account"] = serialize_account(account)
        payload["account_id"] = session.get("account_id")
        payload["account"] = session.get("account")
    return payload


@router.post("/sms/send")
def sms_send(
    payload: SmsSendRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        adapter._apis()
        auth, _response = adapter.start_phone_login(payload.phone)
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    session_id = uuid.uuid4().hex
    with _sessions_lock:
        _prune_expired(_sms_sessions)
        _sms_sessions[session_id] = {
            "auth": auth,
            "phone": payload.phone,
            "user_id": current_user.id,
            "created_at": time.time(),
        }
    return {"session_id": session_id}


@router.post("/sms/login")
def sms_login(
    payload: SmsLoginRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    with _sessions_lock:
        session = _sms_sessions.get(payload.session_id)
    if session is None or session.get("user_id") != current_user.id or session.get("phone") != payload.phone:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found or expired")
    try:
        auth = adapter.complete_phone_login(payload.phone, payload.code, session.get("auth"))
        account = _persist_login(db, current_user.id, auth)
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    with _sessions_lock:
        _sms_sessions.pop(payload.session_id, None)
    return serialize_account(account)
