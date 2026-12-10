"""QTB 融合视图 API（第二代「STB 融合页面」后端）。

在单一程序内以 **SQ 管理员身份**直读 STB 相册域 MongoDB，向前端「融合视图」
页提供总览、相册列表与相册图片。路径统一收敛在 `/api/qtb/stb/*`，避免与
STB 原 `/api/admin/*` 在融合后与 SQ 管理端同名路径冲突。

集合名与字段名沿用 STB：users / albums / images / configs。
"""

from __future__ import annotations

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
    img = images_coll.find_one({"album": album.get("_id")}, {"url": 1, "thumb": 1})
    if img:
        return img.get("thumb") or img.get("url") or ""
    return ""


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

    items = []
    for album in cursor:
        owner = ""
        uid = album.get("user")
        if uid is not None:
            owner_doc = users.find_one({"_id": uid}, {"username": 1})
            owner = (owner_doc or {}).get("username", "")
        items.append(
            {
                "_id": str(album.get("_id")),
                "name": album.get("name") or "",
                "permission": album.get("permission") or "",
                "owner": owner,
                "domainSlug": album.get("domainSlug") or "",
                "imageCount": images.count_documents({"album": album.get("_id")}),
                "viewCount": int(album.get("viewCount") or 0),
                "followerCount": int(album.get("followerCount") or 0),
                "cover": _cover_url(album, images),
                "createdAt": _jsonable(album.get("createdAt")),
                "updatedAt": _jsonable(album.get("updatedAt")),
            }
        )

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
