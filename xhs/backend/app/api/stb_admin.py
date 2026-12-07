from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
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
    auto_approve: bool = False,
    source_meta: dict[str, Any] | None = None,
) -> Any:
    headers = {"X-STB-Service-Token": _service_token()}
    fields = {"albumId": album_id, "email": email, "ip": client_ip}
    if auto_approve:
        fields["autoApprove"] = "1"
    for key, value in (source_meta or {}).items():
        if value is None:
            continue
        fields[key] = str(value)
    try:
        response = requests.post(
            f"{_base_url()}/api/images/albums/{album_id}/upload",
            data=fields,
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


def _asset_url(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    from backend.app.services.wechat import sources as stb_sources

    display, _ = stb_sources._stb_display_url(raw, stb_sources.stb_public_base())
    if display.startswith("/"):
        from backend.app.services.wechat import album_links

        base = album_links.public_base()
        return f"{base}{display}" if base else display
    return display


@router.get("/duplicate-uploads")
def duplicate_uploads(
    status: str = Query(default="pending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    _: User = Depends(get_current_admin),
):
    data = _call(
        "GET",
        "/api/admin/duplicate-uploads",
        params={"status": status, "page": page, "limit": limit},
    )
    items: list[dict[str, Any]] = []
    for row in (data.get("requests") or data.get("items") or []):
        if not isinstance(row, dict):
            continue
        image = row.get("image") if isinstance(row.get("image"), dict) else {}
        target = row.get("targetAlbum") if isinstance(row.get("targetAlbum"), dict) else {}
        source = row.get("sourceAlbum") if isinstance(row.get("sourceAlbum"), dict) else {}
        items.append(
            {
                "id": str(row.get("_id") or row.get("id") or ""),
                "name": str(image.get("name") or row.get("name") or ""),
                "thumb": _asset_url(
                    image.get("thumb") or image.get("url") or row.get("thumb") or ""
                ),
                "url": _asset_url(image.get("url") or row.get("url") or ""),
                "md5": str(image.get("md5") or row.get("md5") or ""),
                "status": str(row.get("status") or ""),
                "album": str(target.get("name") or row.get("album") or ""),
                "album_id": str(target.get("_id") or row.get("targetAlbum") or ""),
                "source_album": str(source.get("name") or row.get("source_album") or ""),
                "created_at": str(row.get("createdAt") or row.get("created_at") or ""),
            }
        )
    return {
        "items": items,
        "total": int(data.get("total") or len(items)),
        "page": int(data.get("page") or page),
        "status": status,
    }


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


def _run_mini(call):
    from backend.app.services.wechat.mini import WechatError

    try:
        return call()
    except WechatError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


@router.post("/stats")
def system_stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(lambda: mini_service.admin_overview(db, mini_service.APP_ADMIN_SESSION))


@router.post("/users/query")
def query_users(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_users(
            db,
            mini_service.APP_ADMIN_SESSION,
            page=int(payload.get("page") or 1),
            limit=min(100, max(1, int(payload.get("limit") or 20))),
            keyword=str(payload.get("keyword") or payload.get("username") or ""),
        )
    )


@router.post("/invite-codes/query")
def query_invite_codes(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_invite_codes(
            db,
            mini_service.APP_ADMIN_SESSION,
            page=int(payload.get("page") or 1),
            limit=min(100, max(1, int(payload.get("limit") or 20))),
        )
    )


@router.post("/logs/query")
def query_logs(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_upload_logs(
            db,
            mini_service.APP_ADMIN_SESSION,
            page=int(payload.get("page") or 1),
            limit=min(100, max(1, int(payload.get("limit") or 20))),
            keyword=str(payload.get("keyword") or ""),
            date_from=str(payload.get("date_from") or ""),
            date_to=str(payload.get("date_to") or ""),
        )
    )


@router.get("/album-bindings")
def admin_album_bindings(
    keyword: str = Query(default="", max_length=64),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_bindings(
            db, mini_service.APP_ADMIN_SESSION, keyword=keyword
        )
    )


@router.get("/album-bindings/{binding_id}")
def admin_album_binding_detail(
    binding_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_binding_detail(
            db, mini_service.APP_ADMIN_SESSION, binding_id
        )
    )


@router.put("/album-bindings/{binding_id}")
def admin_album_binding_update(
    binding_id: int,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_binding_update(
            db, mini_service.APP_ADMIN_SESSION, binding_id, payload
        )
    )


@router.put("/album-bindings/{binding_id}/album")
def admin_album_settings_update(
    binding_id: int,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_album_update(
            db, mini_service.APP_ADMIN_SESSION, binding_id, payload
        )
    )


@router.post("/album-bindings/{binding_id}/notes/merge")
def admin_album_note_merge(
    binding_id: int,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    image_ids = payload.get("image_ids") or []
    text = str(payload.get("text") or "")
    return _run_mini(
        lambda: mini_service.admin_album_note_merge(
            db,
            mini_service.APP_ADMIN_SESSION,
            binding_id,
            image_ids=list(image_ids),
            text=text,
        )
    )


@router.delete("/album-bindings/{binding_id}/images/{image_id}")
def admin_album_delete_image(
    binding_id: int,
    image_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_album_delete_image(
            db, mini_service.APP_ADMIN_SESSION, binding_id, image_id
        )
    )


@router.get("/reviews")
def admin_reviews(
    status: str = Query(default="pending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    album_id: str = Query(default="", max_length=64),
    keyword: str = Query(default="", max_length=64),
    date_from: str = Query(default="", max_length=10),
    date_to: str = Query(default="", max_length=10),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_review_queue(
            db,
            mini_service.APP_ADMIN_SESSION,
            status=status,
            page=page,
            limit=limit,
            album_id=album_id,
            keyword=keyword,
            date_from=date_from,
            date_to=date_to,
        )
    )


@router.get("/reviews/stats")
def admin_review_stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_review_stats(db, mini_service.APP_ADMIN_SESSION)
    )


@router.post("/reviews/batch")
def admin_review_batch(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    items = payload.get("items") or []
    action = str(payload.get("action") or "")
    reason = str(payload.get("reason") or "")
    return _run_mini(
        lambda: mini_service.admin_review_batch(
            db,
            mini_service.APP_ADMIN_SESSION,
            items=list(items),
            action=action,
            reason=reason,
        )
    )


@router.post("/reviews/{album_id}/{image_id}")
def admin_review_single(
    album_id: str,
    image_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    action = str(payload.get("action") or "")
    reason = str(payload.get("reason") or "")
    return _run_mini(
        lambda: mini_service.admin_review_upload(
            db,
            mini_service.APP_ADMIN_SESSION,
            album_id=album_id,
            image_id=image_id,
            action=action,
            reason=reason,
        )
    )


@router.get("/album-bindings/{binding_id}/images")
def admin_album_images(
    binding_id: int,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=30, ge=1, le=60),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat import mini as mini_service

    return _run_mini(
        lambda: mini_service.admin_album_images(
            db, mini_service.APP_ADMIN_SESSION, binding_id, page=page, limit=limit
        )
    )


@router.get("/intermediate")
def list_intermediate(
    status: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    return stb_intermediate.list_items(db, status=status.strip(), page=page, limit=limit)


@router.get("/intermediate/settings")
def get_intermediate_settings(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    return stb_intermediate.get_settings(db)


@router.put("/intermediate/settings")
def update_intermediate_settings(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    current = stb_intermediate.get_settings(db)
    try:
        publish_hour = int(payload.get("publish_hour", current["publish_hour"]))
        publish_minute = int(payload.get("publish_minute", current["publish_minute"]))
        batch_size = int(payload.get("batch_size", current["batch_size"]))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="参数格式不正确")
    auto_plan_raw = payload.get("auto_plan_enabled", current.get("auto_plan_enabled", 1))
    try:
        auto_plan_enabled = 1 if int(auto_plan_raw) else 0
    except (TypeError, ValueError):
        auto_plan_enabled = current.get("auto_plan_enabled", 1)
    return stb_intermediate.save_settings(
        db,
        publish_hour=publish_hour,
        publish_minute=publish_minute,
        batch_size=batch_size,
        auto_plan_enabled=auto_plan_enabled,
    )


@router.get("/intermediate/plan")
def get_intermediate_plan(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    return stb_intermediate.plan_view(db)


@router.get("/intermediate/plan/pool")
def list_intermediate_plan_pool(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    return stb_intermediate.list_unscheduled_pool(db, page=page, limit=limit)


@router.post("/intermediate/plan/auto")
def auto_plan_intermediate(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    batch_size = payload.get("batch_size")
    try:
        batch = int(batch_size) if batch_size is not None else None
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="batch_size 格式不正确")
    try:
        return stb_intermediate.auto_plan(db, batch_size=batch)
    except stb_intermediate.PlanError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/intermediate/plan/swap")
def swap_intermediate_plan_item(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    try:
        item_id = int(payload.get("item_id"))
        replacement_id = int(payload.get("replacement_id"))
    except (TypeError, ValueError, TypeError):
        raise HTTPException(status_code=400, detail="参数格式不正确")
    try:
        return stb_intermediate.swap_item(db, item_id=item_id, replacement_id=replacement_id)
    except stb_intermediate.PlanError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/intermediate/plan/reschedule")
def reschedule_intermediate_plan_item(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    try:
        item_id = int(payload.get("item_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="参数格式不正确")
    day = str(payload.get("day") or "")
    try:
        return stb_intermediate.reschedule_item(db, item_id=item_id, day=day)
    except stb_intermediate.PlanError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/intermediate/plan/unschedule")
def unschedule_intermediate_plan_item(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    try:
        item_id = int(payload.get("item_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="参数格式不正确")
    try:
        return stb_intermediate.unschedule_item(db, item_id=item_id)
    except stb_intermediate.PlanError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/intermediate/{item_id}")
def delete_intermediate(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    return {"deleted": stb_intermediate.delete_items(db, [item_id])}


@router.post("/intermediate/supplement")
def supplement_intermediate(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    raw_limit = payload.get("limit") if isinstance(payload, dict) else None
    if raw_limit in (None, ""):
        return stb_intermediate.publish_due(db)
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        limit = 30
    return stb_intermediate.publish_due(db, limit=max(1, min(limit, 200)))


@router.post("/intermediate/retry")
def retry_intermediate(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services import stb_intermediate

    raw_ids = payload.get("ids") if isinstance(payload, dict) else []
    ids: list[int] = []
    for value in raw_ids or []:
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            continue
    return {"retried": stb_intermediate.retry_items(db, ids)}


@router.post("/albums/{album_id}/backfill-originals")
def backfill_originals(
    album_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat.archive_backfill import backfill_album_originals

    raw_limit = payload.get("limit") if isinstance(payload, dict) else None
    try:
        limit = int(raw_limit) if raw_limit not in (None, "") else 10
    except (TypeError, ValueError):
        limit = 10
    return backfill_album_originals(db, album_id, limit=limit)


@router.post("/albums/{album_id}/repair-source-meta")
def repair_source_meta(
    album_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    from backend.app.services.wechat.archive_backfill import repair_album_source_meta

    raw_limit = payload.get("limit") if isinstance(payload, dict) else None
    try:
        limit = int(raw_limit) if raw_limit not in (None, "") else 500
    except (TypeError, ValueError):
        limit = 500
    return repair_album_source_meta(db, album_id, limit=limit)
