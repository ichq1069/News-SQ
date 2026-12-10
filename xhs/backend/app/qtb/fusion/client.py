"""进程内 STB service 调用封装（P2.1 / design 3.client）。

把原「SQ → STB HTTP」四处直连（``stb_admin`` / ``stb_intermediate`` /
``crawl._push_notes_to_stb`` / ``unified/stb``）收敛到这里的进程内函数：
直接复用 STB 路由已实现的核心逻辑，读写同一 Mongo 集合，结果与 HTTP 推送同构。

``use_http=True`` 时回退到原 HTTP 调用，便于建设期对照与灰度。
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.routers import parse as parse_router
from backend.app.qtb.stb.routers.unified import (
    build_daily_series,
    filter_valid_object_ids,
    map_album_stats,
    summarize_album_views,
)
from backend.app.qtb.stb.shanghai_time import SHANGHAI_TZ, day_key_of, shanghai_day_range

_CHUNK_SIZE = 200


def _stb_base() -> str:
    return (os.getenv("STB_BASE_URL") or "").strip().rstrip("/")


def _chunks(values: Iterable[Any], size: int = _CHUNK_SIZE):
    chunk: list[Any] = []
    for value in values:
        chunk.append(value)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def _to_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


# ---- 推送（POST /api/parse/xhs-import/receive） ----

def push_notes(
    notes: list[dict[str, Any]],
    *,
    album_name: str = "",
    album_id: str = "",
    user_id: str = "",
    ip: str = "",
    use_http: bool = False,
    secret: Optional[str] = None,
) -> dict[str, Any]:
    """把规范化笔记推送到 STB（进程内默认，可选 HTTP 对照）。"""
    if use_http:
        return _http_push_notes(
            notes, album_name=album_name, album_id=album_id,
            user_id=user_id, secret=secret,
        )
    body = {
        "notes": notes,
        "album_name": album_name,
        "album_id": album_id,
        "user_id": user_id,
    }
    return parse_router.receive_xhs_notes(body, ip=ip)


def _http_push_notes(
    notes: list[dict[str, Any]],
    *,
    album_name: str,
    album_id: str,
    user_id: str,
    secret: Optional[str],
) -> dict[str, Any]:
    base = _stb_base()
    token = (secret if secret is not None else os.getenv("STB_PUSH_SECRET") or "").strip()
    if not base or not token:
        return {"ok": False, "error": "STB 推送配置缺失", "created": 0, "skipped": 0, "failed": 0, "album_id": album_id}
    payload = json.dumps(
        {
            "notes": notes,
            "album_name": album_name,
            "album_id": album_id,
            "user_id": user_id,
            "secret": token,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        base + "/api/parse/xhs-import/receive",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    timeout = int(os.getenv("STB_PUSH_TIMEOUT", "300") or "300")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
    return json.loads(body) if body else {}


# ---- 相册列表（GET /api/parse/xhs-import/albums） ----

def list_albums(*, use_http: bool = False, secret: Optional[str] = None) -> dict[str, Any]:
    if use_http:
        return _http_list_albums(secret=secret)
    return parse_router.list_xhs_albums()


def album_options(*, use_http: bool = False, secret: Optional[str] = None) -> list[dict[str, str]]:
    return list(list_albums(use_http=use_http, secret=secret).get("albums") or [])


def _http_list_albums(*, secret: Optional[str]) -> dict[str, Any]:
    base = _stb_base()
    token = (secret if secret is not None else os.getenv("STB_PUSH_SECRET") or "").strip()
    if not base or not token:
        return {"albums": []}
    url = f"{base}/api/parse/xhs-import/albums?secret={urllib.parse.quote(token)}"
    with urllib.request.urlopen(url, timeout=15) as resp:
        body = resp.read().decode("utf-8")
    return json.loads(body) if body else {"albums": []}


# ---- 统一统计（GET /api/admin/unified/stats） ----

def unified_stats(days: int = 7) -> dict[str, Any]:
    if days not in (7, 30):
        days = 7
    rng = shanghai_day_range(days)
    start, end = rng["start"], rng["end"]
    images_coll = get_collection("images")
    albums = get_collection("albums").count_documents({})
    total_images = images_coll.count_documents({})
    storage_bytes = 0
    uploads = 0
    daily_rows: list[dict[str, Any]] = []
    for img in images_coll.find({}):
        storage_bytes += _to_int(img.get("size"))
        dt = img.get("date")
        if isinstance(dt, datetime):
            dt_cmp = dt.replace(tzinfo=end.tzinfo) if dt.tzinfo is None else dt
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


# ---- 相册浏览量（POST /api/admin/unified/album-views） ----

def album_views(link_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    wanted = {int(v) for v in link_ids if v is not None}
    if not wanted:
        return {}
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
    result: dict[int, dict[str, Any]] = {}
    for item in summarize_album_views(rows):
        result[int(item["linkId"])] = {
            "count": _to_int(item.get("count")),
            "days": _to_int(item.get("days")),
            "date_keys": [str(v) for v in item.get("dateKeys") or []],
            "first_at": item.get("firstAt"),
            "last_at": item.get("lastAt"),
        }
    return result


# ---- 相册统计（POST /api/admin/unified/albums） ----

def album_stats(album_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    unique = [str(v) for v in album_ids if v]
    if not unique:
        return {}
    object_ids = filter_valid_object_ids(unique)
    if not object_ids:
        return {}
    id_set = set(object_ids)
    albums_coll = get_collection("albums")
    albums = [a for a in (albums_coll.find_one({"_id": oid}) for oid in object_ids) if a]
    count_rows = []
    for img in get_collection("images").find({}):
        alb = img.get("album")
        if alb is not None and alb in id_set:
            count_rows.append({"albumId": alb, "imageCount": 1})
    result: dict[str, dict[str, Any]] = {}
    for item in map_album_stats(albums, count_rows):
        result[str(item["albumId"])] = {
            "view_count": _to_int(item.get("viewCount")),
            "follower_count": _to_int(item.get("followerCount")),
            "image_count": _to_int(item.get("imageCount")),
        }
    return result
