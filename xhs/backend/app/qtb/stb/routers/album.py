"""移植 server/src/routes/auth.js 的登录态与相册管理接口（P1 增量）。

已移植：
- POST   /api/auth/info                             当前用户信息
- POST   /api/auth/my                               我的图片列表
- POST   /api/auth/albums                           创建相册
- POST   /api/auth/albums/my                        我的相册列表
- GET    /api/auth/albums/{id}                      相册详情
- PATCH  /api/auth/albums/{id}                      更新相册
- DELETE /api/auth/albums/{id}                      删除相册
- POST   /api/auth/albums/{id}/whitelist            添加白名单
- DELETE /api/auth/albums/{id}/whitelist/{userId}   移除白名单
- GET    /api/auth/albums/{id}/access-requests      访问申请列表
- PATCH  /api/auth/access-requests/{id}             审批访问申请
"""

from __future__ import annotations

import bcrypt
from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.cover import attach_cover_fallback, attach_cover_fallback_one
from backend.app.qtb.stb.db import get_collection

router = APIRouter()


def _oid(value):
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
    return out


def _user_id(user):
    return user.get("_id")


def _status(user):
    return user.get("status")


def _req_user(request: Request, authorization, service_token) -> dict:
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return user


@router.post("/auth/info")
def info(request: Request, authorization: str | None = Header(None),
         x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    get_collection("users").update_one({"_id": user["_id"]}, {"$set": {"lastLogin": __import__("datetime").datetime.utcnow()}})
    return {
        "_id": str(user["_id"]),
        "username": user.get("username"),
        "role": user.get("role"),
        "status": user.get("status"),
        "email": user.get("email"),
        "founder": user.get("founder"),
        "avatar": user.get("avatar"),
        "oauth": user.get("oauth"),
    }


@router.post("/auth/my")
def my_images(body: dict, request: Request, authorization: str | None = Header(None),
              x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    b = body or {}
    try:
        page = max(1, int(b.get("page") or 1))
        limit = max(1, int(b.get("limit") or 20))
    except (TypeError, ValueError):
        page, limit = 1, 20
    skip = (page - 1) * limit
    query = {"user": user["_id"]}
    album_id = b.get("albumId")
    if album_id == "standalone":
        query["album"] = None
    elif album_id:
        oid = _oid(album_id)
        query["album"] = oid if oid else album_id
    coll = get_collection("images")
    images = [_jsonable(i) for i in coll.find(query).sort("date", -1).skip(skip).limit(limit)]
    total = coll.count_documents(query)
    return {"images": images, "total": total}


class CreateAlbumBody(BaseModel):
    name: str
    permission: str = "public"
    tags: list | None = None
    coverImage: str | None = None
    accessPassword: str | None = None
    allowTouristUpload: bool = False


@router.post("/auth/albums")
def create_album(body: CreateAlbumBody, request: Request, authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    if not body.name:
        raise HTTPException(status_code=400, detail="相册名称为必填项")
    now = __import__("datetime").datetime.utcnow()
    doc = {
        "name": body.name,
        "user": user["_id"],
        "permission": body.permission or "public",
        "tags": body.tags or [],
        "coverImage": _oid(body.coverImage) if body.coverImage else None,
        "allowTouristUpload": bool(body.allowTouristUpload),
        "createdAt": now,
        "updatedAt": now,
        "followerCount": 0,
    }
    if body.permission == "restricted" and body.accessPassword:
        doc["accessPassword"] = bcrypt.hashpw(body.accessPassword.encode(), bcrypt.gensalt()).decode()
    res = get_collection("albums").insert_one(doc)
    created = _jsonable(dict(doc, _id=res.inserted_id))
    created.pop("accessPassword", None)
    return {"message": "相册创建成功", "album": created}


@router.post("/auth/albums/my")
def my_albums(request: Request, authorization: str | None = Header(None),
              x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    albums_coll = get_collection("albums")
    images_coll = get_collection("images")
    uid = user["_id"]
    pipeline = [
        {"$match": {"user": uid}},
        {"$lookup": {"from": "images", "localField": "_id", "foreignField": "album", "as": "imgDocs"}},
        {"$addFields": {"imageCount": {"$size": "$imgDocs"}}},
        {"$project": {"imgDocs": 0}},
        {"$sort": {"updatedAt": -1}},
    ]
    albums = [_jsonable(a) for a in albums_coll.aggregate(pipeline)]
    standalone = images_coll.count_documents({"user": uid, "album": None})
    attach_cover_fallback(albums)
    return {"albums": albums, "standaloneCount": standalone}


def _find_album(album_id, user):
    oid = _oid(album_id)
    if not oid:
        return None
    if user.get("role") == "admin":
        return get_collection("albums").find_one({"_id": oid})
    return get_collection("albums").find_one({"_id": oid, "user": user["_id"]})


@router.get("/auth/albums/{album_id}")
def get_album(album_id: str, request: Request, authorization: str | None = Header(None),
              x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    album = _find_album(album_id, user)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权访问")
    album = _jsonable(album)
    album.pop("accessPassword", None)
    if album.get("coverImage"):
        img = get_collection("images").find_one({"_id": _oid(album["coverImage"])}, {"thumb": 1, "url": 1})
        album["coverImage"] = _jsonable(img)
    attach_cover_fallback_one(album)
    return {"album": album}


@router.patch("/auth/albums/{album_id}")
def update_album(album_id: str, body: dict, request: Request,
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    albums = get_collection("albums")
    oid = _oid(album_id)
    if not oid:
        raise HTTPException(status_code=404, detail="相册不存在或无权修改")
    album = albums.find_one({"_id": oid, "user": user["_id"]})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权修改")
    updates = body or {}
    allowed = ["name", "permission", "coverImage", "allowTouristUpload"]
    actual = {k: updates[k] for k in allowed if k in updates}
    if "coverImage" in actual and actual["coverImage"]:
        actual["coverImage"] = _oid(actual["coverImage"])
    if "accessPassword" in updates:
        if updates["accessPassword"] in (None, ""):
            actual["accessPassword"] = None
        elif isinstance(updates["accessPassword"], str):
            actual["accessPassword"] = bcrypt.hashpw(updates["accessPassword"].encode(), bcrypt.gensalt()).decode()
    if not actual:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    if actual.get("permission") == "private" and album.get("permission") != "private":
        get_collection("albumfollows").delete_many({"album": oid})
        get_collection("albumaccessrequests").update_many(
            {"album": oid, "status": "pending"},
            {"$set": {"status": "rejected", "decidedAt": __import__("datetime").datetime.utcnow()}},
        )
        actual["followerCount"] = 0
    actual["updatedAt"] = __import__("datetime").datetime.utcnow()
    albums.update_one({"_id": oid}, {"$set": actual})
    updated = _jsonable(albums.find_one({"_id": oid}))
    updated.pop("accessPassword", None)
    attach_cover_fallback_one(updated)
    return {"message": "相册更新成功", "album": updated}


@router.delete("/auth/albums/{album_id}")
def delete_album(album_id: str, request: Request, authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    oid = _oid(album_id)
    albums = get_collection("albums")
    album = albums.find_one({"_id": oid, "user": user["_id"]}) if oid else None
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权删除")
    get_collection("images").update_many({"album": oid}, {"$set": {"album": None}})
    get_collection("albumfollows").delete_many({"album": oid})
    get_collection("albumaccessrequests").delete_many({"album": oid})
    albums.delete_one({"_id": oid})
    return {"message": "相册删除成功"}


@router.post("/auth/albums/{album_id}/whitelist")
def add_whitelist(album_id: str, body: dict, request: Request,
                  authorization: str | None = Header(None),
                  x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    album = _find_album(album_id, user)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权管理")
    username = str((body or {}).get("username") or "").strip()
    if not username:
        raise HTTPException(status_code=400, detail="请输入用户名")
    target = get_collection("users").find_one({"username": username})
    if not target:
        raise HTTPException(status_code=400, detail="用户不存在")
    if str(target["_id"]) == str(album.get("user")):
        raise HTTPException(status_code=400, detail="相册创建者默认可访问")
    get_collection("albums").update_one({"_id": album["_id"]}, {"$addToSet": {"whitelist": target["_id"]}})
    get_collection("albumaccessrequests").update_many(
        {"album": album["_id"], "user": target["_id"], "status": "pending"},
        {"$set": {"status": "approved", "decidedAt": __import__("datetime").datetime.utcnow()}},
    )
    return {"message": "已加入白名单", "user": {"_id": str(target["_id"]), "username": target.get("username")}}


@router.delete("/auth/albums/{album_id}/whitelist/{user_id}")
def remove_whitelist(album_id: str, user_id: str, request: Request,
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    album = _find_album(album_id, user)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权管理")
    target_oid = _oid(user_id)
    if not target_oid:
        raise HTTPException(status_code=400, detail="用户 ID 格式错误")
    ids = [uid for uid in (album.get("whitelist") or []) if str(uid) != str(target_oid)]
    get_collection("albums").update_one({"_id": album["_id"]}, {"$set": {"whitelist": ids}})
    return {"message": "已移出白名单"}


@router.get("/auth/albums/{album_id}/access-requests")
def access_requests(album_id: str, request: Request, status: str | None = None,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    album = _find_album(album_id, user)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权查看")
    flt = {"album": album["_id"]}
    if status in ("pending", "approved", "rejected"):
        flt["status"] = status
    rows = get_collection("albumaccessrequests").find(flt).sort("createdAt", -1).limit(100)
    requests = []
    for r in rows:
        item = _jsonable(r)
        if r.get("user"):
            applicant = get_collection("users").find_one({"_id": r["user"]}, {"username": 1, "avatar": 1})
            item["user"] = _jsonable(applicant) if applicant else str(r["user"])
        requests.append(item)
    return {"requests": requests}


@router.patch("/auth/access-requests/{req_id}")
def decide_access_request(req_id: str, body: dict, request: Request,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    action = (body or {}).get("action")
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="action 须为 approve 或 reject")
    oid = _oid(req_id)
    if not oid:
        raise HTTPException(status_code=400, detail="申请 ID 格式错误")
    reqs = get_collection("albumaccessrequests")
    access_req = reqs.find_one({"_id": oid})
    if not access_req:
        raise HTTPException(status_code=404, detail="申请不存在")
    album = _find_album(access_req.get("album"), user)
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在或无权审批")
    if access_req.get("status") != "pending":
        return {"message": "申请已处理", "request": _jsonable(access_req)}
    now = __import__("datetime").datetime.utcnow()
    if action == "approve":
        get_collection("albums").update_one({"_id": album["_id"]}, {"$addToSet": {"whitelist": access_req["user"]}})
        reqs.update_one({"_id": oid}, {"$set": {"status": "approved", "decidedAt": now}})
        if str(album.get("user")) != str(access_req.get("user")):
            follows = get_collection("albumfollows")
            existing = follows.find_one({"user": access_req["user"], "album": album["_id"]})
            if not existing:
                follows.insert_one({"user": access_req["user"], "album": album["_id"], "createdAt": now})
                get_collection("albums").update_one({"_id": album["_id"]}, {"$inc": {"followerCount": 1}})
    else:
        reqs.update_one({"_id": oid}, {"$set": {"status": "rejected", "decidedAt": now}})
    return {"message": "已通过申请" if action == "approve" else "已驳回申请",
            "request": _jsonable(reqs.find_one({"_id": oid}))}
