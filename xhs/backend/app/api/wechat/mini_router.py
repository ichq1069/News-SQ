from __future__ import annotations

import base64
import binascii
import hmac
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin, get_current_user
from backend.app.models import User, WechatAlbumBinding, WechatMiniAd, WechatMiniCaptureEvent, WechatMiniUser
from backend.app.services.wechat import image_detail as image_detail_service
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat import mini_ads
from backend.app.services.wechat import mini_assets
from backend.app.services.wechat import mini_capture as mini_capture_service
from backend.app.services.wechat import mini_growth
from backend.app.services.wechat import mini_ops as mini_ops_service
from backend.app.services.wechat import mini_pages as mini_page_service
from backend.app.services.wechat import mini_profile
from backend.app.services.wechat import mini_style
from backend.app.services.wechat import mini_tabbar as mini_tabbar_service
from backend.app.services.wechat import mini_ui as mini_ui_service
from backend.app.services.wechat import mini_qr
from backend.app.services.wechat import notifications as notify_service
from backend.app.services.wechat.errors import WechatError

router = APIRouter(prefix="/wechat/mini", tags=["wechat-mini"])


class LoginPayload(BaseModel):
    code: str = Field(min_length=4, max_length=256)
    app_id: str = Field(default="", max_length=64)
    scene: str = Field(default="", max_length=64)
    launch_scene: str = Field(default="", max_length=16)


class SceneScanPayload(BaseModel):
    scene: str = Field(default="", max_length=64)


class CaptureReportPayload(BaseModel):
    page: str = Field(default="", max_length=128)
    kind: str = Field(default="", max_length=32)
    ts: int = Field(default=0)


class NoncePayload(BaseModel):
    binding_id: int = Field(ge=0)
    scene: str = Field(default="", max_length=32)
    lt: str = Field(default="", max_length=64)
    qid: int = Field(default=0, ge=0)


class GroupSwitchPayload(BaseModel):
    group_id: int = Field(ge=1)


class UnlockPayload(BaseModel):
    binding_id: int = Field(ge=0)
    nonce: str = Field(min_length=8, max_length=128)
    ad_unit_id: str = Field(default="", max_length=64)
    scene: str = Field(default="", max_length=32)
    lt: str = Field(default="", max_length=64)
    qid: int = Field(default=0, ge=0)


class ClickPayload(BaseModel):
    binding_id: int = Field(ge=0)
    nonce: str = Field(min_length=8, max_length=128)
    scene: str = Field(default="", max_length=32)

class AdFailPayload(BaseModel):
    binding_id: int = Field(ge=0)
    nonce: str = Field(min_length=8, max_length=128)
    ad_unit_id: str = Field(default="", max_length=64)
    scene: str = Field(default="", max_length=32)
    lt: str = Field(default="", max_length=64)
    qid: int = Field(default=0, ge=0)
    error: str = Field(default="", max_length=200)


class SubscribeItem(BaseModel):
    template_id: str = Field(min_length=1, max_length=128)
    status: str = Field(pattern="^(accept|reject|ban)$")


class SubscribePayload(BaseModel):
    items: list[SubscribeItem] = Field(default_factory=list)
    page: str = Field(default="", max_length=255)
    button_key: str = Field(default="", max_length=32)


class AlbumCodePayload(BaseModel):
    code: str = Field(min_length=1, max_length=32)


class InviteClaimPayload(BaseModel):
    inviter_uid: str = ""


class ReviewActionPayload(BaseModel):
    action: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(default="", max_length=200)


class BatchReviewPayload(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    action: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(default="", max_length=200)


class AdminBindingUpdatePayload(BaseModel):
    album_name: Optional[str] = Field(default=None, max_length=128)
    keyword: Optional[str] = Field(default=None, max_length=64)
    match_type: Optional[str] = Field(default=None, pattern="^(exact|contains)$")
    priority: Optional[int] = None
    link_mode: Optional[str] = Field(default=None, max_length=32)
    date_mode: Optional[str] = Field(default=None, max_length=32)
    enabled: Optional[bool] = None
    searchable: Optional[bool] = None
    search_visible: Optional[bool] = None
    in_wechat_browsing: Optional[bool] = None
    unlock_open_mode: Optional[str] = Field(default=None, pattern="^(miniapp|browser|both)$")
    account_scope: Optional[str] = Field(default=None, pattern="^(single|all)$")
    group_ids: Optional[list[int]] = None
    ad_exempt_group_ids: Optional[list[int]] = None
    ad_enabled: Optional[bool] = None
    code_enabled: Optional[bool] = None
    entry_scenes: Optional[str] = Field(default=None, max_length=255)
    clients: Optional[str] = Field(default=None, max_length=64)
    access_mode: Optional[str] = Field(default=None, pattern="^(any|qr_only)$")
    app_only: Optional[bool] = None
    photo_api_base: Optional[str] = Field(default=None, max_length=255)
    photo_api_mode: Optional[str] = Field(default=None, pattern="^(off|proxy|album)$")


class AdminAlbumUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=128)
    permission: Optional[str] = Field(default=None, pattern="^(public|private|restricted)$")
    access_password: Optional[str] = Field(default=None, max_length=64)
    cover_image: Optional[str] = Field(default=None, max_length=32)
    allow_tourist_upload: Optional[bool] = None
    domain_slug: Optional[str] = Field(default=None, max_length=32)


class AdminNoteMergePayload(BaseModel):
    image_ids: list[str] = Field(default_factory=list, max_length=200)
    text: str = Field(default="", max_length=2000)


class AdminImageSchedulePayload(BaseModel):
    image_ids: list[str] = Field(default_factory=list, max_length=200)
    day: str = Field(default="", max_length=10)


class AdminIntermediatePayload(BaseModel):
    ids: list[int] = Field(default_factory=list, max_length=200)
    day: str = Field(default="", max_length=10)


class AdminReviewModePayload(BaseModel):
    app_id: str = ""
    review_version: str = Field(default="", max_length=32)


class ProfilePayload(BaseModel):
    nickname: Optional[str] = Field(default=None, max_length=32)
    custom_fields: Optional[dict[str, Any]] = None
    qq: Optional[str] = Field(default=None, max_length=32)
    password: Optional[str] = Field(default=None, max_length=128)
    old_password: Optional[str] = Field(default=None, max_length=128)


class ProfileFieldPayload(BaseModel):
    key: str = Field(default="", max_length=32)
    label: str = Field(min_length=1, max_length=32)
    field_type: str = Field(default="text", max_length=16)
    options: list[str] = Field(default_factory=list)
    required: bool = False
    enabled: bool = True
    sort_order: int = 0


class AvatarPayload(BaseModel):
    data: str = Field(min_length=16, max_length=12_000_000)
    filename: str = Field(default="", max_length=128)


class BackgroundPayload(BaseModel):
    data: str = Field(min_length=16, max_length=12_000_000)
    filename: str = Field(default="", max_length=128)


class AlbumImageBase64Payload(BaseModel):
    data: str = Field(min_length=16, max_length=28_000_000)
    filename: str = Field(default="", max_length=128)
    qq: str = Field(default="", max_length=64)


class BrokenImagePayload(BaseModel):
    reason: str = Field(default="preview", max_length=16)


class ParsePreviewPayload(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class ParseStorePayload(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    indexes: list[int] = Field(default_factory=list)


class OriginalFromSourcePayload(BaseModel):
    source_page_url: str = Field(min_length=8, max_length=2048)
    index: int = Field(default=0, ge=0, le=200)
    source_image_id: str = Field(default="", max_length=128)
    expected_count: int = Field(default=0, ge=0, le=500)


class SourceMetaPayload(BaseModel):
    source_page_url: str = Field(min_length=8, max_length=2048)
    source_index: int = Field(default=0, ge=0, le=500)
    source_image_id: str = Field(default="", max_length=128)
    source_image_count: int = Field(default=0, ge=0, le=500)


class ReviewCallbackPayload(BaseModel):
    album_id: str = Field(default="", max_length=64)
    image_id: str = Field(default="", max_length=64)
    image_name: str = Field(default="", max_length=255)
    status: str = Field(default="", max_length=16)
    reason: str = Field(default="", max_length=255)
    uploader_email: str = Field(default="", max_length=255)


class AdPayload(BaseModel):
    name: str = Field(default="", max_length=64)
    ad_unit_id: str = Field(min_length=4, max_length=64)
    kind: str = Field(default="rewarded", max_length=16)
    weight: int = Field(default=10, ge=0, le=100000)
    enabled: bool = True
    remark: str = Field(default="", max_length=255)


class AdUpdatePayload(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    ad_unit_id: str | None = Field(default=None, min_length=4, max_length=64)
    kind: str | None = Field(default=None, max_length=16)
    weight: int | None = Field(default=None, ge=0, le=100000)
    enabled: bool | None = None
    remark: str | None = Field(default=None, max_length=255)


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


def _optional_identity(token: str, db: Session) -> tuple[str, str]:
    """扫码上报用：有效登录返回 (uid展示串, subject_hash)，否则空串。"""
    if not token:
        return "", ""
    try:
        payload = mini_service.read_session(token)
    except Exception:
        return "", ""
    if not payload:
        return "", ""
    subject = str(payload.get("sh") or "")
    raw_uid = payload.get("uid")
    display_uid = ""
    try:
        from backend.app.models import WechatMiniUser

        user = db.get(WechatMiniUser, int(raw_uid)) if raw_uid else None
        if user is not None and user.uid:
            display_uid = str(user.uid)
    except Exception:
        display_uid = ""
    if not display_uid and raw_uid:
        display_uid = str(raw_uid)
    return display_uid, subject


def _review_callback_token() -> str:
    token = (os.getenv("STB_SERVICE_TOKEN") or "").strip()
    if token:
        return token
    path = (os.getenv("STB_SERVICE_TOKEN_FILE") or "/opt/xhs/.stb_service_token").strip()
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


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
    units = mini_service.ad_units(db, "rewarded")
    return {
        "enabled": mini_service.enabled(db, app_id),
        "app_id": mini_service.appid(db, app_id),
        "ad_unit_id": (units[0]["ad_unit_id"] if units else mini_service.ad_unit_id()),
        "ad_units": units,
        "subscribe_templates": templates,
    }


@router.get("/page/version")
def page_version(
    page_key: str = "home",
    app_id: str = "",
    client_version: str = "",
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = mini_service.read_session(token) if token else None
    return mini_page_service.published_version(
        db,
        app_id=app_id,
        page_key=page_key,
        client_version=client_version,
        session=session,
    )


@router.get("/ui")
def ui_config(
    app_id: str = "",
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return mini_ui_service.public_config(db, app_id=app_id)


@router.get("/tabbar")
def tabbar_config(
    app_id: str = "",
    client_version: str = "",
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = mini_service.read_session(token) if token else None
    return mini_tabbar_service.public_tab_config(
        db, app_id=app_id, client_version=client_version, session=session
    )


@router.get("/page")
def page_config(
    page_key: str = "home",
    app_id: str = "",
    client_version: str = "",
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = mini_service.read_session(token) if token else None
    try:
        return mini_page_service.public_config(db, app_id=app_id, page_key=page_key, session=session, client_version=client_version)
    except mini_page_service.PageAccessDenied as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "page_forbidden", "mode": exc.mode, "message": exc.message},
        ) from exc


@router.get("/page/access")
def page_access(
    page_key: str = "home",
    app_id: str = "",
    client_version: str = "",
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = mini_service.read_session(token) if token else None
    try:
        key = mini_page_service._page_key(page_key)
    except ValueError:
        key = "home"
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        return {"page_key": key, "allowed": True, "mode": "public", "reason": ""}
    is_review = mini_page_service.effective_is_review(db, account.id, client_version, session)
    # 审核版本：仅放行 review 和 mine 页面，其余拒绝
    if is_review:
        if key == "home":
            return {"page_key": key, "allowed": True, "mode": "public", "reason": "", "is_review": True}
        if key in ("review", "mine"):
            return {"page_key": key, "allowed": True, "mode": "public", "reason": "", "is_review": True}
        return {"page_key": key, "allowed": False, "mode": "review_locked", "reason": "审核模式下仅开放部分页面", "is_review": True}
    # 审核版本对首页直接放行，避免被线上首页的授权模式拦截
    if key == "home":
        resolved = mini_page_service._resolve_home_page_key(db, account.id, client_version, session)
        if resolved != "home":
            return {"page_key": key, "allowed": True, "mode": "public", "reason": "", "is_review": True}
    return {"page_key": key, **mini_page_service.access_state(db, account.id, key, session)}


@router.get("/bind/official")
def official_bind(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    return mini_service.official_bind_info(db, session)


@router.get("/points")
def point_state(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return mini_growth.point_state(db, uid)


@router.get("/points/calendar")
def point_calendar(
    month: str = "",
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return mini_growth.point_calendar(db, uid, month)


@router.post("/invite/claim")
def invite_claim(
    payload: InviteClaimPayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return mini_growth.claim_invite(db, uid, payload.inviter_uid)


@router.post("/points/checkin")
def point_checkin(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    double = bool(payload.get("double"))
    if double:
        try:
            mini_growth.verify_ad_token(uid, str(payload.get("ad_nonce") or ""))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return mini_growth.checkin(db, uid, double=double)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/points/checkin/makeup")
def point_checkin_makeup(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        return mini_growth.makeup_checkin(
            db,
            uid,
            str(payload.get("date") or ""),
            str(payload.get("source") or "card"),
            str(payload.get("ad_nonce") or ""),
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tasks")
def daily_tasks(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    state = mini_growth.list_tasks(db, uid)
    units = [u for u in mini_ads.ad_units(db, "rewarded") if u.get("ad_unit_id")]
    if not state.get("ad_unit_id") and units:
        state["ad_unit_id"] = units[0]["ad_unit_id"]
    state["ad_units"] = [u["ad_unit_id"] for u in units]
    return state


@router.post("/tasks/report")
def report_daily_task(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        return mini_growth.report_task(
            db, uid,
            str(payload.get("task_id") or ""),
            payload.get("payload") if isinstance(payload.get("payload"), dict) else {},
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/brandcode")
def brand_code_image(
    scene: str = Query(default="home", max_length=32),
    page: str = Query(default="", max_length=128),
    width: int = Query(default=430, ge=280, le=1280),
) -> Response:
    """样机导出用小程序码 PNG。免鉴权，进程内缓存 12 小时。"""
    try:
        data = mini_qr.brand_code(scene=scene, page=page, width=width)
    except WechatError as exc:
        raise HTTPException(status_code=502, detail=exc.message or "小程序码生成失败") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="小程序码生成失败") from exc
    media_type = "image/png"
    if data[:3] == b"\xff\xd8\xff":
        media_type = "image/jpeg"
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=43200", "Content-Disposition": "inline"},
    )


@router.get("/points/spend-items")
def point_spend_items(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return mini_growth.list_spend_items(db, uid)


@router.post("/points/spend")
def point_spend(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        return mini_growth.spend_points(
            db, uid,
            str(payload.get("item_id") or ""),
            int(payload.get("quantity") or 1),
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/medals")
def medal_wall(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    user = db.get(WechatMiniUser, uid)
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return mini_style.style_payload(db, user)


@router.post("/medals/refresh")
def medal_refresh(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    user = db.get(WechatMiniUser, uid)
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return mini_style.style_payload(db, user)


@router.get("/frames")
def frame_list(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    user = db.get(WechatMiniUser, uid)
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    payload = mini_style.style_payload(db, user)
    return {
        "balance": payload.get("balance", 0),
        "items": payload.get("frames", []),
        "equipped_frame": payload.get("equipped_frame"),
    }


@router.post("/frames/{frame_id}/unlock")
def frame_unlock(
    frame_id: int,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    user = db.get(WechatMiniUser, uid)
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        return mini_style.buy_frame(db, user, frame_id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/frames/equip")
def frame_equip(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    user = db.get(WechatMiniUser, uid)
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    frame_id = int(payload.get("frame_id") or 0)
    try:
        if frame_id <= 0:
            if user.avatar_frame_id:
                user.avatar_frame_id = 0
                db.commit()
            return mini_style.style_payload(db, user)
        return mini_style.equip_frame(db, user, frame_id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/groups/redeem")
def group_redeem(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = mini_service.read_session(token) if token else None
    account = mini_service.resolve_account(db, str(payload.get("app_id") or ""))
    if account is None:
        raise HTTPException(status_code=404, detail="账号不存在")
    try:
        return mini_growth.redeem(db, account.id, session, str(payload.get("code") or ""))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/page/unlock")
def page_unlock(
    payload: dict[str, Any] = Body(default={}),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = mini_service.read_session(token) if token else None
    account = mini_service.resolve_account(db, str(payload.get("app_id") or ""))
    if account is None:
        raise HTTPException(status_code=404, detail="账号不存在")
    try:
        return mini_page_service.unlock_with_code(
            db,
            account.id,
            str(payload.get("page_key") or "home"),
            str(payload.get("code") or ""),
            session,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/assets/{account_id}/{file_name}")
def public_asset(account_id: int, file_name: str):
    try:
        path = mini_assets.asset_path(account_id, file_name)
    except mini_assets.AssetError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    suffix = path.suffix.lower()
    media_type = "image/jpeg" if suffix in (".jpg", ".jpeg") else f"image/{suffix.lstrip('.')}"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.post("/login")
def login(payload: LoginPayload, request: Request, db: Session = Depends(get_db)):
    try:
        return mini_service.login(
            db,
            payload.code,
            ip=_ip(request),
            user_agent=request.headers.get("user-agent", ""),
            app_id=payload.app_id,
            scene=payload.scene,
            launch_scene=payload.launch_scene,
        )
    except WechatError as exc:
        raise _fail(exc)

@router.post("/unlock/ad-failed")
def issue_ad_fail_code(
    payload: AdFailPayload,
    request: Request,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.issue_ad_fail_code(
            db,
            session,
            payload.binding_id,
            payload.nonce,
            ad_unit_id_value=payload.ad_unit_id,
            scene=payload.scene,
            error=payload.error,
            ip=_ip(request),
            user_agent=request.headers.get("user-agent", ""),
        )
    except WechatError as exc:
        raise _fail(exc)

class AlbumStayPayload(BaseModel):
    binding_id: int = Field(ge=0)
    seconds: int = Field(default=0, ge=0, le=3600)
    channel: str = Field(default="miniapp", pattern="^(miniapp|web)$")
    scene: str = Field(default="", max_length=32)


@router.post("/heartbeat")
def heartbeat(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.heartbeat(db, session)
    except WechatError as exc:
        raise _fail(exc)


@router.get("/admin/live")
def admin_live(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        mini_service.admin_guard(db, session)
        return mini_service.live_status(db)
    except WechatError as exc:
        raise _fail(exc)


@router.post("/album-stay")
def album_stay(
    payload: AlbumStayPayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.record_album_stay(
            db,
            session,
            payload.binding_id,
            payload.seconds,
            channel=payload.channel,
            scene=payload.scene,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/unlock/privilege")
def unlock_privilege(
    payload: NoncePayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.privileged_unlock(
            db,
            session,
            payload.binding_id,
            scene=payload.scene,
            link_token=payload.lt,
            qrcode_id=payload.qid,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.get("/access/{binding_id}")
def access(
    binding_id: int,
    lt: str = Query(default="", max_length=64),
    qid: int = Query(default=0, ge=0),
    scene: str = Query(default="", max_length=32),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
):
    session = _session(token, db)
    try:
        return mini_service.access(
            db, session, binding_id, link_token=lt, qrcode_id=qid, scene=scene
        )
    except WechatError as exc:
        raise _fail(exc)


@router.get("/notes/{note_id}")
def note_detail(
    note_id: int,
    app_id: str = "",
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.note_detail(db, session, note_id, app_id=app_id)
    except WechatError as exc:
        raise _fail(exc)


def _admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可管理广告位")


@router.get("/ads")
def list_ads(
    kind: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _admin(current_user)
    return {"items": mini_ads.list_ads(db, kind=kind)}


@router.post("/ads")
def create_ad(
    payload: AdPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _admin(current_user)
    try:
        return mini_ads.create_ad(db, **payload.model_dump())
    except WechatError as exc:
        raise _fail(exc)


@router.put("/ads/{ad_id}")
def update_ad(
    ad_id: int,
    payload: AdUpdatePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _admin(current_user)
    row = db.get(WechatMiniAd, ad_id)
    if row is None:
        raise HTTPException(status_code=404, detail="广告位不存在")
    try:
        return mini_ads.update_ad(db, row, **payload.model_dump(exclude_unset=True))
    except WechatError as exc:
        raise _fail(exc)


@router.delete("/ads/{ad_id}")
def delete_ad(
    ad_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _admin(current_user)
    row = db.get(WechatMiniAd, ad_id)
    if row is None:
        raise HTTPException(status_code=404, detail="广告位不存在")
    return mini_ads.disable_ad(db, row)


@router.post("/albums/{binding_id}/images/{image_id}/broken")
def mark_album_image_broken(
    binding_id: int,
    image_id: str,
    payload: BrokenImagePayload,
    scene: str = Query(default="", max_length=32),
    lt: str = Query(default="", max_length=64),
    qid: int = Query(default=0, ge=0),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.mark_album_image_broken(
            db,
            session,
            binding_id,
            image_id,
            scene=scene,
            link_token=lt,
            qrcode_id=qid,
            reason=payload.reason,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.get("/admin/duplicate-uploads")
def admin_duplicate_uploads(
    status: str = Query(default="pending", pattern="^(pending|joined|ignored)$"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_duplicate_uploads(
            db, session, status=status, page=page, limit=limit
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/admin/duplicate-uploads/{request_id}/decision")
def admin_decide_duplicate(
    request_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    action = str(payload.get("action") or "")
    try:
        return mini_service.admin_decide_duplicate(db, session, request_id, action=action)
    except WechatError as exc:
        raise _fail(exc)


@router.get("/admin/broken-images")
def admin_broken_summary(
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_broken_summary(db, session)
    except WechatError as exc:
        raise _fail(exc)


@router.get("/admin/download-lookup")
def admin_download_lookup(
    image_id: str = Query(min_length=1, max_length=128),
    album_id: str = Query(default="", max_length=128),
    binding_id: int = Query(default=0, ge=0),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        mini_service.admin_guard(db, session)
        from backend.app.services.wechat.download_info import lookup_download

        return lookup_download(
            db,
            image_id=image_id,
            album_id=album_id,
            binding_id=binding_id,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.get("/admin/bindings/{binding_id}/broken-images")
def admin_album_broken_images(
    binding_id: int,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_album_broken_images(
            db, session, binding_id, page=page, limit=limit
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/admin/bindings/{binding_id}/images/{image_id}/refresh-source")
def admin_refresh_broken_image(
    binding_id: int,
    image_id: str,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_refresh_broken_image(db, session, binding_id, image_id)
    except WechatError as exc:
        raise _fail(exc)


@router.post("/admin/bindings/{binding_id}/images/{image_id}/original-from-source")
def admin_original_from_source(
    binding_id: int,
    image_id: str,
    payload: OriginalFromSourcePayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_original_from_source(
            db,
            session,
            binding_id,
            image_id,
            source_page_url=payload.source_page_url,
            index=payload.index,
            source_image_id=payload.source_image_id,
            expected_count=payload.expected_count,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/admin/bindings/{binding_id}/images/{image_id}/source-meta")
def admin_set_source_meta(
    binding_id: int,
    image_id: str,
    payload: SourceMetaPayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_set_source_meta(
            db,
            session,
            binding_id,
            image_id,
            source_page_url=payload.source_page_url,
            source_index=payload.source_index,
            source_image_id=payload.source_image_id,
            source_image_count=payload.source_image_count,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/admin/bindings/{binding_id}/parse/preview")
def admin_parse_preview(
    binding_id: int,
    payload: ParsePreviewPayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_parse_preview(
            db, session, binding_id, text=payload.text
        )
    except WechatError as exc:
        raise _fail(exc)


@router.post("/admin/bindings/{binding_id}/parse/store")
def admin_parse_store(
    binding_id: int,
    payload: ParseStorePayload,
    token: str = Depends(_mini_token),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = _session(token, db)
    try:
        return mini_service.admin_parse_store(
            db, session, binding_id, url=payload.url, indexes=payload.indexes
        )
    except WechatError as exc:
        raise _fail(exc)


# ---- 网页管理端：小程序渠道码（STB Web 后台通过服务账号调用）----


@router.get("/web/qrcodes")
def web_qrcodes(
    user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return mini_service.admin_sq_qrcodes(db, {"uid": user.id, "app_admin": True})
    except WechatError as exc:
        raise _fail(exc)


@router.post("/web/qrcodes")
def web_create_qrcode(
    payload: AdminQrcodeCreatePayload,
    user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return mini_service.admin_sq_create_qrcode(
            db,
            {"uid": user.id, "app_admin": True},
            name=payload.name,
            channel=payload.channel,
            account_id=payload.account_id,
            binding_id=payload.binding_id,
            qr_url=payload.qr_url,
            code_type=payload.code_type,
            page=payload.page,
        )
    except WechatError as exc:
        raise _fail(exc)


@router.put("/web/qrcodes/{qrcode_id}")
def web_update_qrcode(
    qrcode_id: int,
    payload: AdminQrcodeUpdatePayload,
    user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return mini_service.admin_sq_update_qrcode(
            db,
            {"uid": user.id, "app_admin": True},
            qrcode_id=qrcode_id,
            name=payload.name,
            enabled=payload.enabled,
            qr_url=payload.qr_url,
        )
    except WechatError as exc:
        raise _fail(exc)
