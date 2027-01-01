from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_gallery_user
from backend.app.core.login_throttle import ensure_login_allowed, record_login_failure, record_login_success
from backend.app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from backend.app.models import WechatAlbumBinding, WechatAccount, WechatMiniPage, WechatMiniUser
from backend.app.services.wechat import album_clients
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import image_detail as image_detail_service
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat import mini_growth, mini_notices, mini_pages
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.mini import _session_subject, _today_unlock

router = APIRouter(prefix="/app", tags=["user-app"])


def _fail(exc: WechatError) -> HTTPException:
    return HTTPException(status_code=400, detail=exc.as_dict())


def gallery_session(user: WechatMiniUser) -> dict[str, Any]:
    """与小程序同一 subject，解锁记录跨端共用。"""
    subject = user.unionid_hash or user.mini_openid_hash
    if not subject:
        subject = link_service.hmac_hex(f"gallery:{user.id}", "app_subject")
    return {
        "uid": int(user.id),
        "uh": user.unionid_hash or "",
        "moh": user.mini_openid_hash or "",
        "sh": subject,
        "sub": "app",
    }


class AppLoginPayload(BaseModel):
    qq: str = Field(min_length=5, max_length=32)
    password: str = Field(min_length=6, max_length=128)

    @model_validator(mode="before")
    @classmethod
    def _accept_username_alias(cls, data: Any) -> Any:
        if isinstance(data, dict) and "qq" not in data and data.get("username"):
            data = {**data, "qq": data["username"]}
        return data


class AppRefreshPayload(BaseModel):
    refresh_token: str = Field(min_length=1)


class UserResponse(BaseModel):
    id: int
    username: str
    role: str = "user"
    qq: str = ""


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: Optional[UserResponse] = None


def _serialize_user(user: WechatMiniUser) -> dict:
    return {
        "id": user.id,
        "username": user.qq or user.uid or str(user.id),
        "role": "user",
        "qq": user.qq or "",
    }


def _token_response(user: WechatMiniUser) -> dict:
    extra = {"kind": "gallery"}
    return {
        "access_token": create_access_token(user.id, extra),
        "refresh_token": create_refresh_token(user.id, extra),
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@router.post("/login")
def login(payload: AppLoginPayload, request: Request, db: Session = Depends(get_db)):
    qq = payload.qq.strip()
    ensure_login_allowed(request, qq, scope="app")
    user = db.scalar(select(WechatMiniUser).where(WechatMiniUser.qq == qq))
    if user is None or not user.password_hash or not verify_password(payload.password, user.password_hash):
        record_login_failure(request, qq, scope="app")
        raise HTTPException(status_code=401, detail="QQ 号或密码不正确")
    record_login_success(request, qq, scope="app")
    return _token_response(user)


class QrcodeStartResponse(BaseModel):
    challenge: str
    public_id: str
    scene: str = ""
    qr_png_base64: str = ""
    expires_in: int = 300
    poll_seconds: int = 2


class ChallengePayload(BaseModel):
    challenge: str = Field(min_length=8, max_length=256)


class QrcodeStatusPayload(BaseModel):
    challenge: str = Field(min_length=8, max_length=256)


class OaVerifyPayload(BaseModel):
    challenge: str = Field(min_length=8, max_length=256)
    code: str = Field(min_length=4, max_length=16)


@router.post("/login/qrcode/start")
def login_qrcode_start(request: Request, db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service
    from backend.app.services.wechat.errors import WechatError

    ip = request.client.host if request.client else ""
    ua = (request.headers.get("user-agent") or "")[:255]
    ua_hash = link_service.hmac_hex(ua, "ua") if ua else ""
    try:
        return app_login_service.start_qrcode(db, ip=ip, ua_hash=ua_hash)
    except WechatError as exc:
        raise _fail(exc)


@router.get("/login/qrcode/status")
def login_qrcode_status(challenge: str = Query(min_length=8, max_length=256), db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service

    try:
        return app_login_service.qrcode_status(db, challenge)
    except app_login_service.HTTPExceptionInvalid as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("/login/qrcode/complete")
def login_qrcode_complete(payload: ChallengePayload, db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service

    try:
        user = app_login_service.complete_qrcode(db, payload.challenge)
    except app_login_service.HTTPExceptionInvalid as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _token_response(user)


@router.post("/login/oa/start")
def login_oa_start(request: Request, db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service

    ip = request.client.host if request.client else ""
    ua = (request.headers.get("user-agent") or "")[:255]
    ua_hash = link_service.hmac_hex(ua, "ua") if ua else ""
    return app_login_service.start_oa(db, ip=ip, ua_hash=ua_hash)


class OaQrStartPayload(BaseModel):
    challenge: str = Field(default="", max_length=256)


@router.post("/login/oa/qr")
def login_oa_qr(
    request: Request,
    payload: OaQrStartPayload | None = None,
    db: Session = Depends(get_db),
):
    from backend.app.services.wechat import app_login as app_login_service
    from backend.app.services.wechat.errors import WechatError

    ip = request.client.host if request.client else ""
    ua = (request.headers.get("user-agent") or "")[:255]
    ua_hash = link_service.hmac_hex(ua, "ua") if ua else ""
    reuse = (payload.challenge if payload else "") or ""
    try:
        return app_login_service.start_oa_qr(db, ip=ip, ua_hash=ua_hash, reuse=reuse)
    except WechatError as exc:
        raise _fail(exc)


@router.get("/login/oa/status")
def login_oa_status(challenge: str = Query(min_length=8, max_length=256), db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service

    try:
        return app_login_service.oa_status(db, challenge)
    except app_login_service.HTTPExceptionInvalid as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("/login/oa/complete")
def login_oa_complete(payload: ChallengePayload, db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service

    try:
        user = app_login_service.complete_oa(db, payload.challenge)
    except app_login_service.HTTPExceptionInvalid as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _token_response(user)


@router.post("/login/oa/verify")
def login_oa_verify(payload: OaVerifyPayload, db: Session = Depends(get_db)):
    from backend.app.services.wechat import app_login as app_login_service

    try:
        user = app_login_service.verify_oa_code(db, challenge=payload.challenge, code=payload.code)
    except app_login_service.HTTPExceptionInvalid as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _token_response(user)


@router.post("/refresh")
def refresh(payload: AppRefreshPayload, db: Session = Depends(get_db)):
    decoded = decode_token(payload.refresh_token)
    if decoded.get("token_type") != "refresh" or decoded.get("kind") != "gallery":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.get(WechatMiniUser, decoded["user_id"])
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return {
        "access_token": create_access_token(user.id, {"kind": "gallery"}),
        "token_type": "bearer",
    }


@router.get("/me")
def me(current_user: WechatMiniUser = Depends(get_current_gallery_user)):
    return _serialize_user(current_user)


@router.get("/profile")
def profile(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return mini_service.profile(db, gallery_session(current_user))


@router.get("/page")
def page(
    page_key: str = Query("home", max_length=31),
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """App 侧 DIY 页面：读取 app_{page_key} 已发布配置，缺失时返回空组件由客户端回退原生页。"""
    key = "".join(ch for ch in (page_key or "home").strip().lower() if ch.isalnum() or ch == "_")[:31]
    if not key:
        key = "home"
    empty = {
        "page_key": key,
        "title": "",
        "version": 0,
        "theme": dict(mini_pages.DEFAULT_THEME),
        "components": [],
    }
    account = mini_service.resolve_account(db)
    if account is None:
        return empty
    row = db.scalar(
        select(WechatMiniPage).where(
            WechatMiniPage.account_id == account.id,
            WechatMiniPage.page_key == f"app_{key}",
        )
    )
    if row is None or not row.published_config or int(row.published_version or 0) <= 0:
        return empty
    if row.access_mode not in ("public", "login"):
        return empty
    config = row.published_config if isinstance(row.published_config, dict) else {}
    components = config.get("components")
    if not isinstance(components, list) or not components:
        return empty
    theme = config.get("theme")
    return {
        "page_key": f"app_{key}",
        "title": str(config.get("title") or row.title or ""),
        "version": int(row.published_version or 0),
        "theme": theme if isinstance(theme, dict) else dict(mini_pages.DEFAULT_THEME),
        "components": components,
    }


@router.get("/reader/docs")
def reader_docs_list(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from backend.app.services.wechat import reader_docs

    return {"items": reader_docs.list_public(db)}


@router.get("/reader/docs/{doc_id}")
def reader_docs_detail(
    doc_id: int,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from backend.app.services.wechat import reader_docs

    try:
        return reader_docs.get_public(db, doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/reader/docs/{doc_id}/file")
def reader_docs_file(
    doc_id: int,
    request: Request,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
) -> Response:
    from backend.app.services.wechat import reader_docs

    try:
        data, _file_name = reader_docs.read_pdf_bytes(db, doc_id)
    except ValueError as exc:
        detail = str(exc)
        status = 404 if "不存在" in detail else 400
        raise HTTPException(status_code=status, detail=detail) from exc
    total = len(data)
    range_header = (request.headers.get("range") or "").strip()
    start = 0
    end = total - 1
    partial = False
    if range_header:
        match = re.match(r"^bytes=(\d*)-(\d*)$", range_header)
        if match is None or (not match.group(1) and not match.group(2)):
            raise HTTPException(
                status_code=416,
                detail="Range 请求无效",
                headers={"Content-Range": f"bytes */{total}"},
            )
        start_text, end_text = match.group(1), match.group(2)
        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else total - 1
        else:
            suffix = int(end_text)
            if suffix <= 0:
                raise HTTPException(
                    status_code=416,
                    detail="Range 请求无效",
                    headers={"Content-Range": f"bytes */{total}"},
                )
            start = max(0, total - suffix)
            end = total - 1
        if start >= total or end < start:
            raise HTTPException(
                status_code=416,
                detail="Range 超出范围",
                headers={"Content-Range": f"bytes */{total}"},
            )
        end = min(end, total - 1)
        partial = True
    body = data[start:end + 1] if partial else data
    headers = {
        "Content-Disposition": f'inline; filename="reader-{int(doc_id)}.pdf"',
        "Cache-Control": "private, no-store",
        "Accept-Ranges": "bytes",
    }
    if partial:
        headers["Content-Range"] = f"bytes {start}-{end}/{total}"
    return Response(
        content=body,
        status_code=206 if partial else 200,
        media_type="application/pdf",
        headers=headers,
    )


@router.get("/points")
def points(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return mini_growth.point_state(db, int(current_user.id))


class AppCheckinPayload(BaseModel):
    double: bool = False
    ad_token: str = ""


@router.post("/points/checkin")
def points_checkin(
    payload: AppCheckinPayload | None = None,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """App 端每日签到：与小程序共用签到记录、连签加成与积分账本。"""
    body = payload or AppCheckinPayload()
    try:
        return mini_growth.checkin(
            db,
            int(current_user.id),
            double=bool(body.double),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"message": str(exc), "code": "checkin_failed"})


class AppMakeupPayload(BaseModel):
    date: str = Field(min_length=8, max_length=10)
    source: str = "card"
    ad_token: str = ""


@router.post("/points/makeup")
def points_makeup(
    payload: AppMakeupPayload,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """App 端补签：card=扣补签卡，ad=看激励视频（小程序广告 nonce 机制复用）。"""
    try:
        return mini_growth.makeup_checkin(
            db,
            int(current_user.id),
            str(payload.date),
            source=str(payload.source or "card"),
            ad_token=str(payload.ad_token or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"message": str(exc), "code": "makeup_failed"})


@router.get("/points/calendar")
def points_calendar(
    month: str = Query("", max_length=7),
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """签到日历：当月签到点、可补签日期与连签状态。"""
    return mini_growth.point_calendar(db, int(current_user.id), month=str(month or ""))


@router.get("/privileges")
def privileges(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return {
        "profile": mini_service.profile(db, gallery_session(current_user)),
        "points": mini_growth.point_state(db, int(current_user.id)),
    }


@router.get("/splash")
def splash(request: Request, db: Session = Depends(get_db)):
    """App 启动页配置（登录前可读）。"""
    from backend.app.services.wechat import app_ops

    data = app_ops.get_splash(db)
    url = (data.get("splash_url") or "").strip()
    enabled = bool(data.get("splash_enabled")) and bool(url)
    seconds = int(data.get("splash_seconds") or 2)
    if not enabled:
        return {"splash_enabled": False, "splash_url": "", "splash_seconds": seconds}
    if url.startswith("/"):
        url = link_service.public_base(request).rstrip("/") + url
    return {"splash_enabled": True, "splash_url": url, "splash_seconds": seconds}


@router.get("/notices/active")
def notices_active(
    page: str = Query("", max_length=40),
    trigger: str = Query("", max_length=40),
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """按页面/触发机制拉取需要展示的 App 通知（弹窗、页面提示、机制提醒）。"""
    from backend.app.services.wechat import app_ops

    items = app_ops.active_notices(db, page=page, trigger=trigger)
    user_id = str(current_user.id)
    return {
        "items": [
            item
            for item in items
            if item.get("target") != "user" or item.get("target_ref") == user_id
        ]
    }


@router.get("/notices")
def notices(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return mini_notices.list_inbox(db, int(current_user.id), page=page, page_size=page_size)


@router.get("/notices/unread-count")
def notices_unread(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return mini_notices.unread_count(db, int(current_user.id))


@router.post("/notices/read-all")
def notices_read_all(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return mini_notices.mark_all_read(db, int(current_user.id))


@router.post("/notices/{notice_id}/read")
def notices_read(
    notice_id: int,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    return mini_notices.mark_read(db, int(current_user.id), notice_id)


@router.get("/albums")
def albums(
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    session = gallery_session(current_user)
    items = mini_service.list_albums(db, session, client="app")
    return {"albums": items}


@router.get("/albums/{binding_id}/images")
def album_images(
    binding_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    type: str = Query("image", pattern="^(image|video|all)$"),
    sort: str = Query("desc", pattern="^(asc|desc)$"),
    sort_field: str = Query("capturedAt", pattern="^(capturedAt|createdAt)$"),
    day: str = Query(default="", max_length=10),
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    session = gallery_session(current_user)
    try:
        return mini_service.list_album_images(
            db,
            session,
            binding_id,
            page=page,
            page_size=page_size,
            media_type=type,
            sort=sort,
            sort_field=sort_field,
            day=day,
            client="app",
        )
    except WechatError as exc:
        raise _fail(exc)


class AppDownloadPayload(BaseModel):
    image_id: str = Field(min_length=1, max_length=64)
    album_id: str = Field(default="", max_length=64)
    album_name: str = Field(default="", max_length=128)
    image_url: str = Field(default="", max_length=1024)
    thumb: str = Field(default="", max_length=1024)
    filename: str = Field(default="", max_length=255)


@router.post("/albums/{binding_id}/download")
def album_download(
    binding_id: int,
    payload: AppDownloadPayload,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="album not found")
    return image_detail_service.record_download(
        db,
        account_id=int(binding.account_id or 0),
        binding_id=int(binding.id),
        album_id=payload.album_id or binding.album_id,
        album_name=payload.album_name or binding.album_name,
        image_id=payload.image_id,
        image_url=payload.image_url,
        thumb=payload.thumb,
        filename=payload.filename,
        user_id=int(current_user.id),
    )


class AppUnlockPayload(BaseModel):
    binding_id: int = Field(ge=1)


@router.get("/albums/{binding_id}/unlock-qr")
def unlock_qr(
    binding_id: int,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """返回该相册当天的小程序广告码，App 扫码看广告后由轮询转入相册。"""
    session = gallery_session(current_user)
    try:
        binding = mini_service._binding(db, binding_id, allow_app_only=True, client="app")
        mini_service._require_group(db, binding, session)
    except WechatError as exc:
        raise _fail(exc)

    subject = _session_subject(session)
    day = link_service.day_key()
    direct = mini_service._direct_access(db, binding, session)
    existing = _today_unlock(db, subject, binding.id)
    payload: dict[str, Any] = {
        "binding_id": binding.id,
        "album_name": binding.album_name,
        "day_key": day,
        "direct": bool(direct),
        "unlocked": existing is not None,
        "scene": "",
        "qr_path": "",
        "url_link": "",
    }
    if direct or existing is not None:
        return payload
    if not bool(binding.ad_enabled):
        payload["direct"] = True
        return payload

    scene = f"a{binding.id}.{day.replace('-', '')}"
    query = urlencode({"scene": scene, "page": "pages/unlock/unlock", "width": 430})
    payload["scene"] = scene
    payload["qr_path"] = f"/api/wechat/mini/brandcode?{query}"
    try:
        payload["url_link"] = mini_service.generate_unlock_url(db, binding.id, app=True)
    except Exception:
        payload["url_link"] = ""
    return payload


@router.post("/albums/{binding_id}/unlock")
def unlock_album(
    binding_id: int,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """用户端当日状态：广告由小程序广告码完成，禁止 App 直接写入解锁。"""
    session = gallery_session(current_user)
    try:
        binding = mini_service._binding(db, binding_id, allow_app_only=True, client="app")
        mini_service._require_group(db, binding, session)
    except WechatError as exc:
        raise _fail(exc)

    subject = _session_subject(session)
    existing = _today_unlock(db, subject, binding.id)
    if existing is not None:
        return {
            "already": True,
            "binding_id": binding.id,
            "album_name": binding.album_name,
            "day_key": existing.day_key,
        }
    if mini_service._direct_access(db, binding, session):
        return {
            "already": True,
            "binding_id": binding.id,
            "album_name": binding.album_name,
            "day_key": link_service.day_key(),
        }
    raise HTTPException(
        status_code=409,
        detail={
            "message": "请用微信扫描小程序广告码，观看广告后自动解锁",
            "code": "need_ad",
            "binding_id": binding.id,
        },
    )


@router.get("/albums/{binding_id}/unlock-status")
def unlock_status(
    binding_id: int,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    session = gallery_session(current_user)
    try:
        binding = mini_service._binding(db, binding_id, allow_app_only=True, client="app")
    except WechatError as exc:
        raise _fail(exc)
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    return {
        "binding_id": binding.id,
        "album_name": binding.album_name,
        "app_only": bool(binding.app_only),
        "unlocked": unlock is not None,
        "day_key": unlock.day_key if unlock else None,
        "ad_enabled": bool(binding.ad_enabled),
        "direct": mini_service._direct_access(db, binding, session),
    }


class AppResolveLinkPayload(BaseModel):
    link: str = Field(min_length=1, max_length=1024)


def _extract_link_token(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    marker = "/album-entry/"
    index = text.find(marker)
    if index >= 0:
        text = text[index + len(marker):]
    elif "://" in text or "/" in text:
        text = text.rstrip("/").rsplit("/", 1)[-1]
    return text.split("?")[0].split("#")[0].strip()


@router.post("/albums/resolve-link")
def resolve_album_link(
    payload: AppResolveLinkPayload,
    current_user: WechatMiniUser = Depends(get_current_gallery_user),
    db: Session = Depends(get_db),
):
    """在 App 内用专属链接/口令定位相册，仅放行对 App 开放的绑定。"""
    token = _extract_link_token(payload.link)
    link = link_service.find_short_link(db, token) if token else None
    if link is None:
        raise HTTPException(status_code=404, detail="相册链接无效或已失效")
    binding = db.get(WechatAlbumBinding, int(link.binding_id))
    account = db.get(WechatAccount, int(link.account_id or 0))
    if binding is None or account is None:
        raise HTTPException(status_code=404, detail="相册链接无效或已失效")
    state = link_service.link_state_error(link, binding, account)
    if state:
        raise HTTPException(status_code=410, detail="链接已过期或已撤销，请重新获取")
    if not album_clients.client_allowed(binding.clients or "", "app"):
        raise HTTPException(status_code=403, detail="该相册未对 App 开放")
    session = gallery_session(current_user)
    try:
        mini_service._require_group(db, binding, session)
    except WechatError as exc:
        raise _fail(exc)
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    direct = mini_service._direct_access(db, binding, session)
    return {
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "account_name": account.name,
        "day_key": link_service.day_key(),
        "unlocked": unlock is not None or bool(direct),
        "direct": bool(direct),
        "ad_enabled": bool(binding.ad_enabled),
        "app_only": bool(binding.app_only),
    }
