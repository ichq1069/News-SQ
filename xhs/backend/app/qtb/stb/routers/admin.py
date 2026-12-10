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