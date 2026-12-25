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

import json
import shutil

import httpx
from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import Response

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.crypto import decrypt_secret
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
        user_coll = users if users is not None else get_collection("users")
        uo = user_coll.find_one({"_id": u})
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


# ============================================================================
# 批次 C：admin images 管理
# 对齐 server/src/routes/admin.js 的 /images* 系列接口
# ============================================================================

import hashlib
import json as _json
import tempfile

from backend.app.qtb.stb.tags import TAGS_MAX_COUNT, sanitize_tags


def _valid_oid(value) -> ObjectId | None:
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def _is_oid_str(value) -> bool:
    return value is not None and _valid_oid(value) is not None


def _sym(value):
    if isinstance(value, str):
        v = value.strip()
        if v in ("null", "undefined", "None"):
            return None
        return v
    return value


def _get_path(doc: dict, path: str):
    cur = doc
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _timestamp_value(value) -> float:
    """把历史混合存储的日期值（datetime / 毫秒 Int64 / 秒 / ISO 字符串）统一成比较用时间戳。"""
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    if isinstance(value, (int, float)):
        num = float(value)
        return num / 1000.0 if abs(num) > 1e11 else num
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0.0
        try:
            num = float(text)
            return num / 1000.0 if abs(num) > 1e11 else num
        except ValueError:
            pass
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            return 0.0
    try:
        num = float(value)
        return num / 1000.0 if abs(num) > 1e11 else num
    except Exception:
        return 0.0


def _cmp_value(actual, bound) -> int:
    if isinstance(actual, (datetime, int, float)) or isinstance(bound, (datetime, int, float)):
        left, right = _timestamp_value(actual), _timestamp_value(bound)
    else:
        left, right = actual, bound
    try:
        if left < right:
            return -1
        if left > right:
            return 1
        return 0
    except TypeError:
        return 0


def _match_cond(doc: dict, cond: dict) -> bool:
    for k, v in cond.items():
        if k == "$or":
            if not any(_match_cond(doc, sub) for sub in v):
                return False
            continue
        actual = _get_path(doc, k)
        if isinstance(v, dict):
            if "$in" in v:
                if actual not in v["$in"]:
                    return False
            if "$nin" in v:
                if actual in v["$nin"]:
                    return False
            if "$ne" in v:
                if actual == v["$ne"]:
                    return False
            if "$exists" in v:
                present = k in doc
                if bool(v["$exists"]) != present:
                    return False
            if "$gte" in v:
                if actual is None or _cmp_value(actual, v["$gte"]) < 0:
                    return False
            if "$gt" in v:
                if actual is None or _cmp_value(actual, v["$gt"]) <= 0:
                    return False
            if "$lte" in v:
                if actual is None or _cmp_value(actual, v["$lte"]) > 0:
                    return False
            if "$lt" in v:
                if actual is None or _cmp_value(actual, v["$lt"]) >= 0:
                    return False
            if not any(key.startswith("$") for key in v):
                if actual != v:
                    return False
            continue
        if actual != v:
            return False
    return True


def _apply_update(doc: dict, update: dict) -> None:
    for path, val in (update.get("$set") or {}).items():
        doc[path] = val
    for path in (update.get("$unset") or {}):
        doc.pop(path, None)
    for path, val in (update.get("$addToSet") or {}).items():
        arr = doc.setdefault(path, [])
        if val not in arr:
            arr.append(val)


def _build_image_conditions(body: dict):
    conditions = []
    search_query = body.get("searchQuery")
    type_ = body.get("type")
    tags = body.get("tags")
    album_id = body.get("albumId")
    username = body.get("username")
    date_from = body.get("dateFrom")
    date_to = body.get("dateTo")
    media_type = body.get("mediaType")
    if type_:
        conditions.append({"type": str(type_).strip()})
    if media_type and media_type != "all":
        mt = str(media_type).strip()
        if mt == "image":
            conditions.append({"$or": [{"mediaType": "image"}, {"mediaType": {"$exists": False}},
                                      {"mediaType": None}]})
        elif mt == "video":
            conditions.append({"mediaType": "video"})
    if tags:
        if isinstance(tags, list):
            tag_list = [str(t).strip() for t in tags]
        else:
            tag_list = [t.strip() for t in str(tags).split(",")]
        tag_list = [t for t in tag_list if t]
        if tag_list:
            conditions.append({"tags": {"$in": tag_list}})
    if album_id == "none":
        conditions.append({"album": None})
    elif album_id and _is_oid_str(album_id):
        conditions.append({"album": ObjectId(str(album_id))})
    if username and str(username).strip():
        owner = get_collection("users").find_one({"username": str(username).strip()})
        if not owner:
            return [], True
        conditions.append({"user": owner.get("_id")})
    if date_from or date_to:
        # 历史数据里 date 既有毫秒整数也有 datetime，两种范围都要匹配，否则会漏图
        int_rng = {}
        dt_rng = {}
        if date_from:
            start_dt = datetime.fromisoformat(f"{date_from}T00:00:00+08:00")
            int_rng["$gte"] = int(start_dt.timestamp() * 1000)
            dt_rng["$gte"] = start_dt
        if date_to:
            end_dt = datetime.fromisoformat(f"{date_to}T23:59:59.999000+08:00")
            int_rng["$lte"] = int(end_dt.timestamp() * 1000)
            dt_rng["$lte"] = end_dt
        if int_rng:
            conditions.append({"$or": [{"date": int_rng}, {"date": dt_rng}]})
    if search_query:
        sq = str(search_query)
        lowered = sq.lower()
        conditions.append({"_search_any": lowered})
    return conditions, False


def _bj_date_int(iso: str) -> int:
    from backend.app.qtb.stb.shanghai_time import _TZ
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        from datetime import timezone as _tz
        dt = dt.replace(tzinfo=_tz.utc)
    return int(dt.timestamp() * 1000)


_SEARCH_FIELDS = ["name", "filename", "md5", "sha1", "remarks", "ip", "tags"]


def _matches_image(doc: dict, conditions: list) -> bool:
    for cond in conditions:
        if len(cond) == 1 and "_search_any" in cond:
            needle = cond["_search_any"]
            hit = False
            for field in _SEARCH_FIELDS:
                val = doc.get(field)
                if val is None:
                    continue
                if isinstance(val, list):
                    if any(needle in str(x).lower() for x in val):
                        hit = True
                        break
                elif needle in str(val).lower():
                    hit = True
                    break
            if not hit:
                return False
            continue
        if not _match_cond(doc, cond):
            return False
    return True


def _query_images(conditions: list) -> list:
    images = get_collection("images")
    fake_docs = getattr(images, "docs", None)
    if isinstance(fake_docs, list):
        return [d for d in fake_docs if _matches_image(d, conditions)]
    if not conditions:
        return list(images.find({}))
    return list(images.find({"$and": conditions}))


def _populate_image(doc: dict) -> dict:
    item = _obj(doc)
    uid = doc.get("user")
    if uid is not None:
        u = get_collection("users").find_one({"_id": uid})
        item["user"] = {"_id": str(uid), "username": u.get("username")} if u else str(uid)
    alb = doc.get("album")
    if alb is not None:
        a = get_collection("albums").find_one({"_id": alb})
        item["album"] = {"_id": str(alb), "name": a.get("name"),
                         "permission": a.get("permission")} if a else str(alb)
    return item


@router.post("/admin/images")
def admin_images(body: dict, request: Request, authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    page = _parse_int(body.get("page"), 1)
    limit = _parse_int(body.get("limit"), 1)
    skip = (page - 1) * limit
    conditions, not_found = _build_image_conditions(body)
    if not_found:
        return {"images": [], "total": 0}
    matched = _query_images(conditions)
    sort_field = str(body.get("sortField") or "date")
    if sort_field not in ("date", "capturedAt", "createdAt"):
        sort_field = "date"
    sort_desc = str(body.get("sort") or "desc").lower() != "asc"

    def _image_sort_value(doc: dict) -> float:
        value = doc.get(sort_field)
        if value is None and sort_field != "date":
            value = doc.get("date")
        if value is None:
            value = doc.get("capturedAt")
        if value is None:
            value = doc.get("createdAt")
        return _timestamp_value(value)

    matched.sort(key=_image_sort_value, reverse=sort_desc)
    total = len(matched)
    paged = matched[skip:skip + limit]
    return {"images": [_populate_image(d) for d in paged], "total": total}


@router.post("/admin/images/origin-meta")
def admin_images_origin_meta(body: dict, request: Request, authorization: str | None = Header(None),
                             x_stb_service_token: str | None = Header(None)):
    """批量读取图片的原图来源地址与唯一标识。

    公开相册接口按安全策略不下发 originUrl；服务端内部按 id 批量回查，
    供 SQ 侧把压缩副本的 original_url 还原为平台原图。
    """
    _admin(request, authorization, x_stb_service_token)
    raw_ids = body.get("ids") if isinstance(body, dict) else None
    oids = [ObjectId(str(i)) for i in (raw_ids or []) if _is_oid_str(i)][:500]
    if not oids:
        return {"items": {}}
    docs = get_collection("images").find(
        {"_id": {"$in": oids}},
        {"originUrl": 1, "sourceImageId": 1, "sourcePageUrl": 1, "platform": 1, "source": 1},
    )
    items: dict[str, dict[str, str]] = {}
    for doc in docs:
        items[str(doc.get("_id") or "")] = {
            "originUrl": str(doc.get("originUrl") or "").strip(),
            "sourceImageId": str(doc.get("sourceImageId") or "").strip(),
            "sourcePageUrl": str(doc.get("sourcePageUrl") or "").strip(),
            "platform": str(doc.get("platform") or doc.get("source") or "").strip(),
        }
    return {"items": items}


@router.post("/admin/images/check-md5")
def admin_images_check_md5(body: dict, request: Request, authorization: str | None = Header(None),
                           x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    md5 = str(body.get("md5") or "").strip().lower()
    album_id = str(body.get("albumId") or "").strip()
    if not re.fullmatch(r"[a-f0-9]{32}", md5):
        raise HTTPException(status_code=400, detail="md5 格式不正确")
    if album_id and not _is_oid_str(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 无效")
    query = {"md5": md5}
    if album_id:
        query["album"] = ObjectId(album_id)
    image = get_collection("images").find_one(query)
    if not image:
        return {"exists": False, "image": None}
    out = {k: _recurse(image.get(k)) for k in
           ("name", "thumb", "url", "md5", "status", "album", "createdAt")}
    out["_id"] = _recurse(image.get("_id"))
    alb = image.get("album")
    if alb is not None:
        a = get_collection("albums").find_one({"_id": alb})
        out["album"] = {"_id": str(alb), "name": a.get("name")} if a else _recurse(alb)
    return {"exists": True, "image": out}


@router.post("/admin/images/facets")
def admin_images_facets(body: dict, request: Request, authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    tag_set = set()
    type_set = set()
    for d in get_collection("images").find({}):
        for t in (d.get("tags") or []):
            if t:
                tag_set.add(t)
        if d.get("type"):
            type_set.add(d["type"])
    albums = list(get_collection("albums").find({}))
    album_items = sorted(({"_id": str(a.get("_id")), "name": a.get("name")} for a in albums),
                         key=lambda x: x["name"] or "")
    return {"tags": sorted(tag_set, key=str.lower),
            "albums": album_items[:1000],
            "types": sorted(type_set)}


def _absolute_url(site_url, value) -> str:
    if not value:
        return ""
    s = str(value)
    if re.match(r"^https?://", s, re.I):
        return s
    if not site_url:
        return s
    base = str(site_url).rstrip("/")
    return f"{base}{'' if s.startswith('/') else '/'}{s}"


def _build_export_query(body: dict):
    conditions, not_found = _build_image_conditions(body or {})
    if not_found:
        return [], True
    image_ids = body.get("imageIds") if isinstance(body, dict) else None
    ids = [ObjectId(str(i)) for i in (image_ids or []) if _is_oid_str(i)]
    matched = _query_images(conditions)
    if ids:
        idset = set(ids)
        matched = [d for d in matched if d.get("_id") in idset]
    return matched, False


def _csv_cell(value) -> str:
    s = "" if value is None else str(value)
    if any(c in s for c in (",", '"', "\n", "\r")):
        return '"' + s.replace('"', '""') + '"'
    return s


CSV_EXPORT_FIELDS = ["名称", "文件名", "主文件链接", "原图链接", "R2链接", "Telegram链接", "存储类型", "大小", "创建时间"]


@router.post("/admin/images/export-links")
def admin_images_export_links(body: dict, request: Request, authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    matched, empty = _build_export_query(body or {})
    config = get_collection("configs").find_one({}) or {}
    site_url = ((config.get("site") or {}).get("url")) if isinstance(config.get("site"), dict) else None
    rows = []
    if not empty:
        matched.sort(key=lambda d: d.get("date") or 0, reverse=True)
        for doc in matched:
            rows.append([
                doc.get("name") or "",
                doc.get("filename") or "",
                _absolute_url(site_url, doc.get("url")),
                _absolute_url(site_url, doc.get("originalUrl")),
                _absolute_url(site_url, doc.get("r2Url")),
                _absolute_url(site_url, doc.get("telegramUrl")),
                doc.get("type") or "",
                "" if doc.get("size") is None else str(doc.get("size")),
                _iso_str(doc.get("date")),
            ])
    buf = ["\ufeff" + ",".join(_csv_cell(c) for c in CSV_EXPORT_FIELDS)]
    for row in rows:
        buf.append(",".join(_csv_cell(c) for c in row))
    content = "\r\n".join(buf)
    headers = {
        "Content-Disposition": f'attachment; filename="images-export-{int(time.time() * 1000)}.csv"',
    }
    if not site_url:
        headers["X-Export-Warning"] = "site-url-missing"
    return Response(content=content, media_type="text/csv; charset=utf-8", headers=headers)


def _iso_str(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat()
    return str(value)


ZIP_EXPORT_LIMIT = 300


def _local_file_for(doc: dict):
    if doc.get("type") != "local":
        return None
    base = os.getenv("QTB_PROJECT_ROOT", os.getcwd())
    for rel in (doc.get("filePath"),):
        if not rel:
            continue
        p = os.path.join(base, str(rel).lstrip("/"))
        if os.path.isfile(p):
            return p
    return None


@router.post("/admin/images/export-zip")
def admin_images_export_zip(body: dict, request: Request, authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    matched, empty = _build_export_query(body or {})
    docs = [] if empty else matched
    docs.sort(key=lambda d: d.get("date") or 0, reverse=True)
    if len(docs) > ZIP_EXPORT_LIMIT:
        raise HTTPException(status_code=400,
                            detail=f"导出文件包单次最多 {ZIP_EXPORT_LIMIT} 张，请缩小筛选范围或使用「导出链接清单」")
    if not docs:
        raise HTTPException(status_code=400, detail="当前筛选没有可导出的图片")
    import io as _io
    import zipfile
    used = set()
    skipped = 0
    zipped = 0
    tmp = tempfile.mkdtemp(prefix="qtb-zip-")
    archive = _io.BytesIO()
    try:
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            def unique(raw):
                base = re.sub(r'[\\/:*?"<>|]+', "_", os.path.basename(str(raw or "image"))) or "image"
                name = base
                n = 1
                stem, ext = os.path.splitext(base)
                while name in used:
                    name = f"{stem}({n}){ext}"
                    n += 1
                used.add(name)
                return name
            for doc in docs:
                src = _local_file_for(doc)
                if not src:
                    skipped += 1
                    continue
                try:
                    zf.write(src, arcname=unique(doc.get("filename") or doc.get("name") or doc.get("_id")))
                    zipped += 1
                except Exception:
                    skipped += 1
        if zipped == 0:
            raise HTTPException(status_code=400, detail="所选图片的文件均无法读取，无法生成文件包")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return Response(content=archive.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="images-export-{int(time.time() * 1000)}.zip"',
                             "X-Export-Skipped": str(skipped)})


@router.post("/admin/images/backfill-captured-at")
def admin_images_backfill_captured_at(body: dict, request: Request,
                                      authorization: str | None = Header(None),
                                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    from backend.app.qtb.stb.exif import get_capture_time
    images = get_collection("images")
    processed = from_exif = from_upload = 0
    for doc in list(images.find({"capturedAt": None})):
        captured = None
        fp = doc.get("filePath")
        if fp:
            base = os.getenv("QTB_PROJECT_ROOT", os.getcwd())
            local = os.path.join(base, str(fp).lstrip("/"))
            if os.path.isfile(local):
                try:
                    captured = get_capture_time(local)
                except Exception:
                    captured = None
        if captured:
            from_exif += 1
        else:
            captured = doc.get("createdAt")
            from_upload += 1
        images.update_one({"_id": doc.get("_id")}, {"$set": {"capturedAt": captured}})
        processed += 1
    return {"processed": processed, "fromExif": from_exif, "fromUpload": from_upload}


@router.post("/admin/images/backfill-phash")
def admin_images_backfill_phash(body: dict, request: Request,
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    from backend.app.qtb.stb.phash import compute_phash
    images = get_collection("images")
    processed = from_local = skipped = failed = 0
    for doc in list(images.find({"phash": None})):
        if doc.get("mediaType") == "video":
            continue
        src = _local_file_for(doc)
        if not src:
            skipped += 1
            continue
        try:
            ph = compute_phash(src)
            images.update_one({"_id": doc.get("_id")}, {"$set": {"phash": ph}})
            processed += 1
            from_local += 1
        except Exception:
            failed += 1
    return {"processed": processed, "fromLocal": from_local, "fromRemote": 0,
            "skipped": skipped, "failed": failed}


@router.patch("/admin/images/{image_id}")
def admin_patch_image(image_id: str, body: dict, request: Request,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    allowed = ("remarks", "tags", "publishAt")
    actual = {k: body[k] for k in allowed if k in body}
    if not actual:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    if "publishAt" in actual:
        if actual["publishAt"] in (None, ""):
            actual["publishAt"] = None
        else:
            try:
                actual["publishAt"] = datetime.fromisoformat(str(actual["publishAt"]))
            except Exception:
                raise HTTPException(status_code=400, detail="计划日期格式不正确")
    if "tags" in actual:
        if not isinstance(actual["tags"], list):
            raise HTTPException(status_code=400, detail="标签数据格式不正确")
        if len([t for t in actual["tags"] if isinstance(t, str) and t.strip()]) > TAGS_MAX_COUNT:
            raise HTTPException(status_code=400, detail=f"标签数量不能超过 {TAGS_MAX_COUNT} 个")
        actual["tags"] = sanitize_tags(actual["tags"])
    oid = _valid_oid(image_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    images = get_collection("images")
    image = images.find_one({"_id": oid})
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在")
    images.update_one({"_id": oid}, {"$set": actual})
    updated = images.find_one({"_id": oid})
    return {"message": "图片数据更新成功", "image": _populate_image(updated)}


_DAY_MS = 24 * 60 * 60 * 1000


def _shanghai_day_start_ms(ms: int) -> int:
    offset = 8 * 60 * 60 * 1000
    return ((ms + offset) // _DAY_MS) * _DAY_MS - offset


def _appear_offset(date_mode: str) -> int:
    return 1 if date_mode in ("before_today_keep", "before_today_expire") else 0


def _appear_day_key(visible_ms: int, date_mode: str) -> str:
    from backend.app.qtb.stb.shanghai_time import _TZ
    offset = _appear_offset(date_mode)
    shifted = _shanghai_day_start_ms(visible_ms) + offset * _DAY_MS
    return datetime.fromtimestamp(shifted / 1000, tz=_TZ).strftime("%Y-%m-%d")


def _to_ms(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return int(value.timestamp() * 1000)
    if isinstance(value, (int, float)):
        return int(value)
    return None


@router.post("/admin/images/upcoming")
def admin_images_upcoming(body: dict, request: Request,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    album_id = body.get("albumId")
    if not _is_oid_str(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    date_mode = body.get("dateMode") or "before_today_keep"
    if date_mode not in ("before_today_keep", "before_today_expire",
                        "before_issue_keep", "same_day_only"):
        date_mode = "before_today_keep"
    offset = _appear_offset(date_mode)
    window_days = min(max(int(body.get("days") or 7), 1), 14)
    per_day = min(max(int(body.get("limitPerDay") or 60), 1), 200)
    today_start = start_of_shanghai_day(datetime.now(timezone.utc))
    today_ms = int(today_start.timestamp() * 1000)
    candidate_start = today_ms - offset * _DAY_MS
    from backend.app.qtb.stb.shanghai_time import _TZ
    today_key = datetime.fromtimestamp(today_ms / 1000, tz=_TZ).strftime("%Y-%m-%d")
    album_oid = ObjectId(str(album_id))
    docs = [d for d in get_collection("images").find({"album": album_oid})
            if d.get("status") not in ("pending", "rejected")]
    groups = {}
    later_count = 0
    for doc in docs:
        pub_ms = _to_ms(doc.get("publishAt"))
        created_ms = _to_ms(doc.get("createdAt"))
        if pub_ms is not None:
            if pub_ms < candidate_start:
                continue
            visible_ms = pub_ms
        else:
            if created_ms is None or created_ms < candidate_start:
                continue
            visible_ms = created_ms
        day = _appear_day_key(visible_ms, date_mode)
        if day < today_key:
            continue
        bucket = groups.setdefault(day, {"day": day, "count": 0, "items": []})
        bucket["count"] += 1
        if len(bucket["items"]) < per_day:
            bucket["items"].append(_obj(doc))
    days_list = sorted(groups.values(), key=lambda b: b["day"])
    window_end = datetime.fromtimestamp((today_ms + window_days * _DAY_MS) / 1000, tz=_TZ).strftime("%Y-%m-%d")
    visible_days = [b for b in days_list if b["day"] < window_end]
    for b in days_list:
        if b["day"] >= window_end:
            later_count += b["count"]
    return {"albumId": str(album_id), "dateMode": date_mode, "offset": offset,
            "today": today_key, "windowDays": window_days,
            "total": sum(b["count"] for b in visible_days),
            "laterCount": later_count, "days": visible_days}


@router.post("/admin/images/publish")
def admin_images_publish(body: dict, request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    album_id = body.get("albumId")
    if not _is_oid_str(album_id):
        raise HTTPException(status_code=400, detail="相册 ID 格式错误")
    ids = [ObjectId(str(i)) for i in (body.get("ids") or []) if _is_oid_str(i)]
    if not ids:
        raise HTTPException(status_code=400, detail="请至少选择一张图片")
    value = None
    pub = body.get("publishAt")
    if pub not in (None, ""):
        try:
            value = datetime.fromisoformat(str(pub))
        except Exception:
            raise HTTPException(status_code=400, detail="计划日期格式不正确")
    album_oid = ObjectId(str(album_id))
    affected = 0
    images = get_collection("images")
    for iid in ids:
        doc = images.find_one({"_id": iid})
        if doc and doc.get("album") == album_oid:
            images.update_one({"_id": iid}, {"$set": {"publishAt": value}})
            affected += 1
    return {"affected": affected, "publishAt": _recurse(value)}


@router.delete("/admin/images/{image_id}")
def admin_delete_image(image_id: str, request: Request, albumId: str | None = None,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    from backend.app.qtb.stb.delete_image import delete_image
    oid = _valid_oid(image_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    images = get_collection("images")
    info = images.find_one({"_id": oid})
    if not info:
        raise HTTPException(status_code=404, detail="图片不存在")
    if albumId and str(info.get("album") or "") != str(albumId):
        raise HTTPException(status_code=400, detail="图片不属于该相册")
    delete_image(info, oid)
    return {"message": "删除成功"}


@router.post("/admin/images/album-check")
def admin_images_album_check(body: dict, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    album_id = body.get("albumId")
    ids = body.get("ids")
    if not _is_oid_str(album_id) or not isinstance(ids, list):
        raise HTTPException(status_code=400, detail="参数错误")
    valid = [ObjectId(str(i)) for i in ids if _is_oid_str(i)][:500]
    if not valid:
        return {"ids": []}
    album_oid = ObjectId(str(album_id))
    found = []
    images = get_collection("images")
    for iid in valid:
        doc = images.find_one({"_id": iid})
        if doc and doc.get("album") == album_oid:
            found.append(str(iid))
    return {"ids": found}


@router.post("/admin/images/batch")
def admin_images_batch(body: dict, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    from backend.app.qtb.stb.delete_image import delete_image
    body = body or {}
    action = body.get("action")
    ids = body.get("ids")
    if not isinstance(ids, list) or not ids:
        raise HTTPException(status_code=400, detail="请至少选择一张图片")
    valid = [ObjectId(str(i)) for i in ids if _is_oid_str(i)]
    if not valid:
        raise HTTPException(status_code=400, detail="图片 ID 格式错误")
    if action not in ("move", "remove-album", "public", "private", "delete"):
        raise HTTPException(status_code=400, detail="无效的批量操作")
    images = get_collection("images")
    if action == "move":
        target = body.get("targetAlbumId")
        if not _is_oid_str(target):
            raise HTTPException(status_code=400, detail="目标相册 ID 格式错误")
        album = get_collection("albums").find_one({"_id": ObjectId(str(target))})
        if not album:
            raise HTTPException(status_code=404, detail="目标相册不存在")
        affected = 0
        for iid in valid:
            if images.find_one({"_id": iid}):
                images.update_one({"_id": iid}, {"$set": {"album": album.get("_id")}})
                affected += 1
        return {"affected": affected}
    if action == "remove-album":
        affected = 0
        for iid in valid:
            if images.find_one({"_id": iid}):
                images.update_one({"_id": iid}, {"$set": {"album": None}})
                affected += 1
        return {"affected": affected}
    if action in ("public", "private"):
        affected = 0
        for iid in valid:
            if images.find_one({"_id": iid}):
                images.update_one({"_id": iid}, {"$set": {"isPublic": action == "public"}})
                affected += 1
        return {"affected": affected}
    affected = 0
    for iid in valid:
        info = images.find_one({"_id": iid})
        if not info:
            continue
        try:
            delete_image(info, iid)
            affected += 1
        except Exception:
            pass
    return {"affected": affected}


def _push_notion_one(image_id: str) -> dict:
    from backend.app.qtb.stb.notion import NotionError, get_notion_context, push_image

    oid = _valid_oid(image_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    image = get_collection("images").find_one({"_id": oid})
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在")
    config = get_collection("configs").find_one() or {}
    ctx = get_notion_context(config)
    if not ctx.get("ready"):
        raise HTTPException(status_code=400, detail=ctx["error"])
    album = None
    if image.get("album"):
        album_doc = get_collection("albums").find_one({"_id": image["album"]})
        if album_doc:
            album = {"name": album_doc.get("name")}
    user = None
    if image.get("user"):
        user_doc = get_collection("users").find_one({"_id": image["user"]})
        if user_doc:
            user = {"username": user_doc.get("username")}
    doc = dict(image)
    doc["album"] = album
    doc["user"] = user
    try:
        return push_image(doc, token=ctx["token"], databaseId=ctx["databaseId"],
                          siteUrl=ctx.get("siteUrl") or "")
    except NotionError as exc:
        raise HTTPException(status_code=exc.status or 500, detail=str(exc))


@router.post("/admin/images/{image_id}/push-notion")
def admin_image_push_notion(image_id: str, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    return _push_notion_one(image_id)


@router.post("/admin/images/push-notion-batch")
def admin_images_push_notion_batch(body: dict, request: Request,
                                   authorization: str | None = Header(None),
                                   x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    ids = body.get("ids")
    if not isinstance(ids, list) or not ids:
        raise HTTPException(status_code=400, detail="请提供图片 ID 列表")
    succeeded = []
    failed = []
    for image_id in ids[:100]:
        try:
            result = _push_notion_one(str(image_id))
            succeeded.append({"imageId": str(image_id), "pageId": result.get("pageId")})
        except HTTPException as exc:
            failed.append({"imageId": str(image_id), "error": exc.detail})
    return {"succeeded": succeeded, "failed": failed}


# ============================================================================
# 批次 D：admin.js 剩余端点
# 实现：agents CRUD、ai-chat history、model-configs CRUD、link-entries、link-schedules、
#       source-meta、telegram-original（纯 DB / 本地可测）
# 501 stub：mini-channels、agents chat、model fetch/test、notion gallery、smtp test、
#       zip-imports、import-batch、link-schedule run、refresh-source
# ============================================================================

from backend.app.qtb.stb.crypto import encrypt_secret, decrypt_secret, mask_secret

AGENT_SKILLS = (
    "image_audit", "tag_generate", "desc_translate", "ocr", "nsfw_check",
    "browser_navigate", "browser_screenshot", "browser_extract",
    "notion_query", "notion_update", "db_query",
)


def _soft_delete_marker():
    return datetime.now(timezone.utc)


# ---- 智能体 agents ----

@router.get("/admin/agents")
def admin_agents(request: Request, page: int = 1, limit: int = 20, search: str = "",
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(50, max(1, limit))
    coll = get_collection("agents")
    matched = [d for d in coll.find({}) if d.get("deletedAt") is None]
    if search:
        s = str(search).strip().lower()
        matched = [d for d in matched if s in str(d.get("name") or "").lower()]
    matched.sort(key=lambda d: _to_ms(d.get("createdAt")) or 0, reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]
    return {"agents": [_agent_list_item(d) for d in paged], "total": total, "page": page, "limit": limit}


def _agent_list_item(doc: dict) -> dict:
    model_config_id = doc.get("modelConfigId")
    return {"_id": str(doc.get("_id")), "name": doc.get("name"), "skills": doc.get("skills") or [],
            "enabled": bool(doc.get("enabled")),
            "modelConfigId": str(model_config_id) if model_config_id else None,
            "createdAt": _iso_str(doc.get("createdAt")), "updatedAt": _iso_str(doc.get("updatedAt"))}


@router.get("/admin/agents/{agent_id}")
def admin_agent_detail(agent_id: str, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(agent_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    agent = get_collection("agents").find_one({"_id": oid})
    if not agent or agent.get("deletedAt") is not None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    cfg = dict(agent.get("apiConfig") or {})
    plain_key = decrypt_secret(cfg.get("apiKey") or "") if cfg.get("apiKey") else ""
    return {"_id": str(agent.get("_id")), "name": agent.get("name"), "skills": agent.get("skills") or [],
            "apiConfig": {**cfg, "apiKey": "", "apiKeyMasked": mask_secret(plain_key)},
            "modelConfigId": str(agent.get("modelConfigId")) if agent.get("modelConfigId") else None,
            "enabled": bool(agent.get("enabled")),
            "createdAt": _iso_str(agent.get("createdAt")), "updatedAt": _iso_str(agent.get("updatedAt"))}


def _norm_api_config(api_config: dict) -> dict:
    api_config = api_config or {}
    return {
        "endpoint": str(api_config.get("endpoint") or ""),
        "apiKey": str(api_config.get("apiKey") or ""),
        "model": str(api_config.get("model") or "gpt-4o"),
        "temperature": float(api_config.get("temperature")) if _is_num(api_config.get("temperature")) else 0.7,
        "maxTokens": int(api_config.get("maxTokens")) if _is_num(api_config.get("maxTokens")) else 1024,
    }


def _is_num(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _resolve_model_config(oid, raise_missing=True):
    if not oid:
        return None
    o = _valid_oid(oid)
    if o is None:
        if raise_missing:
            raise HTTPException(status_code=400, detail="模型配置不存在")
        return None
    mc = get_collection("modelconfigs").find_one({"_id": o})
    if not mc or mc.get("deletedAt") is not None:
        if raise_missing:
            raise HTTPException(status_code=400, detail="模型配置不存在")
        return None
    return o


@router.post("/admin/agents", status_code=201)
def admin_create_agent(body: dict, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    name = str(body.get("name") or "").strip()
    skills = body.get("skills")
    if not name:
        raise HTTPException(status_code=400, detail="名称必填")
    if not isinstance(skills, list) or not skills:
        raise HTTPException(status_code=400, detail="技能列表非空")
    if any(s not in AGENT_SKILLS for s in skills):
        raise HTTPException(status_code=400, detail="技能列表含非法项")
    coll = get_collection("agents")
    if coll.find_one({"name": name, "deletedAt": None}):
        raise HTTPException(status_code=409, detail="名称已存在")
    mc_oid = _resolve_model_config(body.get("modelConfigId"))
    cfg = _norm_api_config(body.get("apiConfig"))
    if cfg["apiKey"]:
        cfg["apiKey"] = encrypt_secret(cfg["apiKey"])
    doc = {"name": name, "skills": skills, "apiConfig": cfg, "modelConfigId": mc_oid,
           "enabled": bool(body.get("enabled", True)),
           "createdAt": _now(), "updatedAt": _now(), "deletedAt": None}
    res = coll.insert_one(doc)
    return {"_id": str(res.inserted_id), "name": name, "skills": skills,
            "enabled": bool(body.get("enabled", True)),
            "modelConfigId": str(mc_oid) if mc_oid else None,
            "createdAt": _iso_str(doc["createdAt"])}


@router.put("/admin/agents/{agent_id}")
def admin_update_agent(agent_id: str, body: dict, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(agent_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    coll = get_collection("agents")
    agent = coll.find_one({"_id": oid})
    if not agent or agent.get("deletedAt") is not None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    body = body or {}
    updates = {}
    if "name" in body:
        name = str(body["name"]).strip()
        if not name:
            raise HTTPException(status_code=400, detail="名称必填")
        if coll.find_one({"name": name, "_id": {"$ne": oid}, "deletedAt": None}):
            raise HTTPException(status_code=409, detail="名称已存在")
        updates["name"] = name
    if "skills" in body:
        skills = body["skills"]
        if not isinstance(skills, list) or not skills:
            raise HTTPException(status_code=400, detail="技能列表非空")
        if any(s not in AGENT_SKILLS for s in skills):
            raise HTTPException(status_code=400, detail="技能列表含非法项")
        updates["skills"] = skills
    if "apiConfig" in body:
        cfg = _norm_api_config(body["apiConfig"])
        plain_old = ""
        old = agent.get("apiConfig") or {}
        if old.get("apiKey"):
            plain_old = decrypt_secret(old["apiKey"])
        if cfg["apiKey"]:
            cfg["apiKey"] = encrypt_secret(cfg["apiKey"])
        else:
            cfg["apiKey"] = encrypt_secret(plain_old) if plain_old else ""
        updates["apiConfig"] = cfg
    if "modelConfigId" in body:
        updates["modelConfigId"] = _resolve_model_config(body["modelConfigId"], raise_missing=False)
    if "enabled" in body:
        updates["enabled"] = bool(body["enabled"])
    if updates:
        updates["updatedAt"] = _now()
        coll.update_one({"_id": oid}, {"$set": updates})
    updated = coll.find_one({"_id": oid})
    updated_model_config_id = updated.get("modelConfigId")
    return {"_id": str(oid), "name": updated.get("name"), "skills": updated.get("skills") or [],
            "enabled": bool(updated.get("enabled")),
            "modelConfigId": str(updated_model_config_id) if updated_model_config_id else None,
            "updatedAt": _iso_str(updated.get("updatedAt"))}


@router.delete("/admin/agents/{agent_id}")
def admin_delete_agent(agent_id: str, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(agent_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    coll = get_collection("agents")
    agent = coll.find_one({"_id": oid})
    if not agent or agent.get("deletedAt") is not None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    coll.update_one({"_id": oid}, {"$set": {"deletedAt": _now()}})
    return {"message": "已删除"}


# ---- AI 对话历史 ----

@router.get("/admin/ai-chat/history")
def admin_ai_chat_history(request: Request, agentId: str = "",
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    user = _admin(request, authorization, x_stb_service_token)
    if not _is_oid_str(agentId):
        raise HTTPException(status_code=400, detail="参数错误")
    history = get_collection("chathistories").find_one(
        {"user": user["_id"], "agent": ObjectId(agentId)})
    return {"messages": (history or {}).get("messages") or []}


@router.delete("/admin/ai-chat/history")
def admin_ai_chat_history_clear(request: Request, agentId: str = "",
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    user = _admin(request, authorization, x_stb_service_token)
    if not _is_oid_str(agentId):
        raise HTTPException(status_code=400, detail="参数错误")
    get_collection("chathistories").delete_many(
        {"user": user["_id"], "agent": ObjectId(agentId)})
    return {"ok": True}


# ---- 模型配置 model-configs ----

def _is_http_url(v) -> bool:
    try:
        from urllib.parse import urlparse
        p = urlparse(str(v or "").strip())
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def _model_config_safe(cfg: dict) -> dict:
    plain = decrypt_secret(cfg.get("apiKeyEnc") or "") if cfg.get("apiKeyEnc") else ""
    return {"_id": str(cfg.get("_id")), "name": cfg.get("name"), "endpoint": cfg.get("endpoint"),
            "protocol": cfg.get("protocol") or "openai", "modelId": cfg.get("modelId"),
            "apiKeyMasked": mask_secret(plain),
            "createdAt": _iso_str(cfg.get("createdAt")), "updatedAt": _iso_str(cfg.get("updatedAt"))}


@router.get("/admin/model-configs")
def admin_model_configs(request: Request, authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    matched = [d for d in get_collection("modelconfigs").find({}) if d.get("deletedAt") is None]
    matched.sort(key=lambda d: _to_ms(d.get("updatedAt")) or 0, reverse=True)
    return {"configs": [_model_config_safe(d) for d in matched], "total": len(matched)}


@router.post("/admin/model-configs", status_code=201)
def admin_create_model_config(body: dict, request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    name = str(body.get("name") or "").strip()
    endpoint = str(body.get("endpoint") or "").strip()
    model_id = str(body.get("modelId") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="名称必填")
    if not _is_http_url(endpoint):
        raise HTTPException(status_code=400, detail="接口地址格式错误")
    if not model_id:
        raise HTTPException(status_code=400, detail="模型 ID 必填")
    coll = get_collection("modelconfigs")
    if coll.find_one({"name": name, "deletedAt": None}):
        raise HTTPException(status_code=409, detail="名称已存在")
    protocol = "custom" if body.get("protocol") == "custom" else "openai"
    doc = {"name": name, "endpoint": endpoint, "protocol": protocol, "modelId": model_id,
           "apiKeyEnc": encrypt_secret(str(body.get("apiKey") or "")),
           "createdAt": _now(), "updatedAt": _now(), "deletedAt": None}
    res = coll.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _model_config_safe(doc)


@router.put("/admin/model-configs/{cfg_id}")
def admin_update_model_config(cfg_id: str, body: dict, request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(cfg_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    coll = get_collection("modelconfigs")
    cfg = coll.find_one({"_id": oid})
    if not cfg or cfg.get("deletedAt") is not None:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    body = body or {}
    updates = {}
    if "name" in body:
        name = str(body["name"]).strip()
        if not name:
            raise HTTPException(status_code=400, detail="名称必填")
        if coll.find_one({"name": name, "deletedAt": None, "_id": {"$ne": oid}}):
            raise HTTPException(status_code=409, detail="名称已存在")
        updates["name"] = name
    if "endpoint" in body:
        if not _is_http_url(body["endpoint"]):
            raise HTTPException(status_code=400, detail="接口地址格式错误")
        updates["endpoint"] = str(body["endpoint"]).strip()
    if "protocol" in body:
        updates["protocol"] = "custom" if body["protocol"] == "custom" else "openai"
    if "modelId" in body:
        mid = str(body["modelId"]).strip()
        if not mid:
            raise HTTPException(status_code=400, detail="模型 ID 必填")
        updates["modelId"] = mid
    api_key = body.get("apiKey")
    if api_key is not None and str(api_key).strip():
        updates["apiKeyEnc"] = encrypt_secret(str(api_key).strip())
    if updates:
        updates["updatedAt"] = _now()
        coll.update_one({"_id": oid}, {"$set": updates})
    return _model_config_safe(coll.find_one({"_id": oid}))


@router.delete("/admin/model-configs/{cfg_id}")
def admin_delete_model_config(cfg_id: str, request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(cfg_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    coll = get_collection("modelconfigs")
    cfg = coll.find_one({"_id": oid})
    if not cfg or cfg.get("deletedAt") is not None:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    coll.update_one({"_id": oid}, {"$set": {"deletedAt": _now()}})
    return {"message": "已删除"}


# ---- 链接库 link-entries ----

@router.get("/admin/link-entries")
def admin_link_entries(request: Request, page: int = 1, limit: int = 20,
                       status: str = "", q: str = "",
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(100, max(1, limit))
    coll = get_collection("linkentries")
    matched = list(coll.find({}))
    if status in ("unimported", "imported", "partial"):
        matched = [d for d in matched if d.get("status") == status]
    if q:
        needle = str(q).strip().lower()
        matched = [d for d in matched if needle in str(d.get("title") or "").lower()
                   or needle in str(d.get("url") or "").lower()]
    matched.sort(key=lambda d: _to_ms(d.get("createdAt")) or 0, reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]
    keys = ("url", "title", "sourceListUrl", "status", "importedAt", "importedCount",
            "failedCount", "createdAt")
    return {"entries": [{k: _recurse(d.get(k)) for k in keys if k in d} for d in paged],
            "total": total, "page": page, "limit": limit}


@router.delete("/admin/link-entries/{entry_id}")
def admin_delete_link_entry(entry_id: str, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(entry_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="条目不存在")
    coll = get_collection("linkentries")
    if not coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="条目不存在")
    coll.delete_one({"_id": oid})
    return {"success": True}


# ---- 定时收集 link-schedules ----

def _validate_schedule(body: dict, partial: bool = False):
    data = {}
    if "url" in body or not partial:
        try:
            from urllib.parse import urlparse
            u = urlparse(str(body.get("url") or "").strip())
            if u.scheme not in ("http", "https") or not u.netloc:
                return None, "请提供有效的列表页地址"
            data["url"] = u.geturl()
        except Exception:
            return None, "请提供有效的列表页地址"
    if "pageFrom" in body or "pageTo" in body or not partial:
        from_v = body.get("pageFrom", data.get("pageFrom", 1))
        to_v = body.get("pageTo", 1)
        try:
            fr, to = int(from_v), int(to_v)
        except (TypeError, ValueError):
            return None, "页码范围无效"
        if fr < 1 or to < fr:
            return None, "页码范围无效"
        if to - fr + 1 > 1000:
            return None, "单个收集任务最多 1000 页"
        data["pageFrom"], data["pageTo"] = fr, to
    if "pageUrlPattern" in body:
        p = str(body.get("pageUrlPattern") or "").strip()
        if p and "{page}" not in p:
            return None, "页码模板需包含 {page} 占位符"
        data["pageUrlPattern"] = p
    if "selector" in body:
        data["selector"] = str(body.get("selector") or "")[:200]
    if "intervalMinutes" in body or not partial:
        try:
            m = int(body.get("intervalMinutes", 1440))
        except (TypeError, ValueError):
            return None, "间隔需在 1 分钟到 1 年之间"
        if m < 1 or m > 525600:
            return None, "间隔需在 1 分钟到 1 年之间"
        data["intervalMinutes"] = m
    if "earlyStop" in body:
        data["earlyStop"] = bool(body.get("earlyStop"))
    if "enabled" in body:
        data["enabled"] = bool(body.get("enabled"))
    return data, None


@router.get("/admin/link-schedules")
def admin_link_schedules(request: Request, authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    matched = list(get_collection("linkschedules").find({}))
    matched.sort(key=lambda d: _to_ms(d.get("createdAt")) or 0, reverse=True)
    keys = ("url", "pageFrom", "pageTo", "pageUrlPattern", "selector", "intervalMinutes",
            "earlyStop", "enabled", "lastRunAt", "lastTaskId", "createdAt")
    return {"schedules": [{k: _recurse(d.get(k)) for k in keys if k in d} | {"_id": str(d.get("_id"))}
                          for d in matched]}


@router.post("/admin/link-schedules", status_code=201)
def admin_create_link_schedule(body: dict, request: Request,
                               authorization: str | None = Header(None),
                               x_stb_service_token: str | None = Header(None)):
    user = _admin(request, authorization, x_stb_service_token)
    data, err = _validate_schedule(body or {})
    if err:
        raise HTTPException(status_code=400, detail=err)
    doc = {**data, "createdBy": user["_id"], "createdAt": _now()}
    res = get_collection("linkschedules").insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"schedule": {k: _recurse(doc.get(k)) for k in doc if k not in ("createdBy",)}}


@router.patch("/admin/link-schedules/{schedule_id}")
def admin_update_link_schedule(schedule_id: str, body: dict, request: Request,
                               authorization: str | None = Header(None),
                               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(schedule_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="计划不存在")
    coll = get_collection("linkschedules")
    if not coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="计划不存在")
    data, err = _validate_schedule(body or {}, partial=True)
    if err:
        raise HTTPException(status_code=400, detail=err)
    if data:
        coll.update_one({"_id": oid}, {"$set": data})
    return {"schedule": coll.find_one({"_id": oid})}


@router.delete("/admin/link-schedules/{schedule_id}")
def admin_delete_link_schedule(schedule_id: str, request: Request,
                               authorization: str | None = Header(None),
                               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(schedule_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="计划不存在")
    coll = get_collection("linkschedules")
    if not coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="计划不存在")
    coll.delete_one({"_id": oid})
    return {"success": True}


# ---- 图片来源元数据 / Telegram 冷备（DB 直写）----

def _must_find_album_image(album_oid, image_oid, coll):
    doc = coll.find_one({"_id": image_oid})
    if not doc or doc.get("album") != album_oid:
        raise HTTPException(status_code=404, detail="图片不存在")
    return doc


@router.post("/admin/albums/{album_id}/images/{image_id}/source-meta")
def admin_set_source_meta(album_id: str, image_id: str, body: dict, request: Request,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    album_oid = _valid_oid(album_id)
    image_oid = _valid_oid(image_id)
    if album_oid is None or image_oid is None:
        raise HTTPException(status_code=400, detail="参数格式错误")
    body = body or {}
    updates = {}
    txt = lambda v, m: (str(v or "").strip()[:m]) or None
    if "sourcePageUrl" in body:
        updates["sourcePageUrl"] = txt(body["sourcePageUrl"], 2000)
    if "platform" in body:
        updates["platform"] = txt(body["platform"], 32)
    if "originUrl" in body:
        updates["originUrl"] = txt(body["originUrl"], 2000)
    if "sourceImageId" in body:
        updates["sourceImageId"] = txt(body["sourceImageId"], 128)
    if "sourceIndex" in body:
        idx = int(body["sourceIndex"])
        updates["sourceIndex"] = idx if idx >= 0 else None
    if "sourceImageCount" in body:
        count = int(body["sourceImageCount"])
        updates["sourceImageCount"] = count if count > 0 else None
    if not updates:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    coll = get_collection("images")
    _must_find_album_image(album_oid, image_oid, coll)
    coll.update_one({"_id": image_oid}, {"$set": updates})
    return {"ok": True, "imageId": str(image_oid),
            "source": {k: _recurse(coll.find_one({"_id": image_oid}).get(k))
                       for k in ("sourcePageUrl", "sourceIndex", "sourceImageId", "sourceImageCount")}}


@router.get("/admin/albums/{album_id}/images/{image_id}/telegram-original")
def admin_get_telegram_original(album_id: str, image_id: str, request: Request,
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    album_oid = _valid_oid(album_id)
    image_oid = _valid_oid(image_id)
    if album_oid is None or image_oid is None:
        raise HTTPException(status_code=400, detail="参数格式错误")
    coll = get_collection("images")
    doc = _must_find_album_image(album_oid, image_oid, coll)
    keys = ("_id", "platform", "originalUrl", "originUrl", "sourcePageUrl", "sourceIndex",
            "sourceImageId", "sourceImageCount", "telegramOriginalFileId",
            "telegramOriginalMessageId", "telegramOriginalChatId", "telegramOriginalSize",
            "telegramOriginalAt")
    return {"ok": True, "imageId": str(image_oid),
            "original": {k: _recurse(doc.get(k)) for k in keys if k in doc}}


@router.post("/admin/albums/{album_id}/images/{image_id}/telegram-original")
def admin_set_telegram_original(album_id: str, image_id: str, body: dict, request: Request,
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    album_oid = _valid_oid(album_id)
    image_oid = _valid_oid(image_id)
    if album_oid is None or image_oid is None:
        raise HTTPException(status_code=400, detail="参数格式错误")
    body = body or {}
    file_id = str(body.get("fileId") or "").strip()[:512]
    if not file_id:
        raise HTTPException(status_code=400, detail="缺少 fileId")
    coll = get_collection("images")
    _must_find_album_image(album_oid, image_oid, coll)
    try:
        size = max(0, int(body.get("size") or 0))
    except (TypeError, ValueError):
        size = 0
    coll.update_one({"_id": image_oid}, {"$set": {
        "telegramOriginalFileId": file_id,
        "telegramOriginalMessageId": (str(body.get("messageId") or "").strip()[:64]) or None,
        "telegramOriginalChatId": (str(body.get("chatId") or "").strip()[:64]) or None,
        "telegramOriginalSize": size,
        "telegramOriginalAt": _now(),
    }})
    doc = coll.find_one({"_id": image_oid})
    return {"ok": True, "imageId": str(image_oid),
            "archive": {k: _recurse(doc.get(k)) for k in
                        ("telegramOriginalFileId", "telegramOriginalMessageId", "telegramOriginalChatId",
                         "telegramOriginalSize", "telegramOriginalAt")}}


# ---- 外部依赖 / 未接入能力：统一 501 ----

_CHAT_MAX_IMAGES = 4
_CHAT_MAX_MESSAGES = 200
_NAV_RULES = [
    (r"系统配置|站点配置|后台设置|设置页", "/admin/config"),
    (r"模型配置|智能体|agent", "/admin/agents"),
    (r"AI对话|智能对话|ai.?chat", "/admin/ai-chat"),
    (r"相册管理|相册", "/admin/albums"),
    (r"图片管理|图片列表|图库", "/admin/images"),
    (r"日志|导入任务", "/admin/logs"),
    (r"用户管理|用户列表|用户", "/admin/users"),
    (r"数据看板|仪表盘|统计面板", "/admin/dashboard"),
    (r"邀请码", "/admin/invitecodes"),
    (r"存储组", "/admin/storagegroups"),
    (r"链接管理|链接", "/admin/links"),
]


def _chat_history_coll():
    return get_collection("chatlogs")


def _chat_history_append(user_id, agent_id, user_msg: str, assistant_content: str, tool: str = ""):
    coll = _chat_history_coll()
    doc = coll.find_one({"user": user_id, "agent": agent_id})
    now = _now()
    entry_user = {"role": "user", "content": user_msg, "tool": "", "createdAt": now}
    entry_assistant = {"role": "assistant", "content": assistant_content, "tool": tool, "createdAt": now}
    if not doc:
        coll.insert_one({"user": user_id, "agent": agent_id,
                         "messages": [entry_user, entry_assistant],
                         "createdAt": now, "updatedAt": now})
        return
    messages = list(doc.get("messages") or []) + [entry_user, entry_assistant]
    if len(messages) > _CHAT_MAX_MESSAGES:
        messages = messages[-_CHAT_MAX_MESSAGES:]
    coll.update_one({"_id": doc["_id"]}, {"$set": {"messages": messages, "updatedAt": now}})


def _agent_llm_cfg(agent: dict) -> dict:
    mc_oid = agent.get("modelConfigId")
    if mc_oid:
        mc = get_collection("modelconfigs").find_one({"_id": mc_oid})
        if not mc or mc.get("deletedAt") is not None:
            return {"error": "所选模型配置已失效，请重新选择"}
        return {"endpoint": _resolve_chat_url(str(mc.get("endpoint") or "")),
                "apiKey": decrypt_secret(mc.get("apiKeyEnc") or ""),
                "model": str(mc.get("modelId") or ""),
                "temperature": 0.7, "maxTokens": 1024}
    cfg = dict(agent.get("apiConfig") or {})
    endpoint = _resolve_chat_url(str(cfg.get("endpoint") or ""))
    api_key = decrypt_secret(cfg.get("apiKey") or "") if cfg.get("apiKey") else ""
    return {"endpoint": endpoint, "apiKey": api_key,
            "model": str(cfg.get("model") or ""),
            "temperature": float(cfg.get("temperature") or 0.7),
            "maxTokens": int(cfg.get("maxTokens") or 1024)}


@router.post("/admin/agents/{agent_id}/chat")
def admin_agent_chat(agent_id: str, body: dict, request: Request,
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    from fastapi.responses import StreamingResponse

    user = _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(agent_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    agent = get_collection("agents").find_one({"_id": oid})
    if not agent or agent.get("deletedAt") is not None:
        raise HTTPException(status_code=404, detail="智能体不存在")
    if not agent.get("enabled"):
        raise HTTPException(status_code=400, detail="智能体已禁用")
    body = body or {}
    user_msg = str(body.get("message") or "").strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="消息不能为空")
    context = body.get("context") if isinstance(body.get("context"), dict) else {}
    skills = agent.get("skills") or []

    def sse(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def run():
        events = []

        def send_thinking(text):
            events.append(sse({"type": "thinking", "content": text}))

        def send_tool(tool, args):
            events.append(sse({"type": "tool_call", "tool": tool, "args": args}))

        def send_result(text):
            events.append(sse({"type": "result", "content": text}))

        final_result = ""
        last_tool = ""

        cfg = _agent_llm_cfg(agent)
        if isinstance(cfg, dict) and cfg.get("error"):
            send_thinking("")
            send_result(cfg["error"])
        elif re.search(r"打开|进入|跳转|切换|导航", user_msg) and not re.search(r"https?://", user_msg):
            nav_path = None
            for pattern, path in _NAV_RULES:
                if re.search(pattern, user_msg):
                    nav_path = path
                    break
            if nav_path:
                send_thinking(f"导航到 {nav_path}…")
                send_tool("navigate", {"path": nav_path})
                events.append(sse({"type": "navigate", "path": nav_path}))
                send_result(f"已为你打开 {nav_path}。")
        elif skills and any(s in ("browser_navigate", "browser_extract", "browser_screenshot") for s in skills) \
                and re.search(r"打开|访问|浏览|截图|抓取|提取|正文|http", user_msg, re.I):
            send_result("浏览器抓取技能暂未接入 QTB，请在一代管理端使用。")
        elif "db_query" in skills and re.search(r"数据库|集合|多少|几张|有几个|统计|查询|count", user_msg, re.I):
            send_result("数据库查询技能暂未接入 QTB，请在一代管理端使用。")
        elif "notion_query" in skills and re.search(r"列出|查看|搜索|画廊|标签|notion", user_msg, re.I):
            send_result("Notion 查询技能暂未接入 QTB，请在一代管理端使用。")
        else:
            if not cfg.get("endpoint") or not cfg.get("apiKey"):
                send_result("该智能体未配置 LLM API（endpoint / apiKey 为空）。请在智能体设置中完善 API 配置，或引用模型配置。")
            else:
                send_thinking("调用 LLM 分析…")
                try:
                    resp = httpx.post(
                        cfg["endpoint"],
                        headers={"Content-Type": "application/json",
                                 "Authorization": f"Bearer {cfg['apiKey']}"},
                        json={"model": cfg["model"],
                              "temperature": cfg["temperature"],
                              "max_tokens": cfg["maxTokens"],
                              "messages": [
                                  {"role": "system",
                                   "content": f"你是图床管理端的 AI 助手，当前页面：{context.get('page') or 'unknown'}。技能：{', '.join(skills)}。回答保持简洁，用中文。"},
                                  {"role": "user", "content": user_msg}
                              ]},
                        timeout=60,
                    )
                    if resp.status_code >= 400:
                        send_result(f"LLM 请求失败（HTTP {resp.status_code}）：{resp.text[:200]}")
                    else:
                        data = resp.json()
                        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "(无响应)"
                        send_result(content)
                except Exception as exc:
                    send_result(f"LLM 调用异常：{exc}")
        send_thinking("")

        for event in events:
            try:
                payload = json.loads(event[len("data: "):].strip())
            except Exception:
                continue
            if payload.get("type") == "result":
                final_result = str(payload.get("content") or "")
            if payload.get("type") == "tool_call" and payload.get("tool") and payload.get("tool") != "model_config":
                last_tool = payload["tool"]
        if final_result:
            try:
                _chat_history_append(user["_id"], oid, user_msg, final_result, last_tool)
            except Exception:
                pass
        yield "".join(events)
        yield "data: [DONE]\n\n"

    return StreamingResponse(run(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "Connection": "keep-alive"})


@router.get("/admin/ai-chat/history")
def admin_ai_chat_history(request: Request, agentId: str = "",
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    user = _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(agentId)
    if oid is None:
        raise HTTPException(status_code=400, detail="参数错误")
    doc = _chat_history_coll().find_one({"user": user["_id"], "agent": oid})
    messages = []
    for m in (doc.get("messages") or []) if doc else []:
        messages.append({"role": m.get("role"), "content": m.get("content"),
                         "tool": m.get("tool") or "",
                         "createdAt": _iso_str(m.get("createdAt"))})
    return {"messages": messages}


@router.delete("/admin/ai-chat/history")
def admin_ai_chat_history_delete(request: Request, agentId: str = "",
                                 authorization: str | None = Header(None),
                                 x_stb_service_token: str | None = Header(None)):
    user = _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(agentId)
    if oid is None:
        raise HTTPException(status_code=400, detail="参数错误")
    _chat_history_coll().delete_one({"user": user["_id"], "agent": oid})
    return {"ok": True}


def _resolve_models_url(endpoint: str, protocol: str = "openai") -> str:
    base = str(endpoint or "").strip()
    base = re.sub(r"[?#].*$", "", base).rstrip("/")
    if protocol == "openai":
        base = re.sub(r"/chat/completions$", "", base)
        base = re.sub(r"/completions$", "", base)
        return f"{base}/models"
    idx = base.find("//")
    last = base.rfind("/")
    if last > idx + 2:
        base = base[:last]
    return f"{base}/models"


def _resolve_chat_url(endpoint: str) -> str:
    base = str(endpoint or "").strip()
    base = re.sub(r"[?#].*$", "", base).rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _parse_models_response(data) -> list | None:
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict) and isinstance(data.get("data"), list):
        items = data["data"]
    else:
        return None
    out = []
    for item in items:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            out.append(str(item.get("id") or item.get("name") or ""))
    return [m for m in out if m]


def _resolve_model_api_key(api_key, cfg_id) -> str:
    inline = str(api_key or "").strip()
    if inline:
        return inline
    oid = _valid_oid(cfg_id) if cfg_id else None
    if oid is not None:
        cfg = get_collection("modelconfigs").find_one({"_id": oid, "deletedAt": None})
        if cfg:
            return decrypt_secret(cfg.get("apiKeyEnc") or "")
    return ""


@router.post("/admin/model-configs/fetch-models")
def admin_fetch_models(body: dict, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    endpoint = str(body.get("endpoint") or "")
    protocol = str(body.get("protocol") or "openai")
    if not _is_http_url(endpoint):
        raise HTTPException(status_code=400, detail="接口地址格式错误")
    key = _resolve_model_api_key(body.get("apiKey"), body.get("id"))
    if not key:
        raise HTTPException(status_code=400, detail="请输入 API Key")
    url = _resolve_models_url(endpoint, protocol)
    try:
        resp = httpx.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=15)
    except httpx.TimeoutException:
        raise HTTPException(status_code=400, detail="请求超时")
    except Exception:
        raise HTTPException(status_code=400, detail="接口地址无法访问")
    if resp.status_code in (401, 403):
        raise HTTPException(status_code=400, detail="鉴权失败，请检查 API Key")
    if resp.status_code >= 400:
        raise HTTPException(status_code=400, detail=f"模型列表请求失败（HTTP {resp.status_code}）")
    try:
        data = resp.json()
    except Exception:
        data = None
    models = _parse_models_response(data)
    if not models:
        raise HTTPException(status_code=400, detail="模型列表格式无法识别")
    return {"models": models, "url": url}


@router.post("/admin/model-configs/test")
def admin_model_test(body: dict, request: Request,
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    endpoint = str(body.get("endpoint") or "")
    model_id = str(body.get("modelId") or "").strip()
    if not _is_http_url(endpoint):
        raise HTTPException(status_code=400, detail="接口地址格式错误")
    if not model_id:
        raise HTTPException(status_code=400, detail="模型 ID 必填")
    key = _resolve_model_api_key(body.get("apiKey"), body.get("id"))
    if not key:
        raise HTTPException(status_code=400, detail="请输入 API Key")
    url = _resolve_chat_url(endpoint)
    payload = {"model": model_id, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1}
    try:
        resp = httpx.post(url, json=payload,
                          headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                          timeout=20)
    except httpx.TimeoutException:
        raise HTTPException(status_code=400, detail="测试请求超时")
    except Exception:
        raise HTTPException(status_code=400, detail="网络不可达")
    if resp.status_code in (401, 403):
        raise HTTPException(status_code=400, detail="鉴权失败，请检查 API Key")
    if resp.status_code == 404:
        raise HTTPException(status_code=400, detail="接口不存在或模型不存在")
    try:
        data = resp.json()
    except Exception:
        data = None
    if resp.status_code >= 400:
        detail = ""
        if isinstance(data, dict):
            err = data.get("error")
            detail = (err.get("message") if isinstance(err, dict) else err) or data.get("message") or ""
        detail = str(detail)
        raise HTTPException(status_code=400, detail=f"测试失败（HTTP {resp.status_code}）{('：' + detail) if detail else ''}")
    return {"ok": True, "model": (data.get("model") if isinstance(data, dict) and data.get("model") else model_id)}


@router.get("/admin/notion/gallery")
def admin_notion_gallery(request: Request, page: int = 1, limit: int = 30, search: str = "",
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.notion import NotionError, get_notion_context, list_images

    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(50, max(1, limit))
    config = get_collection("configs").find_one() or {}
    ctx = get_notion_context(config)
    if not ctx.get("ready"):
        raise HTTPException(status_code=400, detail=ctx["error"])
    try:
        return list_images(ctx["token"], ctx["databaseId"], page=page, limit=limit, search=search)
    except NotionError as exc:
        raise HTTPException(status_code=exc.status or 500, detail=str(exc))


@router.post("/admin/smtp/test")
def admin_smtp_test(body: dict, request: Request,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    import smtplib
    from email.mime.text import MIMEText
    from email.utils import formataddr

    from backend.app.qtb.stb.db import get_collection as _gc

    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    smtp = body.get("smtp") or {}
    to_email = str(body.get("email") or "").strip()
    host = str(smtp.get("host") or "").strip()
    try:
        port = int(smtp.get("port"))
    except (TypeError, ValueError):
        port = 0
    from_addr = str(smtp.get("from") or "").strip()
    username = str(smtp.get("username") or "").strip()
    if not host:
        raise HTTPException(status_code=400, detail="请填写 SMTP 服务器地址")
    if not (1 <= port <= 65535):
        raise HTTPException(status_code=400, detail="请填写正确的 SMTP 端口（1-65535）")
    if not from_addr:
        raise HTTPException(status_code=400, detail="请填写发件人邮箱地址")
    if not username:
        raise HTTPException(status_code=400, detail="请填写 SMTP 用户名")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", to_email):
        raise HTTPException(status_code=400, detail="请填写正确的收件邮箱")
    from_name = str(smtp.get("fromName") or "")
    password = str(smtp.get("password") or "")
    secure = str(smtp.get("secure") or "none") == "ssl"
    conf = _gc("configs").find_one() or {}
    site = conf.get("site") or {}
    subject = f"【{site.get('title') or '图床'}】SMTP 配置测试邮件"
    html = (f"<p>这是一封 SMTP 配置测试邮件。</p>"
            f"<p>站点：{site.get('title') or ''}<br>时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>")
    msg = MIMEText(html, "html", "utf-8")
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name or "STB", from_addr))
    msg["To"] = to_email
    try:
        if secure:
            server = smtplib.SMTP_SSL(host, port, timeout=15)
        else:
            server = smtplib.SMTP(host, port, timeout=15)
            server.starttls()
        try:
            if username:
                server.login(username, password)
            server.sendmail(from_addr, [to_email], msg.as_string())
        finally:
            server.quit()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"测试邮件发送失败：{exc or '未知错误'}")
    return {"success": True}


def _zip_user_brief(user_id):
    if user_id is None:
        return None
    uo = get_collection("users").find_one({"_id": user_id})
    if not uo:
        return str(user_id)
    return {"_id": str(user_id), "username": uo.get("username"), "email": uo.get("email")}


@router.get("/admin/zip-imports")
def admin_zip_imports(request: Request, page: int = 1, limit: int = 20,
                      status: str | None = None,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(50, max(1, limit))
    query = {}
    if status in ("pending", "processing", "done", "failed"):
        query["status"] = status
    coll = get_collection("zipimportjobs")
    total = coll.count_documents(query)
    tasks = []
    for doc in coll.find(query).sort("createdAt", -1).skip((page - 1) * limit).limit(limit):
        item = {k: doc.get(k) for k in
                ("token", "fileName", "status", "total", "processed", "counts",
                 "failureReason", "tourist", "email", "ip", "createdAt", "updatedAt")}
        item["_id"] = str(doc["_id"])
        item["user"] = _zip_user_brief(doc.get("user"))
        tasks.append(item)
    return {"tasks": tasks, "total": total, "page": page, "limit": limit}


@router.get("/admin/zip-imports/{token}")
def admin_zip_import_detail(token: str, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    doc = get_collection("zipimportjobs").find_one({"token": token})
    if not doc:
        raise HTTPException(status_code=404, detail="导入任务不存在")
    out = {k: doc.get(k) for k in
           ("token", "fileName", "status", "total", "processed", "counts", "errors", "logs",
            "failureReason", "albumId", "tourist", "email", "ip", "createdAt", "updatedAt")}
    out["_id"] = str(doc["_id"])
    out["user"] = _zip_user_brief(doc.get("user"))
    return out


def _import_tasks_coll():
    return get_collection("importtasks")


def _import_task_public(doc: dict, with_results: bool = True) -> dict:
    out = {"_id": str(doc["_id"]), "name": doc.get("name"), "type": doc.get("type"),
           "meta": doc.get("meta") or {}, "status": doc.get("status"),
           "progress": doc.get("progress") or {},
           "createdAt": _iso_str(doc.get("createdAt")), "updatedAt": _iso_str(doc.get("updatedAt"))}
    if with_results:
        out["results"] = doc.get("results") or []
    return out


def _import_task_http(base: str, token: str, path: str, body: dict) -> dict:
    resp = httpx.post(f"{base}{path}", json=body,
                      headers={"Content-Type": "application/json",
                               "Authorization": f"Bearer {token}"},
                      timeout=120)
    try:
        data = resp.json()
    except Exception:
        data = {}
    if resp.status_code >= 400:
        raise RuntimeError(data.get("detail") or data.get("error") or f"HTTP {resp.status_code}")
    return data


def _run_import_task(task_id: ObjectId) -> None:
    import threading

    from backend.app.qtb.stb.auth import sign_access_token

    coll = _import_tasks_coll()
    task = coll.find_one({"_id": task_id})
    if not task:
        return
    coll.update_one({"_id": task_id}, {"$set": {"status": "running", "updatedAt": _now()}})
    try:
        creator = None
        if task.get("createdBy"):
            creator = get_collection("users").find_one({"_id": task["createdBy"]})
        creator = creator or get_collection("users").find_one({"role": "admin"})
        if not creator:
            raise RuntimeError("未找到执行用户")
        token = sign_access_token({"userId": str(creator["_id"]), "role": creator.get("role")})
        base = "http://127.0.0.1:8000"

        for index, link in enumerate(task.get("links") or []):
            fresh = coll.find_one({"_id": task_id}, {"status": 1})
            if not fresh or fresh.get("status") == "cancelled":
                return
            results = list(task.get("results") or [])
            result = results[index] if index < len(results) else {"link": link, "status": "pending"}
            if result.get("status") in ("success", "skipped"):
                continue
            try:
                result["status"] = "parsing"
                coll.update_one({"_id": task_id}, {"$set": {f"results.{index}.status": "parsing", "updatedAt": _now()}})
                parsed = _import_task_http(base, token, "/api/stb/parse/", {"url": link})
                result["status"] = "parsed"
                coll.update_one({"_id": task_id}, {"$set": {f"results.{index}.status": "parsed", "updatedAt": _now()}})

                items = []
                for img_index in range(min(len(parsed.get("images") or []), 10)):
                    items.append({"type": "image", "index": img_index})
                if parsed.get("videoUrl"):
                    items.append({"type": "video", "index": 0})
                if not items:
                    raise RuntimeError("解析无有效媒体")

                result["status"] = "storing"
                coll.update_one({"_id": task_id}, {"$set": {f"results.{index}.status": "storing", "updatedAt": _now()}})
                stored = _import_task_http(base, token, "/api/stb/parse/store",
                                           {"url": link, "items": items, "isPublic": "true"})
                first_ok = (stored.get("succeeded") or [{}])[0]
                result["status"] = "success"
                result["imageId"] = first_ok.get("_id") if isinstance(first_ok, dict) else None
            except Exception as exc:
                result["status"] = "failed"
                result["error"] = str(exc) or "导入失败"
            coll.update_one({"_id": task_id}, {"$set": {f"results.{index}": result, "updatedAt": _now()}})

            doc = coll.find_one({"_id": task_id}, {"results": 1})
            all_results = doc.get("results") or []
            progress = {
                "total": len(task.get("links") or []),
                "processed": len([r for r in all_results if r.get("status") in ("success", "failed", "skipped")]),
                "succeeded": len([r for r in all_results if r.get("status") == "success"]),
                "failed": len([r for r in all_results if r.get("status") == "failed"]),
            }
            coll.update_one({"_id": task_id}, {"$set": {"progress": progress, "updatedAt": _now()}})

        fresh = coll.find_one({"_id": task_id}, {"status": 1})
        if fresh and fresh.get("status") != "cancelled":
            doc = coll.find_one({"_id": task_id}, {"progress": 1})
            failed = (doc.get("progress") or {}).get("failed") or 0
            coll.update_one({"_id": task_id},
                            {"$set": {"status": "completed" if failed == 0 else "failed", "updatedAt": _now()}})
    except Exception:
        coll.update_one({"_id": task_id}, {"$set": {"status": "failed", "updatedAt": _now()}})


@router.get("/admin/import-batch")
def admin_import_batch_list(request: Request, page: int = 1, limit: int = 20,
                            type: str | None = None,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    page = max(1, page)
    limit = min(50, max(1, limit))
    query = {"deletedAt": None}
    if type in ("link", "web", "collect", "cloud"):
        query["type"] = type
    coll = _import_tasks_coll()
    total = coll.count_documents(query)
    tasks = []
    for doc in coll.find(query).sort("createdAt", -1).skip((page - 1) * limit).limit(limit):
        item = _import_task_public(doc, with_results=False)
        item["name"] = doc.get("name")
        tasks.append(item)
    return {"tasks": tasks, "total": total, "page": page, "limit": limit}


@router.post("/admin/import-batch", status_code=201)
def admin_import_batch_create(body: dict, request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    import threading

    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    links = body.get("links")
    if not isinstance(links, list) or not links:
        raise HTTPException(status_code=400, detail="请至少输入一个链接")
    if len(links) > 200:
        raise HTTPException(status_code=400, detail="单次最多 200 个链接")
    links = [str(link or "").strip() for link in links if str(link or "").strip()]
    now = _now()
    doc = {
        "name": str(body.get("name") or "导入任务")[:64],
        "type": "link",
        "createdBy": _admin(request, authorization, x_stb_service_token)["_id"],
        "links": links,
        "deletedAt": None,
        "status": "pending",
        "progress": {"total": len(links), "processed": 0, "succeeded": 0, "failed": 0},
        "results": [{"link": link, "status": "pending"} for link in links],
        "meta": {},
        "createdAt": now,
        "updatedAt": now,
    }
    res = _import_tasks_coll().insert_one(doc)
    threading.Thread(target=_run_import_task, args=(res.inserted_id,), daemon=True).start()
    return {"taskId": str(res.inserted_id), "status": "pending"}


@router.get("/admin/import-batch/{task_id}")
def admin_import_batch_detail(task_id: str, request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(task_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    doc = _import_tasks_coll().find_one({"_id": oid, "deletedAt": None})
    if not doc:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _import_task_public(doc)


@router.post("/admin/import-batch/{task_id}/cancel")
def admin_import_batch_cancel(task_id: str, request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(task_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    coll = _import_tasks_coll()
    doc = coll.find_one({"_id": oid, "deletedAt": None})
    if not doc:
        raise HTTPException(status_code=404, detail="任务不存在")
    if doc.get("status") in ("pending", "waiting_cloud", "running"):
        coll.update_one({"_id": oid}, {"$set": {"status": "cancelled", "updatedAt": _now()}})
        return {"message": "已取消"}
    return {"message": "无需取消"}


@router.post("/admin/link-schedules/{schedule_id}/run")
def admin_link_schedule_run(schedule_id: str, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.webcollect import start_collect_task

    user = _admin(request, authorization, x_stb_service_token)
    oid = _valid_oid(schedule_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="计划不存在")
    coll = get_collection("linkschedules")
    schedule = coll.find_one({"_id": oid})
    if not schedule:
        raise HTTPException(status_code=404, detail="计划不存在")
    last_task_id = schedule.get("lastTaskId")
    if last_task_id:
        last_oid = _valid_oid(str(last_task_id))
        if last_oid is not None:
            last = get_collection("importtasks").find_one({"_id": last_oid}, {"status": 1})
            if last and last.get("status") in ("pending", "running"):
                raise HTTPException(status_code=400, detail="上一次收集任务尚未结束")
    list_url = str(schedule.get("url") or "")
    try:
        host = urlparse(list_url).hostname or "task"
    except Exception:
        host = "task"
    result = start_collect_task(
        list_url=list_url,
        page_from=int(schedule.get("pageFrom") or 1),
        page_to=int(schedule.get("pageTo") or 1),
        page_url_pattern=str(schedule.get("pageUrlPattern") or ""),
        selector=str(schedule.get("selector") or ""),
        early_stop=bool(schedule.get("earlyStop", True)),
        created_by=user["_id"],
        name=f"手动运行：{host}".strip()[:64],
        extra_meta={"scheduleId": schedule_id},
    )
    coll.update_one({"_id": oid},
                    {"$set": {"lastRunAt": _now(), "lastTaskId": result["taskId"], "updatedAt": _now()}})
    return {"taskId": result["taskId"]}


_REFRESH_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
_DIRECT_MEDIA_EXT_RE = re.compile(r"\.(jpe?g|png|gif|webp|bmp|avif|mp4|mov|webm|m4v|mkv)(\?|#|$)", re.I)


def _canonical_media_url(value) -> str:
    raw = str(value or "").strip()
    try:
        from urllib.parse import urlparse, unquote
        parsed = urlparse(raw)
        return f"{parsed.hostname.lower() if parsed.hostname else ''}{unquote(parsed.path)}"
    except Exception:
        return raw


def _collect_file_hosts(config) -> set:
    hosts = set()
    site_url = (config.get("site") or {}).get("url")
    if site_url:
        try:
            from urllib.parse import urlparse
            hosts.add(urlparse(site_url).hostname.lower())
        except Exception:
            pass
    storage = config.get("storage") or {}
    for key in ("r2", "oss", "cos", "s3", "qiniu", "upyun", "webdav", "sftp", "ftp"):
        bucket = storage.get(key) or {}
        d = bucket.get("domain") or bucket.get("publicUrl") or bucket.get("endpoint")
        if isinstance(d, str) and "." in d:
            try:
                from urllib.parse import urlparse
                hosts.add(urlparse(d if "://" in d else f"https://{d}").hostname.lower())
            except Exception:
                pass
    return hosts


def _is_direct_media_url(value, file_hosts) -> bool:
    raw = str(value or "").strip()
    if not re.match(r"^https?://", raw, re.I):
        return False
    try:
        from urllib.parse import urlparse
        parsed = urlparse(raw)
    except Exception:
        return False
    if _DIRECT_MEDIA_EXT_RE.search(parsed.path or ""):
        return True
    host = (parsed.hostname or "").lower()
    return host in file_hosts or any(host.endswith(f".{h}") for h in file_hosts if h)


def _media_reachable(url: str, referer: str | None) -> bool:
    headers = {"User-Agent": _REFRESH_UA, "Range": "bytes=0-1023"}
    if referer:
        headers["Referer"] = referer
    try:
        resp = httpx.get(url, headers=headers, timeout=15, follow_redirects=True)
    except Exception:
        return False
    if resp.status_code >= 400:
        return False
    ctype = (resp.headers.get("content-type") or "").lower()
    return ctype.startswith("image/") or ctype.startswith("video/") or ctype == "application/octet-stream"


@router.post("/admin/albums/{album_id}/images/{image_id}/refresh-source")
def admin_refresh_source(album_id: str, image_id: str, request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.routers.parse import _get_parse_base, _parse_share_url

    user = _admin(request, authorization, x_stb_service_token)
    if not re.match(r"^[0-9a-f]{24}$", album_id) or not re.match(r"^[0-9a-f]{24}$", image_id):
        raise HTTPException(status_code=400, detail="参数格式错误")
    image = get_collection("images").find_one({"_id": ObjectId(image_id), "album": ObjectId(album_id)})
    if not image:
        raise HTTPException(status_code=404, detail="图片不存在")

    config, base = _get_parse_base()
    file_hosts = _collect_file_hosts(config)
    page_url = str(image.get("sourcePageUrl") or "").strip()
    origin_url = str(image.get("originUrl") or "").strip()
    page_is_media = _is_direct_media_url(page_url, file_hosts)
    origin_is_media = _is_direct_media_url(origin_url, file_hosts)
    page_usable = bool(re.match(r"^https?://", page_url, re.I)) and not page_is_media
    origin_is_share = bool(re.match(r"^https?://", origin_url, re.I)) and not origin_is_media

    parse_url = page_url if page_usable else (origin_url if origin_is_share else "")
    if parse_url:
        parse_cfg = config.get("parse") or {}
        has_rules = any(r and r.get("enabled") is not False for r in (parse_cfg.get("rules") or []))
        if not base and not has_rules:
            raise HTTPException(status_code=501, detail="解析服务未配置")
        result = _parse_share_url(parse_url, config, base)
        candidates = []
        for index, url in enumerate(result.get("images") or []):
            candidates.append({"url": url, "origin": (result.get("origins") or [url] * (index + 1))[index]})
        if result.get("videoUrl"):
            candidates.append({"url": result["videoUrl"], "origin": result["videoUrl"]})
        if not candidates:
            raise HTTPException(status_code=404, detail="来源链接未解析到可用的图片或视频")
        wanted = _canonical_media_url(origin_url or image.get("url"))
        matched = None
        for item in candidates:
            if _canonical_media_url(item["origin"]) == wanted or _canonical_media_url(item["url"]) == wanted:
                matched = item
                break
        if matched is None and len(candidates) == 1:
            matched = candidates[0]
        if matched is None:
            raise HTTPException(status_code=404, detail="来源链接已找不到这张图片")
        if not _media_reachable(matched["url"], parse_url):
            raise HTTPException(status_code=502, detail="新地址仍无法访问，请稍后重试或删除")
        get_collection("images").update_one(
            {"_id": image["_id"]},
            {"$set": {"url": matched["url"], "thumb": matched["url"],
                      "originUrl": matched["origin"] or matched["url"],
                      "broken": False, "brokenAt": None, "brokenReason": None,
                      "updatedAt": _now()}}
        )
        return {"ok": True, "imageId": image_id, "url": matched["url"], "sourcePageUrl": parse_url}

    probe_list = []
    seen = set()
    for raw in (image.get("url"), image.get("thumb"), origin_url, image.get("r2Url"),
                image.get("originalUrl"), image.get("telegramUrl"), image.get("filePath")):
        candidate = str(raw or "").strip()
        if not re.match(r"^https?://", candidate, re.I):
            continue
        key = _canonical_media_url(candidate)
        if key in seen:
            continue
        seen.add(key)
        probe_list.append(candidate)
    if not probe_list:
        raise HTTPException(status_code=400, detail="该图片没有可重新拉取的来源页面，只能删除")

    referer = page_url if page_url and page_usable else None
    healthy = None
    for candidate in probe_list:
        if _media_reachable(candidate, referer):
            healthy = candidate
            break
    if healthy is None:
        raise HTTPException(status_code=404, detail="该图片没有可重新拉取的来源页面，媒体文件已失效，只能删除")

    prev_url = str(image.get("url") or "")
    updates = {"url": healthy, "broken": False, "brokenAt": None, "brokenReason": None, "updatedAt": _now()}
    thumb = str(image.get("thumb") or "")
    if not thumb or thumb == prev_url or thumb == healthy:
        updates["thumb"] = healthy
    elif not _media_reachable(thumb, referer):
        updates["thumb"] = healthy
    get_collection("images").update_one({"_id": image["_id"]}, {"$set": updates})
    return {"ok": True, "imageId": image_id, "url": healthy,
            "sourcePageUrl": page_url or healthy,
            "restoredFrom": "primary" if healthy == prev_url else "mirror"}


def _sq_admin_session(db):
    from backend.app.models import User

    row = db.query(User).filter(User.role == "admin").order_by(User.id).first()
    if row is None:
        raise HTTPException(status_code=502, detail="SQ 服务无管理员账号")
    return {"uid": row.id, "app_admin": True}


def _mini_channels_ctx():
    from backend.app.core.deps import get_db
    from backend.app.services.wechat import mini as mini_service

    db = next(get_db())
    try:
        yield mini_service, db, _sq_admin_session(db)
    finally:
        db.close()


@router.get("/admin/mini-channels")
def admin_mini_channels(request: Request, authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    for mini_service, db, session in _mini_channels_ctx():
        try:
            return mini_service.admin_sq_qrcodes(db, session)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc) or "获取小程序渠道码失败")


@router.post("/admin/mini-channels")
def admin_mini_channels_create(body: dict, request: Request,
                               authorization: str | None = Header(None),
                               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    for mini_service, db, session in _mini_channels_ctx():
        try:
            return mini_service.admin_sq_create_qrcode(
                db, session,
                name=str(body.get("name") or "")[:64],
                channel=str(body.get("channel") or "")[:64],
                account_id=(int(body["account_id"]) if body.get("account_id") else None),
                binding_id=(int(body["binding_id"]) if body.get("binding_id") else None),
                qr_url=str(body.get("qr_url") or "")[:2048],
                code_type=str(body.get("code_type") or "auto")[:16],
                page=str(body.get("page") or "")[:128],
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc) or "创建小程序渠道码失败")


@router.put("/admin/mini-channels/{channel_id}")
def admin_mini_channels_update(channel_id: str, body: dict, request: Request,
                               authorization: str | None = Header(None),
                               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    try:
        qid = int(channel_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="渠道码 ID 格式错误")
    for mini_service, db, session in _mini_channels_ctx():
        try:
            return mini_service.admin_sq_update_qrcode(
                db, session, qrcode_id=qid,
                name=(str(body["name"])[:64] if "name" in body else None),
                enabled=(bool(body["enabled"]) if "enabled" in body else None),
                qr_url=(str(body["qr_url"])[:2048] if "qr_url" in body else None),
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc) or "更新小程序渠道码失败")
