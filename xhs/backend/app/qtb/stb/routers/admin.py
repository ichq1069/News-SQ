"""移植 server/src/routes/admin.js —— 管理端接口（分批进行）。

本文件当前批次（A）：
- POST   /api/admin/users                用户列表（分页 + 用户名模糊）
- DELETE /api/admin/users/{id}           删除用户
- PATCH  /api/admin/users/{id}           更新用户
- POST   /api/admin/users/create         新建用户
- POST   /api/admin/users/search         搜索用户（下拉）
- POST   /api/admin/invite-codes/generate 生成邀请码
- POST   /api/admin/invite-codes         邀请码列表
- GET    /api/admin/invite-codes/export  导出邀请码 CSV
- DELETE /api/admin/invite-codes/{id}    删除邀请码
- POST   /api/admin/stats                系统统计
- GET    /api/admin/notifications        通知列表
- PATCH  /api/admin/notifications/{id}/read 单条已读
- POST   /api/admin/notifications/read-all 全部已读

仅 admin 可访问。
"""

from __future__ import annotations

import csv
import io
import os
import platform
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import shutil

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import Response

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.shanghai_time import start_of_shanghai_day

try:
    import bcrypt as _bcrypt
except Exception:  # pragma: no cover
    _bcrypt = None

router = APIRouter()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _admin(request: Request, authorization, service_token) -> dict:
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权限")
    return user


def _obj(doc):
    if doc is None:
        return None
    out = {}
    for k, v in doc.items():
        if k in ("__v",):
            continue
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, list):
            out[k] = [str(x) if isinstance(x, ObjectId) else (x.isoformat() if isinstance(x, datetime) else x) for x in v]
        else:
            out[k] = v
    return _recurse(out)


def _recurse(value):
    if isinstance(value, dict):
        return {k: _recurse(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_recurse(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _parse_int(value, default=1):
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _hash_password(plain: str) -> str:
    if _bcrypt is None:
        raise HTTPException(status_code=500, detail="bcrypt 不可用")
    return _bcrypt.hashpw(plain.encode("utf-8"), _bcrypt.gensalt(rounds=10)).decode("utf-8")


def _normalize_storage_group_id(value):
    if value is None or value == "":
        return None
    try:
        oid = ObjectId(str(value))
    except Exception:
        raise HTTPException(status_code=400, detail="存储组不存在")
    group = get_collection("storagegroups").find_one({"_id": oid})
    if not group:
        raise HTTPException(status_code=400, detail="存储组不存在")
    if not group.get("enabled"):
        raise HTTPException(status_code=400, detail="存储组未启用")
    return oid


def _format_size(num) -> str:
    try:
        num = float(num or 0)
    except (TypeError, ValueError):
        num = 0.0
    if num == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    import math

    i = min(int(math.log(num) / math.log(1024)), len(units) - 1)
    return f"{round(num / (1024 ** i), 2)} {units[i]}"


def _format_uptime(seconds: float) -> str:
    seconds = int(seconds or 0)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days > 0:
        parts.append(f"{days}天")
    if hours > 0:
        parts.append(f"{hours}小时")
    if minutes > 0:
        parts.append(f"{minutes}分钟")
    if secs > 0:
        parts.append(f"{secs}秒")
    return " ".join(parts) or "0秒"


# ---------- 用户 ----------

def _user_public(doc):
    out = _obj(doc)
    out.pop("password", None)
    return out


@router.post("/admin/users")
def list_users(request: Request, body: dict | None = None,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    page = _parse_int(body.get("page"))
    limit = _parse_int(body.get("limit"))
    username = body.get("username")
    coll = get_collection("users")
    docs = []
    for u in coll.find({}):
        if username and username.lower() not in str(u.get("username") or "").lower():
            continue
        docs.append(u)
    total = len(docs)
    skip = (page - 1) * limit
    paged = docs[skip:skip + limit]
    return {"users": [_user_public(u) for u in paged], "total": total}


@router.delete("/admin/users/{user_id}")
def delete_user(user_id: str, request: Request,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(user_id))
    except Exception:
        raise HTTPException(status_code=404, detail="用户不存在")
    coll = get_collection("users")
    user = coll.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.get("founder"):
        raise HTTPException(status_code=403, detail="无法删除创始人账号")
    coll.delete_one({"_id": oid})
    return {"message": "删除成功"}


ALLOWED_USER_UPDATES = {"username", "email", "role", "status", "password", "storageGroupId", "avatar"}


@router.patch("/admin/users/{user_id}")
def update_user(user_id: str, body: dict | None = None, request: Request = None,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    try:
        oid = ObjectId(str(user_id))
    except Exception:
        raise HTTPException(status_code=404, detail="用户不存在")
    updates = {k: v for k, v in body.items() if k in ALLOWED_USER_UPDATES}

    if "storageGroupId" in updates:
        updates["storageGroupId"] = _normalize_storage_group_id(updates["storageGroupId"])
    if not updates:
        raise HTTPException(status_code=400, detail="没有要更新的字段")

    coll = get_collection("users")
    user = coll.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    if user.get("founder"):
        if "role" in updates and updates["role"] != user.get("role"):
            raise HTTPException(status_code=403, detail="无法修改创始人角色")
        if "status" in updates and updates["status"] != user.get("status"):
            raise HTTPException(status_code=403, detail="无法修改创始人状态")
        founder_allowed = {"username", "email", "avatar", "password", "storageGroupId"}
        updates = {k: v for k, v in updates.items() if k in founder_allowed}

    if "username" in updates and updates["username"] != user.get("username"):
        if coll.find_one({"username": updates["username"], "_id": {"$ne": oid}}):
            raise HTTPException(status_code=400, detail="用户名已存在")
    if "email" in updates and updates["email"] != user.get("email"):
        if coll.find_one({"email": updates["email"], "_id": {"$ne": oid}}):
            raise HTTPException(status_code=400, detail="邮箱已被注册")
    set_fields = dict(updates)
    if "password" in set_fields:
        if len(str(set_fields["password"])) < 6:
            raise HTTPException(status_code=400, detail="密码长度不能小于6个字符")
        set_fields["password"] = _hash_password(str(set_fields["password"]))

    coll.update_one({"_id": oid}, {"$set": set_fields})
    updated = coll.find_one({"_id": oid})
    return {"message": "用户数据更新成功", "user": _user_public(updated)}


@router.post("/admin/users/create")
def create_user(request: Request, body: dict | None = None,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    username = body.get("username")
    email = body.get("email")
    password = body.get("password")
    if not username or not email or not password:
        raise HTTPException(status_code=400, detail="用户名、邮箱和密码为必填项")
    group_id = None
    if body.get("storageGroupId"):
        group_id = _normalize_storage_group_id(body["storageGroupId"])
    coll = get_collection("users")
    if coll.find_one({"username": username}):
        raise HTTPException(status_code=400, detail="用户名已存在")
    if coll.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="邮箱已被注册")
    doc = {
        "username": username,
        "email": email,
        "password": _hash_password(str(password)),
        "role": body.get("role") or "user",
        "status": "active",
        "socialType": "email",
        "storageGroupId": group_id,
        "createdAt": _now(),
        "updatedAt": _now(),
    }
    res = coll.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"message": "用户创建成功", "user": _user_public(doc)}


@router.post("/admin/users/search")
def search_users(request: Request, body: dict | None = None,
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    username = body.get("username")
    coll = get_collection("users")
    docs = []
    for u in coll.find({}):
        if username and str(username).lower() not in str(u.get("username") or "").lower():
            continue
        docs.append(u)
    docs.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    docs = docs[:50]
    return {"users": [{"value": str(u["_id"]), "label": u.get("username")} for u in docs]}


# ---------- 邀请码 ----------

@router.post("/admin/invite-codes/generate")
def generate_invite_codes(request: Request, body: dict | None = None,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    try:
        count = int(body.get("count") or 1)
    except (TypeError, ValueError):
        count = 1
    coll = get_collection("invitecodes")
    codes = []
    for _ in range(max(1, count)):
        code = secrets.token_bytes(4).hex().upper()
        doc = {"code": code, "status": "unused", "usedBy": None, "usedAt": None, "createdAt": _now()}
        res = coll.insert_one(doc)
        doc["_id"] = res.inserted_id
        codes.append(_obj(doc))
    return {"message": "邀请码生成成功", "codes": codes}


@router.post("/admin/invite-codes")
def list_invite_codes(request: Request, body: dict | None = None,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    page = _parse_int(body.get("page"))
    limit = _parse_int(body.get("limit"))
    coll = get_collection("invitecodes")
    users = get_collection("users")
    docs = list(coll.find({}))
    docs.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(docs)
    paged = docs[(page - 1) * limit:(page - 1) * limit + limit]
    out = []
    for c in paged:
        item = _obj(c)
        ub = c.get("usedBy")
        if ub is not None:
            uo = users.find_one({"_id": ub})
            item["usedBy"] = {"_id": str(ub), "username": uo.get("username"), "email": uo.get("email")} if uo else str(ub)
        out.append(item)
    return {"codes": out, "total": total}


@router.get("/admin/invite-codes/export")
def export_invite_codes(request: Request,
                        authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    coll = get_collection("invitecodes")
    users = get_collection("users")
    docs = list(coll.find({}))
    docs.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["邀请码", "状态", "使用人", "使用时间", "生成时间"])
    for c in docs:
        ub = c.get("usedBy")
        user_label = "-"
        if ub is not None:
            uo = users.find_one({"_id": ub})
            user_label = f"{uo.get('username')} ({uo.get('email')})" if uo else "-"
        used_at = c.get("usedAt")
        created = c.get("createdAt")
        writer.writerow([
            c.get("code"),
            "未使用" if c.get("status") == "unused" else "已使用",
            user_label,
            used_at.isoformat() if isinstance(used_at, datetime) else "-",
            created.isoformat() if isinstance(created, datetime) else "-",
        ])
    content = "\ufeff" + buf.getvalue()
    return Response(content=content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=invite-codes.csv"})


@router.delete("/admin/invite-codes/{code_id}")
def delete_invite_code(code_id: str, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(code_id))
    except Exception:
        raise HTTPException(status_code=404, detail="邀请码不存在")
    coll = get_collection("invitecodes")
    if not coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="邀请码不存在")
    coll.delete_one({"_id": oid})
    return {"message": "邀请码删除成功"}


# ---------- 统计 ----------

@router.post("/admin/stats")
def admin_stats(request: Request, body: dict | None = None,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    images_coll = get_collection("images")
    users_coll = get_collection("users")
    now = _now()
    today = start_of_shanghai_day(now)
    week_start = (now.astimezone(timezone.utc) - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    total_size = 0
    image_count = 0
    today_images = week_images = month_images = 0
    for img in images_coll.find({}):
        image_count += 1
        try:
            total_size += int(img.get("size") or 0)
        except (TypeError, ValueError):
            pass
        dt = img.get("date")
        if isinstance(dt, datetime):
            d = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            if d >= today:
                today_images += 1
            if d >= week_start:
                week_images += 1
            if d >= month_start:
                month_images += 1

    user_count = users_coll.count_documents({})
    active_users = users_coll.count_documents({"status": "active"})

    try:
        vmem = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        vmem = 0
    try:
        statvfs = shutil.disk_usage("/")
        freemem = statvfs.free
    except Exception:
        freemem = 0
    try:
        uptime = time.time() - _boot_time()
    except Exception:
        uptime = 0

    version = os.getenv("APP_VERSION", "")
    stats = {"stats": [
        {"name": "用户总数", "value": user_count},
        {"name": "图片总数", "value": image_count},
        {"name": "活跃用户数", "value": active_users},
        {"name": "图片总存储", "value": _format_size(total_size)},
        {"name": "今日上传", "value": today_images},
        {"name": "本周上传", "value": week_images},
        {"name": "本月上传", "value": month_images},
    ], "system": [
        {"name": "版本号", "value": version},
        {"name": "操作系统", "value": platform.platform()},
        {"name": "系统架构", "value": platform.machine()},
        {"name": "系统运行时间", "value": _format_uptime(uptime)},
        {"name": "系统总内存", "value": _format_size(vmem)},
        {"name": "系统可用内存", "value": _format_size(freemem)},
        {"name": "Python版本", "value": platform.python_version()},
        {"name": "主机名", "value": platform.node()},
    ]}
    return stats


def _boot_time():
    with open("/proc/stat", "r") as fh:
        for line in fh:
            if line.startswith("btime"):
                return int(line.split()[1])
    return time.time()


# ---------- 通知 ----------

@router.get("/admin/notifications")
def list_notifications(request: Request, page: int = 1, limit: int = 20,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    admin = _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(100, max(1, limit))
    coll = get_collection("notifications")
    docs = list(coll.find({}))
    docs.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(docs)

    def _unread(d):
        readers = d.get("readBy") or []
        return str(admin["_id"]) not in {str(r) for r in readers}

    unread = sum(1 for d in docs if _unread(d))
    paged = docs[(page - 1) * limit:(page - 1) * limit + limit]
    return {"items": [_obj(d) for d in paged], "total": total, "unread": unread,
            "page": page, "limit": limit}


@router.patch("/admin/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, request: Request,
                           authorization: str | None = Header(None),
                           x_stb_service_token: str | None = Header(None)):
    admin = _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(notif_id))
    except Exception:
        raise HTTPException(status_code=400, detail="通知 ID 格式错误")
    coll = get_collection("notifications")
    coll.update_one({"_id": oid}, {"$addToSet": {"readBy": admin["_id"]}})
    docs = list(coll.find({}))
    unread = sum(1 for d in docs if str(admin["_id"]) not in {str(r) for r in (d.get("readBy") or [])})
    return {"unread": unread}


@router.post("/admin/notifications/read-all")
def mark_all_notifications_read(request: Request,
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    admin = _admin(request, authorization, x_stb_service_token)
    coll = get_collection("notifications")
    for d in coll.find({}):
        if str(admin["_id"]) not in {str(r) for r in (d.get("readBy") or [])}:
            coll.update_one({"_id": d["_id"]}, {"$addToSet": {"readBy": admin["_id"]}})
    return {"unread": 0}

# ---------- 相册（管理端） ----------

RESTRICTED_PERMS = ("public", "private", "restricted")


def _slug_of(value):
    from backend.app.qtb.stb.domain import normalize_slug
    return normalize_slug(value)


def _assert_slug_available(slug, album_id=None):
    if not slug:
        return
    coll = get_collection("albums")
    for a in coll.find({}):
        if a.get("domainSlug") != slug:
            continue
        if album_id is not None and a.get("_id") == album_id:
            continue
        raise HTTPException(status_code=409, detail=f"后缀「{slug}」已被相册「{a.get('name')}」使用")


def _album_populate(album, users=None):
    item = _obj(album)
    u = album.get("user")
    if u is not None:
        uo = (users or get_collection("users")).find_one({"_id": u})
        item["user"] = {"_id": str(u), "username": uo.get("username")} if uo else str(u)
    cover = album.get("coverImage")
    if cover is not None:
        img = get_collection("images").find_one({"_id": cover})
        item["coverImage"] = _obj(img) if img else str(cover)
    return item


@router.post("/admin/albums")
def admin_list_albums(request: Request, body: dict | None = None,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    page = _parse_int(body.get("page"))
    limit = _parse_int(body.get("limit"))
    name = body.get("name")
    permission = body.get("permission")
    username = body.get("username")

    users_coll = get_collection("users")
    user_ids = None
    if username:
        user_ids = {u["_id"] for u in users_coll.find({})
                    if username.lower() in str(u.get("username") or "").lower()}

    albums_coll = get_collection("albums")
    images_coll = get_collection("images")
    matched = []
    for a in albums_coll.find({}):
        if name and name.lower() not in str(a.get("name") or "").lower():
            continue
        if permission and a.get("permission") != permission:
            continue
        if user_ids is not None and a.get("user") not in user_ids:
            continue
        matched.append(a)
    matched.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]
    out = []
    for a in paged:
        item = _album_populate(a, users_coll)
        item.pop("accessPassword", None)
        item["imageCount"] = images_coll.count_documents({"album": a["_id"]})
        out.append(item)
    return {"albums": out, "total": total}


@router.post("/admin/albums/new")
def admin_create_album(request: Request, body: dict | None = None,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    user_id = body.get("userId")
    name = body.get("name")
    permission = body.get("permission")
    if not user_id or not name or not permission:
        raise HTTPException(status_code=400, detail="用户ID、相册名称和权限为必填项")
    slug = "" if body.get("domainSlug") is None else _slug_of(body.get("domainSlug"))
    if slug is None:
        raise HTTPException(status_code=400, detail="后缀格式不正确，仅支持 3-32 位小写字母、数字、连字符")
    _assert_slug_available(slug)
    if permission not in RESTRICTED_PERMS:
        raise HTTPException(status_code=400, detail="无效的权限值")
    try:
        uoid = ObjectId(str(user_id))
    except Exception:
        raise HTTPException(status_code=404, detail="用户不存在")
    users_coll = get_collection("users")
    if not users_coll.find_one({"_id": uoid}):
        raise HTTPException(status_code=404, detail="用户不存在")
    albums_coll = get_collection("albums")
    album = None
    if body.get("reuseExisting"):
        for a in albums_coll.find({}):
            if a.get("user") == uoid and a.get("name") == str(name).strip():
                album = a
                break
    access_password = body.get("accessPassword")
    if not album:
        doc = {"user": uoid, "name": name, "permission": permission, "followerCount": 0,
               "viewCount": 0, "whitelist": [], "createdAt": _now(), "updatedAt": _now()}
        if slug:
            doc["domainSlug"] = slug
        if isinstance(access_password, str) and access_password.strip():
            doc["accessPassword"] = _hash_password(access_password.strip())
        res = albums_coll.insert_one(doc)
        doc["_id"] = res.inserted_id
        album = doc
    elif slug:
        _assert_slug_available(slug, album["_id"])
        albums_coll.update_one({"_id": album["_id"]}, {"$set": {"domainSlug": slug}})
        album["domainSlug"] = slug
    return {"message": "相册创建成功", "album": _album_populate(album)}


@router.put("/admin/albums/{album_id}")
def admin_update_album(album_id: str, body: dict | None = None, request: Request = None,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    try:
        oid = ObjectId(str(album_id))
    except Exception:
        raise HTTPException(status_code=404, detail="相册不存在")
    albums_coll = get_collection("albums")
    album = albums_coll.find_one({"_id": oid})
    if not album:
        raise HTTPException(status_code=404, detail="相册不存在")

    set_fields = {}
    permission = body.get("permission")
    if permission and permission not in RESTRICTED_PERMS:
        raise HTTPException(status_code=400, detail="无效的权限值")
    if "domainSlug" in body:
        slug = _slug_of(body.get("domainSlug"))
        if slug is None:
            raise HTTPException(status_code=400, detail="后缀格式不正确，仅支持 3-32 位小写字母、数字、连字符")
        _assert_slug_available(slug, oid)
        set_fields["domainSlug"] = slug or None
    if "allowTouristUpload" in body:
        if not isinstance(body["allowTouristUpload"], bool):
            raise HTTPException(status_code=400, detail="allowTouristUpload 必须为布尔值")
        set_fields["allowTouristUpload"] = body["allowTouristUpload"]
    if "coverImage" in body:
        cover = body["coverImage"]
        if cover is None:
            set_fields["coverImage"] = None
        else:
            try:
                coid = ObjectId(str(cover))
            except Exception:
                raise HTTPException(status_code=400, detail="封面图片 ID 格式错误")
            if not get_collection("images").find_one({"_id": coid}):
                raise HTTPException(status_code=404, detail="封面图片不存在")
            set_fields["coverImage"] = coid
    prev_permission = album.get("permission")
    if body.get("name"):
        set_fields["name"] = body["name"]
    if permission:
        set_fields["permission"] = permission
    if body.get("accessPassword") is None and "accessPassword" in body:
        set_fields["accessPassword"] = None
    elif isinstance(body.get("accessPassword"), str) and body["accessPassword"].strip():
        set_fields["accessPassword"] = _hash_password(body["accessPassword"].strip())

    if set_fields.get("permission") == "private" and prev_permission != "private":
        get_collection("albumfollows").delete_many({"album": oid})
        for req_doc in get_collection("albumaccessrequests").find({"album": oid, "status": "pending"}):
            get_collection("albumaccessrequests").update_one(
                {"_id": req_doc["_id"]}, {"$set": {"status": "rejected", "decidedAt": _now()}})
        set_fields["followerCount"] = 0

    albums_coll.update_one({"_id": oid}, {"$set": set_fields})
    updated = albums_coll.find_one({"_id": oid})
    item = _album_populate(updated)
    item.pop("accessPassword", None)
    return {"message": "相册更新成功", "album": item}


@router.delete("/admin/albums/{album_id}")
def admin_delete_album(album_id: str, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(album_id))
    except Exception:
        raise HTTPException(status_code=404, detail="相册不存在")
    albums_coll = get_collection("albums")
    if not albums_coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="相册不存在")
    for img in get_collection("images").find({"album": oid}):
        get_collection("images").update_one({"_id": img["_id"]}, {"$set": {"album": None}})
    albums_coll.delete_one({"_id": oid})
    return {"message": "相册删除成功"}


@router.get("/admin/whitelist-members")
def admin_whitelist_members(request: Request, username: str = "",
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    users_coll = get_collection("users")
    albums_coll = get_collection("albums")
    result = {}
    for album in albums_coll.find({}):
        for member_id in album.get("whitelist") or []:
            key = str(member_id)
            row = result.get(key)
            if not row:
                uo = users_coll.find_one({"_id": member_id})
                row = {"_id": key, "username": (uo.get("username") if uo else "") or "",
                       "albumCount": 0, "albums": []}
                result[key] = row
            row["albumCount"] += 1
            row["albums"].append({"albumId": str(album["_id"]), "albumName": album.get("name")})
    members = sorted(result.values(), key=lambda r: str(r["username"]))
    if username:
        kw = username.lower()
        members = [m for m in members if kw in str(m["username"]).lower()]
    return {"members": members, "total": len(members)}


@router.get("/admin/review-summary")
def admin_review_summary(request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    admin = _admin(request, authorization, x_stb_service_token)
    images_coll = get_collection("images")
    tourist_pending = 0
    for img in images_coll.find({"status": "pending"}):
        if img.get("uploaderEmail") is not None or img.get("reviewSource") is not None:
            tourist_pending += 1
    access_pending = get_collection("albumaccessrequests").count_documents({"status": "pending"})
    unread = 0
    for d in get_collection("notifications").find({}):
        if str(admin["_id"]) not in {str(r) for r in (d.get("readBy") or [])}:
            unread += 1
    return {"touristPending": tourist_pending, "accessPending": access_pending,
            "pendingTotal": tourist_pending + access_pending, "unread": unread}


@router.get("/admin/tourist-uploads")
def admin_tourist_uploads(request: Request, page: int = 1, limit: int = 20,
                          status: str | None = None,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(100, max(1, limit))
    eff_status = "pending" if status is None else str(status)
    matched = []
    for img in get_collection("images").find({}):
        if img.get("uploaderEmail") is None and img.get("reviewSource") is None:
            continue
        if eff_status in ("pending", "approved", "rejected") and img.get("status") != eff_status:
            continue
        matched.append(img)
    matched.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]
    out = []
    albums_coll = get_collection("albums")
    users_coll = get_collection("users")
    for img in paged:
        item = _obj(img)
        alb = img.get("album")
        if alb is not None:
            a = albums_coll.find_one({"_id": alb})
            if a:
                uo = users_coll.find_one({"_id": a.get("user")}) if a.get("user") else None
                item["album"] = {"_id": str(alb), "name": a.get("name"),
                                 "user": {"_id": str(a.get("user")), "username": uo.get("username")} if uo else None}
        out.append(item)
    return {"images": out, "total": total}


@router.get("/admin/duplicate-uploads")
def admin_duplicate_uploads(request: Request, page: int = 1, limit: int = 20,
                            status: str | None = None,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(100, max(1, limit))
    eff_status = "pending" if status is None else str(status)
    coll = get_collection("duplicateuploads")
    matched = []
    for r in coll.find({}):
        if eff_status in ("pending", "joined", "ignored") and r.get("status") != eff_status:
            continue
        matched.append(r)
    matched.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]
    images_coll = get_collection("images")
    albums_coll = get_collection("albums")
    out = []
    for r in paged:
        item = _obj(r)
        img = r.get("image")
        if img is not None:
            im = images_coll.find_one({"_id": img})
            item["image"] = _obj(im) if im else str(img)
        ta = r.get("targetAlbum")
        if ta is not None:
            a = albums_coll.find_one({"_id": ta})
            item["targetAlbum"] = {"_id": str(ta), "name": a.get("name")} if a else str(ta)
        sa = r.get("sourceAlbum")
        if sa is not None:
            a = albums_coll.find_one({"_id": sa})
            item["sourceAlbum"] = {"_id": str(sa), "name": a.get("name")} if a else str(sa)
        out.append(item)
    return {"requests": out, "total": total}


@router.post("/admin/duplicate-uploads/{req_id}/decision")
def admin_duplicate_decision(req_id: str, body: dict | None = None, request: Request = None,
                             authorization: str | None = Header(None),
                             x_stb_service_token: str | None = Header(None)):
    admin = _admin(request, authorization, x_stb_service_token)
    body = body or {}
    action = str(body.get("action") or "")
    if action not in ("join", "ignore"):
        raise HTTPException(status_code=400, detail="无效的操作")
    try:
        oid = ObjectId(str(req_id))
    except Exception:
        raise HTTPException(status_code=404, detail="重复请求不存在或已处理")
    coll = get_collection("duplicateuploads")
    req_doc = coll.find_one({"_id": oid})
    if not req_doc or req_doc.get("status") != "pending":
        raise HTTPException(status_code=404, detail="重复请求不存在或已处理")
    images_coll = get_collection("images")
    albums_coll = get_collection("albums")
    if action == "join":
        image = images_coll.find_one({"_id": req_doc.get("image")}) if req_doc.get("image") else None
        album = albums_coll.find_one({"_id": req_doc.get("targetAlbum")}) if req_doc.get("targetAlbum") else None
        if not image:
            raise HTTPException(status_code=404, detail="重复图片已删除，无法加入相册")
        if not album:
            raise HTTPException(status_code=404, detail="目标相册已删除，无法加入")
        if image.get("status") != "approved":
            raise HTTPException(status_code=400, detail="该重复图片仍在审核中，请先到审核页处理")
        images_coll.update_one({"_id": image["_id"]}, {"$set": {"album": req_doc.get("targetAlbum")}})
    new_status = "joined" if action == "join" else "ignored"
    coll.update_one({"_id": oid}, {"$set": {"status": new_status,
                                           "decidedBy": admin["_id"], "decidedAt": _now()}})
    return {"ok": True, "status": new_status}


@router.get("/admin/access-requests")
def admin_access_requests(request: Request, page: int = 1, limit: int = 20,
                          status: str | None = None,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(100, max(1, limit))
    eff_status = "pending" if status is None else str(status)
    coll = get_collection("albumaccessrequests")
    matched = []
    for r in coll.find({}):
        if eff_status in ("pending", "approved", "rejected") and r.get("status") != eff_status:
            continue
        matched.append(r)
    matched.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]
    users_coll = get_collection("users")
    albums_coll = get_collection("albums")
    out = []
    for r in paged:
        item = _obj(r)
        u = r.get("user")
        if u is not None:
            uo = users_coll.find_one({"_id": u})
            item["user"] = {"_id": str(u), "username": uo.get("username"),
                            "avatar": uo.get("avatar")} if uo else str(u)
        alb = r.get("album")
        if alb is not None:
            a = albums_coll.find_one({"_id": alb})
            item["album"] = {"_id": str(alb), "name": a.get("name")} if a else str(alb)
        out.append(item)
    return {"requests": out, "total": total}
