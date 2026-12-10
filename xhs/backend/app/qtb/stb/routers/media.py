"""移植 server/src/routes/auth.js 的关注/图片管理/邮箱变更接口（P1 增量）。

已移植：
- POST   /api/auth/albums/{id}/follow                关注/取关切换
- POST   /api/auth/follow/albums                     我的关注相册
- POST   /api/auth/follow/feed                       我的最新图片流水
- PATCH  /api/auth/images/album/batch                批量移动图片到相册
- PATCH  /api/auth/images/{id}/album                 单图加入/移出相册
- PATCH  /api/auth/images/{id}/remarks               修改备注
- POST   /api/auth/albums/{id}/notes/merge           共享手记合并
- PATCH  /api/auth/images/{id}/tags                  修改标签
- PATCH  /api/auth/images/{id}/public                单图公开状态
- PATCH  /api/auth/images/public/batch               批量公开状态
- POST   /api/auth/user/send-code                    改邮箱验证码
- POST   /api/auth/user/verify-code                  校验并改邮箱

删除图片（DELETE /images/{id}、批量删除）依赖存储后端，暂未移植。
"""

from __future__ import annotations

import datetime as _dt

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request

from backend.app.qtb.stb import mailer
from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.cover import attach_cover_fallback
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.tags import TAGS_MAX_COUNT, sanitize_tags

router = APIRouter()
REMARKS_MAX_LENGTH = 2000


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


def _req_user(request: Request, authorization, service_token) -> dict:
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return user


def _pick_image_ids(values):
    return [v for v in (values or []) if _oid(v)]


@router.post("/auth/albums/{album_id}/follow")
def toggle_follow(album_id: str, request: Request, authorization: str | None = Header(None),
                  x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    oid = _oid(album_id)
    if not oid:
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    albums = get_collection("albums")
    album = albums.find_one({"_id": oid})
    if not album or album.get("permission") == "private":
        raise HTTPException(status_code=404, detail="相册不存在或不可关注")
    if str(album.get("user")) == str(user["_id"]):
        raise HTTPException(status_code=400, detail="无需关注自己的相册")
    follows = get_collection("albumfollows")
    removed = follows.find_one({"user": user["_id"], "album": oid})
    if removed:
        follows.delete_one({"_id": removed["_id"]})
        albums.update_one({"_id": oid}, {"$inc": {"followerCount": -1}})
    else:
        follows.insert_one({"user": user["_id"], "album": oid, "createdAt": _dt.datetime.utcnow()})
        albums.update_one({"_id": oid}, {"$inc": {"followerCount": 1}})
    fresh = albums.find_one({"_id": oid}, {"followerCount": 1}) or {}
    return {"following": not removed, "followerCount": max(0, fresh.get("followerCount") or 0)}


@router.post("/auth/follow/albums")
def follow_albums(request: Request, authorization: str | None = Header(None),
                  x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    follows = list(get_collection("albumfollows").find({"user": user["_id"]}).sort("createdAt", -1))
    albums_coll = get_collection("albums")
    albums = []
    for f in follows:
        album = albums_coll.find_one({"_id": f.get("album")})
        if not album or album.get("permission") == "private":
            continue
        item = _jsonable(album)
        item.pop("accessPassword", None)
        albums.append(item)
    albums.sort(key=lambda a: a.get("updatedAt") or _dt.datetime.min, reverse=True)
    ids = [a["_id"] for a in albums]
    counts = list(get_collection("images").aggregate([
        {"$match": {"album": {"$in": [ObjectId(i) for i in ids if _oid(i)]},
                    "status": {"$nin": ["pending", "rejected"]}}},
        {"$group": {"_id": "$album", "n": {"$sum": 1}}},
    ]))
    count_map = {str(c["_id"]): c["n"] for c in counts}
    attach_cover_fallback(albums)
    return {"albums": [{**a, "imageCount": count_map.get(str(a["_id"]), 0)} for a in albums]}


@router.post("/auth/follow/feed")
def follow_feed(body: dict, request: Request, authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    b = body or {}
    try:
        page = max(1, int(b.get("page") or 1))
        limit = min(50, max(1, int(b.get("limit") or 20)))
    except (TypeError, ValueError):
        page, limit = 1, 20
    skip = (page - 1) * limit
    query = {"user": user["_id"], "status": "approved"}
    images_coll = get_collection("images")
    images = [_jsonable(i) for i in images_coll.find(query).sort("createdAt", -1).skip(skip).limit(limit)]
    total = images_coll.count_documents(query)
    albums_coll = get_collection("albums")
    album_cache = {}
    for img in images:
        aid = img.get("album")
        if aid and aid not in album_cache:
            album_cache[aid] = _jsonable(albums_coll.find_one({"_id": _oid(aid)}))
        if aid:
            img["album"] = album_cache.get(aid)
    return {"images": images, "total": total}


@router.patch("/auth/images/album/batch")
def batch_move_album(body: dict, request: Request, authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    b = body or {}
    album_id = b.get("albumId")
    image_ids = _pick_image_ids(b.get("imageIds"))
    if not image_ids:
        raise HTTPException(status_code=400, detail="请选择要移动的图片")
    if len(image_ids) > 200:
        raise HTTPException(status_code=400, detail="单次最多移动 200 张图片")
    if album_id:
        album = get_collection("albums").find_one({"_id": _oid(album_id), "user": user["_id"]})
        if not album:
            raise HTTPException(status_code=404, detail="相册不存在或无权操作")
    target = _oid(album_id) if album_id else None
    res = get_collection("images").update_many(
        {"_id": {"$in": [_oid(i) for i in image_ids]}, "user": user["_id"]},
        {"$set": {"album": target}},
    )
    modified = getattr(res, "modified_count", 0)
    msg = f"已将 {modified} 张图片加入相册" if album_id else f"已将 {modified} 张图片移出相册"
    return {"message": msg, "modified": modified}


@router.patch("/auth/images/{image_id}/album")
def single_move_album(image_id: str, body: dict, request: Request,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    oid = _oid(image_id)
    images = get_collection("images")
    image = images.find_one({"_id": oid, "user": user["_id"]}) if oid else None
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    album_id = (body or {}).get("albumId")
    target = None
    if album_id:
        album = get_collection("albums").find_one({"_id": _oid(album_id), "user": user["_id"]})
        if not album:
            raise HTTPException(status_code=404, detail="相册不存在或无权操作")
        target = _oid(album_id)
    images.update_one({"_id": oid}, {"$set": {"album": target}})
    return {"message": "图片已添加到相册" if album_id else "图片已移出相册"}


@router.patch("/auth/images/{image_id}/remarks")
def update_remarks(image_id: str, body: dict, request: Request,
                   authorization: str | None = Header(None),
                   x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    remarks = (body or {}).get("remarks")
    if not isinstance(remarks, str):
        raise HTTPException(status_code=400, detail="备注格式不正确")
    text = remarks.strip()
    if len(text) > REMARKS_MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"备注不能超过 {REMARKS_MAX_LENGTH} 个字符")
    oid = _oid(image_id)
    images = get_collection("images")
    image = images.find_one({"_id": oid, "user": user["_id"]}) if oid else None
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    images.update_one({"_id": oid}, {"$set": {"remarks": text}})
    return {"message": "备注更新成功", "remarks": text}


@router.post("/auth/albums/{album_id}/notes/merge")
def notes_merge(album_id: str, body: dict, request: Request,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    oid = _oid(album_id)
    if not oid:
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    b = body or {}
    album = get_collection("albums").find_one({"_id": oid})
    if not album or str(album.get("user")) != str(user["_id"]):
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    unique_ids = list(dict.fromkeys(_pick_image_ids(b.get("imageIds"))))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="没有可写入的图片")
    text = b.get("text")
    if not isinstance(text, str):
        raise HTTPException(status_code=400, detail="备注格式不正确")
    merged = text.strip()
    if len(merged) > REMARKS_MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"备注不能超过 {REMARKS_MAX_LENGTH} 个字符")
    images_coll = get_collection("images")
    oids = [_oid(i) for i in unique_ids]
    images = list(images_coll.find({"_id": {"$in": oids}, "album": oid, "user": user["_id"]}))
    if len(images) != len(unique_ids):
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    replica = max(images, key=lambda i: i.get("createdAt") or _dt.datetime.min)
    for img in images:
        images_coll.update_one({"_id": img["_id"]},
                               {"$set": {"remarks": merged if img["_id"] == replica["_id"] else ""}})
    return {"message": "手记保存成功", "replicaImageId": str(replica["_id"]), "remarks": merged}


@router.patch("/auth/images/{image_id}/tags")
def update_tags(image_id: str, body: dict, request: Request,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    tags = (body or {}).get("tags")
    oid = _oid(image_id)
    images = get_collection("images")
    image = images.find_one({"_id": oid, "user": user["_id"]}) if oid else None
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    if not isinstance(tags, list):
        raise HTTPException(status_code=400, detail="标签数据格式不正确")
    if len([t for t in tags if isinstance(t, str) and t.strip()]) > TAGS_MAX_COUNT:
        raise HTTPException(status_code=400, detail=f"标签数量不能超过 {TAGS_MAX_COUNT} 个")
    clean = sanitize_tags(tags)
    images.update_one({"_id": oid}, {"$set": {"tags": clean}})
    return {"message": "图片标签更新成功", "tags": clean}


@router.patch("/auth/images/{image_id}/public")
def set_public(image_id: str, body: dict, request: Request,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    is_public = (body or {}).get("isPublic")
    if not isinstance(is_public, bool):
        raise HTTPException(status_code=400, detail="isPublic 必须为布尔值")
    oid = _oid(image_id)
    images = get_collection("images")
    image = images.find_one({"_id": oid, "user": user["_id"]}) if oid else None
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    images.update_one({"_id": oid}, {"$set": {"isPublic": is_public}})
    return {"message": "图片已公开到图片广场" if is_public else "图片已设为私密", "isPublic": is_public}


@router.patch("/auth/images/public/batch")
def batch_public(body: dict, request: Request, authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    b = body or {}
    image_ids = _pick_image_ids(b.get("imageIds"))
    if not image_ids:
        raise HTTPException(status_code=400, detail="请选择要操作的图片")
    if len(image_ids) > 200:
        raise HTTPException(status_code=400, detail="单次最多操作 200 张图片")
    is_public = b.get("isPublic")
    if not isinstance(is_public, bool):
        raise HTTPException(status_code=400, detail="isPublic 必须为布尔值")
    res = get_collection("images").update_many(
        {"_id": {"$in": [_oid(i) for i in image_ids]}, "user": user["_id"]},
        {"$set": {"isPublic": is_public}},
    )
    modified = getattr(res, "modified_count", 0)
    tail = "公开到图片广场" if is_public else "设为私密"
    return {"message": f"已将 {modified} 张图片{tail}", "modified": modified}


def _smtp_enabled() -> bool:
    conf = get_collection("configs").find_one() or {}
    return bool((conf.get("smtp") or {}).get("enabled"))


@router.post("/auth/user/send-code")
def user_send_code(body: dict, request: Request, authorization: str | None = Header(None),
                   x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    b = body or {}
    email = b.get("email")
    code_type = b.get("type")
    if not _smtp_enabled():
        raise HTTPException(status_code=400, detail="未开启邮箱验证功能")
    codes = get_collection("verificationcodes")
    from backend.app.qtb.stb.routers.auth import _gen_code
    code = _gen_code()
    doc = {"email": email, "type": code_type, "code": code,
           "expires": _dt.datetime.utcnow() + _dt.timedelta(minutes=5),
           "createdAt": _dt.datetime.utcnow()}
    rec = codes.find_one({"email": email, "type": code_type})
    if rec:
        codes.update_one({"_id": rec.get("_id")}, {"$set": doc})
    else:
        codes.insert_one(doc)
    try:
        mailer.send_verification_code(email, code, code_type or "changeEmail")
    except mailer.MailError:
        raise HTTPException(status_code=500, detail="发送邮件失败")
    return {"message": "验证码已发送"}


@router.post("/auth/user/verify-code")
def user_verify_code(body: dict, request: Request, authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    b = body or {}
    email = b.get("email")
    code = b.get("code")
    if not email or not code:
        raise HTTPException(status_code=400, detail="邮箱或验证码为空")
    codes = get_collection("verificationcodes")
    rec = codes.find_one({"email": email})
    now = _dt.datetime.utcnow()
    if not rec or rec.get("code") != code or (isinstance(rec.get("expires"), _dt.datetime) and rec["expires"] < now):
        if rec:
            codes.delete_one({"_id": rec.get("_id")})
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    codes.delete_one({"_id": rec.get("_id")})
    get_collection("users").update_one({"_id": user["_id"]}, {"$set": {"email": email}})
    return {"message": "邮箱修改成功"}


@router.delete("/auth/images/{image_id}")
def delete_single_image(image_id: str, request: Request, authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.delete_image import delete_image
    user = _req_user(request, authorization, x_stb_service_token)
    oid = _oid(image_id)
    images = get_collection("images")
    image = images.find_one({"_id": oid, "user": user["_id"]}) if oid else None
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在")
    delete_image(image, oid)
    return {"message": "删除成功"}


@router.post("/auth/images/delete/batch")
def delete_batch_images(body: dict, request: Request, authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.delete_image import delete_image
    user = _req_user(request, authorization, x_stb_service_token)
    image_ids = _pick_image_ids((body or {}).get("imageIds"))
    if not image_ids:
        raise HTTPException(status_code=400, detail="请选择要删除的图片")
    if len(image_ids) > 200:
        raise HTTPException(status_code=400, detail="单次最多删除 200 张图片")
    images = list(get_collection("images").find(
        {"_id": {"$in": [_oid(i) for i in image_ids]}, "user": user["_id"]}))
    if not images:
        raise HTTPException(status_code=404, detail="图片不存在或无权操作")
    deleted = 0
    errors = []
    for image in images:
        try:
            delete_image(image, image["_id"])
            deleted += 1
        except Exception as exc:
            errors.append(f"{image.get('filename')}: {exc}")
    tail = f"，{len(errors)} 张失败" if errors else ""
    return {"message": f"已删除 {deleted} 张图片{tail}", "deleted": deleted, "errors": errors}


@router.get("/auth/albums/{album_id}/tourist-uploads")
def tourist_uploads(album_id: str, request: Request, status: str = "pending",
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    oid = _oid(album_id)
    album = get_collection("albums").find_one({"_id": oid}) if oid else None
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")
    if str(album.get("user")) != str(user["_id"]) and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权查看该相册的审核队列")
    images = [_jsonable(i) for i in get_collection("images").find(
        {"album": oid, "status": status}).sort("createdAt", -1).limit(100)]
    return {"images": images}


def _review_tourist(image_id: str, album_id: str, action: str, reason: str, user: dict) -> dict:
    oid_i, oid_a = _oid(image_id), _oid(album_id)
    if not oid_i:
        raise HTTPException(status_code=400, detail="图片 ID 格式错误")
    albums = get_collection("albums")
    album = albums.find_one({"_id": oid_a}) if oid_a else None
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")
    if str(album.get("user")) != str(user["_id"]) and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权审核该相册")
    images = get_collection("images")
    image = images.find_one({"_id": oid_i, "album": oid_a})
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在或不属于该相册")
    if image.get("status") != "pending":
        raise HTTPException(status_code=409, detail={"error": "该图片已被处理", "status": image.get("status")})
    update = {"status": "approved" if action == "approve" else "rejected"}
    if action == "approve" and (image.get("reviewSource") or image.get("uploaderEmail")):
        push = image.get("createdAt") or _dt.datetime.utcnow()
        update["capturedAt"] = push
        update["date"] = push
    images.update_one({"_id": oid_i}, {"$set": update})
    get_collection("touristuploadaudits").insert_one({
        "image": oid_i, "album": oid_a, "reviewer": user["_id"], "action": action,
        "reason": (reason or "") if action == "reject" else "", "createdAt": _dt.datetime.utcnow(),
    })
    fresh = images.find_one({"_id": oid_i})
    return {"message": "已通过" if action == "approve" else "已拒绝", "image": _jsonable(fresh)}


@router.post("/auth/albums/{album_id}/tourist-uploads/{image_id}/approve")
def approve_tourist(album_id: str, image_id: str, request: Request,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    return _review_tourist(image_id, album_id, "approve", "", user)


@router.post("/auth/albums/{album_id}/tourist-uploads/{image_id}/reject")
def reject_tourist(album_id: str, image_id: str, request: Request, body: dict | None = None,
                   authorization: str | None = Header(None),
                   x_stb_service_token: str | None = Header(None)):
    user = _req_user(request, authorization, x_stb_service_token)
    reason = (body or {}).get("reason") if body else ""
    return _review_tourist(image_id, album_id, "reject", reason or "", user)
