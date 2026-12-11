"""QTB 融合视图 API（第二代「STB 融合页面」后端）。

在单一程序内以 **SQ 管理员身份**直读 STB 相册域 MongoDB，向前端「融合视图」
页提供总览、相册列表与相册图片。路径统一收敛在 `/api/qtb/stb/*`，避免与
STB 原 `/api/admin/*` 在融合后与 SQ 管理端同名路径冲突。

集合名与字段名沿用 STB：users / albums / images / configs。
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User
from backend.app.qtb.admin import get_qtb_mode
from backend.app.qtb.stb.db import get_collection, ping

router = APIRouter(prefix="/qtb/stb", tags=["qtb-stb-fusion"])

PERMISSIONS = {"public", "private", "restricted"}


def _oid(value) -> Optional[ObjectId]:
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def _jsonable(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


def _cover_url(album, images_coll) -> str:
    cover = album.get("cover")
    if isinstance(cover, str) and cover:
        return cover
    cover_image = album.get("coverImage")
    if isinstance(cover_image, ObjectId):
        img = images_coll.find_one({"_id": cover_image}, {"url": 1, "thumb": 1})
        if img:
            return img.get("thumb") or img.get("url") or ""
    fallback = album.get("coverFallback") or {}
    if fallback.get("thumb") or fallback.get("url"):
        return fallback.get("thumb") or fallback.get("url") or ""
    img = images_coll.find_one({"album": album.get("_id")}, {"url": 1, "thumb": 1})
    if img:
        return img.get("thumb") or img.get("url") or ""
    return ""


def _album_items(albums, images_coll, users_coll) -> list[dict]:
    items = []
    for album in albums:
        owner = ""
        uid = album.get("user")
        if uid is not None:
            owner_doc = users_coll.find_one({"_id": uid}, {"username": 1})
            owner = (owner_doc or {}).get("username", "")
        items.append(
            {
                "_id": str(album.get("_id")),
                "name": album.get("name") or "",
                "permission": album.get("permission") or "",
                "owner": owner,
                "domainSlug": album.get("domainSlug") or "",
                "allowTouristUpload": bool(album.get("allowTouristUpload")),
                "imageCount": images_coll.count_documents({"album": album.get("_id")}),
                "viewCount": int(album.get("viewCount") or 0),
                "followerCount": int(album.get("followerCount") or 0),
                "cover": _cover_url(album, images_coll),
                "createdAt": _jsonable(album.get("createdAt")),
                "updatedAt": _jsonable(album.get("updatedAt")),
            }
        )
    return items


@router.get("/overview")
def overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    mode = get_qtb_mode(db)
    albums = get_collection("albums")
    images = get_collection("images")
    users = get_collection("users")
    conf = get_collection("configs").find_one({}) or {}
    site = conf.get("site") or {}

    total_size = 0
    for row in images.aggregate([{"$group": {"_id": None, "size": {"$sum": "$size"}}}]):
        try:
            total_size = int(row.get("size") or 0)
        except (TypeError, ValueError):
            total_size = 0

    return {
        "mode": mode.mode,
        "modeUpdatedAt": _jsonable(mode.updated_at),
        "mongoReachable": ping(),
        "counts": {
            "albums": albums.count_documents({}),
            "publicAlbums": albums.count_documents({"permission": "public"}),
            "images": images.count_documents({}),
            "users": users.count_documents({}),
        },
        "storageBytes": total_size,
        "site": {
            "url": site.get("url") or "",
            "albumDomain": site.get("albumDomain") or "",
        },
    }


@router.get("/albums")
def list_albums(
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    keyword: str = "",
    permission: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    albums = get_collection("albums")
    images = get_collection("images")
    users = get_collection("users")

    query: dict = {}
    if permission in PERMISSIONS:
        query["permission"] = permission

    keyword = (keyword or "").strip()
    if keyword:
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        owner_ids = [
            u["_id"]
            for u in users.find({})
            if pattern.search(str(u.get("username") or ""))
        ]
        or_terms: list = [{"name": pattern}]
        if owner_ids:
            or_terms.append({"user": {"$in": owner_ids}})
        query["$or"] = or_terms

    total = albums.count_documents(query)
    skip = (page - 1) * page_size
    cursor = albums.find(query).sort("createdAt", -1).skip(skip).limit(page_size)

    items = _album_items(cursor, images, users)

    return {"items": items, "total": total, "page": page, "pageSize": page_size}


@router.get("/albums/{album_id}/images")
def album_images(
    album_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    oid = _oid(album_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="相册不存在")
    album = get_collection("albums").find_one({"_id": oid})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")

    images = get_collection("images")
    query = {"album": oid}
    total = images.count_documents(query)
    skip = (page - 1) * page_size
    cursor = images.find(query).sort("date", -1).skip(skip).limit(page_size)

    items = []
    for img in cursor:
        items.append(
            {
                "_id": str(img.get("_id")),
                "name": img.get("name") or "",
                "url": img.get("url") or "",
                "thumb": img.get("thumb") or "",
                "size": int(img.get("size") or 0),
                "width": img.get("width"),
                "height": img.get("height"),
                "isPublic": bool(img.get("isPublic")),
                "remarks": img.get("remarks") or "",
                "tags": _jsonable(img.get("tags") or []),
                "date": _jsonable(img.get("date") or img.get("createdAt")),
            }
        )

    return {
        "album": {"_id": str(oid), "name": album.get("name") or ""},
        "items": items,
        "total": total,
        "page": page,
        "pageSize": page_size,
    }


@router.patch("/albums/{album_id}")
def update_album(
    album_id: str,
    body: dict,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    oid = _oid(album_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="相册不存在")
    albums = get_collection("albums")
    album = albums.find_one({"_id": oid})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")

    payload = body or {}
    actual: dict = {}
    if "name" in payload:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="相册名称不能为空")
        actual["name"] = name
    if "permission" in payload:
        permission = str(payload.get("permission") or "")
        if permission not in PERMISSIONS:
            raise HTTPException(status_code=400, detail="非法的相册权限")
        actual["permission"] = permission
    if "domainSlug" in payload:
        slug = str(payload.get("domainSlug") or "").strip()
        if slug:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", slug):
                raise HTTPException(status_code=400, detail="后缀仅支持字母、数字、下划线和短横线")
            duplicated = albums.find_one({"domainSlug": slug, "_id": {"$ne": oid}})
            if duplicated:
                raise HTTPException(status_code=400, detail="该相册后缀已被占用")
        actual["domainSlug"] = slug or None
    if "allowTouristUpload" in payload:
        actual["allowTouristUpload"] = bool(payload.get("allowTouristUpload"))
    if "coverImage" in payload:
        cover = payload.get("coverImage")
        if cover:
            cover_oid = _oid(cover)
            if cover_oid is None:
                raise HTTPException(status_code=400, detail="非法的封面图片")
            images = get_collection("images")
            if not images.find_one({"_id": cover_oid, "album": oid}, {"_id": 1}):
                raise HTTPException(status_code=400, detail="封面图片不属于该相册")
            actual["coverImage"] = cover_oid
        else:
            actual["coverImage"] = None

    if not actual:
        raise HTTPException(status_code=400, detail="没有要更新的字段")

    if actual.get("permission") == "private" and album.get("permission") != "private":
        get_collection("albumfollows").delete_many({"album": oid})
        get_collection("albumaccessrequests").update_many(
            {"album": oid, "status": "pending"},
            {"$set": {"status": "rejected", "decidedAt": datetime.utcnow()}},
        )
        actual["followerCount"] = 0

    actual["updatedAt"] = datetime.utcnow()
    albums.update_one({"_id": oid}, {"$set": actual})

    images_coll = get_collection("images")
    users_coll = get_collection("users")
    updated = _album_items([albums.find_one({"_id": oid})], images_coll, users_coll)[0]
    return {"message": "相册更新成功", "album": updated}


@router.delete("/albums/{album_id}")
def delete_album(
    album_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    oid = _oid(album_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="相册不存在")
    albums = get_collection("albums")
    album = albums.find_one({"_id": oid}, {"_id": 1})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")

    get_collection("images").update_many({"album": oid}, {"$set": {"album": None}})
    get_collection("albumfollows").delete_many({"album": oid})
    get_collection("albumaccessrequests").delete_many({"album": oid})
    albums.delete_one({"_id": oid})
    return {"message": "相册删除成功"}


_SENSITIVE_KEY_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "accesskey",
    "secretkey",
    "apikey",
    "privatekey",
    "credential",
    "authcode",
    "clientsecret",
)


def _is_sensitive_key(key: str) -> bool:
    normalized = str(key).lower().replace("_", "").replace("-", "")
    return any(marker in normalized for marker in _SENSITIVE_KEY_MARKERS)


def _redact(value):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if _is_sensitive_key(key):
                out[key] = "***" if item else item
            else:
                out[key] = _redact(item)
        return out
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return _jsonable(value)


def _mask_email(email: str) -> str:
    local, _, domain = str(email or "").partition("@")
    if not domain:
        return "***" if local else ""
    head = local[:1] if local else ""
    return f"{head}***@{domain}"


@router.get("/users")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    users = get_collection("users")
    query: dict = {}
    keyword = (keyword or "").strip()
    if keyword:
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        query["$or"] = [{"username": pattern}, {"email": pattern}]

    total = users.count_documents(query)
    skip = (page - 1) * page_size
    cursor = users.find(query).sort("createdAt", -1).skip(skip).limit(page_size)

    items = []
    for user in cursor:
        items.append(
            {
                "_id": str(user.get("_id")),
                "username": user.get("username") or "",
                "email": _mask_email(user.get("email") or ""),
                "role": user.get("role") or "",
                "status": user.get("status") or "",
                "founder": bool(user.get("founder")),
                "storageGroupId": str(user.get("storageGroupId") or ""),
                "createdAt": _jsonable(user.get("createdAt")),
                "lastLogin": _jsonable(user.get("lastLogin")),
            }
        )

    return {"items": items, "total": total, "page": page, "pageSize": page_size}


@router.get("/storage-groups")
def list_storage_groups(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    groups = get_collection("storagegroups")
    items = []
    for group in groups.find({}).sort("createdAt", 1):
        items.append(
            {
                "_id": str(group.get("_id")),
                "name": group.get("name") or "",
                "enabled": bool(group.get("enabled")),
                "storageSourceId": str(group.get("storageSourceId") or ""),
                "createdAt": _jsonable(group.get("createdAt")),
                "updatedAt": _jsonable(group.get("updatedAt")),
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/config")
def get_config(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    config = get_collection("configs").find_one({}) or {}
    config.pop("_id", None)
    config.pop("__v", None)
    return {"config": _redact(config)}


@router.get("/upload-logs")
def list_upload_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> dict:
    logs = get_collection("uploadlogs")
    users = get_collection("users")
    images = get_collection("images")

    total = logs.count_documents({})
    skip = (page - 1) * page_size
    cursor = logs.find({}).sort("createdAt", -1).skip(skip).limit(page_size)

    items = []
    for log in cursor:
        owner = ""
        uid = log.get("user")
        if uid is not None:
            owner = (users.find_one({"_id": uid}, {"username": 1}) or {}).get("username", "")
        image_id = log.get("image")
        image_url = ""
        if image_id is not None:
            image_doc = images.find_one({"_id": image_id}, {"url": 1, "thumb": 1})
            if image_doc:
                image_url = image_doc.get("thumb") or image_doc.get("url") or ""
        items.append(
            {
                "_id": str(log.get("_id")),
                "originalName": log.get("originalName") or "",
                "format": log.get("format") or "",
                "size": int(log.get("size") or 0),
                "width": log.get("width"),
                "height": log.get("height"),
                "ip": log.get("ip") or "",
                "owner": owner,
                "imageUrl": image_url,
                "createdAt": _jsonable(log.get("createdAt")),
            }
        )

    return {"items": items, "total": total, "page": page, "pageSize": page_size}


@router.get("/session-token")
def stb_session_token(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> dict:
    """为当前 QTB 管理员签发 STB 管理员令牌，供原生页面调用完整 STB 接口。"""
    from backend.app.qtb.stb.auth import sign_access_token

    users = get_collection("users")
    user = None
    username = (getattr(admin, "username", None) or "").strip()
    if username:
        user = users.find_one({"username": username})
    if not user:
        service_user = os.getenv("STB_SERVICE_USER", "boy").strip()
        if service_user:
            user = users.find_one({"username": service_user})
    if not user:
        user = users.find_one({"role": "admin"})
    if not user:
        raise HTTPException(status_code=404, detail="STB 管理员账号不存在")

    token = sign_access_token({"userId": str(user["_id"]), "role": user.get("role")})
    return {
        "token": token,
        "user": {
            "_id": str(user["_id"]),
            "username": user.get("username"),
            "role": user.get("role"),
            "avatar": user.get("avatar"),
            "email": user.get("email"),
            "createdAt": user.get("createdAt").isoformat() if getattr(user.get("createdAt"), "isoformat", None) else user.get("createdAt"),
        },
    }
