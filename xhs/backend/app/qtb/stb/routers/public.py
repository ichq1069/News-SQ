"""移植 server/src/routes/public.js 的只读公开接口（P1 增量）。

已移植：
- POST /api/public/users/{userId}                     公共用户信息
- GET  /api/public/albums/by-domain                   域名+后缀 → 相册
- POST /api/public/users/{userId}/albums              用户公开相册列表
- GET  /api/public/albums/allow-tourist-upload        可游客上传的公开相册
- POST /api/public/albums                             全站公开图集列表（圈子广场）

集合名沿用 Mongo：users / albums / images / configs。
"""

from __future__ import annotations

import re
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from backend.app.qtb.stb.cover import attach_cover_fallback
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.domain import normalize_host, normalize_slug
from backend.app.qtb.stb.public_sanitize import sanitize_public_album

router = APIRouter()


def _oid(value) -> Optional[ObjectId]:
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def _jsonable(doc):
    if doc is None:
        return None
    out = dict(doc)
    for key, val in list(out.items()):
        if isinstance(val, ObjectId):
            out[key] = str(val)
        elif isinstance(val, list):
            out[key] = [str(v) if isinstance(v, ObjectId) else v for v in val]
        elif isinstance(val, dict):
            out[key] = _jsonable(val)
    return out


def _public_album_summary(album):
    return sanitize_public_album(_jsonable(album))


def _int_param(value, default):
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _populate_cover_images(albums):
    ids = []
    for album in albums:
        cover = album.get("coverImage")
        if isinstance(cover, ObjectId):
            ids.append(cover)
    if not ids:
        return albums
    by_id = {
        row["_id"]: row
        for row in get_collection("images").find({"_id": {"$in": ids}}, {"thumb": 1, "url": 1})
    }
    for album in albums:
        cover = album.get("coverImage")
        if isinstance(cover, ObjectId):
            row = by_id.get(cover)
            album["coverImage"] = (
                {"_id": str(cover), "thumb": row.get("thumb"), "url": row.get("url")} if row else None
            )
    return albums


@router.post("/public/users/{userId}")
def public_user(userId: str):
    oid = _oid(userId)
    if not oid:
        raise HTTPException(status_code=404, detail="用户不存在")
    user = get_collection("users").find_one(
        {"_id": oid}, {"username": 1, "avatar": 1, "founder": 1, "createdAt": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return _jsonable(user)


@router.get("/public/albums/by-domain")
def albums_by_domain(request: Request, domain: Optional[str] = None, slug: Optional[str] = None):
    conf = get_collection("configs").find_one({}, {"site.albumDomain": 1, "site.albumDomains": 1}) or {}
    site = conf.get("site") or {}
    primary = normalize_host(site.get("albumDomain"))
    aliases = [normalize_host(item) for item in (site.get("albumDomains") or [])]
    allowed = {h for h in [primary, *aliases] if h}
    if not allowed:
        raise HTTPException(status_code=404, detail="后台尚未配置相册主域名")
    host = normalize_host(domain or request.headers.get("host", ""))
    if not host or host not in allowed:
        raise HTTPException(status_code=404, detail="该域名不是相册主域名")
    norm_slug = normalize_slug(slug)
    if not norm_slug:
        raise HTTPException(status_code=400, detail="相册后缀无效")
    album = get_collection("albums").find_one(
        {"domainSlug": norm_slug}, {"_id": 1, "name": 1, "permission": 1, "user": 1, "domainSlug": 1}
    )
    if not album:
        raise HTTPException(status_code=404, detail="该后缀未绑定相册")
    owner = ""
    oid = album.get("user")
    if oid:
        u = get_collection("users").find_one({"_id": oid}, {"username": 1})
        owner = (u or {}).get("username", "")
    return {"album": {"_id": str(album["_id"]), "name": album.get("name"),
                       "permission": album.get("permission"), "owner": owner,
                       "slug": album.get("domainSlug"), "baseDomain": host}}


class UserAlbumsBody(BaseModel):
    page: int = 1
    limit: int = 10


@router.post("/public/users/{userId}/albums")
def user_public_albums(userId: str, body: Optional[UserAlbumsBody] = None):
    oid = _oid(userId)
    if not oid:
        raise HTTPException(status_code=404, detail="用户不存在")
    page = _int_param((body.page if body else 1), 1)
    limit = _int_param((body.limit if body else 10), 10)
    skip = (page - 1) * limit
    coll = get_collection("albums")
    cursor = coll.find({"user": oid, "permission": "public"}).sort("createdAt", -1).skip(skip).limit(limit)
    raw = list(cursor)
    _populate_cover_images(raw)
    albums = [_public_album_summary(a) for a in raw]
    total = coll.count_documents({"user": oid, "permission": "public"})
    attach_cover_fallback(albums)
    albums = [sanitize_public_album(a) for a in albums]
    return {"albums": albums, "total": total}


@router.get("/public/albums/allow-tourist-upload")
def allow_tourist_upload(page: int = 1, limit: int = 50):
    page = _int_param(page, 1)
    limit = _int_param(limit, 50)
    skip = (page - 1) * limit
    flt = {"allowTouristUpload": True, "permission": "public"}
    coll = get_collection("albums")
    raw = list(coll.find(flt).sort("createdAt", -1).skip(skip).limit(limit))
    _populate_cover_images(raw)
    albums = [_public_album_summary(a) for a in raw]
    total = coll.count_documents(flt)
    attach_cover_fallback(albums)
    albums = [sanitize_public_album(a) for a in albums]
    return {"albums": albums, "total": total}


class AlbumsListBody(BaseModel):
    page: int = 1
    limit: int = 12
    keyword: Optional[str] = None
    sort: Optional[str] = None


_SORT_MAP = {
    "updatedAt": {"updatedAt": -1, "createdAt": -1},
    "imageCount": {"imageCount": -1, "createdAt": -1},
    "followerCount": {"followerCount": -1, "createdAt": -1},
    "createdAt": {"createdAt": -1},
}


@router.post("/public/albums")
def public_albums(body: Optional[AlbumsListBody] = None):
    body = body or AlbumsListBody()
    page = _int_param(body.page, 1)
    limit = _int_param(body.limit, 12)
    skip = (page - 1) * limit
    match = {"permission": {"$in": ["public", "restricted"]}}
    trimmed = (body.keyword or "").strip()
    if trimmed:
        match["name"] = {"$regex": re.escape(trimmed), "$options": "i"}
    sort_spec = _SORT_MAP.get(body.sort or "", _SORT_MAP["updatedAt"])
    pipeline = [
        {"$match": match},
        {"$lookup": {"from": "images", "localField": "_id", "foreignField": "album",
                     "pipeline": [{"$match": {"status": {"$nin": ["pending", "rejected"]}}}], "as": "imgDocs"}},
        {"$addFields": {"imageCount": {"$size": "$imgDocs"},
                        "followerCount": {"$ifNull": ["$followerCount", 0]}}},
        {"$sort": sort_spec},
        {"$project": {"imgDocs": 0}},
        {"$facet": {"list": [{"$skip": skip}, {"$limit": limit}],
                    "total": [{"$count": "count"}]}},
    ]
    result = list(get_collection("albums").aggregate(pipeline))
    aggregated = result[0] if result else {"list": [], "total": []}
    raw = list(aggregated.get("list", []))
    _populate_cover_images(raw)
    albums = [_public_album_summary(a) for a in raw]
    total = (aggregated.get("total") or [{}])[0].get("count", 0) if aggregated.get("total") else 0
    attach_cover_fallback(albums)
    albums = [sanitize_public_album(a) for a in albums]
    return {"albums": albums, "total": total}
