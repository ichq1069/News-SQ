"""移植 server/src/routes/unified.js —— 管理端统一统计。

- GET  /api/admin/unified/stats?days=7|30
- POST /api/admin/unified/album-views  { linkIds: number[] }
- POST /api/admin/unified/albums       { albumIds: string[] }

仅 admin 可访问。统计用 Python 侧聚合，避免依赖 Mongo 聚合阶段的可移植性。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.shanghai_time import (SHANGHAI_TZ, day_key_of,
                                               shanghai_day_range)

router = APIRouter()

MAX_BATCH_SIZE = 200


def _admin(request: Request, authorization, service_token) -> dict:
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权限")
    return user


def parse_days(raw) -> Optional[int]:
    if raw is None or raw == "":
        return 7
    try:
        days = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return days if days in (7, 30) else None


def normalize_positive_int_ids(raw, limit=MAX_BATCH_SIZE):
    if not isinstance(raw, list):
        return False, "linkIds 必须是数组"
    if len(raw) > limit:
        return False, f"linkIds 单次最多 {limit} 个"
    for v in raw:
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
            return False, "linkIds 元素必须是正整数"
    return True, list(raw)


def normalize_album_ids(raw, limit=MAX_BATCH_SIZE):
    if not isinstance(raw, list):
        return False, "albumIds 必须是数组"
    if len(raw) > limit:
        return False, f"albumIds 单次最多 {limit} 个"
    for v in raw:
        if not isinstance(v, str) or not v.strip():
            return False, "albumIds 元素必须是非空字符串"
    return True, [v.strip() for v in raw]


def filter_valid_object_ids(ids):
    out = []
    for i in ids:
        try:
            out.append(ObjectId(str(i)))
        except Exception:
            continue
    return out


def build_daily_series(keys, rows):
    counts = {}
    for row in rows:
        day = str(row.get("day") or "")
        if not day:
            continue
        counts[day] = counts.get(day, 0) + (row.get("images") or 0)
    return [{"day": k, "images": counts.get(k, 0)} for k in keys]


def summarize_album_views(rows):
    grouped = {}
    for row in rows:
        try:
            link_id = int(row.get("linkId"))
        except (TypeError, ValueError):
            continue
        if link_id <= 0:
            continue
        item = grouped.setdefault(link_id, {"linkId": link_id, "count": 0,
                                            "dayKeys": set(), "firstAt": None, "lastAt": None})
        item["count"] += int(row.get("count") or 0)
        if row.get("dateKey"):
            item["dayKeys"].add(str(row["dateKey"]))
        fa = row.get("firstAt")
        la = row.get("lastAt")
        if isinstance(fa, datetime) and (item["firstAt"] is None or fa < item["firstAt"]):
            item["firstAt"] = fa
        if isinstance(la, datetime) and (item["lastAt"] is None or la > item["lastAt"]):
            item["lastAt"] = la
    out = []
    for link_id in sorted(grouped):
        item = grouped[link_id]
        fa, la = item["firstAt"], item["lastAt"]
        if fa and la and fa > la:
            fa, la = la, fa
        out.append({
            "linkId": link_id,
            "count": item["count"],
            "days": len(item["dayKeys"]),
            "dateKeys": sorted(item["dayKeys"]),
            "firstAt": fa.isoformat() if fa else None,
            "lastAt": la.isoformat() if la else None,
        })
    return out


def map_album_stats(albums, count_rows):
    counts = {}
    for row in count_rows:
        aid = row.get("albumId")
        if aid is None:
            continue
        counts[str(aid)] = counts.get(str(aid), 0) + (row.get("imageCount") or 0)
    return [{
        "albumId": str(a.get("_id")),
        "viewCount": int(a.get("viewCount") or 0),
        "followerCount": int(a.get("followerCount") or 0),
        "imageCount": counts.get(str(a.get("_id")), 0),
    } for a in albums]


@router.get("/admin/unified/stats")
def unified_stats(request: Request, days: str | None = None,
                  authorization: str | None = Header(None),
                  x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    d = parse_days(days)
    if d is None:
        raise HTTPException(status_code=400, detail="days 仅支持 7 或 30")
    rng = shanghai_day_range(d)
    start, end = rng["start"], rng["end"]

    images_coll = get_collection("images")
    albums = get_collection("albums").count_documents({})
    total_images = images_coll.count_documents({})

    storage_bytes = 0
    uploads = 0
    daily_rows = []
    for img in images_coll.find({}):
        try:
            storage_bytes += int(img.get("size") or 0)
        except (TypeError, ValueError):
            pass
        dt = img.get("date")
        if isinstance(dt, datetime):
            if dt.tzinfo is None:
                dt_cmp = dt.replace(tzinfo=end.tzinfo)
            else:
                dt_cmp = dt
            if start <= dt_cmp < end:
                uploads += 1
                daily_rows.append({"day": day_key_of(dt_cmp), "images": 1})

    return {
        "albums": albums,
        "images": total_images,
        "storageBytes": storage_bytes,
        "uploads": uploads,
        "daily": build_daily_series(rng["keys"], daily_rows),
        "timezone": SHANGHAI_TZ,
    }


@router.post("/admin/unified/album-views")
def album_views(request: Request, payload: dict | None = None,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    payload = payload or {}
    ok, val = normalize_positive_int_ids(payload.get("linkIds"))
    if not ok:
        raise HTTPException(status_code=400, detail=val)
    if not val:
        return {"items": []}
    wanted = set(val)
    rows = []
    for view in get_collection("albumlinkviews").find({}):
        if view.get("linkId") in wanted:
            rows.append({
                "linkId": view.get("linkId"),
                "dateKey": view.get("dateKey"),
                "count": view.get("count") or 0,
                "firstAt": view.get("firstAt"),
                "lastAt": view.get("lastAt"),
            })
    return {"items": summarize_album_views(rows)}


@router.post("/admin/unified/albums")
def unified_albums(request: Request, payload: dict | None = None,
                   authorization: str | None = Header(None),
                   x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    payload = payload or {}
    ok, val = normalize_album_ids(payload.get("albumIds"))
    if not ok:
        raise HTTPException(status_code=400, detail=val)
    object_ids = filter_valid_object_ids(val)
    if not object_ids:
        return {"items": []}
    id_set = {oid for oid in object_ids}
    albums_coll = get_collection("albums")
    albums = []
    for oid in object_ids:
        a = albums_coll.find_one({"_id": oid})
        if a:
            albums.append(a)
    count_rows = []
    for img in get_collection("images").find({}):
        alb = img.get("album")
        if alb is not None and alb in id_set:
            count_rows.append({"albumId": alb, "imageCount": 1})
    return {"items": map_album_stats(albums, count_rows)}
