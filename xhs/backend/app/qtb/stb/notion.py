"""移植 server/src/services/notion.js 的画廊查询与图片推送。

不移植 ensureDatabaseColumns（自动建列），推送时按数据库实际列裁剪字段。
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from backend.app.qtb.stb.db import get_collection

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
TAG_LIMIT = 100
TAG_NAME_LIMIT = 100

_schema_cache: dict = {}
_schema_lock = threading.Lock()
SCHEMA_TTL_MS = 10 * 60 * 1000


class NotionError(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


def notion_fetch(path: str, *, method: str = "POST", body=None, token: str) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    for attempt in range(2):
        try:
            resp = httpx.request(method, f"{NOTION_API}{path}", headers=headers,
                                 json=body, timeout=15)
        except httpx.TimeoutException:
            raise NotionError("Notion 请求超时")
        except Exception as exc:
            raise NotionError(f"Notion 请求失败：{exc}")
        if resp.status_code == 429 and attempt == 0:
            time.sleep(1)
            continue
        break
    try:
        data = resp.json()
    except Exception:
        data = {"message": resp.text[:300]}
    if resp.status_code >= 400:
        raise NotionError(data.get("message") or f"Notion API HTTP {resp.status_code}", resp.status_code)
    return data


def get_notion_context(config: dict) -> dict:
    notion = (config or {}).get("notion") or {}
    if not notion.get("token") or not notion.get("databaseId"):
        return {"ready": False, "error": "请先在配置页填写 Notion Token 与 Database ID"}
    if notion.get("lastCheckOk") is False:
        return {"ready": False,
                "error": f"Notion 凭据未通过校验：{notion.get('lastCheckError') or '请重新测试连接'}"}
    return {"ready": True, "token": notion["token"], "databaseId": notion["databaseId"],
            "siteUrl": ((config or {}).get("site") or {}).get("url")}


def fetch_database_schema(token: str, database_id: str, force: bool = False) -> dict:
    key = str(database_id)
    if not force:
        with _schema_lock:
            hit = _schema_cache.get(key)
            if hit and time.time() * 1000 - hit["at"] < SCHEMA_TTL_MS:
                return hit
    db = notion_fetch(f"/databases/{database_id}", method="GET", token=token)
    props = db.get("properties") or {}
    title_prop = None
    files_props = []
    for name, definition in props.items():
        if isinstance(definition, dict):
            if definition.get("type") == "title" and not title_prop:
                title_prop = name
            if definition.get("type") == "files":
                files_props.append(name)
    schema = {"at": time.time() * 1000, "titleProp": title_prop,
              "filesProps": files_props, "all": set(props.keys())}
    with _schema_lock:
        _schema_cache[key] = schema
    return schema


def _plain(segment) -> str:
    if isinstance(segment, dict):
        return segment.get("plain_text") or (segment.get("text") or {}).get("content") or ""
    return ""


def _prop_text(props: dict, name: str) -> str:
    prop = props.get(name)
    if not isinstance(prop, dict):
        return ""
    if prop.get("title"):
        return "".join(_plain(seg) for seg in prop["title"])
    if prop.get("rich_text"):
        return "".join(_plain(seg) for seg in prop["rich_text"])
    if prop.get("url"):
        return str(prop.get("url") or "")
    if prop.get("select"):
        return str((prop.get("select") or {}).get("name") or "")
    if prop.get("multi_select"):
        return "、".join(str(t.get("name") or "") for t in prop["multi_select"])
    if prop.get("date"):
        return str((prop.get("date") or {}).get("start") or "")
    if isinstance(prop.get("number"), (int, float)):
        return str(prop["number"])
    return ""


def list_images(token: str, database_id: str, page: int = 1, limit: int = 30, search: str = "") -> dict:
    skip = max(0, (page - 1) * limit)
    max_limit = min(limit, 500)
    schema = fetch_database_schema(token, database_id)
    title_prop = schema.get("titleProp") or "文件名"
    all_props = schema["all"]
    flt = {}
    if str(search or "").strip():
        kw = str(search).strip()
        clauses = []
        if title_prop in all_props:
            clauses.append({"property": title_prop, "title": {"contains": kw}})
        if "标签" in all_props:
            clauses.append({"property": "标签", "multi_select": {"contains": kw}})
        if "备注" in all_props:
            clauses.append({"property": "备注", "rich_text": {"contains": kw}})
        if clauses:
            flt["or"] = clauses
    collected = []
    cursor = None
    done = False
    while len(collected) < skip + max_limit and not done:
        body = {"page_size": min(100, skip + max_limit - len(collected))}
        if flt:
            body["filter"] = flt
        if cursor:
            body["start_cursor"] = cursor
        data = notion_fetch(f"/databases/{database_id}/query", body=body, token=token)
        collected.extend(data.get("results") or [])
        if not data.get("has_more") or not data.get("next_cursor"):
            done = True
        else:
            cursor = data["next_cursor"]
    results = []
    for row in collected[skip:skip + max_limit]:
        props = row.get("properties") or {}
        results.append({
            "id": row.get("id"),
            "name": _prop_text(props, title_prop),
            "link": _prop_text(props, "链接"),
            "tags": _prop_text(props, "标签"),
            "note": _prop_text(props, "备注"),
            "album": _prop_text(props, "相册"),
            "storageType": _prop_text(props, "存储类型"),
            "size": _prop_text(props, "大小(MB)"),
            "uploader": _prop_text(props, "上传者"),
            "uploadedAt": _prop_text(props, "上传时间"),
            "md5": _prop_text(props, "MD5"),
        })
    has_more = (len(collected) > skip + max_limit) if done else True
    return {"images": results,
            "total": skip + len(results) + 1 if has_more else len(collected),
            "hasMore": has_more}


def _to_beijing_iso(value) -> Optional[str]:
    if isinstance(value, datetime):
        ms = value.timestamp() * 1000
    else:
        try:
            ms = float(value)
        except (TypeError, ValueError):
            return None
    if ms != ms:
        return None
    shifted = datetime.fromtimestamp((ms + 8 * 3600 * 1000) / 1000, tz=timezone.utc)
    return shifted.isoformat().replace("+00:00", "+08:00")


def build_properties(image: dict, site_url: str = "", schema: dict | None = None) -> dict:
    properties = {}
    title_key = (schema or {}).get("titleProp") or "文件名"
    all_props = (schema or {}).get("all")

    def put(key, value):
        if all_props is None or key in all_props:
            properties[key] = value

    def rich_text(content):
        return [{"type": "text", "text": {"content": str(content or "")[:2000]}}]

    properties[title_key] = {"title": rich_text(image.get("name") or image.get("filename") or "未命名图片")}
    raw_url = str(image.get("url") or "")
    if re.match(r"^https?://", raw_url, re.I):
        full_url = raw_url
    else:
        full_url = f"{str(site_url or '').rstrip('/')}{raw_url}"
    if full_url:
        put("链接", {"url": full_url})
    seen = set()
    tags = []
    for raw in image.get("tags") or []:
        name = str(raw or "").strip()[:TAG_NAME_LIMIT]
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        tags.append(name)
        if len(tags) >= TAG_LIMIT:
            break
    if tags:
        put("标签", {"multi_select": [{"name": name} for name in tags]})
    album = image.get("album")
    if isinstance(album, dict) and album.get("name"):
        put("相册", {"select": {"name": str(album["name"])[:100]}})
    if image.get("type"):
        put("存储类型", {"select": {"name": str(image["type"])}})
    if isinstance(image.get("size"), (int, float)):
        put("大小(MB)", {"number": round(image["size"] / 1048576, 2)})
    start = _to_beijing_iso(image.get("date") or image.get("createdAt"))
    if start:
        put("上传时间", {"date": {"start": start}})
    user = image.get("user")
    if isinstance(user, dict) and user.get("username"):
        put("上传者", {"select": {"name": str(user["username"])}})
    if image.get("remarks"):
        put("备注", {"rich_text": rich_text(image["remarks"])})
    if image.get("md5"):
        put("MD5", {"rich_text": rich_text(image["md5"])})
    return properties


def push_image(image: dict, *, token: str, database_id: str, site_url: str = "") -> dict:
    try:
        schema = fetch_database_schema(token, database_id)
    except Exception:
        schema = None
    properties = build_properties(image, site_url, schema)
    sync_coll = get_collection("notionsyncs")
    image_id = image["_id"]
    sync = sync_coll.find_one({"image": image_id})
    if sync and sync.get("pageId"):
        try:
            page = notion_fetch(f"/pages/{sync['pageId']}", method="PATCH",
                                body={"properties": properties}, token=token)
            sync_coll.update_one({"_id": sync["_id"]},
                                 {"$set": {"pageId": page.get("id") or sync["pageId"],
                                           "status": "synced", "lastError": "", "updatedAt": _now_utc()}})
            return {"ok": True, "pageId": page.get("id") or sync["pageId"], "updated": True}
        except NotionError as error:
            if error.status != 404:
                sync_coll.update_one({"_id": sync["_id"]},
                                     {"$set": {"status": "failed", "lastError": str(error), "updatedAt": _now_utc()}})
                raise
            sync_coll.update_one({"_id": sync["_id"]}, {"$set": {"pageId": "", "updatedAt": _now_utc()}})
            sync = None
    try:
        page = notion_fetch("/pages", body={"parent": {"database_id": database_id},
                                            "properties": properties}, token=token)
        if sync:
            sync_coll.update_one({"_id": sync["_id"]},
                                 {"$set": {"pageId": page.get("id"), "status": "synced",
                                           "lastError": "", "updatedAt": _now_utc()}})
        else:
            sync_coll.insert_one({"image": image_id, "pageId": page.get("id"), "status": "synced",
                                  "lastError": "", "createdAt": _now_utc(), "updatedAt": _now_utc()})
        return {"ok": True, "pageId": page.get("id"), "created": True}
    except NotionError as error:
        if sync:
            sync_coll.update_one({"_id": sync["_id"]},
                                 {"$set": {"status": "failed", "lastError": str(error), "updatedAt": _now_utc()}})
        else:
            sync_coll.insert_one({"image": image_id, "pageId": "", "status": "failed",
                                  "lastError": str(error), "createdAt": _now_utc(), "updatedAt": _now_utc()})
        raise


def _now_utc():
    return datetime.now(timezone.utc)
