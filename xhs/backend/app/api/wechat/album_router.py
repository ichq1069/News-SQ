from __future__ import annotations

import os
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin, get_current_user
from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import (
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatAlbumBrowserTicket,
    WechatAlbumLink,
    WechatAlbumLinkEvent,
    WechatMiniAlbumStay,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatQrcode,
)
from backend.app.services.unified import audience as audience_service
from backend.app.services.unified import stb as stb_client
from backend.app.services.wechat import album_entry as entry_service
from backend.app.services.wechat import album_scenes
from backend.app.services.wechat import album_clients
from backend.app.services.wechat import album_share
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import jsapi as jsapi_service
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat.errors import WechatError

router = APIRouter(tags=["wechat-album"])
_ALBUM_ID = re.compile(r"^[0-9a-fA-F]{24}$")


def _account(db: Session, user: User, account_id: int) -> WechatAccount:
    account = db.get(WechatAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="公众号账号不存在")
    if account.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="无权操作该公众号")
    return account


def _binding(db: Session, user: User, binding_id: int) -> WechatAlbumBinding:
    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="相册绑定不存在")
    _account(db, user, binding.account_id)
    return binding


def _scope(db: Session, user: User):
    statement = select(WechatAlbumBinding).join(WechatAccount, WechatAccount.id == WechatAlbumBinding.account_id)
    if user.role != "admin":
        statement = statement.where(WechatAccount.user_id == user.id)
    return statement


def _detail(binding: WechatAlbumBinding, share_enabled: bool = True) -> dict[str, Any]:
    return {
        "id": binding.id,
        "account_id": binding.account_id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "album_base_url": binding.album_base_url,
        "keyword": binding.keyword,
        "match_type": binding.match_type,
        "menu_key": binding.menu_key,
        "priority": binding.priority,
        "link_mode": binding.link_mode,
        "date_mode": binding.date_mode,
        "date_field": binding.date_field,
        "link_ttl_seconds": binding.link_ttl_seconds,
        "code_ttl_seconds": binding.code_ttl_seconds,
        "session_ttl_seconds": binding.session_ttl_seconds,
        "in_wechat_browsing": bool(binding.in_wechat_browsing),
        "unlock_open_mode": binding.unlock_open_mode or "miniapp",
        "searchable": bool(binding.searchable),
        "search_visible": bool(binding.search_visible),
        "account_scope": binding.account_scope or "single",
        "entry_scenes": binding.entry_scenes or "",
        "clients": binding.clients or "",
        "access_mode": binding.access_mode or "any",
        "app_only": bool(binding.app_only),
        "photo_api_base": binding.photo_api_base or "",
        "photo_api_mode": binding.photo_api_mode or "off",
        "miniapp_reply": bool(binding.miniapp_reply),
        "scene_cutoff_mode": binding.scene_cutoff_mode or "off",
        "stale_notice": binding.stale_notice or "",
        "group_ids": list(binding.group_ids or []),
        "ad_exempt_group_ids": list(binding.ad_exempt_group_ids or []),
        "ad_enabled": bool(binding.ad_enabled),
        "code_enabled": bool(binding.code_enabled),
        "code_max_attempts": binding.code_max_attempts,
        "share_enabled": bool(share_enabled),
        "enabled": bool(binding.enabled),
        "created_at": binding.created_at.isoformat() if binding.created_at else None,
        "updated_at": binding.updated_at.isoformat() if binding.updated_at else None,
    }


def _link_detail(link: WechatAlbumLink) -> dict[str, Any]:
    return {
        "id": link.id,
        "binding_id": link.binding_id,
        "account_id": link.account_id,
        "album_id": link.album_id,
        "link_mode": link.link_mode,
        "date_mode": link.date_mode,
        "period_key": link.period_key,
        "openid_masked": link.openid_masked,
        "cutoff_at": link.cutoff_at.isoformat() if link.cutoff_at else None,
        "status": link.status,
        "short_expires_at": link.short_expires_at.isoformat() if link.short_expires_at else None,
        "authorized_at": link.authorized_at.isoformat() if link.authorized_at else None,
        "consumed_at": link.consumed_at.isoformat() if link.consumed_at else None,
        "revoked_at": link.revoked_at.isoformat() if link.revoked_at else None,
        "first_open_at": link.first_open_at.isoformat() if link.first_open_at else None,
        "last_open_at": link.last_open_at.isoformat() if link.last_open_at else None,
        "open_count": int(link.open_count or 0),
        "auth_level": link.auth_level,
        "code_expires_at": link.code_expires_at.isoformat() if link.code_expires_at else None,
        "code_attempts": int(link.code_attempts or 0),
        "created_at": link.created_at.isoformat() if link.created_at else None,
    }


class BindingPayload(BaseModel):
    account_id: int
    album_id: str = Field(min_length=24, max_length=24)
    album_name: str = Field(default="", max_length=128)
    album_base_url: str = Field(default="", max_length=255)
    keyword: str = Field(default="相册", max_length=64)
    match_type: str = "exact"
    menu_key: str = Field(default="", max_length=64)
    priority: int = Field(default=0, ge=0, le=100)
    link_mode: str = "per_user_daily"
    date_mode: str = "before_today_keep"
    link_ttl_seconds: int = Field(default=86400, ge=300, le=2592000)
    code_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    session_ttl_seconds: int = Field(default=7200, ge=300, le=86400)
    in_wechat_browsing: bool = True
    unlock_open_mode: str = Field(default="miniapp", pattern="^(miniapp|browser|both)$")
    searchable: bool = True
    search_visible: bool = True
    account_scope: str = Field(default="single", pattern="^(single|all)$")
    entry_scenes: str = Field(default="", max_length=255)
    clients: str = Field(default="", max_length=64)
    access_mode: str = Field(default="any", pattern="^(any|qr_only)$")
    app_only: bool = False
    photo_api_base: str = Field(default="", max_length=255)
    photo_api_mode: str = Field(default="off", pattern="^(off|proxy|album)$")
    miniapp_reply: bool = False
    scene_cutoff_mode: str = Field(default="off", pattern="^(off|issue_day)$")
    stale_notice: str = Field(default="", max_length=255)
    group_ids: list[int] = Field(default_factory=list)
    ad_exempt_group_ids: list[int] = Field(default_factory=list)
    ad_enabled: bool = True
    code_enabled: bool = True
    code_max_attempts: int = Field(default=5, ge=1, le=20)
    share_enabled: bool = True
    enabled: bool = True


class BindingUpdatePayload(BaseModel):
    account_id: Optional[int] = None
    album_id: Optional[str] = None
    album_name: Optional[str] = None
    album_base_url: Optional[str] = None
    keyword: Optional[str] = None
    match_type: Optional[str] = None
    menu_key: Optional[str] = None
    priority: Optional[int] = Field(default=None, ge=0, le=100)
    link_mode: Optional[str] = None
    date_mode: Optional[str] = None
    link_ttl_seconds: Optional[int] = Field(default=None, ge=300, le=2592000)
    code_ttl_seconds: Optional[int] = Field(default=None, ge=60, le=3600)
    session_ttl_seconds: Optional[int] = Field(default=None, ge=300, le=86400)
    in_wechat_browsing: Optional[bool] = None
    unlock_open_mode: Optional[str] = Field(default=None, pattern="^(miniapp|browser|both)$")
    searchable: Optional[bool] = None
    search_visible: Optional[bool] = None
    account_scope: Optional[str] = Field(default=None, pattern="^(single|all)$")
    entry_scenes: Optional[str] = Field(default=None, max_length=255)
    clients: Optional[str] = Field(default=None, max_length=64)
    access_mode: Optional[str] = Field(default=None, pattern="^(any|qr_only)$")
    app_only: Optional[bool] = None
    photo_api_base: Optional[str] = Field(default=None, max_length=255)
    photo_api_mode: Optional[str] = Field(default=None, pattern="^(off|proxy|album)$")
    miniapp_reply: Optional[bool] = None
    scene_cutoff_mode: Optional[str] = Field(default=None, pattern="^(off|issue_day)$")
    stale_notice: Optional[str] = Field(default=None, max_length=255)
    group_ids: Optional[list[int]] = None
    ad_exempt_group_ids: Optional[list[int]] = None
    ad_enabled: Optional[bool] = None
    code_enabled: Optional[bool] = None
    code_max_attempts: Optional[int] = Field(default=None, ge=1, le=20)
    share_enabled: Optional[bool] = None
    enabled: Optional[bool] = None


@router.get("/wechat/album-bindings")
def list_bindings(
    account_id: Optional[int] = None,
    enabled: Optional[bool] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = _scope(db, current_user)
    if account_id:
        _account(db, current_user, account_id)
        statement = statement.where(
            or_(
                WechatAlbumBinding.account_id == account_id,
                WechatAlbumBinding.account_scope == "all",
            )
        )
    if enabled is not None:
        statement = statement.where(WechatAlbumBinding.enabled.is_(enabled))
    rows = db.scalars(statement.order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id.desc())).all()
    share_map = album_share.share_enabled_map(db, [row.album_id for row in rows])
    return {"items": [_detail(row, share_map.get(row.album_id, True)) for row in rows]}


def _ensure_album_unique(db: Session, album_id: str, account_id: int, exclude_id: int = 0) -> None:
    statement = select(WechatAlbumBinding).where(
        WechatAlbumBinding.album_id == album_id,
        WechatAlbumBinding.account_id != account_id,
        WechatAlbumBinding.enabled.is_(True),
    )
    if exclude_id:
        statement = statement.where(WechatAlbumBinding.id != exclude_id)
    duplicate = db.scalar(statement)
    if duplicate is None:
        return
    account = db.get(WechatAccount, duplicate.account_id)
    name = (account.name or account.app_id) if account else str(duplicate.account_id)
    raise HTTPException(
        status_code=400,
        detail=f"该相册已绑定公众号「{name}」，请把原绑定的生效范围设为全部公众号，或先停用原绑定",
    )


@router.post("/wechat/album-bindings")
def create_binding(payload: BindingPayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _account(db, current_user, payload.account_id)
    if not _ALBUM_ID.match(payload.album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    try:
        link_service.validate_modes(payload.link_mode, payload.date_mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.match_type not in ("exact", "contains"):
        raise HTTPException(status_code=400, detail="无效的匹配方式")
    try:
        scenes = album_scenes.normalize_scenes(payload.entry_scenes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        clients = album_clients.normalize_clients(payload.clients)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    exists = db.scalar(
        select(WechatAlbumBinding).where(
            WechatAlbumBinding.account_id == payload.account_id,
            WechatAlbumBinding.album_id == payload.album_id,
        )
    )
    if exists:
        raise HTTPException(status_code=400, detail="该相册已绑定此公众号")
    _ensure_album_unique(db, payload.album_id, payload.account_id)
    data = payload.model_dump()
    share_enabled = bool(data.pop("share_enabled", True))
    data["group_ids"] = sorted({int(value) for value in data.get("group_ids") or [] if int(value) > 0})
    data["ad_exempt_group_ids"] = sorted({int(value) for value in data.get("ad_exempt_group_ids") or [] if int(value) > 0})
    binding = WechatAlbumBinding(**{**data, "entry_scenes": scenes, "clients": clients})
    if not binding.album_base_url:
        binding.album_base_url = (os.getenv("STB_PUBLIC_URL") or "https://mpic.dhso.top").rstrip("/")
    db.add(binding)
    album_share.set_share_enabled(db, binding.album_id, share_enabled)
    db.commit()
    db.refresh(binding)
    return _detail(binding, share_enabled)


@router.put("/wechat/album-bindings/{binding_id}")
def update_binding(
    binding_id: int,
    payload: BindingUpdatePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    binding = _binding(db, current_user, binding_id)
    data = payload.model_dump(exclude_unset=True)
    share_enabled = data.pop("share_enabled", None)
    if "group_ids" in data:
        data["group_ids"] = sorted({int(value) for value in data.get("group_ids") or [] if int(value) > 0})
    if "ad_exempt_group_ids" in data:
        data["ad_exempt_group_ids"] = sorted({int(value) for value in data.get("ad_exempt_group_ids") or [] if int(value) > 0})
    if "account_id" in data:
        _account(db, current_user, int(data["account_id"]))
    if "album_id" in data and not _ALBUM_ID.match(str(data["album_id"] or "")):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    next_album = str(data.get("album_id") or binding.album_id)
    next_account = int(data.get("account_id") or binding.account_id)
    if next_album != binding.album_id or next_account != binding.account_id:
        _ensure_album_unique(db, next_album, next_account, exclude_id=binding.id)
    if "entry_scenes" in data:
        try:
            data["entry_scenes"] = album_scenes.normalize_scenes(data["entry_scenes"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if "clients" in data:
        try:
            data["clients"] = album_clients.normalize_clients(data["clients"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    link_mode = data.get("link_mode", binding.link_mode)
    date_mode = data.get("date_mode", binding.date_mode)
    try:
        link_service.validate_modes(link_mode, date_mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for key, value in data.items():
        setattr(binding, key, value)
    if share_enabled is not None:
        album_share.set_share_enabled(db, next_album, bool(share_enabled))
    db.commit()
    db.refresh(binding)
    return _detail(binding, album_share.is_share_enabled(db, binding.album_id))


@router.delete("/wechat/album-bindings/{binding_id}")
def disable_binding(binding_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    binding = _binding(db, current_user, binding_id)
    binding.enabled = False
    db.commit()
    return {"id": binding.id, "status": "disabled"}


@router.post("/wechat/album-bindings/{binding_id}/test")
def test_binding(
    binding_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    binding = _binding(db, current_user, binding_id)
    account = _account(db, current_user, binding.account_id)
    base = link_service.public_base(request)
    viewer = link_service.hmac_hex(f"test:{current_user.id}", "viewer")
    qr = db.scalar(
        select(WechatQrcode)
        .where(WechatQrcode.binding_id == binding.id)
        .order_by(WechatQrcode.id.desc())
    )
    try:
        link, token, code = link_service.issue_link(
            db,
            binding,
            viewer_hash=viewer,
            base=base,
            qrcode_id=qr.id if qr else None,
            channel=qr.channel if qr else "",
        )
    except WechatError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    return {
        "link": _link_detail(link),
        "short_url": link_service.short_url(base, token),
        "code": code,
        "account_type": account.account_type,
    }


@router.get("/wechat/album-binding-scenes")
def binding_scene_options(current_user: User = Depends(get_current_user)):
    return {"items": album_scenes.SCENE_OPTIONS}


@router.get("/wechat/album-binding-clients")
def binding_client_options(current_user: User = Depends(get_current_user)):
    return {"items": album_clients.CLIENT_OPTIONS}


@router.get("/wechat/album-bindings/stats")
def binding_stats(
    account_id: Optional[int] = None,
    binding_id: Optional[int] = None,
    date_from: str = "",
    date_to: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if binding_id:
        _binding(db, current_user, binding_id)
        bindings = [binding_id]
    else:
        statement = _scope(db, current_user)
        if account_id:
            _account(db, current_user, account_id)
            statement = statement.where(WechatAlbumBinding.account_id == account_id)
        bindings = [row.id for row in db.scalars(statement).all()]
    start = _parse_day(date_from)
    end = _parse_day(date_to)
    if end:
        end = end + timedelta(days=1)
    return link_service.binding_stats(db, bindings, start, end)


@router.get("/wechat/album-bindings/stats/by-album")
def binding_stats_by_album(
    account_id: Optional[int] = None,
    date_from: str = "",
    date_to: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = _scope(db, current_user)
    if account_id:
        _account(db, current_user, account_id)
        statement = statement.where(WechatAlbumBinding.account_id == account_id)
    rows = db.scalars(
        statement.order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id.desc())
    ).all()
    start = _parse_day(date_from)
    end = _parse_day(date_to)
    if end:
        end = end + timedelta(days=1)
    stats = link_service.binding_stats_by_album(db, [row.id for row in rows], start, end)
    try:
        album_totals = stb_client.albums([row.album_id for row in rows])
    except Exception:
        album_totals = {}
    items = []
    for row in rows:
        item = {
            "binding_id": row.id,
            "account_id": row.account_id,
            "album_id": row.album_id,
            "album_name": row.album_name,
            "enabled": bool(row.enabled),
        }
        item.update(
            stats.get(
                row.id,
                {"issued": 0, "opened": 0, "unique_viewers": 0, "total_opens": 0, "failed": 0},
            )
        )
        total = album_totals.get(row.album_id) or {}
        item["album_view_count"] = total.get("view_count")
        item["album_follower_count"] = total.get("follower_count")
        item["album_image_count"] = total.get("image_count")
        items.append(item)
    return {"items": items}


def _parse_day(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc
    return parsed


@router.get("/wechat/album-bindings/{binding_id}/links")
def list_links(
    binding_id: int,
    date: str = "",
    status: str = "",
    openid: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    binding = _binding(db, current_user, binding_id)
    statement = select(WechatAlbumLink).where(WechatAlbumLink.binding_id == binding.id)
    if date:
        start = _parse_day(date)
        statement = statement.where(WechatAlbumLink.created_at >= start, WechatAlbumLink.created_at < start + timedelta(days=1))
    if status:
        statement = statement.where(WechatAlbumLink.status == status)
    if openid.strip():
        statement = statement.where(WechatAlbumLink.openid_masked.ilike(f"%{openid.strip()}%"))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatAlbumLink.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    uid_map = audience_service.uids_for_official_openids(
        db, [(row.account_id, row.openid_hash) for row in rows if row.openid_hash]
    )
    items = []
    for row in rows:
        detail = _link_detail(row)
        detail["uid"] = uid_map.get((int(row.account_id or 0), row.openid_hash), "")
        items.append(detail)
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/wechat/album-links/{link_id}")
def link_detail(link_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.get(WechatAlbumLink, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="发行记录不存在")
    _binding(db, current_user, link.binding_id)
    events = db.scalars(
        select(WechatAlbumLinkEvent)
        .where(WechatAlbumLinkEvent.link_id == link.id)
        .order_by(WechatAlbumLinkEvent.id.desc())
        .limit(200)
    ).all()
    uid_map = audience_service.uids_for_official_openids(
        db, [(link.account_id, link.openid_hash)] if link.openid_hash else []
    )
    detail = _link_detail(link)
    detail["uid"] = uid_map.get((int(link.account_id or 0), link.openid_hash), "")
    return {
        "link": detail,
        "events": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "viewer_hash": event.viewer_hash,
                "ip": event.ip,
                "user_agent": event.user_agent,
                "detail": event.detail_json,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ],
    }


@router.post("/wechat/album-links/{link_id}/revoke")
def revoke_link(link_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.get(WechatAlbumLink, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="发行记录不存在")
    _binding(db, current_user, link.binding_id)
    if link.status != "revoked":
        link.status = "revoked"
        link.revoked_at = shanghai_now()
        link_service.record_event(db, link.id, "revoke", viewer_hash=link.openid_hash)
        db.commit()
    return {"id": link.id, "status": "revoked"}


def _mini_unlock_url(
    db: Session,
    binding: WechatAlbumBinding,
    link: Optional[WechatAlbumLink] = None,
    token: str = "",
) -> str:
    try:
        return mini_service.generate_unlock_url(
            db,
            binding.id,
            link_token=token or "",
            qrcode_id=int(getattr(link, "qrcode_id", 0) or 0),
        )
    except Exception:
        return ""


def _is_mobile_ua(user_agent: str) -> bool:
    value = (user_agent or "").lower()
    return any(marker in value for marker in ("mobile", "android", "iphone", "ipad", "ipod"))


def _mini_qr_url(binding: WechatAlbumBinding, token: str, request: Request) -> str:
    """生成指向小程序解锁页的二维码地址，scene 携带绑定 id 与访问 token。"""
    clean = (token or "").strip()
    if not clean or binding is None:
        return ""
    scene = f"{binding.id}.{clean}"
    if len(scene) > 32:
        return ""
    base = link_service.public_base(request)
    if not base:
        return ""
    query = urlencode({"scene": scene, "page": "pages/unlock/unlock", "width": 430})
    return f"{base}/api/wechat/mini/brandcode?{query}"


_GUIDE_META_CACHE: dict[str, Any] = {}


def _mini_guide_meta() -> tuple[str, str]:
    path = Path(__file__).resolve().parents[4] / "miniprogram" / "config.js"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return "", ""
    cached = _GUIDE_META_CACHE.get("version")
    if cached and cached[0] == mtime:
        return cached[1], cached[2]
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "", ""
    matched = re.search(r"version\s*:\s*['\"]([^'\"]+)['\"]", text)
    version = matched.group(1) if matched else ""
    updated = datetime.fromtimestamp(mtime, SHANGHAI_TZ).isoformat()
    _GUIDE_META_CACHE["version"] = (mtime, version, updated)
    return version, updated


@router.get("/wechat/public/guide")
def public_guide(db: Session = Depends(get_db)):
    version, updated = _mini_guide_meta()
    try:
        mini_link = mini_service.home_url(db)
    except Exception:
        mini_link = ""
    return {"mini_version": version, "updated_at": updated, "mini_link": mini_link}


@router.get("/wechat/album-entry/{token}", response_class=HTMLResponse)
def album_entry(token: str, request: Request, db: Session = Depends(get_db)):
    resolved = entry_service.resolve_link(db, token)
    if resolved is None:
        return _html(entry_service.error_page("链接不可用", "链接不存在或已失效，请回公众号重新获取。", status=404))
    link, binding, account = resolved
    state_error = link_service.link_state_error(link, binding, account)
    if state_error:
        message = "链接已被撤销。" if state_error == "revoked" else ("链接已过期，请回公众号重新获取。" if state_error == "expired" else "该相册暂时不可访问。")
        return _html(entry_service.error_page("链接不可用", message, status=410))

    ua = request.headers.get("user-agent", "")
    in_wechat = entry_service.is_wechat_ua(ua)
    cookie_value = request.cookies.get(entry_service.VIEWER_COOKIE, "")
    base = link_service.public_base(request)
    target_url = link_service.short_url(base, token)
    if request.query_params.get("bt"):
        target_url = f"{target_url}?{urlencode({'bt': request.query_params['bt'], 'guide': '1'})}"

    qr_url = "" if in_wechat or _is_mobile_ua(ua) else _mini_qr_url(binding, token, request)

    ticket_value = request.query_params.get("bt", "")
    access_value = request.cookies.get(entry_service.ACCESS_COOKIE, "")
    access_ok = bool(access_value) and link_service.verify_access_token(link, access_value)

    if request.query_params.get("guide") == "1":
        if in_wechat:
            return _html(
                entry_service.guide_page(
                    target_url,
                    in_wechat=True,
                    mini_url=_mini_unlock_url(db, binding, link, token),
                    qr_url=qr_url,
                    token=token,
                )
            )
        if not ticket_value and not access_ok:
            return _html(
                entry_service.guide_page(
                    target_url,
                    in_wechat=False,
                    mini_url=_mini_unlock_url(db, binding, link, token),
                    qr_url=qr_url,
                    token=token,
                )
            )

    if access_ok:
        link_service.record_event(db, link.id, "session_exchange", viewer_hash=link.openid_hash or link.viewer_cookie_hash)
        viewer = entry_service.viewer_for(db, link, cookie_value, _ip(request), ua)
        link_service.refresh_open(db, link)
        entry = link_service.create_entry(db, binding, link, viewer)
        return RedirectResponse(link_service.album_url(binding, entry), status_code=302)

    if ticket_value and not in_wechat:
        ticket = link_service.consume_browser_ticket(db, ticket_value)
        if ticket is None or ticket.link_id != link.id:
            link_service.record_event(db, link.id, "browser_ticket_fail", detail={"reason": "invalid"})
            db.commit()
            return _html(entry_service.error_page("链接已失效", "浏览器凭证已过期或已使用，请回公众号重新获取。", status=410))
        link_service.record_event(db, link.id, "browser_ticket_use", viewer_hash=ticket.openid_hash or ticket.viewer_cookie_hash)
        link_service.refresh_open(db, link)
        viewer = ticket.openid_hash or ticket.viewer_cookie_hash
        entry = link_service.create_entry(db, binding, link, viewer)
        response = RedirectResponse(link_service.album_url(binding, entry), status_code=302)
        _set_access_cookie(response, link, binding)
        return response

    if not bool(binding.code_enabled):
        if bool(binding.ad_enabled):
            mini_url = _mini_unlock_url(db, binding, link, token)
            if in_wechat:
                return _html(entry_service.guide_page(target_url, in_wechat=True, mini_url=mini_url, qr_url=qr_url, token=token))
            return _html(entry_service.ad_page(mini_url=mini_url, token=token, qr_url=qr_url))
        new_cookie = ""
        if not cookie_value:
            cookie_value = entry_service.new_viewer_cookie()
            new_cookie = cookie_value
        viewer = entry_service.viewer_for(db, link, cookie_value, _ip(request), ua)
        link_service.refresh_open(db, link)
        entry = link_service.create_entry(db, binding, link, viewer)
        response = RedirectResponse(link_service.album_url(binding, entry), status_code=302)
        if new_cookie:
            _set_viewer_cookie(response, new_cookie)
        return response

    if in_wechat and not binding.in_wechat_browsing:
        if ticket_value:
            return _html(
                entry_service.guide_page(
                    target_url,
                    in_wechat=True,
                    mini_url=_mini_unlock_url(db, binding, link, token),
                    qr_url=qr_url,
                    token=token,
                )
            )
        if account.account_type == "service" and link_service.oauth_enabled(account):
            redirect_uri = f"{link_service.oauth_base(request).rstrip('/')}/api/wechat/album-oauth/callback"
            state = link_service.sign_state(
                {"t": token, "mode": "guide", "exp": _state_exp()}
            )
            link_service.record_event(db, link.id, "wechat_guide")
            db.commit()
            return RedirectResponse(link_service.oauth_authorize_url(account, redirect_uri, state), status_code=302)
        link_service.record_event(db, link.id, "wechat_guide")
        db.commit()
        return _html(
            entry_service.guide_page(
                target_url,
                in_wechat=True,
                mini_url=_mini_unlock_url(db, binding, link, token),
                token=token,
            )
        )

    if binding.link_mode == "daily_public":
        new_cookie = ""
        if not cookie_value:
            cookie_value = entry_service.new_viewer_cookie()
            new_cookie = cookie_value
        viewer = entry_service.viewer_for(db, link, cookie_value, _ip(request), ua)
        link_service.refresh_open(db, link)
        entry = link_service.create_entry(db, binding, link, viewer)
        response = RedirectResponse(link_service.album_url(binding, entry), status_code=302)
        if new_cookie:
            _set_viewer_cookie(response, new_cookie)
        return response

    if account.account_type == "service" and link_service.oauth_enabled(account):
        if in_wechat:
            redirect_uri = f"{link_service.oauth_base(request).rstrip('/')}/api/wechat/album-oauth/callback"
            state = link_service.sign_state({"t": token, "mode": "enter", "exp": _state_exp()})
            return RedirectResponse(link_service.oauth_authorize_url(account, redirect_uri, state), status_code=302)
        return _html(
            entry_service.code_page(token, mini_url=_mini_unlock_url(db, binding, link, token), qr_url=qr_url),
            headers=_viewer_cookie_headers(request, link),
        )

    return _html(
        entry_service.code_page(token, mini_url="" if in_wechat else _mini_unlock_url(db, binding, link, token), qr_url=qr_url),
        headers=_viewer_cookie_headers(request, link),
    )


@router.get("/wechat/album-entry/{token}/unlock-status")
def album_unlock_status(token: str, request: Request, db: Session = Depends(get_db)):
    """供网页广告等待页轮询：小程序解锁成功后签发一次性浏览器凭证。"""
    resolved = entry_service.resolve_link(db, token)
    if resolved is None:
        raise HTTPException(status_code=404, detail="链接不可用")
    link, binding, account = resolved
    state_error = link_service.link_state_error(link, binding, account)
    if state_error:
        raise HTTPException(status_code=410, detail="链接已失效，请回公众号重新获取")
    unlock = db.scalar(
        select(WechatMiniUnlock)
        .where(
            WechatMiniUnlock.link_id == link.id,
            WechatMiniUnlock.day_key == link_service.day_key(),
        )
        .order_by(WechatMiniUnlock.id.desc())
        .limit(1)
    )
    headers = {"Cache-Control": "no-store"}
    if unlock is None:
        return JSONResponse({"unlocked": False}, headers=headers)
    ticket = link_service.create_browser_ticket(
        db, link, unlock.subject_hash, unlock.subject_hash, ttl=300
    )
    base = link_service.public_base(request)
    url = f"{link_service.short_url(base, token)}?{urlencode({'bt': ticket})}"
    return JSONResponse({"unlocked": True, "url": url}, headers=headers)


@router.post("/wechat/album-entry/{token}/code")
def submit_code(token: str, request: Request, payload: dict[str, Any] = Body(default_factory=dict), db: Session = Depends(get_db)):
    resolved = entry_service.resolve_link(db, token)
    if resolved is None:
        raise HTTPException(status_code=404, detail="链接不可用")
    link, binding, account = resolved
    state_error = link_service.link_state_error(link, binding, account)
    if state_error:
        raise HTTPException(status_code=410, detail="链接已失效，请回公众号重新获取")
    if not bool(binding.code_enabled):
        raise HTTPException(status_code=403, detail="该相册未启用验证码")
    if not link.code_hash and not link.code_prev_hash:
        raise HTTPException(status_code=410, detail="验证码已失效，请回公众号重新获取")
    code = str(payload.get("code") or "").strip()
    ok, message, remaining = link_service.verify_code(db, link, binding, code)
    if not ok:
        status_code = 429 if remaining <= 0 else 400
        return JSONResponse({"ok": False, "message": message, "remaining": remaining}, status_code=status_code)
    viewer = entry_service.viewer_for(db, link, request.cookies.get(entry_service.VIEWER_COOKIE, ""), _ip(request), request.headers.get("user-agent", ""))
    link_service.refresh_open(db, link)
    entry = link_service.create_entry(db, binding, link, viewer)
    response = JSONResponse({"ok": True, "redirect": link_service.album_url(binding, entry)})
    _set_access_cookie(response, link, binding)
    return response


class SubscribeConsentPayload(BaseModel):
    state: str = Field(min_length=1)
    status: str = "accept"


def _trusted_subscribe_url(request: Request, url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    allowed = {request.url.netloc}
    base = link_service.public_base(request)
    if base:
        allowed.add(urlparse(base).netloc)
    return parsed.netloc in allowed


@router.get("/wechat/album-oauth/subscribe-config")
def subscribe_config(
    request: Request,
    state: str = "",
    url: str = "",
    db: Session = Depends(get_db),
):
    payload = link_service.parse_state(state)
    if not payload or payload.get("k") != "subscribe":
        raise HTTPException(status_code=400, detail="授权状态已过期，请重新打开链接")
    if not _trusted_subscribe_url(request, url):
        raise HTTPException(status_code=400, detail="页面地址不合法")
    account = db.get(WechatAccount, int(payload.get("a") or 0))
    if account is None or not account.enabled:
        raise HTTPException(status_code=404, detail="公众号不可用")
    try:
        config = jsapi_service.config(db, account, url)
    except WechatError as exc:
        raise HTTPException(status_code=400, detail=exc.as_dict()) from exc
    return {
        **config,
        "templates": [{"template_id": item, "title": ""} for item in (payload.get("tpl") or [])],
    }


@router.post("/wechat/album-oauth/subscribe")
def subscribe_consent(payload: SubscribeConsentPayload, db: Session = Depends(get_db)):
    state = link_service.parse_state(payload.state)
    if not state or state.get("k") != "subscribe":
        raise HTTPException(status_code=400, detail="授权状态已过期，请重新打开链接")
    status = payload.status if payload.status in ("accept", "reject") else "accept"
    from backend.app.models import WechatSubscriber
    from backend.app.services.wechat import notifications as notify_service

    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.account_id == int(state.get("a") or 0),
            WechatSubscriber.openid_hash == str(state.get("h") or ""),
        )
    )
    if subscriber is None:
        raise HTTPException(status_code=404, detail="订阅用户不存在，请重新打开链接")
    template_ids = [str(item) for item in (state.get("tpl") or []) if item]
    notify_service.record_official_consent(
        db,
        subscriber=subscriber,
        account_id=subscriber.account_id,
        template_ids=template_ids,
        status=status,
        page="album-oauth",
    )
    return {"ok": True, "redirect": str(state.get("u") or "/")}


def _capture_unionid_bg(account_id: int, openid: str) -> None:
    """后台补 unionid：失败静默，独立会话避免阻塞请求。"""
    from backend.app.core.database import SessionLocal

    session = SessionLocal()
    try:
        account = session.get(WechatAccount, account_id)
        if account is None:
            return
        mini_service.capture_unionid(session, account, openid, timeout=5.0)
        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()


@router.get("/wechat/album-oauth/callback", response_class=HTMLResponse)
def oauth_callback(
    request: Request,
    background_tasks: BackgroundTasks,
    code: str = "",
    state: str = "",
    db: Session = Depends(get_db),
):
    payload = link_service.parse_state(state)
    if not payload:
        return _html(entry_service.error_page("授权失败", "授权状态已过期，请重新打开链接。", status=400))
    resolved = entry_service.resolve_link(db, str(payload.get("t") or ""))
    if resolved is None:
        return _html(entry_service.error_page("链接不可用", "链接不存在或已失效。", status=404))
    link, binding, account = resolved
    state_error = link_service.link_state_error(link, binding, account)
    if state_error:
        return _html(entry_service.error_page("链接不可用", "链接已失效，请回公众号重新获取。", status=410))
    if not code:
        link_service.record_event(db, link.id, "oauth_denied", detail={"reason": "no_code"})
        db.commit()
        return _html(entry_service.error_page("授权失败", "你取消了微信授权，请重新打开链接。", status=403))
    try:
        openid = link_service.exchange_oauth_code(account, code)
    except WechatError as exc:
        link_service.record_event(db, link.id, "oauth_denied", detail={"reason": exc.message})
        db.commit()
        return _html(entry_service.error_page("授权失败", exc.message, status=403))
    openid_hash = link_service.hmac_hex(openid, "openid")
    if (
        link.openid_hash
        and link.link_mode != "daily_public"
        and not _safe_equal(link.openid_hash, openid_hash)
    ):
        link_service.record_event(db, link.id, "oauth_denied", detail={"reason": "openid_mismatch"})
        db.commit()
        return _html(entry_service.error_page("无访问权限", "该链接不属于当前微信用户。", status=403))
    # unionid 只是补充信息，放后台执行，避免阻塞首开跳转
    background_tasks.add_task(_capture_unionid_bg, int(account.id), openid)
    subscriber = None
    notify_service = None
    try:
        from backend.app.services.wechat import notifications as notify_service

        subscriber = notify_service.ensure_subscriber(
            db,
            channel="official",
            account_id=account.id,
            openid=openid,
            source="oauth",
        )
    except Exception:
        db.rollback()
    link_service.record_event(db, link.id, "oauth_ok", viewer_hash=openid_hash)
    db.commit()
    base = link_service.public_base(request)
    mode = payload.get("mode")
    if mode == "guide":
        ticket = link_service.create_browser_ticket(db, link, openid_hash, openid_hash)
        target = link_service.short_url(base, str(payload.get("t") or "")) + "?" + urlencode({"bt": ticket, "guide": "1"})
    else:
        link_service.refresh_open(db, link)
        entry = link_service.create_entry(db, binding, link, openid_hash)
        target = link_service.album_url(binding, entry)
    if subscriber is not None and notify_service is not None:
        templates = [
            item
            for item in notify_service.list_templates(db, channel="official", account_id=account.id)
            if item.get("is_primary")
        ]
        template_ids = [str(item["template_id"]) for item in templates if item.get("template_id")]
        consents = notify_service.official_consent_map(db, subscriber.id, template_ids)
        if template_ids and any(consents.get(template_id) not in ("accept", "reject") for template_id in template_ids):
            token = link_service.sign_state(
                {
                    "k": "subscribe",
                    "a": account.id,
                    "h": openid_hash,
                    "u": target,
                    "tpl": template_ids,
                    "exp": _state_exp(),
                }
            )
            response = _html(entry_service.subscribe_page(state=token, target=target, templates=templates))
            _set_access_cookie(response, link, binding)
            return response
    response = RedirectResponse(target, status_code=302)
    _set_access_cookie(response, link, binding)
    return response


def _record_web_stay(
    db: Session,
    link: WechatAlbumLink,
    viewer_hash: str,
    detail: dict[str, Any],
) -> None:
    """把网页相册停留事件归到具体小程序用户，按天累加。"""
    try:
        seconds = int(detail.get("seconds") or 0)
    except (TypeError, ValueError):
        return
    if seconds < 5:
        return
    seconds = min(seconds, 3600)
    user = None
    subject = (viewer_hash or "").strip()
    for value in (subject,):
        if not value:
            continue
        user = db.scalar(
            select(WechatMiniUser).where(
                or_(
                    WechatMiniUser.unionid_hash == value,
                    WechatMiniUser.mini_openid_hash == value,
                )
            ).limit(1)
        )
        if user is not None:
            break
    if user is None:
        unlock = db.scalar(
            select(WechatMiniUnlock)
            .where(WechatMiniUnlock.link_id == link.id)
            .order_by(WechatMiniUnlock.id.desc())
            .limit(1)
        )
        if unlock is not None and unlock.subject_hash:
            user = db.scalar(
                select(WechatMiniUser).where(
                    or_(
                        WechatMiniUser.unionid_hash == unlock.subject_hash,
                        WechatMiniUser.mini_openid_hash == unlock.subject_hash,
                    )
                ).limit(1)
            )
    if user is None and link.openid_hash:
        uid = audience_service.uids_for_official_openids(
            db, [(int(link.account_id or 0), link.openid_hash)]
        ).get((int(link.account_id or 0), link.openid_hash))
        if uid:
            user = db.scalar(select(WechatMiniUser).where(WechatMiniUser.uid == uid))
    if user is None:
        return
    day = shanghai_now().strftime("%Y-%m-%d")
    row = db.scalar(
        select(WechatMiniAlbumStay).where(
            WechatMiniAlbumStay.user_id == user.id,
            WechatMiniAlbumStay.binding_id == link.binding_id,
            WechatMiniAlbumStay.channel == "web",
            WechatMiniAlbumStay.day_key == day,
        )
    )
    if row is None:
        db.add(
            WechatMiniAlbumStay(
                user_id=user.id,
                binding_id=link.binding_id,
                channel="web",
                day_key=day,
                seconds=seconds,
                visits=1,
            )
        )
    else:
        row.seconds = int(row.seconds or 0) + seconds
        row.visits = int(row.visits or 0) + 1


@router.post("/wechat/internal/album-events")
def internal_events(
    request: Request,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
):
    expected = (os.getenv("SQ_INTERNAL_TOKEN") or "").strip()
    provided = (request.headers.get("x-internal-token") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="内部令牌未配置")
    if not _safe_equal(expected, provided):
        raise HTTPException(status_code=403, detail="内部令牌校验失败")
    link_id = payload.get("link_id")
    event_type = str(payload.get("event_type") or "")
    if not isinstance(link_id, int) or event_type not in link_service.EVENT_TYPES:
        raise HTTPException(status_code=400, detail="事件参数错误")
    link = db.get(WechatAlbumLink, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="发行记录不存在")
    link_service.record_event(
        db,
        link.id,
        event_type,
        viewer_hash=str(payload.get("viewer_hash") or ""),
        ip=str(payload.get("ip") or ""),
        user_agent=str(payload.get("user_agent") or ""),
        detail=payload.get("detail") if isinstance(payload.get("detail"), dict) else {},
    )
    if event_type == "session_exchange":
        now = shanghai_now()
        if link.first_open_at is None:
            link.first_open_at = now
        link.last_open_at = now
    if event_type == "album_stay":
        detail = payload.get("detail") if isinstance(payload.get("detail"), dict) else {}
        _record_web_stay(db, link, str(payload.get("viewer_hash") or ""), detail)
    db.commit()
    return {"ok": True}


def _html(result: tuple[str, int], *, headers: Optional[dict[str, str]] = None) -> HTMLResponse:
    body, status_code = result
    merged = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    if headers:
        merged.update(headers)
    return HTMLResponse(body, status_code=status_code, headers=merged)


def _ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _safe_equal(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(str(left), str(right))


def _state_exp() -> int:
    return int((shanghai_now().replace(tzinfo=SHANGHAI_TZ) + timedelta(minutes=10)).timestamp())


def _set_viewer_cookie(response, value: str) -> None:
    response.set_cookie(
        entry_service.VIEWER_COOKIE,
        value,
        max_age=30 * 24 * 3600,
        httponly=True,
        samesite="lax",
        path="/api/wechat/album-entry",
    )


def _set_access_cookie(response, link: WechatAlbumLink, binding: WechatAlbumBinding) -> None:
    ttl = link_service.access_ttl(binding, link)
    response.set_cookie(
        entry_service.ACCESS_COOKIE,
        link_service.access_token(link, ttl),
        max_age=ttl,
        httponly=True,
        samesite="lax",
        path="/api/wechat/album-entry",
    )


def _viewer_cookie_headers(request: Request, link: WechatAlbumLink) -> dict[str, str]:
    return {}


class MiniReviewerPayload(BaseModel):
    is_reviewer: bool


@router.get("/wechat/mini-reviewers")
def list_mini_reviewers(
    keyword: str = "",
    only_reviewers: bool = False,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = select(WechatMiniUser)
    if only_reviewers:
        query = query.where(WechatMiniUser.is_reviewer.is_(True))
    if keyword.strip():
        kw = keyword.strip()
        query = query.where(
            (WechatMiniUser.nickname.ilike(f"%{kw}%")) |
            (WechatMiniUser.uid.ilike(f"%{kw}%"))
        )
    query = query.order_by(WechatMiniUser.id.desc()).limit(200)
    rows = db.scalars(query).all()
    return {
        "items": [
            {
                "id": row.id,
                "uid": row.uid or f"XM{int(row.id):05d}",
                "channel": "GZ" if row.unionid_hash else "XM",
                "nickname": row.nickname or f"微信用户 {row.uid or row.id}",
                "avatar_url": row.avatar_url or "",
                "is_reviewer": bool(row.is_reviewer),
                "login_count": int(row.login_count or 0),
                "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
            }
            for row in rows
        ]
    }


@router.put("/wechat/mini-reviewers/{user_id}")
def update_mini_reviewer(
    user_id: int,
    payload: MiniReviewerPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    row = db.get(WechatMiniUser, user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="小程序用户不存在")
    row.is_reviewer = bool(payload.is_reviewer)
    db.commit()
    return {"id": row.id, "is_reviewer": bool(row.is_reviewer)}
