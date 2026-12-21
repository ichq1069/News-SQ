from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.core.time import SHANGHAI_TZ
from backend.app.core.ttl_cache import TTLCache
from backend.app.models import User
from backend.app.api.ai import get_text_ai_client
from backend.app.services.ai_service import TextAiClient
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat import mini_notices as notice_service

router = APIRouter(prefix="/wechat", tags=["wechat-mini-notice"])
_TARGETS_CACHE = TTLCache(ttl_seconds=30.0, max_items=16)


class NoticePayload(BaseModel):
    title: str = ""
    body: str = ""
    level: str = "info"
    scope: str = "all"
    target_group_ids: Optional[list[int]] = None
    target_segments: Optional[list[str]] = None
    target_user_ids: Optional[list[int]] = None
    binding_id: Optional[int] = None
    show_inbox: bool = True
    show_popup: bool = False
    show_banner: bool = False
    popup_policy: str = "once"
    action_type: str = "none"
    action_value: str = ""
    enabled: bool = True
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None


class NoticeAiComposePayload(BaseModel):
    prompt: str = ""
    title: str = ""
    body: str = ""
    segment_label: str = ""


def _text_model_context(db: Session, current_user: User):
    from sqlalchemy import select

    from backend.app.core.security import decrypt_text
    from backend.app.models import ModelConfig

    config = db.scalars(
        select(ModelConfig).where(
            ModelConfig.user_id == current_user.id,
            ModelConfig.model_type == "text",
            ModelConfig.is_default.is_(True),
        )
    ).first()
    if config is None:
        config = db.scalars(
            select(ModelConfig)
            .join(User, User.id == ModelConfig.user_id)
            .where(
                User.role == "admin",
                ModelConfig.model_type == "text",
                ModelConfig.is_default.is_(True),
            )
            .order_by(ModelConfig.id.asc())
        ).first()
    if config is None:
        config = db.scalars(
            select(ModelConfig)
            .where(
                ModelConfig.user_id == current_user.id,
                ModelConfig.model_type == "text",
            )
            .order_by(ModelConfig.id.desc())
        ).first()
    if config is None:
        raise HTTPException(status_code=400, detail="尚未配置默认文本模型，请先在「模型配置」中设置默认文本模型")
    api_key = decrypt_text(config.encrypted_api_key) if config.encrypted_api_key else ""
    return config, api_key


def _fail(exc: notice_service.NoticeError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


def _naive(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return value


def _payload_dict(payload: NoticePayload) -> dict[str, Any]:
    data = payload.model_dump()
    data["start_at"] = _naive(payload.start_at)
    data["end_at"] = _naive(payload.end_at)
    return data


def _mini_token(
    x_mini_token: str = Header(default="", alias="X-Mini-Token"),
    authorization: str = Header(default=""),
) -> str:
    if x_mini_token:
        return x_mini_token
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def _mini_user_id(token: str) -> int:
    if not token:
        raise HTTPException(status_code=401, detail="缺少小程序登录凭证")
    session = mini_service.read_session(token)
    if session is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    user_id = int(session.get("uid") or 0)
    if not user_id:
        raise HTTPException(status_code=401, detail="请先登录")
    return user_id


# ---------------- admin ----------------


@router.get("/mini-admin/notices")
def admin_list(
    keyword: str = "",
    scope: str = "",
    enabled: Optional[bool] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return notice_service.list_admin(db, page=page, page_size=page_size, scope=scope, keyword=keyword, enabled=enabled)


@router.get("/mini-admin/notice-targets")
def admin_targets(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _TARGETS_CACHE.get_or_set("notice_targets", lambda: notice_service.admin_targets(db))


@router.post("/mini-admin/notices/ai-compose")
def admin_ai_compose(
    payload: NoticeAiComposePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
    text_ai_client: TextAiClient = Depends(get_text_ai_client),
) -> dict[str, Any]:
    prompt = (payload.prompt or "").strip()
    title = (payload.title or "").strip()
    body = (payload.body or "").strip()
    if not prompt and not title and not body:
        raise HTTPException(status_code=400, detail="请先输入通知要点或填写标题/内容")
    if len(prompt) > 2000:
        raise HTTPException(status_code=400, detail="输入内容过长，请精简到 2000 字以内")
    model_config, api_key = _text_model_context(db, current_user)
    try:
        return text_ai_client.compose_mini_notice(
            model_config=model_config,
            api_key=api_key,
            prompt=prompt or "请根据当前标题和内容润色完善通知",
            title=title,
            body=body,
            segment_label=(payload.segment_label or "").strip()[:64],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"AI 生成通知失败: {exc}") from exc


@router.post("/mini-admin/notices")
def admin_create(
    payload: NoticePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return notice_service.create_notice(db, _payload_dict(payload), created_by=current_user.id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.put("/mini-admin/notices/{notice_id}")
def admin_update(
    notice_id: int,
    payload: NoticePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return notice_service.update_notice(db, notice_id, _payload_dict(payload))
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.delete("/mini-admin/notices/{notice_id}")
def admin_delete(
    notice_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return notice_service.delete_notice(db, notice_id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


# ---------------- mini ----------------


@router.get("/mini/notices")
def mini_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_id = _mini_user_id(token)
    try:
        return notice_service.list_inbox(db, user_id, page=page, page_size=page_size)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.get("/mini/notices/unread-count")
def mini_unread(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_id = _mini_user_id(token)
    try:
        return notice_service.unread_count(db, user_id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.get("/mini/notices/popup")
def mini_popup(
    binding_id: Optional[int] = None,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_id = _mini_user_id(token)
    try:
        return notice_service.list_popup(db, user_id, binding_id=binding_id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.get("/mini/notices/album/{binding_id}")
def mini_album_banner(
    binding_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return notice_service.list_album_banner(db, binding_id)


@router.post("/mini/notices/read-all")
def mini_read_all(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_id = _mini_user_id(token)
    try:
        return notice_service.mark_all_read(db, user_id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.post("/mini/notices/{notice_id}/read")
def mini_read(
    notice_id: int,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_id = _mini_user_id(token)
    try:
        return notice_service.mark_read(db, user_id, notice_id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc


@router.post("/mini/notices/{notice_id}/dismiss")
def mini_dismiss(
    notice_id: int,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_id = _mini_user_id(token)
    try:
        return notice_service.dismiss(db, user_id, notice_id)
    except notice_service.NoticeError as exc:
        raise _fail(exc) from exc
