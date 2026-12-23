"""移植 server/src/routes/public.js 的相册分享读取接口（P1 增量）。

已移植：
- POST /api/public/albums/{albumId}/session            入口令牌换短期会话
- POST /api/public/albums/{albumId}/stay               停留上报（回传可省）
- POST /api/public/albums/{albumId}/view               游客访问计数
- POST /api/public/albums/{albumId}/unlock             私域密码解锁
- POST /api/public/albums/{albumId}/access-request     提交访问申请
- POST /api/public/albums/{albumId}/images             相册内图片列表
- POST /api/public/albums/{albumId}/notes              手记（备注聚合）
- POST /api/public/albums/{albumId}/daily-counts       日历视图数量
- POST /api/public/albums/{albumId}/images/{imageId}/broken   标记原图失效
- POST /api/public/albums/{albumId}/broken-images      失效图片列表

访问授权：public 直通；restricted 走白名单/会话/密码凭证；private 仅相册主。
"""

from __future__ import annotations

import datetime as _dt
import re
import urllib.request
from typing import Optional

import bcrypt
from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from backend.app.qtb.stb import album_session as sessions
from backend.app.qtb.stb.auth import resolve_user_for_request, sign_access_token, verify_access_token
from backend.app.qtb.stb.cover import attach_cover_fallback_one
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.public_sanitize import sanitize_public_album, sanitize_public_image

router = APIRouter()

_UNLOCK_MAX = 5
_UNLOCK_WINDOW = 10 * 60 * 1000
_unlock_attempts: dict = {}
_stay_reports: dict = {}


def _oid(value):
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def _jsonable(doc):
    if doc is None:
        return None
    if isinstance(doc, ObjectId):
        return str(doc)
    if isinstance(doc, (_dt.datetime, _dt.date)):
        return doc.isoformat()
    out = dict(doc)
    for key, val in list(out.items()):
        if isinstance(val, ObjectId):
            out[key] = str(val)
        elif isinstance(val, _dt.datetime):
            out[key] = val.isoformat()
        elif isinstance(val, list):
            out[key] = [_jsonable(v) if isinstance(v, (dict, ObjectId)) else v for v in val]
        elif isinstance(val, dict):
            out[key] = _jsonable(val)
    return out


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else ""


def _service_request(request: Request) -> bool:
    import os
    expected = str(os.getenv("STB_SERVICE_TOKEN", ""))
    provided = str(request.headers.get("X-STB-Service-Token", ""))
    if not expected or not provided:
        return False
    return len(provided) == len(expected) and _hcmp(provided, expected)


def _hcmp(a, b):
    import hmac
    return hmac.compare_digest(a.encode(), b.encode())


def _optional_user(request: Request) -> Optional[dict]:
    auth = request.headers.get("Authorization")
    if auth and auth.startswith("Bearer "):
        try:
            decoded = verify_access_token(auth[len("Bearer "):])
            oid = _oid(decoded.get("userId"))
            if oid:
                return get_collection("users").find_one({"_id": oid})
        except Exception:
            return None
    return None


def _authorize_album_access(album: dict, request: Request, user: Optional[dict]):
    """返回 (ok: bool, status: int, payload: dict, session: Optional[dict])。"""
    if _service_request(request):
        return True, 0, {}, None
    token = request.headers.get("x-album-access-token") or (request.headers.get("X-Album-Access-Token"))
    if token:
        try:
            session = sessions.resolve_album_session(album["_id"], token)
            if session:
                return True, 0, {}, session
        except Exception:
            pass
    if album.get("permission") == "public":
        return True, 0, {}, None
    uid = user.get("_id") if user else None
    if uid and user.get("role") == "admin":
        return True, 0, {}, None
    owner_id = album.get("user")
    if hasattr(owner_id, "get"):
        owner_id = owner_id.get("_id")
    if uid and str(owner_id) == str(uid):
        return True, 0, {}, None
    if album.get("permission") == "private":
        return False, 404, {"error": "相册不存在或不是公开相册"}, None
    if uid and any(str(w) == str(uid) for w in (album.get("whitelist") or [])):
        return True, 0, {}, None
    if token:
        try:
            payload = verify_access_token(token)
            if payload.get("sub") == "album-access" and str(payload.get("albumId")) == str(album["_id"]):
                return True, 0, {}, None
        except Exception:
            pass
    pending = None
    if uid:
        pending = get_collection("albumaccessrequests").find_one(
            {"album": album["_id"], "user": uid, "status": "pending"})
    reason = "request_pending" if pending else (
        "request" if uid else ("password_required" if album.get("accessPassword") else "login_required"))
    return False, 401, {"error": "需要访问授权", "reason": reason,
                        "hasPassword": bool(album.get("accessPassword")), "albumName": album.get("name")}, None


def _load_album(album_id: str, projection: Optional[dict] = None):
    oid = _oid(album_id)
    if not oid:
        return None
    return get_collection("albums").find_one({"_id": oid}, projection)


def _populate_album_owner(album: dict):
    if album and album.get("user") is not None and not isinstance(album.get("user"), dict):
        oid = _oid(album["user"])
        owner = get_collection("users").find_one({"_id": oid}, {"username": 1}) if oid else None
        if owner:
            album["user"] = {"_id": owner["_id"], "username": owner.get("username")}
    return album


def _public_album(album: dict):
    return sanitize_public_album(_jsonable(album))


class SessionBody(BaseModel):
    token: str = ""


@router.post("/public/albums/{album_id}/session")
def album_session_exchange(album_id: str, body: SessionBody):
    if not _oid(album_id):
        raise HTTPException(status_code=404, detail="相册不存在")
    album = _load_album(album_id, {"_id": 1})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")
    if not body.token:
        raise HTTPException(status_code=400, detail="缺少访问令牌")
    try:
        result = sessions.create_album_session(album_id, body.token)
    except RuntimeError as exc:
        msg = str(exc)
        if "ALBUM_LINK_SECRET" in msg:
            raise HTTPException(status_code=503, detail="相册链接密钥未配置")
        raise HTTPException(status_code=403, detail=msg)
    return _jsonable(result)


class StayBody(BaseModel):
    token: str = ""
    seconds: float = 0


@router.post("/public/albums/{album_id}/stay")
def album_stay(album_id: str, body: StayBody):
    if not _oid(album_id):
        raise HTTPException(status_code=404, detail="相册不存在")
    seconds = max(0, min(int(body.seconds or 0), 3600))
    if not body.token:
        raise HTTPException(status_code=400, detail="缺少相册会话")
    if seconds < 5:
        return {"ok": True, "seconds": 0}
    session = sessions.resolve_album_session(album_id, body.token)
    if not session:
        raise HTTPException(status_code=401, detail="相册会话已失效")
    return {"ok": True, "seconds": seconds}


class ViewBody(BaseModel):
    fingerprint: str = ""


@router.post("/public/albums/{album_id}/view")
def album_view(album_id: str, body: ViewBody):
    fp = body.fingerprint
    if not isinstance(fp, str) or len(fp) < 8 or len(fp) > 64:
        raise HTTPException(status_code=400, detail="无效的设备标识")
    oid = _oid(album_id)
    if not oid:
        raise HTTPException(status_code=404, detail="相册不存在")
    album = get_collection("albums").find_one({"_id": oid}, {"viewCount": 1})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")
    counted = False
    visits = get_collection("album_visits")
    if not visits.find_one({"album": oid, "fingerprint": fp}):
        try:
            visits.insert_one({"album": oid, "fingerprint": fp, "createdAt": _dt.datetime.utcnow()})
            get_collection("albums").update_one({"_id": oid}, {"$inc": {"viewCount": 1}})
            counted = True
        except Exception:
            pass
    base = album.get("viewCount") or 0
    return {"viewCount": base + 1 if counted else base, "counted": counted}


class UnlockBody(BaseModel):
    password: str = ""


@router.post("/public/albums/{album_id}/unlock")
def album_unlock(album_id: str, body: UnlockBody, request: Request):
    album = _load_album(album_id)
    if not album or album.get("permission") != "restricted":
        raise HTTPException(status_code=404, detail="相册不存在或不是私域相册")
    if not album.get("accessPassword"):
        raise HTTPException(status_code=400, detail="该相册未设置访问密码，请使用申请访问")
    key = f"{_client_ip(request)}_{album_id}"
    now = _dt.datetime.utcnow().timestamp() * 1000
    entry = _unlock_attempts.get(key)
    if entry and now - entry["firstAt"] <= _UNLOCK_WINDOW and entry["count"] >= _UNLOCK_MAX:
        raise HTTPException(status_code=429, detail="尝试次数过多，请 10 分钟后再试")
    try:
        matched = bcrypt.checkpw(body.password.encode(), str(album["accessPassword"]).encode())
    except Exception:
        matched = False
    if not matched:
        if not entry or now - entry["firstAt"] > _UNLOCK_WINDOW:
            _unlock_attempts[key] = {"count": 1, "firstAt": now}
        else:
            entry["count"] += 1
        raise HTTPException(status_code=401, detail={"error": "访问密码错误", "reason": "password_invalid"})
    _unlock_attempts.pop(key, None)
    token = sign_access_token({"sub": "album-access", "albumId": str(album["_id"])},
                              expires_in=_dt.timedelta(hours=12))
    return {"token": token, "message": "解锁成功"}


class AccessRequestBody(BaseModel):
    message: Optional[str] = None


@router.post("/public/albums/{album_id}/access-request")
def album_access_request(album_id: str, body: AccessRequestBody, request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    user = resolve_user_for_request(authorization, x_stb_service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    oid = _oid(album_id)
    if not oid:
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    album = get_collection("albums").find_one({"_id": oid})
    if not album or album.get("permission") != "restricted":
        raise HTTPException(status_code=404, detail="相册不存在或不是私域相册")
    if str(album.get("user")) == str(user["_id"]):
        raise HTTPException(status_code=400, detail="相册创建者无需申请")
    if any(str(w) == str(user["_id"]) for w in (album.get("whitelist") or [])):
        raise HTTPException(status_code=400, detail="已在白名单中")
    reqs = get_collection("albumaccessrequests")
    existing = reqs.find_one({"album": oid, "user": user["_id"], "status": "pending"})
    if existing:
        return {"message": "申请已在审批中", "request": _jsonable(existing)}
    msg = (body.message or "")[:200] if body.message else ""
    doc = {"album": oid, "user": user["_id"], "message": msg, "status": "pending",
           "createdAt": _dt.datetime.utcnow()}
    res = reqs.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"message": "申请已提交，等待相册创建者审批", "request": _jsonable(doc)}


def _parse_int(value, default):
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _album_images_query(album_id, media_type, cutoff):
    oid = _oid(album_id)
    media = {} if media_type == "all" else {"mediaType": media_type}
    q = {"album": oid, **media, "status": {"$nin": ["pending", "rejected"]}, "broken": {"$ne": True}}
    q.update(cutoff)
    return q


class ImagesBody(BaseModel):
    page: int = 1
    limit: int = 20
    sort: Optional[str] = None
    mediaType: str = "all"
    sortField: str = "capturedAt"
    day: str = ""


@router.post("/public/albums/{album_id}/images")
def album_images(album_id: str, body: ImagesBody, request: Request):
    user = _optional_user(request)
    day_key = (body.day or "").strip()
    if day_key and not re.match(r"^\d{4}-\d{2}-\d{2}$", day_key):
        raise HTTPException(status_code=400, detail="day 参数错误")
    page = _parse_int(body.page, 1)
    limit = _parse_int(body.limit, 20)
    if body.mediaType not in ("all", "image", "video"):
        raise HTTPException(status_code=400, detail="mediaType 参数错误")
    if body.sortField not in ("capturedAt", "createdAt"):
        raise HTTPException(status_code=400, detail="sortField 参数错误")
    sort_dir = 1 if body.sort == "asc" else -1
    skip = (page - 1) * limit
    if not _oid(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    album = _load_album(album_id)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或不是公开相册")
    _populate_album_owner(album)
    ok, code, payload, session = _authorize_album_access(album, request, user)
    if not ok:
        raise HTTPException(status_code=code, detail=payload)
    cutoff = sessions.build_album_cutoff(session)
    query = _album_images_query(album_id, body.mediaType, cutoff)
    images_coll = get_collection("images")
    sort_key = "$createdAt" if body.sortField == "createdAt" else "$capturedAt"
    sort_fallback = "$capturedAt" if body.sortField == "createdAt" else "$createdAt"
    pipeline = [
        {"$match": query},
        {"$addFields": {"_sortTime": {"$ifNull": [sort_key, sort_fallback]}}},
    ]
    if day_key:
        from_dt = _dt.datetime.fromisoformat(day_key + "T00:00:00+08:00")
        to_dt = from_dt + _dt.timedelta(days=1)
        pipeline.append({"$match": {"_sortTime": {"$gte": from_dt, "$lt": to_dt}}})
    pipeline += [{"$sort": {"_sortTime": sort_dir}}, {"$skip": skip}, {"$limit": limit},
                 {"$project": {"_sortTime": 0, "__v": 0}}]
    images = [_jsonable(sanitize_public_image(i)) for i in images_coll.aggregate(pipeline)]
    total = images_coll.count_documents(query) if not day_key else len(images)
    stats = None
    if page == 1:
        photos = images_coll.count_documents({"album": _oid(album_id), "mediaType": "image",
                                              "status": {"$nin": ["pending", "rejected"]},
                                              "broken": {"$ne": True}, **cutoff})
        videos = images_coll.count_documents({"album": _oid(album_id), "mediaType": "video",
                                              "status": {"$nin": ["pending", "rejected"]},
                                              "broken": {"$ne": True}, **cutoff})
        stats = {"photos": photos, "videos": videos, "followers": album.get("followerCount") or 0,
                 "viewCount": album.get("viewCount") or 0}
    if session:
        album["coverImage"] = None
        album["coverFallback"] = None
    else:
        attach_cover_fallback_one(album)
    viewer_is_owner = bool(user) and str(album.get("user")) == str(user["_id"]) if user else False
    return {
        "images": images, "total": total, "album": _public_album(album), "stats": stats,
        "viewerIsOwner": viewer_is_owner,
        "cutoff": _jsonable(session.get("cutoff")) if session else None,
        "dateMode": (session or {}).get("dateMode", "") if session else "",
        "dayStart": _jsonable((session or {}).get("dayStart")) if session else None,
        "dayEnd": _jsonable((session or {}).get("dayEnd")) if session else None,
        "cutoffLabel": sessions.cutoff_label(session),
    }


class NotesBody(BaseModel):
    page: int = 1
    limit: int = 20
    sort: Optional[str] = None
    sortField: str = "capturedAt"


@router.post("/public/albums/{album_id}/notes")
def album_notes(album_id: str, body: NotesBody, request: Request):
    user = _optional_user(request)
    page = _parse_int(body.page, 1)
    limit = _parse_int(body.limit, 20)
    if body.sortField not in ("capturedAt", "createdAt"):
        raise HTTPException(status_code=400, detail="sortField 参数错误")
    sort_dir = 1 if body.sort == "asc" else -1
    skip = (page - 1) * limit
    if not _oid(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    album = _load_album(album_id)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或不是公开相册")
    _populate_album_owner(album)
    ok, code, payload, session = _authorize_album_access(album, request, user)
    if not ok:
        raise HTTPException(status_code=code, detail=payload)
    cutoff = sessions.build_album_cutoff(session)
    query = {"album": _oid(album_id), "remarks": {"$exists": True, "$nin": ["", None]},
             "status": {"$nin": ["pending", "rejected"]}, "broken": {"$ne": True}, **cutoff}
    images_coll = get_collection("images")
    pipeline = [
        {"$match": query},
        {"$addFields": {"_sortTime": {"$ifNull": [f"${body.sortField}", "$createdAt"]}}},
        {"$sort": {"_sortTime": sort_dir}}, {"$skip": skip}, {"$limit": limit},
        {"$project": {"_sortTime": 0, "__v": 0}},
    ]
    notes = [_jsonable(sanitize_public_image(n)) for n in images_coll.aggregate(pipeline)]
    total = images_coll.count_documents(query)
    stats = None
    if page == 1:
        photos = images_coll.count_documents({"album": _oid(album_id), "mediaType": "image",
                                              "status": {"$nin": ["pending", "rejected"]}, **cutoff})
        videos = images_coll.count_documents({"album": _oid(album_id), "mediaType": "video",
                                              "status": {"$nin": ["pending", "rejected"]}, **cutoff})
        stats = {"photos": photos, "videos": videos, "followers": album.get("followerCount") or 0,
                 "viewCount": album.get("viewCount") or 0}
    if session:
        album["coverImage"] = None
        album["coverFallback"] = None
    else:
        attach_cover_fallback_one(album)
    viewer_is_owner = bool(user) and str(album.get("user")) == str(user["_id"]) if user else False
    return {"notes": notes, "total": total, "album": _public_album(album), "stats": stats,
            "viewerIsOwner": viewer_is_owner,
            "cutoff": _jsonable(session.get("cutoff")) if session else None,
            "dateMode": (session or {}).get("dateMode", "") if session else "",
            "dayStart": _jsonable((session or {}).get("dayStart")) if session else None,
            "dayEnd": _jsonable((session or {}).get("dayEnd")) if session else None,
            "cutoffLabel": sessions.cutoff_label(session)}


class DailyCountsBody(BaseModel):
    sortField: str = "capturedAt"
    dateMode: str = ""
    mediaType: str = "all"


@router.post("/public/albums/{album_id}/daily-counts")
def album_daily_counts(album_id: str, body: DailyCountsBody, request: Request):
    user = _optional_user(request)
    if not _oid(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    album = get_collection("albums").find_one({"_id": _oid(album_id)})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或不是公开相册")
    ok, code, payload, session = _authorize_album_access(album, request, user)
    if not ok:
        raise HTTPException(status_code=code, detail=payload)
    media = {"mediaType": body.mediaType} if body.mediaType in ("image", "video") else {}
    if body.sortField == "createdAt":
        field = {"$ifNull": ["$createdAt", "$capturedAt"]}
    else:
        field = {"$ifNull": ["$capturedAt", {"$ifNull": ["$date", "$createdAt"]}]}
    cutoff = sessions.build_album_cutoff(session)
    query = {"album": _oid(album_id), "status": {"$nin": ["pending", "rejected"]},
             "broken": {"$ne": True}, **media, **cutoff}
    rows = list(get_collection("images").aggregate([
        {"$match": query},
        {"$addFields": {"_day": {"$dateToString": {"format": "%Y-%m-%d", "date": field, "timezone": "Asia/Shanghai"}}}},
        {"$match": {"_day": {"$ne": None}}},
        {"$group": {"_id": "$_day", "count": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ]))
    days = [{"day": r["_id"], "count": r["count"]} for r in rows]
    return {"albumId": str(album_id), "sortField": "createdAt" if body.sortField == "createdAt" else "capturedAt",
            "days": days, "total": sum(d["count"] for d in days),
            "cutoff": _jsonable(session.get("cutoff")) if session else None,
            "dayStart": _jsonable(session.get("dayStart")) if session else None,
            "dayEnd": _jsonable(session.get("dayEnd")) if session else None}


_PROBE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def _media_reachable(url: str) -> bool:
    target = str(url or "").strip()
    if not re.match(r"^https?://", target, re.I):
        return False
    try:
        req = urllib.request.Request(target, headers={"User-Agent": _PROBE_UA, "Range": "bytes=0-1023"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            ctype = str(resp.headers.get("content-type", "")).lower()
            if ctype.startswith(("image/", "video/")) or ctype == "application/octet-stream":
                return True
            return "text/html" not in ctype
    except Exception:
        return False


class BrokenBody(BaseModel):
    reason: Optional[str] = "preview"


@router.post("/public/albums/{album_id}/images/{image_id}/broken")
def mark_broken(album_id: str, image_id: str, body: BrokenBody, request: Request):
    if not _oid(album_id) or not _oid(image_id):
        raise HTTPException(status_code=400, detail="参数格式错误")
    user = _optional_user(request)
    album = get_collection("albums").find_one({"_id": _oid(album_id)})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或不是公开相册")
    ok, code, payload, _ = _authorize_album_access(album, request, user)
    if not ok:
        raise HTTPException(status_code=code, detail=payload)
    reason = str(body.reason or "preview")[:40]
    images = get_collection("images")
    existing = images.find_one({"_id": _oid(image_id), "album": _oid(album_id)})
    if not existing:
        raise HTTPException(status_code=404, detail="图片不存在")
    candidates = [existing.get(k) for k in ("url", "thumb", "originUrl", "originalUrl", "r2Url", "telegramUrl")]
    seen = set()
    for raw in candidates:
        cand = str(raw or "").strip()
        if not cand or cand in seen:
            continue
        seen.add(cand)
        if _media_reachable(cand):
            return {"ok": True, "skipped": True, "imageId": str(existing["_id"]), "reason": "still_accessible"}
    images.update_one({"_id": _oid(image_id), "album": _oid(album_id)},
                      {"$set": {"broken": True, "brokenAt": _dt.datetime.utcnow(), "brokenReason": reason}})
    return {"ok": True, "imageId": str(_oid(image_id))}


class BrokenImagesBody(BaseModel):
    page: int = 1
    limit: int = 50


@router.post("/public/albums/{album_id}/broken-images")
def broken_images(album_id: str, body: BrokenImagesBody, request: Request):
    if not _oid(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    user = _optional_user(request)
    album = get_collection("albums").find_one({"_id": _oid(album_id)})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或不是公开相册")
    ok, code, payload, _ = _authorize_album_access(album, request, user)
    if not ok:
        raise HTTPException(status_code=code, detail=payload)
    page = _parse_int(body.page, 1)
    limit = min(100, _parse_int(body.limit, 50))
    base = {"album": _oid(album_id), "broken": True}
    images_coll = get_collection("images")
    rows = [_jsonable(sanitize_public_image(r)) for r in images_coll.find(base).sort("brokenAt", -1).skip((page - 1) * limit).limit(limit)]
    total = images_coll.count_documents(base)
    return {"albumId": str(album_id), "images": rows, "total": total}