"""移植 server/src/routes/logs.js —— 管理端上传日志查询与统计。

- POST   /api/admin/logs           日志列表（日期/IP/用户名过滤 + 分页）
- POST   /api/admin/logs/stats     统计（按天、IP、用户）
- DELETE /api/admin/logs/{id}      删除单条
- DELETE /api/admin/logs           清空全部

仅 admin 可访问。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.db import get_collection

router = APIRouter()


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
    out = dict(doc)
    for k, v in list(out.items()):
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
    return out


def _parse_date(value) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _date_in_range(dt, start, end):
    if not isinstance(dt, datetime):
        return False
    if start and dt < start:
        return False
    if end and dt > end:
        return False
    return True


@router.post("/admin/logs")
def list_logs(request: Request, payload: dict | None = None,
              authorization: str | None = Header(None),
              x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    payload = payload or {}
    try:
        page = int(payload.get("page") or 1)
    except (TypeError, ValueError):
        page = 1
    try:
        limit = int(payload.get("limit") or 1)
    except (TypeError, ValueError):
        limit = 1
    start = _parse_date(payload.get("startDate"))
    end = _parse_date(payload.get("endDate"))
    ip_pat = payload.get("ip")
    username = payload.get("username")

    user_ids = None
    if username:
        rx = re.compile(re.escape(username), re.I)
        user_ids = {u["_id"] for u in get_collection("users").find({})
                    if rx.search(str(u.get("username") or ""))}

    logs_coll = get_collection("uploadlogs")
    users_coll = get_collection("users")
    matched = []
    for log in logs_coll.find({}):
        if not _date_in_range(log.get("createdAt"), start, end):
            continue
        if ip_pat and not re.search(re.escape(ip_pat), str(log.get("ip") or ""), re.I):
            continue
        if user_ids is not None and log.get("user") not in user_ids:
            continue
        matched.append(log)

    matched.sort(key=lambda d: d.get("createdAt") or datetime.min.replace(tzinfo=None), reverse=True)
    total = len(matched)
    paged = matched[(page - 1) * limit:(page - 1) * limit + limit]

    images_coll = get_collection("images")
    out = []
    for log in paged:
        item = _obj(log)
        u = log.get("user")
        uo = users_coll.find_one({"_id": u}) if u is not None else None
        item["user"] = {"_id": str(u), "username": uo.get("username")} if uo else (str(u) if u is not None else None)
        img = log.get("image")
        item["image"] = _obj(images_coll.find_one({"_id": img})) if img is not None else None
        out.append(item)
    return {"logs": out, "total": total, "page": page, "limit": limit}


@router.post("/admin/logs/stats")
def logs_stats(request: Request, payload: dict | None = None,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    payload = payload or {}
    start = _parse_date(payload.get("startDate"))
    end = _parse_date(payload.get("endDate"))

    logs = [l for l in get_collection("uploadlogs").find({})
            if _date_in_range(l.get("createdAt"), start, end)]

    daily = {}
    ip_counts = {}
    user_counts = {}
    user_sizes = {}
    for log in logs:
        dt = log.get("createdAt")
        if isinstance(dt, datetime):
            key = (dt.year, dt.month, dt.day)
            entry = daily.setdefault(key, {"count": 0, "totalSize": 0})
            entry["count"] += 1
            try:
                entry["totalSize"] += int(log.get("size") or 0)
            except (TypeError, ValueError):
                pass
        ip = log.get("ip") or ""
        ip_counts[ip] = ip_counts.get(ip, 0) + 1
        uid = log.get("user")
        uk = str(uid) if uid is not None else "None"
        user_counts[uk] = user_counts.get(uk, 0) + 1
        try:
            user_sizes[uk] = user_sizes.get(uk, 0) + int(log.get("size") or 0)
        except (TypeError, ValueError):
            user_sizes[uk] = user_sizes.get(uk, 0)

    daily_stats = []
    for (y, m, d) in sorted(daily):
        entry = daily[(y, m, d)]
        daily_stats.append({"_id": {"year": y, "month": m, "day": d},
                            "count": entry["count"], "totalSize": entry["totalSize"]})

    ip_stats = [{"_id": ip, "count": c}
                for ip, c in sorted(ip_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]]

    users_coll = get_collection("users")
    user_stats = []
    for uk, c in sorted(user_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]:
        username = None
        if uk != "None":
            try:
                uo = users_coll.find_one({"_id": ObjectId(uk)})
                username = uo.get("username") if uo else None
            except Exception:
                username = None
        user_stats.append({"_id": None if uk == "None" else uk,
                           "username": username, "count": c,
                           "totalSize": user_sizes.get(uk, 0)})

    return {"dailyStats": daily_stats, "ipStats": ip_stats, "userStats": user_stats}


@router.delete("/admin/logs/{log_id}")
def delete_log(log_id: str, request: Request,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(log_id))
    except Exception:
        raise HTTPException(status_code=404, detail="日志不存在")
    coll = get_collection("uploadlogs")
    if not coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="日志不存在")
    coll.delete_one({"_id": oid})
    return {"message": "日志删除成功"}


@router.delete("/admin/logs")
def clear_logs(request: Request,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    get_collection("uploadlogs").delete_many({})
    return {"message": "所有日志已清空"}
