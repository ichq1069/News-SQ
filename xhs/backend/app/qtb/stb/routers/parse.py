"""移植 server/src/routes/parse.js —— 链接解析与小红书导入。

已移植（DB / 本地可测）：
- GET  /api/parse/config                       解析服务状态
- POST /api/parse/check-imported               按 originUrl 批量查重
- POST /api/parse/xhs-import/config            XHS 服务配置 + 备用存储源
- POST /api/parse/xhs-import/commit            小红书 notes 直链/备份入库
- GET  /api/parse/xhs-import/receive-records   接收记录列表
- POST /api/parse/xhs-import/receive           推送接收（XHS_PUSH_SECRET 鉴权）

未移植（返回 501）：通用分享解析、store、store-urls、web-import、cloud-import、
collect-links、browser、google-photos、xhs-import resolve/push/albums
（依赖外部解析服务 / 无头浏览器 / 小红书服务端）。
"""

from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.tags import sanitize_tags
from backend.app.qtb.stb.xhs_url import extract_xhs_image_id, extract_xhs_user_id, sanitize_image_url, xhs_ci_candidates

router = APIRouter()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(request: Request, authorization, service_token, need_admin=False):
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    if need_admin and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def _str(v, max_len=None):
    s = str(v or "").strip()
    return s[:max_len] if max_len else s


def _subdoc_text(value, max_len):
    s = str(value or "").strip()
    return s[:max_len] if s else None


def _uploads_root() -> Path:
    return Path(os.getenv("QTB_UPLOADS_ROOT", "/workspace/uploads"))


# ---- GET /config ----

@router.get("/parse/config")
def parse_config():
    config = get_collection("configs").find_one({}) or {}
    parse_cfg = config.get("parse") or {}
    base = _parse_base(config)
    rule_enabled = any(r and r.get("enabled") is not False for r in (parse_cfg.get("rules") or []))
    return {"enabled": bool(base) or rule_enabled,
            "maxVideoSizeMb": parse_cfg.get("maxVideoSizeMb") or 500}


def _parse_base(config):
    return _str(os.getenv("XHS_PARSE_API") or (config.get("parse") or {}).get("apiBase") or "")


# ---- POST /check-imported ----

def _to_original_image_url(raw) -> str:
    value = str(raw or "")
    if not re.search(r"\.googleusercontent\.com/", value, re.I):
        return value
    if not re.search(r"=[whs]\d+(?:-[a-z0-9]+)*$", value, re.I):
        return value
    return re.sub(r"=[whs]\d+(?:-[a-z0-9]+)*$", "=s0", value, flags=re.I)


@router.post("/parse/check-imported")
def parse_check_imported(body: dict, request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token, need_admin=True)
    inputs = [str(u) for u in (body or {}).get("urls") or [] if re.match(r"^https?://", str(u), re.I)][:100]
    if not inputs:
        return {"existing": []}
    by_canonical = {}
    for u in inputs:
        key = _to_original_image_url(u)
        by_canonical.setdefault(key, []).append(u)
    wanted = set(by_canonical.keys())
    existing = set()
    for row in get_collection("images").find({}):
        origin = row.get("originUrl")
        if origin in wanted:
            for u in by_canonical.get(origin, []):
                existing.add(u)
    return {"existing": list(existing)}


# ---- GET /xhs-import/config ----

def _xhs_configured() -> bool:
    api_base = _str(os.getenv("XHS_API_BASE"))
    token = _str(os.getenv("XHS_SERVICE_TOKEN"))
    user = _str(os.getenv("XHS_SERVICE_USERNAME"))
    pwd = _str(os.getenv("XHS_SERVICE_PASSWORD"))
    return bool(api_base and (token or (user and pwd)))


@router.get("/parse/xhs-import/config")
def xhs_import_config(request: Request, authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token, need_admin=True)
    configured = _xhs_configured()
    storage_sources = []
    if configured:
        config = get_collection("configs").find_one({}) or {}
        sources = (config.get("storage") or {}).get("sources") or []
        for s in sources:
            if s and s.get("enabled") and s.get("type") not in ("local", "notion"):
                storage_sources.append({"id": s.get("id"), "name": s.get("name") or s.get("type"),
                                        "type": s.get("type")})
    return {"configured": configured, "storageSources": storage_sources}


# ---- 小红书 notes 入库辅助 ----

def _find_or_create_album(user_id, album_name: str) -> dict:
    name = _str(album_name, 100)
    if not name:
        raise HTTPException(status_code=400, detail="相册名称不能为空")
    coll = get_collection("albums")
    existing = coll.find_one({"name": name, "user": user_id})
    if existing:
        return existing
    doc = {"name": name, "user": user_id, "permission": "public", "createdAt": _now()}
    res = coll.insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


def _image_md5_by_url(image_url: str) -> str:
    return hashlib.md5(image_url.encode("utf-8")).hexdigest()


def _image_sha1_by_url(image_url: str) -> str:
    return hashlib.sha1(image_url.encode("utf-8")).hexdigest()


def _url_ext(image_url: str) -> str:
    try:
        m = re.search(r"\.([a-zA-Z0-9]{2,5})$", urlparse(image_url).path)
        return m.group(1).lower() if m else "jpg"
    except Exception:
        return "jpg"


def _store_xhs_link(image_url, album, user, tags, note_title, note_url, index, source_index, remarks,
                    author_name, author_id):
    md5 = _image_md5_by_url(image_url)
    images = get_collection("images")
    if images.find_one({"md5": md5}):
        return {"status": "skipped", "reason": "已存在相同链接"}
    ext = _url_ext(image_url)
    try:
        base_name = os.path.basename(urlparse(image_url).path)
    except Exception:
        base_name = ""
    display_name = (base_name or f"xhs_{_ts36()}_{index}.{ext}")[:120]
    doc = {
        "name": display_name, "filename": display_name, "url": image_url, "thumb": image_url,
        "md5": md5, "sha1": _image_sha1_by_url(image_url), "type": "cloud",
        "width": 0, "height": 0, "ip": user.get("_ip") or "", "size": 0, "filePath": image_url,
        "user": user.get("_id"), "album": album.get("_id"), "isPublic": True, "status": "approved",
        "source": "parse", "platform": "xhs", "originUrl": image_url,
        "authorName": author_name or None, "authorId": author_id or None,
        "sourcePageUrl": note_url or None, "sourcePageTitle": note_title or None,
        "sourceIndex": source_index if isinstance(source_index, int) else (index if isinstance(index, int) else None),
        "sourceImageId": extract_xhs_image_id(image_url) or None,
        "originAlt": str(note_title)[:300] if note_title else None,
        "tags": tags or [], "remarks": remarks or "", "capturedAt": _now(),
        "mediaType": "image", "date": int(_now().timestamp() * 1000),
    }
    res = images.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"status": "success", "id": str(res.inserted_id), "name": display_name, "linkOnly": True,
            "_doc": doc}


def _store_xhs_backup(image_url, album, user, tags, note_title, note_url, index, source_index,
                      remarks, author_name, author_id):
    import urllib.request
    md5 = _image_md5_by_url(image_url)
    images = get_collection("images")
    existing = images.find_one({"md5": md5})
    if existing:
        return {"status": "skipped", "reason": "已存在相同链接", "id": str(existing.get("_id"))}
    ext = _url_ext(image_url)
    filename = f"xhs_{_ts36()}_{index}.{ext}"
    root = _uploads_root()
    root.mkdir(parents=True, exist_ok=True)
    dest = root / filename
    data = None
    last_error = None
    for candidate in xhs_ci_candidates(image_url):
        req = urllib.request.Request(candidate, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
        except Exception as exc:
            last_error = exc
            continue
        if data:
            break
    if not data:
        return {"status": "failed", "error": f"图片下载失败 {last_error}"}
    try:
        dest.write_bytes(data)
        url = f"/uploads/{filename}"
        doc = {
            "name": filename, "filename": filename, "url": url, "thumb": url,
            "md5": md5, "sha1": hashlib.sha1(data).hexdigest(), "type": "local",
            "width": 0, "height": 0, "ip": user.get("_ip") or "", "size": len(data),
            "filePath": url, "user": user.get("_id"), "album": album.get("_id"),
            "isPublic": True, "status": "approved", "source": "parse", "platform": "xhs",
            "originUrl": image_url, "authorName": author_name or None, "authorId": author_id or None,
            "sourcePageUrl": note_url or None, "sourcePageTitle": note_title or None,
            "sourceIndex": source_index if isinstance(source_index, int) else (index if isinstance(index, int) else None),
            "sourceImageId": extract_xhs_image_id(image_url) or None,
            "originAlt": str(note_title)[:300] if note_title else None,
            "tags": tags or [], "remarks": remarks or "", "capturedAt": _now(),
            "mediaType": "image", "date": int(_now().timestamp() * 1000),
        }
        res = images.insert_one(doc)
        doc["_id"] = res.inserted_id
        return {"status": "success", "id": str(res.inserted_id), "_doc": doc}
    finally:
        try:
            dest.unlink()
        except OSError:
            pass


def _ts36() -> str:
    import time
    return _to_base36(int(time.time() * 1000))


def _to_base36(n: int) -> str:
    if n == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        out.append(digits[n % 36])
        n //= 36
    return "".join(reversed(out))


# ---- POST /xhs-import/commit ----

@router.post("/parse/xhs-import/commit")
def xhs_import_commit(body: dict, request: Request,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    user = _user(request, authorization, x_stb_service_token, need_admin=True)
    body = body or {}
    kind = "user" if body.get("kind") == "user" else "note"
    url = _str(body.get("url"))
    notes = body.get("notes") if isinstance(body.get("notes"), list) else []
    album_id = _str(body.get("albumId"))
    album_name = _str(body.get("albumName"))
    mode = "all" if body.get("mode") == "all" else "select"
    storage_mode = "backup" if body.get("storageMode") == "backup" else "link"
    if not notes:
        raise HTTPException(status_code=400, detail="没有可导入的笔记")

    if album_id:
        album = get_collection("albums").find_one({"_id": _oid(album_id), "user": user["_id"]})
        if not album:
            raise HTTPException(status_code=400, detail="目标相册不存在或不属于你")
    else:
        fallback = album_name or (notes[0].get("author_name") if notes and isinstance(notes[0], dict) else "") \
            or f"小红书导入_{_ts36()}"
        album = _find_or_create_album(user["_id"], fallback)

    seen = set()
    created = skipped = failed = 0
    failures = []
    imported_note_ids = []
    index = 0
    for note in notes:
        if not isinstance(note, dict):
            continue
        note_id = str(note.get("note_id") or "")
        if note_id:
            imported_note_ids.append(note_id)
        tag_basis = list(note.get("tags") or []) if isinstance(note.get("tags"), list) else []
        if note.get("title"):
            tag_basis.append(str(note.get("title"))[:30])
        note_tags = sanitize_tags([t for t in tag_basis if t])
        urls = note.get("image_urls") if isinstance(note.get("image_urls"), list) else []
        for raw_url in urls:
            image_url = sanitize_image_url(raw_url)
            if not image_url or image_url in seen:
                if image_url:
                    skipped += 1
                index += 1
                continue
            seen.add(image_url)
            src_index = urls.index(raw_url) if raw_url in urls else None
            kwargs = dict(tags=note_tags, note_title=note.get("title"), note_url=note.get("note_url"),
                          index=index, source_index=src_index,
                          remarks=str(note.get("content") or note.get("title") or "")[:2000],
                          author_name=note.get("author_name"), author_id=note.get("author_id"))
            try:
                if storage_mode == "backup":
                    outcome = _store_xhs_backup(image_url, album, user, **kwargs)
                else:
                    outcome = _store_xhs_link(image_url, album, user, **kwargs)
            except Exception as exc:
                outcome = {"status": "failed", "error": str(exc)}
            if outcome.get("status") == "success":
                created += 1
            elif outcome.get("status") == "skipped":
                skipped += 1
            else:
                failed += 1
                if len(failures) < 20:
                    failures.append({"url": image_url, "error": outcome.get("error") or "未知错误"})
            index += 1

    if kind == "user":
        user_id_key = extract_xhs_user_id(url)
        if user_id_key and imported_note_ids:
            _record_import(user_id_key, url, notes, imported_note_ids)

    return {"albumId": str(album.get("_id")), "albumName": album.get("name"),
            "mode": mode, "storageMode": storage_mode,
            "created": created, "skipped": skipped, "failed": failed, "failures": failures}


def _record_import(user_id_key, url, notes, imported_note_ids):
    coll = get_collection("xhsimportrecords")
    rec = coll.find_one({"userId": user_id_key})
    author = notes[0].get("author_name") if notes and isinstance(notes[0], dict) else ""
    if rec:
        ids = rec.get("importedNoteIds") or []
        for nid in imported_note_ids:
            if nid not in ids:
                ids.append(nid)
        coll.update_one({"_id": rec.get("_id")}, {"$set": {
            "userUrl": url, "authorName": author or "", "lastImportedAt": _now(),
            "importedNoteIds": ids}})
    else:
        coll.insert_one({"userId": user_id_key, "userUrl": url, "authorName": author or "",
                         "importedNoteIds": list(dict.fromkeys(imported_note_ids)),
                         "lastImportedAt": _now(), "createdAt": _now()})


# ---- GET /xhs-import/receive-records ----

@router.get("/parse/xhs-import/receive-records")
def xhs_receive_records(request: Request, limit: int = 50,
                        authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token)
    limit = min(max(1, limit), 200)
    records = list(get_collection("xhsreceiverecords").find({}))
    records.sort(key=lambda d: _to_ms(d.get("createdAt")) or 0, reverse=True)
    return {"records": [_recurse(r) for r in records[:limit]]}


# ---- POST /xhs-import/receive ----

@router.post("/parse/xhs-import/receive")
def xhs_receive(body: dict, request: Request):
    expected = _str(os.getenv("XHS_PUSH_SECRET"))
    if not expected:
        raise HTTPException(status_code=503, detail="STB 未配置 XHS_PUSH_SECRET")
    body = body or {}
    if _str(body.get("secret")) != expected:
        raise HTTPException(status_code=401, detail="推送密钥无效")
    client_ip = request.client.host if request.client else ""
    return receive_xhs_notes(body, ip=client_ip)


def receive_xhs_notes(body: dict, *, ip: str = "") -> dict:
    """推送接收核心逻辑（鉴权后），供 HTTP 端点与融合层进程内调用共享。"""
    body = body or {}
    notes = body.get("notes") if isinstance(body.get("notes"), list) else []
    album_name = _str(body.get("album_name"))
    album_id = _str(body.get("album_id"))
    user_id = _str(body.get("user_id"))
    if not notes:
        raise HTTPException(status_code=400, detail="没有可导入的笔记")

    owner = None
    if user_id:
        try:
            owner = get_collection("users").find_one({"_id": ObjectId(user_id)})
        except Exception:
            owner = None
    if not owner:
        owner = get_collection("users").find_one({"role": "admin", "status": "active"})
    if not owner:
        raise HTTPException(status_code=500, detail="无可用管理员账号接收推送")

    if album_id:
        album = get_collection("albums").find_one({"_id": _oid(album_id), "user": owner["_id"]})
        if not album:
            raise HTTPException(status_code=400, detail="目标相册不存在")
    else:
        fallback = album_name or (notes[0].get("author_name") if notes and isinstance(notes[0], dict) else "") \
            or f"小红书推送_{_ts36()}"
        album = _find_or_create_album(owner["_id"], fallback)

    seen = set()
    created = skipped = failed = linked = 0
    imported_note_ids = []
    for note in notes:
        if not isinstance(note, dict):
            continue
        note_id = str(note.get("note_id") or "")
        if note_id:
            imported_note_ids.append(note_id)
        tag_basis = list(note.get("tags") or []) if isinstance(note.get("tags"), list) else []
        if note.get("title"):
            tag_basis.append(str(note.get("title"))[:30])
        note_tags = sanitize_tags([t for t in tag_basis if t])
        urls = note.get("image_urls") if isinstance(note.get("image_urls"), list) else []
        for raw_url in urls:
            image_url = sanitize_image_url(raw_url)
            if not image_url or image_url in seen:
                if image_url:
                    skipped += 1
                continue
            seen.add(image_url)
            src_index = urls.index(raw_url) if raw_url in urls else None
            is_self = False
            try:
                is_self = _self_hosted_url(image_url)
            except Exception:
                is_self = False
            kwargs = dict(tags=note_tags, note_title=note.get("title"), note_url=note.get("note_url"),
                          index=0, source_index=src_index,
                          remarks=str(note.get("content") or note.get("title") or "")[:2000],
                          author_name=note.get("author_name"), author_id=note.get("author_id"))
            try:
                if is_self:
                    outcome = _store_xhs_link(image_url, album, owner, **kwargs)
                    if outcome.get("status") == "success":
                        linked += 1
                else:
                    outcome = _store_xhs_backup(image_url, album, owner, **kwargs)
            except Exception as exc:
                outcome = {"status": "failed", "error": str(exc)}
            if outcome.get("status") == "success":
                created += 1
            elif outcome.get("status") == "skipped":
                skipped += 1
            else:
                failed += 1

    get_collection("xhsreceiverecords").insert_one({
        "noteIds": imported_note_ids, "albumId": str(album.get("_id")),
        "albumName": album.get("name") or "", "created": created, "skipped": skipped,
        "failed": failed, "linked": linked, "ip": ip,
        "error": "", "createdAt": _now()})

    source_url = notes[0].get("note_url") if notes and isinstance(notes[0], dict) else ""
    if imported_note_ids and source_url:
        key = extract_xhs_user_id(source_url)
        if key:
            _record_import(key, source_url, notes, imported_note_ids)

    return {"album_id": str(album.get("_id")), "album_name": album.get("name"),
            "created": created, "skipped": skipped, "failed": failed}


def _self_hosted_url(image_url: str) -> bool:
    try:
        target = urlparse(image_url).hostname
    except Exception:
        return False
    if not target:
        return False
    hosts = set()
    config = get_collection("configs").find_one({}) or {}
    site_url = (config.get("site") or {}).get("url")
    if site_url:
        h = urlparse(site_url).hostname
        if h:
            hosts.add(h)
    storage = config.get("storage") or {}
    for key in ("r2", "oss", "cos", "s3", "qiniu", "upyun"):
        d = (storage.get(key) or {}).get("domain") or (storage.get(key) or {}).get("publicUrl") \
            or (storage.get(key) or {}).get("endpoint")
        if isinstance(d, str) and "." in d:
            h = urlparse(d if "://" in d else f"https://{d}").hostname
            if h:
                hosts.add(h)
    return target in hosts


# ---- 外部依赖：501 ----

def _stub(detail):
    def _handler(*args, **kwargs):
        raise HTTPException(status_code=501, detail=detail)
    return _handler


def _require_admin_stub(request, authorization, service_token):
    _user(request, authorization, service_token, need_admin=True)


@router.post("/parse/")
def parse_root_stub(body: dict, request: Request,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入分享链接解析服务，待后续接入")


@router.post("/parse/admin/resolve")
def parse_admin_resolve_stub(body: dict, request: Request,
                             authorization: str | None = Header(None),
                             x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入分享链接解析服务，待后续接入")


@router.post("/parse/store")
def parse_store_stub(body: dict, request: Request,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入解析媒体入库，待后续接入")


@router.post("/parse/store-urls")
def parse_store_urls_stub(body: dict, request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入网页图片批量入库，待后续接入")


@router.post("/parse/web-import")
def parse_web_import_stub(body: dict, request: Request,
                         authorization: str | None = Header(None),
                         x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入网页导入后台任务，待后续接入")


@router.post("/parse/web-import/{task_id}/retry")
def parse_web_import_retry_stub(task_id: str, request: Request,
                               authorization: str | None = Header(None),
                               x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入网页导入后台任务，待后续接入")


@router.post("/parse/web-import/{task_id}/force/{index}")
def parse_web_import_force_stub(task_id: str, index: int, request: Request,
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入网页导入后台任务，待后续接入")


@router.post("/parse/cloud-import")
def parse_cloud_import_stub(body: dict, request: Request,
                           authorization: str | None = Header(None),
                           x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入云端导入，待后续接入")


@router.post("/parse/cloud-import/{task_id}/cloud-done")
def parse_cloud_import_done_stub(task_id: str, request: Request,
                                authorization: str | None = Header(None),
                                x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入云端导入，待后续接入")


@router.get("/parse/cloud-import/tick")
def parse_cloud_tick_get_stub(request: Request,
                             authorization: str | None = Header(None),
                             x_stb_service_token: str | None = Header(None)):
    raise HTTPException(status_code=501, detail="QTB 暂未接入云端导入，待后续接入")


@router.post("/parse/cloud-import/tick")
def parse_cloud_tick_post_stub(request: Request,
                              authorization: str | None = Header(None),
                              x_stb_service_token: str | None = Header(None)):
    raise HTTPException(status_code=501, detail="QTB 暂未接入云端导入，待后续接入")


@router.post("/parse/cloud-import/{task_id}/retry-recheck")
def parse_cloud_recheck_stub(task_id: str, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入云端导入，待后续接入")


@router.post("/parse/collect-links")
def parse_collect_links_stub(body: dict, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入网页链接收集，待后续接入")


@router.post("/parse/browser")
def parse_browser_stub(body: dict, request: Request,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入无头浏览器抓取，待后续接入")


@router.post("/parse/google-photos")
def parse_google_photos_stub(body: dict, request: Request,
                            authorization: str | None = Header(None),
                            x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入 Google 相册导入，待后续接入")


@router.post("/parse/xhs-import/resolve")
def xhs_import_resolve_stub(body: dict, request: Request,
                           authorization: str | None = Header(None),
                           x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入小红书服务端解析，待后续接入")


@router.get("/parse/xhs-import/albums")
def xhs_import_albums(request: Request, secret: str = "",
                      x_push_secret: str | None = Header(None)):
    expected = _str(os.getenv("XHS_PUSH_SECRET"))
    if not expected:
        raise HTTPException(status_code=503, detail="STB 未配置 XHS_PUSH_SECRET")
    provided = _str(secret) or _str(x_push_secret)
    if not provided or provided != expected:
        raise HTTPException(status_code=401, detail="推送密钥无效")
    return list_xhs_albums()


def list_xhs_albums() -> dict:
    """列出管理员名下相册（供 HTTP 端点与融合层进程内调用共享）。"""
    owner = get_collection("users").find_one({"role": "admin", "status": "active"})
    if not owner:
        raise HTTPException(status_code=500, detail="无可用管理员账号")
    albums = [a for a in get_collection("albums").find({"user": owner["_id"]})]
    albums.sort(key=lambda d: d.get("name") or "")
    return {"albums": [{"id": str(a.get("_id")), "name": a.get("name") or ""} for a in albums[:500]]}


@router.post("/parse/xhs-import/push")
def xhs_import_push_stub(body: dict, request: Request,
                        authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _require_admin_stub(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未接入小红书服务端推送，待后续接入")


# ---- helpers ----

def _oid(value):
    try:
        return ObjectId(str(value))
    except Exception:
        raise HTTPException(status_code=400, detail="ID 格式错误")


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


def _recurse(value):
    if isinstance(value, dict):
        return {k: _recurse(v) for k, v in value.items() if k != "__v"}
    if isinstance(value, list):
        return [_recurse(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value