from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests
from fastapi import APIRouter, Body, Depends, HTTPException, Query

from backend.app.core.deps import get_current_admin
from backend.app.models import User

router = APIRouter(prefix="/stb-admin", tags=["stb-admin"])

_TIMEOUT = 30


def _base_url() -> str:
    value = (os.getenv("STB_BASE_URL") or "http://127.0.0.1:25519").strip().rstrip("/")
    return value


def _service_token() -> str:
    token = (os.getenv("STB_SERVICE_TOKEN") or "").strip()
    if not token:
        path = (os.getenv("STB_SERVICE_TOKEN_FILE") or "/opt/xhs/.stb_service_token").strip()
        try:
            token = Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            token = ""
    if not token:
        raise HTTPException(status_code=503, detail="STB 服务令牌未配置")
    return token


def _call(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json: Any = None,
    headers: dict[str, str] | None = None,
    service_token: bool = True,
) -> Any:
    merged: dict[str, str] = {}
    if service_token:
        merged["X-STB-Service-Token"] = _service_token()
    merged.update(headers or {})
    try:
        response = requests.request(
            method,
            f"{_base_url()}{path}",
            params=params,
            json=json,
            headers=merged,
            timeout=_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"STB 服务不可达: {exc}") from exc
    try:
        data = response.json()
    except ValueError:
        data = {"error": response.text[:500]}
    if response.status_code >= 400:
        detail = data.get("error") if isinstance(data, dict) else None
        raise HTTPException(status_code=response.status_code, detail=detail or "STB 请求失败")
    return data


def upload_album_image(
    album_id: str,
    *,
    filename: str,
    content: bytes,
    content_type: str,
    email: str,
    client_ip: str = "",
) -> Any:
    headers = {"X-STB-Service-Token": _service_token()}
    try:
        response = requests.post(
            f"{_base_url()}/api/images/albums/{album_id}/upload",
            data={"albumId": album_id, "email": email, "ip": client_ip},
            files={"image": (filename, content, content_type or "application/octet-stream")},
            headers=headers,
            timeout=120,
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="STB 服务暂不可用") from exc
    try:
        data = response.json()
    except ValueError:
        data = {"error": response.text[:500]}
    if response.status_code >= 400:
        detail = data.get("error") if isinstance(data, dict) else None
        raise HTTPException(status_code=response.status_code, detail=detail or "STB 上传失败")
    return data


@router.post("/albums/query")
def query_albums(
    payload: dict[str, Any] = Body(default_factory=dict),
    _: User = Depends(get_current_admin),
):
    body = {
        "page": payload.get("page", 1),
        "limit": payload.get("limit", 20),
        "name": payload.get("name") or "",
        "permission": payload.get("permission") or "",
        "username": payload.get("username") or "",
    }
    return _call("POST", "/api/admin/albums", json=body)


@router.post("/albums")
def create_album(
    payload: dict[str, Any] = Body(...),
    _: User = Depends(get_current_admin),
):
    return _call("POST", "/api/admin/albums/new", json=payload)


@router.put("/albums/{album_id}")
def update_album(
    album_id: str,
    payload: dict[str, Any] = Body(...),
    _: User = Depends(get_current_admin),
):
    return _call("PUT", f"/api/admin/albums/{album_id}", json=payload)


@router.post("/users/search")
def search_users(
    payload: dict[str, Any] = Body(default_factory=dict),
    _: User = Depends(get_current_admin),
):
    return _call("POST", "/api/admin/users/search", json={"username": payload.get("username") or ""})


@router.get("/tourist-uploads")
def tourist_uploads(
    status: str = Query(default="pending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    _: User = Depends(get_current_admin),
):
    return _call(
        "GET",
        "/api/admin/tourist-uploads",
        params={"status": status, "page": page, "limit": limit},
    )


@router.post("/tourist-uploads/{album_id}/{image_id}/{action}")
def review_tourist_upload(
    album_id: str,
    image_id: str,
    action: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    _: User = Depends(get_current_admin),
):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="无效的审核动作")
    return _call(
        "POST",
        f"/api/auth/albums/{album_id}/tourist-uploads/{image_id}/{action}",
        json=payload,
    )


@router.get("/duplicate-uploads")
def duplicate_uploads(
    status: str = Query(default="pending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    _: User = Depends(get_current_admin),
):
    return _call(
        "GET",
        "/api/admin/duplicate-uploads",
        params={"status": status, "page": page, "limit": limit},
    )


@router.post("/duplicate-uploads/{request_id}/decision")
def decide_duplicate(
    request_id: str,
    payload: dict[str, Any] = Body(...),
    _: User = Depends(get_current_admin),
):
    action = str(payload.get("action") or "")
    if action not in ("join", "ignore"):
        raise HTTPException(status_code=400, detail="无效的决策动作")
    return _call(
        "POST",
        f"/api/admin/duplicate-uploads/{request_id}/decision",
        json={"action": action},
    )


@router.get("/site-config")
def site_config(_: User = Depends(get_current_admin)):
    return _call("POST", "/api/auth/config")
