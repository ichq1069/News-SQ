from __future__ import annotations

import hmac
import json
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.services import telegram_sync as tg

router = APIRouter(prefix="/telegram-sync", tags=["telegram-sync"])
settings_router = APIRouter(prefix="/settings", tags=["settings"])


class TelegramConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    auto_sync: Optional[bool] = None
    video_auto_sync: Optional[bool] = None
    ins_auto_sync: Optional[bool] = None
    x_auto_sync: Optional[bool] = None
    bot_token: Optional[str] = Field(default=None, max_length=256)
    chat_id: Optional[str] = Field(default=None, max_length=64)
    chat_ids: Optional[dict[str, str]] = None
    proxy: Optional[str] = Field(default=None, max_length=512)
    timeout: Optional[int] = Field(default=None, ge=5, le=120)
    base_api_url: Optional[str] = Field(default=None, max_length=256)
    file_proxy_url: Optional[str] = Field(default=None, max_length=512)
    ingest_enabled: Optional[bool] = None
    ingest_chat_ids: Optional[list[str]] = Field(default=None, max_length=50)


class RunSyncRequest(BaseModel):
    note_ids: Optional[list[int]] = Field(default=None, max_length=500)
    asset_ids: Optional[list[int]] = Field(default=None, max_length=500)
    force: bool = False
    limit: Optional[int] = Field(default=None, ge=1, le=5000)


@settings_router.get("/telegram")
def get_telegram_config(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = tg.get_setting_row(db, user_id=current_user.id, create=True)
    return tg.serialize_setting(row)


@settings_router.put("/telegram")
def update_telegram_config(
    payload: TelegramConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        row = tg.save_setting(
            db,
            user_id=current_user.id,
            enabled=payload.enabled,
            auto_sync=payload.auto_sync,
            video_auto_sync=payload.video_auto_sync,
            ins_auto_sync=payload.ins_auto_sync,
            x_auto_sync=payload.x_auto_sync,
            bot_token=payload.bot_token,
            chat_id=payload.chat_id,
            chat_ids=payload.chat_ids,
            proxy=payload.proxy,
            timeout=payload.timeout,
            base_api_url=payload.base_api_url,
            file_proxy_url=payload.file_proxy_url,
            ingest_enabled=payload.ingest_enabled,
            ingest_chat_ids=payload.ingest_chat_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return tg.serialize_setting(row)


@settings_router.get("/telegram/ingest-status")
def telegram_ingest_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from backend.app.services.telegram_ingest import ingest_status

    return ingest_status(db)


@settings_router.post("/telegram/test")
def test_telegram_config(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return tg.test_connection(db, current_user.id)



class RunVideoSyncRequest(BaseModel):
    note_ids: Optional[list[int]] = Field(default=None, max_length=500)
    asset_ids: Optional[list[int]] = Field(default=None, max_length=500)
    delivery: Literal["server", "direct"] = "server"
    force: bool = False
    limit: Optional[int] = Field(default=None, ge=1, le=5000)


class ChatIdPayload(BaseModel):
    chat_id: str = Field(min_length=1, max_length=64)

@settings_router.post("/telegram/resolve-chat")
def resolve_telegram_chat(
    payload: ChatIdPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """getChat 校验群/频道 ID 并返回标题，供前端验证后加入候选下拉单选。"""
    import requests as _requests

    chat_id = (payload.chat_id or "").strip()
    if not chat_id:
        raise HTTPException(status_code=400, detail="chat_id required")
    row = tg.get_setting_row(db, user_id=current_user.id, create=False)
    token = tg.get_bot_token(row) if row is not None else ""
    if not row or not token:
        raise HTTPException(status_code=503, detail="bot_token_missing")
    base = tg._api_base(row)
    proxies = tg._proxies(row.proxy or "")
    try:
        resp = _requests.get(
            f"{base}/getChat",
            params={"chat_id": chat_id},
            timeout=(5, 20),
            proxies=proxies,
        )
        data = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=tg._scrub_with_token(str(exc), token))
    if not isinstance(data, dict) or not data.get("ok"):
        desc = str((data or {}).get("description") or "getChat failed") if isinstance(data, dict) else "getChat failed"
        raise HTTPException(status_code=422, detail=tg._scrub_with_token(desc, token))
    chat = (data.get("result") or {})
    ctype = str(chat.get("type") or "")
    if ctype not in ("group", "supergroup", "channel"):
        raise HTTPException(status_code=422, detail=f"不是群/频道类型（type={ctype or 'unknown'}）")
    return {
        "id": str(chat.get("id")),
        "title": str(chat.get("title") or chat.get("username") or ""),
        "type": ctype,
    }


@router.post("/ingest-webhook/{token}")
async def telegram_ingest_webhook(token: str, request: Request, background: BackgroundTasks):
    """Telegram webhook：校验后原样转发给 teleup，同时处理 SQ 群媒体入库。"""
    from backend.app.services import telegram_ingest

    expected = telegram_ingest.webhook_token()
    if not hmac.compare_digest(str(token), expected):
        raise HTTPException(status_code=404, detail="Not Found")
    incoming_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if incoming_secret and not hmac.compare_digest(incoming_secret, expected):
        raise HTTPException(status_code=401, detail="invalid secret token")
    body = await request.body()
    # 本服务自己转发过来的 update 不再转发，避免自循环
    if request.headers.get("X-SQ-Forwarded", "") != "1":
        background.add_task(telegram_ingest.forward_raw_update, body)
    try:
        update = json.loads(body) if body else {}
    except Exception:
        update = {}
    if isinstance(update, dict) and update:
        background.add_task(telegram_ingest.process_webhook_update, update)
    return {"ok": True}


@router.post("/run")
def run_telegram_sync(
    payload: RunSyncRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # touch row 确保已初始化
    tg.get_setting_row(db, user_id=current_user.id, create=True)
    result = tg.run_sync_background(
        current_user.id,
        note_ids=payload.note_ids,
        asset_ids=payload.asset_ids,
        force=payload.force,
        trigger="manual",
        limit=payload.limit,
    )
    if not result.get("ok"):
        detail = result.get("error") or "failed"
        code = 400 if detail in ("telegram_disabled", "telegram_misconfigured") else 500
        raise HTTPException(status_code=code, detail=detail)
    return result


@router.post("/videos")
def run_video_sync(
    payload: RunVideoSyncRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """同步视频：server=先下载到服务器再上传，direct=Telegram 直接拉取公网地址。"""
    tg.get_setting_row(db, user_id=current_user.id, create=True)
    if not payload.note_ids and not payload.asset_ids:
        raise HTTPException(status_code=400, detail="note_ids or asset_ids required")
    trigger = "video_direct" if payload.delivery == "direct" else "video_server"
    result = tg.run_sync_background(
        current_user.id,
        note_ids=payload.note_ids,
        asset_ids=payload.asset_ids,
        force=payload.force,
        trigger=trigger,
        limit=payload.limit,
        asset_types=("video",),
        require_cloud_marked=False,
        delivery=payload.delivery,
    )
    if not result.get("ok"):
        detail = result.get("error") or "failed"
        code = 400 if detail in ("telegram_disabled", "telegram_misconfigured") else 500
        raise HTTPException(status_code=code, detail=detail)
    return result


@router.get("/history")
def telegram_history(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
):
    return tg.list_batches(page=max(page, 1), page_size=min(max(page_size, 1), 100), user_id=current_user.id)


@router.get("/batches/{batch_id}")
def telegram_batch_detail(
    batch_id: int,
    page: int = 1,
    page_size: int = 50,
    current_user: User = Depends(get_current_user),
):
    detail = tg.get_batch_detail(
        batch_id, page=max(page, 1), page_size=min(max(page_size, 1), 200), user_id=current_user.id
    )
    if detail.get("error") == "not_found":
        raise HTTPException(status_code=404, detail="Batch not found")
    return detail


@router.post("/batches/{batch_id}/retry-failed")
def telegram_retry_failed(
    batch_id: int,
    current_user: User = Depends(get_current_user),
):
    result = tg.retry_failed(batch_id, current_user.id)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error") or "retry_failed")
    return result


@router.post("/batches/{batch_id}/cancel")
def telegram_cancel_batch(
    batch_id: int,
    current_user: User = Depends(get_current_user),
):
    result = tg.request_cancel(batch_id, current_user.id)
    if not result.get("ok"):
        detail = result.get("error") or "cancel_failed"
        code = 404 if detail == "not_found" else 400
        raise HTTPException(status_code=code, detail=detail)
    return result
