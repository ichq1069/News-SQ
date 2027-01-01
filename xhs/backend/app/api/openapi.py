from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import OpenApiKey
from backend.app.services import openapi as svc
from backend.app.services.wechat import album_links

router = APIRouter(prefix="/openapi", tags=["openapi"])
admin_router = APIRouter(
    prefix="/admin/openapi",
    tags=["admin-openapi"],
    dependencies=[Depends(get_current_admin)],
)

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
_OPENAPI_MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _extract_key(request: Request) -> str:
    value = (request.headers.get("x-api-key") or "").strip()
    if value:
        return value
    auth = (request.headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.query_params.get("key") or "").strip()


def _client_ip(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else ""


def _authenticate(request: Request, db: Session) -> OpenApiKey:
    row = svc.authenticate(db, _extract_key(request))
    if row is None:
        raise HTTPException(status_code=401, detail="API Key 无效或已停用")
    return row


def _enforce_limits(row: OpenApiKey) -> None:
    if not svc.check_rate_limit(row.id, int(row.rate_limit_per_min or 0)):
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")
    if svc.quota_exceeded(row):
        raise HTTPException(status_code=429, detail="今日调用额度已用完")


def _require_key(request: Request, db: Session = Depends(get_db)) -> OpenApiKey:
    row = _authenticate(request, db)
    _enforce_limits(row)
    return row


def require_scope(scope: str):
    def dependency(request: Request, db: Session = Depends(get_db)) -> OpenApiKey:
        row = _authenticate(request, db)
        if not svc.has_scope(row, scope):
            raise HTTPException(status_code=403, detail=f"缺少权限: {scope}")
        _enforce_limits(row)
        return row

    return dependency


def _media_dir() -> Path:
    from backend.app.core.config import get_settings

    return Path(get_settings().storage_dir) / "media"


def _finish(
    db: Session,
    key: OpenApiKey,
    request: Request,
    endpoint: str,
    started: float,
    *,
    status_code: int = 200,
    bytes_out: int = 0,
) -> None:
    if status_code < 400:
        svc.consume(db, key)
    svc.record_usage(
        db,
        key,
        endpoint=endpoint,
        method=request.method,
        status_code=status_code,
        bytes_out=bytes_out,
        latency_ms=int((time.monotonic() - started) * 1000),
        ip=_client_ip(request),
    )


def _push_to_stb_album(
    album_id: str,
    *,
    filename: str,
    content: bytes,
    content_type: str,
    client_ip: str,
    auto_approve: bool,
) -> Any:
    from backend.app.api import stb_admin

    try:
        return stb_admin.upload_album_image(
            album_id,
            filename=filename,
            content=content,
            content_type=content_type,
            email="openapi@stb.local",
            client_ip=client_ip,
            auto_approve=auto_approve,
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"STB 相册上传失败: {exc}") from exc


class FromUrlPayload(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    album_id: str = Field(default="", max_length=64)
    auto_approve: bool = False


# ---------------------------------------------------------------------------
# v1 开放接口
# ---------------------------------------------------------------------------


@router.get("/v1/me")
def openapi_me(
    request: Request,
    key: OpenApiKey = Depends(_require_key),
    db: Session = Depends(get_db),
):
    started = time.monotonic()
    svc.reset_daily_if_needed(key)
    quota = int(key.quota_daily or 0)
    used = int(key.used_today or 0)
    payload = {
        "name": key.name or "",
        "prefix": key.key_prefix or "",
        "scopes": list(key.scopes or []),
        "quota_daily": quota,
        "used_today": used,
        "remaining_today": max(0, quota - used) if quota > 0 else None,
        "rate_limit_per_min": int(key.rate_limit_per_min or 0),
        "request_count": int(key.request_count or 0),
        "expires_at": key.expires_at.isoformat() if key.expires_at else None,
        "available_scopes": svc.SCOPES,
    }
    _finish(db, key, request, "/openapi/v1/me", started)
    return payload


@router.get("/v1/albums")
def openapi_albums(
    request: Request,
    key: OpenApiKey = Depends(require_scope("albums:read")),
    db: Session = Depends(get_db),
):
    from backend.app.services.wechat import sources

    started = time.monotonic()
    try:
        albums = sources.list_stb_albums()
    except HTTPException as exc:
        _finish(db, key, request, "/openapi/v1/albums", started, status_code=exc.status_code)
        raise
    _finish(db, key, request, "/openapi/v1/albums", started)
    return {"items": albums, "total": len(albums)}


@router.get("/v1/images")
def openapi_images(
    request: Request,
    album_id: str = Query(default="", max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, ge=1, le=100),
    media_type: str = Query(default="image", pattern="^(image|video|all)$"),
    key: OpenApiKey = Depends(require_scope("images:read")),
    db: Session = Depends(get_db),
):
    from backend.app.services.wechat import sources

    started = time.monotonic()
    target = (album_id or "").strip()
    if not target:
        _finish(db, key, request, "/openapi/v1/images", started, status_code=400)
        raise HTTPException(status_code=400, detail="album_id 必填")
    try:
        data = sources.list_stb_media(
            album_id=target,
            media_type=media_type,
            page=page,
            page_size=page_size,
        )
    except HTTPException as exc:
        _finish(db, key, request, "/openapi/v1/images", started, status_code=exc.status_code)
        raise
    items = [
        {
            "id": str(item.get("id") or ""),
            "url": str(item.get("url") or ""),
            "thumb": str(item.get("thumb") or ""),
            "width": int(item.get("width") or 0),
            "height": int(item.get("height") or 0),
            "title": str(item.get("title") or ""),
            "media_type": str(item.get("media_type") or "image"),
            "created_at": item.get("created_at") or "",
        }
        for item in (data.get("items") or [])
    ]
    payload = {
        "album_id": target,
        "page": page,
        "page_size": page_size,
        "total": int(data.get("total") or 0),
        "items": items,
    }
    _finish(db, key, request, "/openapi/v1/images", started)
    return payload


@router.post("/v1/images")
async def openapi_upload_image(
    request: Request,
    file: UploadFile = File(...),
    album_id: str = Form(default=""),
    auto_approve: bool = Form(default=False),
    key: OpenApiKey = Depends(require_scope("images:write")),
    db: Session = Depends(get_db),
):
    from backend.app.api import files as files_api

    started = time.monotonic()
    filename = (file.filename or "").strip()
    ext = Path(filename).suffix.lower()
    if ext not in _IMAGE_EXTS:
        _finish(db, key, request, "/openapi/v1/images", started, status_code=400)
        raise HTTPException(status_code=400, detail=f"仅支持图片格式: {', '.join(sorted(_IMAGE_EXTS))}")
    media_dir = _media_dir()
    media_dir.mkdir(parents=True, exist_ok=True)
    file_name = f"xhs-openapi-k{key.id}-{uuid4().hex}{ext}"
    output_path = media_dir / file_name
    try:
        size = await files_api._write_upload_limited(
            file, output_path, _OPENAPI_MAX_UPLOAD_BYTES, ext
        )
    except HTTPException as exc:
        _finish(db, key, request, "/openapi/v1/images", started, status_code=exc.status_code)
        raise
    content = output_path.read_bytes()
    payload: dict[str, Any] = svc.build_media_payload(
        file_name,
        size=size,
        public_base=album_links.public_base(request),
    )
    payload["content_type"] = files_api._media_type(file_name)
    target_album = (album_id or "").strip()
    if target_album:
        try:
            stb_result = _push_to_stb_album(
                target_album,
                filename=filename or file_name,
                content=content,
                content_type=payload["content_type"],
                client_ip=_client_ip(request),
                auto_approve=auto_approve,
            )
        except HTTPException as exc:
            _finish(db, key, request, "/openapi/v1/images", started, status_code=exc.status_code)
            raise
        payload["album"] = {"id": target_album, "result": stb_result}
    _finish(db, key, request, "/openapi/v1/images", started, bytes_out=size)
    return payload


@router.post("/v1/images/from-url")
def openapi_upload_from_url(
    payload: FromUrlPayload,
    request: Request,
    key: OpenApiKey = Depends(require_scope("images:write")),
    db: Session = Depends(get_db),
):
    from backend.app.api import files as files_api

    started = time.monotonic()
    try:
        content, content_type, ext = svc.fetch_remote_image(payload.url)
    except ValueError as exc:
        _finish(db, key, request, "/openapi/v1/images/from-url", started, status_code=400)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    media_dir = _media_dir()
    media_dir.mkdir(parents=True, exist_ok=True)
    file_name = f"xhs-openapi-k{key.id}-{uuid4().hex}{ext}"
    output_path = media_dir / file_name
    output_path.write_bytes(content)
    size = len(content)
    result: dict[str, Any] = svc.build_media_payload(
        file_name,
        size=size,
        public_base=album_links.public_base(request),
    )
    result["content_type"] = files_api._media_type(file_name)
    result["source_url"] = payload.url
    target_album = (payload.album_id or "").strip()
    if target_album:
        try:
            stb_result = _push_to_stb_album(
                target_album,
                filename=file_name,
                content=content,
                content_type=content_type,
                client_ip=_client_ip(request),
                auto_approve=payload.auto_approve,
            )
        except HTTPException as exc:
            _finish(db, key, request, "/openapi/v1/images/from-url", started, status_code=exc.status_code)
            raise
        result["album"] = {"id": target_album, "result": stb_result}
    _finish(db, key, request, "/openapi/v1/images/from-url", started, bytes_out=size)
    return result


@router.get("/v1/random")
def openapi_random_image(
    request: Request,
    album_id: str = Query(default="", max_length=64),
    key: OpenApiKey = Depends(require_scope("images:read")),
    db: Session = Depends(get_db),
):
    from backend.app.services import public_random_image as random_service

    started = time.monotonic()
    target = (album_id or "").strip()
    if not target:
        _finish(db, key, request, "/openapi/v1/random", started, status_code=400)
        raise HTTPException(status_code=400, detail="album_id 必填")
    item = random_service.pick_item(target)
    if not item:
        _finish(db, key, request, "/openapi/v1/random", started, status_code=404)
        raise HTTPException(status_code=404, detail="该相册暂无可用图片")
    payload = {
        "id": str(item.get("id") or ""),
        "album_id": target,
        "url": str(item.get("url") or ""),
        "thumb": str(item.get("thumb") or ""),
        "width": int(item.get("width") or 0),
        "height": int(item.get("height") or 0),
        "title": str(item.get("title") or ""),
        "media_type": str(item.get("media_type") or "image"),
    }
    _finish(db, key, request, "/openapi/v1/random", started)
    return payload


@router.delete("/v1/images/{file_name}")
def openapi_delete_image(
    file_name: str,
    request: Request,
    key: OpenApiKey = Depends(require_scope("images:write")),
    db: Session = Depends(get_db),
):
    started = time.monotonic()
    prefix = f"xhs-openapi-k{key.id}-"
    if (
        Path(file_name).name != file_name
        or ".." in file_name
        or not file_name.startswith(prefix)
    ):
        _finish(db, key, request, "/openapi/v1/images/{id}", started, status_code=404)
        raise HTTPException(status_code=404, detail="图片不存在")
    path = _media_dir() / file_name
    if not path.is_file():
        _finish(db, key, request, "/openapi/v1/images/{id}", started, status_code=404)
        raise HTTPException(status_code=404, detail="图片不存在")
    path.unlink(missing_ok=True)
    _finish(db, key, request, "/openapi/v1/images/{id}", started)
    return {"deleted": file_name}


# ---------------------------------------------------------------------------
# 管理端：Key 管理与用量统计
# ---------------------------------------------------------------------------


@admin_router.get("/scopes")
def admin_openapi_scopes():
    return {"scopes": svc.SCOPES, "defaults": svc.DEFAULT_SCOPES}


@admin_router.get("/keys")
def admin_openapi_keys(db: Session = Depends(get_db)):
    return {"items": svc.list_keys(db)}


@admin_router.post("/keys")
def admin_openapi_create_key(payload: dict[str, Any], db: Session = Depends(get_db)):
    expires_at = None
    raw_expires = payload.get("expires_at")
    if isinstance(raw_expires, str) and raw_expires.strip():
        try:
            from datetime import datetime

            expires_at = datetime.fromisoformat(raw_expires.replace("Z", "+00:00"))
        except ValueError:
            expires_at = None
    return svc.create_key(
        db,
        name=str(payload.get("name") or ""),
        note=str(payload.get("note") or ""),
        scopes=payload.get("scopes"),
        quota_daily=int(payload.get("quota_daily") or 1000),
        rate_limit_per_min=int(payload.get("rate_limit_per_min") or 60),
        expires_at=expires_at,
    )


@admin_router.put("/keys/{key_id}")
def admin_openapi_update_key(
    key_id: int, payload: dict[str, Any], db: Session = Depends(get_db)
):
    row = svc.update_key(db, key_id, payload)
    if row is None:
        raise HTTPException(status_code=404, detail="Key 不存在")
    return row


@admin_router.delete("/keys/{key_id}")
def admin_openapi_delete_key(key_id: int, db: Session = Depends(get_db)):
    if not svc.delete_key(db, key_id):
        raise HTTPException(status_code=404, detail="Key 不存在")
    return {"ok": True}


@admin_router.get("/usage")
def admin_openapi_usage(
    days: int = Query(default=7, ge=1, le=90),
    key_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    return svc.usage_summary(db, days=days, key_id=key_id)
