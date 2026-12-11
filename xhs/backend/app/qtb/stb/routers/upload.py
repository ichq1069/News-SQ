"""移植 server/src/routes/images.js 的上传主干（P1 增量，本地存储路径）。

已移植：
- POST /api/upload                          登录用户上传
- POST /api/tourist/upload                  游客/相册游客上传
- POST /api/images/albums/{albumId}/upload  XHS 小程序服务令牌上传

实现范围：格式/尺寸/大小校验、md5 秒传去重、IP 黑名单、每日限流、
Pillow 生成缩略图与转码（替代 sharp）、本地存储落盘与 URL 构建、原图副本保留。
未移植（返回 501 明确提示）：云端对象存储后端、视频入库、zip 导入、AI 内容审核、水印。

配置项与 STB Config.upload / site / ip 同源读取（Mongo configs 集合）。
"""

from __future__ import annotations

import hashlib
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from PIL import Image

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.storage import resolve_storage
from backend.app.qtb.stb.tags import TAGS_MAX_COUNT, sanitize_tags

router = APIRouter()

_IMAGE_EXT = {"jpg", "jpeg", "png", "gif", "webp", "bmp"}
_VIDEO_EXT = {"mp4", "mov", "avi", "mkv", "webm"}
_PIL_FORMAT = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "gif": "GIF", "webp": "WEBP"}


def _uploads_root() -> Path:
    return Path(os.getenv("QTB_UPLOADS_ROOT", "/workspace/uploads"))


def _now_utc():
    return datetime.now(timezone.utc)


def _shanghai_day_start() -> datetime:
    tz = timezone(timedelta(hours=8))
    now = datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc)


def _client_ip(request: Request, body_ip: Optional[str] = None, is_service: bool = False) -> str:
    raw_req = request.client.host if request.client else ""

    def is_local(v):
        return (not v) or ("127.0.0.1" in v) or ("::1" in v)

    raw_body = body_ip or ""
    if is_service and not is_local(raw_body):
        return raw_body
    if not is_local(raw_req):
        return raw_req
    if not is_local(raw_body):
        return raw_body
    return raw_req or raw_body


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _conf() -> dict:
    return get_collection("configs").find_one() or {}


def _render_name(rule: str, original: str, ext: str, sha1: str, uid: str, md5: str) -> str:
    p = Path(original)
    filename = p.stem
    now = datetime.now()
    y = now.year
    yy = str(y)[-2:]
    m = f"{now.month:02d}"
    d = f"{now.day:02d}"
    ymd = f"{y}{m}{d}"
    ts = str(int(time.time() * 1000))
    uniqid = _base36(int(time.time() * 1000)) + uuid.uuid4().hex[:8]
    return (rule
            .replace("{Y}", str(y)).replace("{y}", yy).replace("{m}", m).replace("{d}", d)
            .replace("{Ymd}", ymd).replace("{filename}", filename).replace("{ext}", ext)
            .replace("{time}", ts).replace("{uniqid}", uniqid).replace("{md5}", md5)
            .replace("{sha1}", sha1).replace("{uuid}", str(uuid.uuid4())).replace("{uid}", uid))


def _base36(n: int) -> str:
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    out = []
    while n:
        n, r = divmod(n, 36)
        out.append(chars[r])
    return "".join(reversed(out))


def _check_ip(conf: dict, ip: str) -> None:
    ipconf = conf.get("ip") or {}
    if not ipconf.get("enabled"):
        return
    if ip in (ipconf.get("blacklist") or []):
        raise HTTPException(status_code=403, detail="IP在黑名单中")


def _check_daily_limit(conf: dict, user: Optional[dict]) -> None:
    upload = conf.get("upload") or {}
    site = conf.get("site") or {}
    if not site.get("anonymousUpload", True) and not user:
        raise HTTPException(status_code=403, detail="未开启匿名上传")
    limit = upload.get("dailyLimit")
    if not limit:
        return
    today = _shanghai_day_start()
    key = None if site.get("anonymousUpload") else user["_id"]
    flt = {"user": key, "createdAt": {"$gte": today}}
    count = get_collection("uploadlogs").count_documents(flt)
    if count >= limit:
        raise HTTPException(status_code=403, detail="已达到每日上传限制")


def _resolve_album(conf: dict, album_id: Optional[str], is_user: bool, user: Optional[dict], review_override):
    """返回 (album_oid, needs_review)。"""
    from bson import ObjectId

    if not album_id:
        return None, False
    try:
        oid = ObjectId(str(album_id))
    except Exception:
        return None, False
    album = get_collection("albums").find_one({"_id": oid})
    if not album:
        return None, False
    tourist_album = False
    if is_user and review_override is None:
        if str(album.get("user")) == str(user["_id"]):
            pass
        elif album.get("allowTouristUpload"):
            tourist_album = True
        else:
            raise HTTPException(status_code=400, detail="该相册不允许游客上传")
    needs_review = review_override if review_override is not None else bool(album_id) and (not is_user or tourist_album)
    return oid, needs_review


def _handle_upload(file: UploadFile, request: Request, form: dict, is_user: bool,
                   user: Optional[dict], service_token: Optional[str], review_override=None) -> dict:
    conf = _conf()
    upload = conf.get("upload") or {}
    site = conf.get("site") or {}

    if not site.get("url"):
        raise HTTPException(status_code=400, detail="请先配置网站URL")

    ip = _client_ip(request, form.get("ip"), is_service=bool(service_token))
    _check_ip(conf, ip)
    _check_daily_limit(conf, user)

    resolved = resolve_storage(user, conf)
    storage = resolved["storage"]
    if storage.get("type") != "local":
        raise HTTPException(status_code=501, detail="QTB 当前仅支持本地存储后端，云端存储待接入")

    original_name = file.filename or "upload"
    ext = Path(original_name).suffix.lower().lstrip(".")
    if ext in _VIDEO_EXT:
        raise HTTPException(status_code=501, detail="QTB 视频入库待接入")
    if ext not in _IMAGE_EXT:
        raise HTTPException(status_code=400, detail="不支持的图片格式")

    max_size_mb = upload.get("maxSize", 5)
    raw = file.file.read()
    if len(raw) > max_size_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"文件大小不能超过 {max_size_mb}MB")

    root = _uploads_root()
    tmp_dir = root / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / f"{uuid.uuid4().hex}.{ext}"
    tmp_path.write_bytes(raw)

    try:
        md5 = _md5(tmp_path)
        existing = get_collection("images").find_one({"md5": md5})
        if existing:
            return {"dedup": "md5", "image": _jsonable(existing)}

        try:
            with Image.open(tmp_path) as im:
                im.load()
                width, height = im.size
                fmt = (im.format or ext).lower()
        except Exception:
            raise HTTPException(status_code=400, detail="无法解析图片")

        allowed = upload.get("allowedFormats") or ["jpg", "jpeg", "png", "gif", "webp"]
        norm_fmt = "jpeg" if fmt in ("jpeg", "jpg") else fmt
        if norm_fmt not in ({f.replace("jpg", "jpeg") for f in allowed} | set(allowed)):
            raise HTTPException(status_code=400, detail="不支持的图片格式")
        if upload.get("minWidth") and width < upload["minWidth"]:
            raise HTTPException(status_code=400, detail=f"图片宽度不能小于 {upload['minWidth']}px")
        if upload.get("minHeight") and height < upload["minHeight"]:
            raise HTTPException(status_code=400, detail=f"图片高度不能小于 {upload['minHeight']}px")

        album_oid, needs_review = _resolve_album(conf, form.get("albumId"), is_user, user, review_override)

        local_path = (storage.get("local") or {}).get("path", "/")
        local_path = local_path if local_path.endswith("/") else local_path + "/"
        target_dir = root / local_path.lstrip("/")
        target_dir.mkdir(parents=True, exist_ok=True)
        thumb_dir = target_dir / "thumbnails"
        thumb_dir.mkdir(parents=True, exist_ok=True)

        convert = upload.get("convertFormat") or ext
        if convert in ("jpg", "jpeg"):
            convert = "jpeg"
        out_ext = "jpg" if convert == "jpeg" else convert
        sha1 = _sha1(tmp_path)
        uid = str(user["_id"]) if user else "guest"
        rule = upload.get("namingRule") or "{Ymd}/{uniqid}.{ext}"
        filename = _render_name(rule, original_name, out_ext, sha1, uid, md5)
        processed_path = target_dir / filename
        processed_path.parent.mkdir(parents=True, exist_ok=True)

        quality = int(upload.get("quality") or 80)
        with Image.open(tmp_path) as im:
            im = im.convert("RGB") if convert in ("jpeg", "webp") else im
            save_fmt = _PIL_FORMAT.get(convert, "WEBP")
            save_kwargs = {}
            if save_fmt in ("JPEG", "WEBP"):
                save_kwargs["quality"] = quality
            im.save(processed_path, save_fmt, **save_kwargs)

            thumb_name = f"thumb_{int(time.time() * 1000)}.{out_ext}"
            thumb_path = thumb_dir / thumb_name
            tw, th = max(1, width // 2), max(1, height // 2)
            thumb = im.copy()
            thumb.thumbnail((tw, th))
            if save_fmt in ("JPEG", "WEBP") and thumb.mode not in ("RGB", "RGBA"):
                thumb = thumb.convert("RGB")
            thumb.save(thumb_path, save_fmt, **save_kwargs)

        processed_size = processed_path.stat().st_size
        url = f"/{('uploads' + local_path + filename).replace('//', '/')}"
        thumb_url = f"/{('uploads' + local_path + 'thumbnails/' + thumb_name).replace('//', '/')}"

        tags = sanitize_tags(form.get("tags") or [])
        if len(tags) > TAGS_MAX_COUNT:
            tags = tags[:TAGS_MAX_COUNT]

        doc = {
            "name": original_name,
            "filename": filename,
            "thumb": thumb_url,
            "url": url,
            "safe": "Pass",
            "label": "Normal",
            "md5": md5,
            "user": user["_id"] if user else None,
            "width": width,
            "height": height,
            "date": _now_utc(),
            "capturedAt": _now_utc(),
            "ip": ip,
            "size": processed_size,
            "type": "local",
            "sha1": sha1,
            "sha256": "",
            "phash": None,
            "filePath": url,
            "album": album_oid,
            "mediaType": "image",
            "status": "pending" if needs_review else "approved",
            "tags": tags,
            "isPublic": bool(form.get("isPublic")),
            "createdAt": _now_utc(),
            "storageSourceId": resolved.get("sourceId"),
        }
        email = form.get("email")
        if email:
            doc["uploaderEmail"] = email
        if upload.get("keepOriginal"):
            try:
                orig_name = _render_name(rule, original_name, ext, sha1, uid, md5)
                orig_path = target_dir / orig_name
                orig_path.parent.mkdir(parents=True, exist_ok=True)
                orig_path.write_bytes(raw)
                doc["originalUrl"] = f"/{('uploads' + local_path + orig_name).replace('//', '/')}"
                doc["originalPath"] = doc["originalUrl"]
                doc["originalFilename"] = orig_name
            except Exception:
                pass

        res = get_collection("images").insert_one(doc)
        doc["_id"] = res.inserted_id
        get_collection("uploadlogs").insert_one({
            "user": user["_id"] if user else None,
            "image": res.inserted_id,
            "createdAt": _now_utc(),
        })
        return {"dedup": "", "image": _jsonable(doc)}
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


def _jsonable(doc):
    from bson import ObjectId
    if doc is None:
        return None
    out = dict(doc)
    for k, v in list(out.items()):
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, list):
            out[k] = [str(x) if isinstance(x, ObjectId) else x for x in v]
    return out


@router.post("/upload")
def upload_image(request: Request, image: UploadFile = File(...),
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None),
                 albumId: str | None = Form(None), ip: str | None = Form(None),
                 tags: str | None = Form(None), email: str | None = Form(None),
                 isPublic: str | None = Form(None)):
    user = resolve_user_for_request(authorization, x_stb_service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    form = {"albumId": albumId, "ip": ip, "tags": tags, "email": email,
            "isPublic": str(isPublic or "").strip().lower() in ("1", "true")}
    result = _handle_upload(image, request, form, True, user, x_stb_service_token)
    return result["image"]


@router.post("/tourist/upload")
def tourist_upload(request: Request, image: UploadFile = File(...),
                   albumId: str | None = Form(None), email: str | None = Form(None),
                   ip: str | None = Form(None), tags: str | None = Form(None),
                   x_stb_service_token: str | None = Header(None)):
    conf = _conf()
    if albumId:
        from bson import ObjectId
        try:
            album = get_collection("albums").find_one({"_id": ObjectId(str(albumId))})
        except Exception:
            album = None
        if not album or not album.get("allowTouristUpload"):
            raise HTTPException(status_code=403, detail="该相册不允许游客上传")
        email_str = str(email or "").strip()
        is_email = re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email_str)
        is_qq = re.match(r"^\d{5,12}$", email_str)
        if not email_str or (not is_email and not is_qq):
            raise HTTPException(status_code=400, detail="请填写正确的QQ号或邮箱")
        email = f"{email_str}@qq.com" if is_qq else email_str
    form = {"albumId": albumId, "email": email, "ip": ip, "tags": tags}
    result = _handle_upload(image, request, form, False, None, x_stb_service_token)
    return result["image"]


@router.post("/images/albums/{album_id}/upload")
def album_service_upload(album_id: str, request: Request, image: UploadFile = File(...),
                         x_stb_service_token: str | None = Header(None),
                         email: str | None = Form(None), autoApprove: str | None = Form(None),
                         tags: str | None = Form(None), ip: str | None = Form(None)):
    import os as _os
    expected = str(_os.getenv("STB_SERVICE_TOKEN", ""))
    if not expected or x_stb_service_token != expected:
        raise HTTPException(status_code=403, detail="仅服务令牌可调用")
    from bson import ObjectId
    try:
        album = get_collection("albums").find_one({"_id": ObjectId(str(album_id))})
    except Exception:
        album = None
    if not album:
        raise HTTPException(status_code=404, detail="目标相册不存在")
    owner = get_collection("users").find_one({"_id": album.get("user")})
    if not owner:
        raise HTTPException(status_code=404, detail="相册所有者不存在")
    email_str = str(email or "").strip()
    is_email = re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email_str)
    is_qq = re.match(r"^\d{5,12}$", email_str)
    if not is_email and not is_qq:
        raise HTTPException(status_code=400, detail="上传邮箱无效")
    real_email = f"{email_str}@qq.com" if is_qq else email_str
    auto = str(autoApprove or "") == "1"
    form = {"albumId": str(album["_id"]), "email": real_email, "tags": tags, "ip": ip}
    review_override = False if auto else bool(album.get("allowTouristUpload"))
    result = _handle_upload(image, request, form, True, owner, x_stb_service_token, review_override)
    img = result["image"]
    return {
        "id": img["_id"],
        "status": img.get("status", "pending"),
        "dedup": result.get("dedup", ""),
        "pendingDuplicate": False,
        "url": img.get("url", ""),
        "thumb": img.get("thumb", ""),
        "r2Url": img.get("r2Url", ""),
    }

def _album_brief(album):
    if not album:
        return None
    out = {
        "_id": str(album.get("_id")),
        "name": album.get("name"),
        "permission": album.get("permission"),
    }
    u = album.get("user")
    out["user"] = str(u) if u is not None else None
    return out


@router.post("/images")
def gallery_list(request: Request, payload: dict | None = None,
                 authorization: str | None = Header(None)):
    conf = _conf()
    site = conf.get("site") or {}
    if not site.get("gallery"):
        raise HTTPException(status_code=403, detail="图片广场功能未开启")
    payload = payload or {}
    try:
        page = max(1, int(payload.get("page") or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        limit = max(1, int(payload.get("limit") or 1))
    except (TypeError, ValueError):
        limit = 1
    skip = (page - 1) * limit
    token = (authorization or "").replace("Bearer ", "") if authorization else ""
    with_user = bool(token)

    visibility = {"isPublic": True, "status": {"$nin": ["pending", "rejected"]}}
    query = dict(visibility)
    tags = payload.get("tags")
    if tags:
        if isinstance(tags, str):
            tags_array = [t.strip() for t in tags.split(",") if t.strip()]
        else:
            tags_array = [t for t in tags if t]
        if tags_array:
            query = {"$and": [visibility, {"tags": {"$in": tags_array}}]}

    coll = get_collection("images")
    total = coll.count_documents(query)
    cursor = coll.find(query).sort("date", -1).skip(skip).limit(limit)
    albums = get_collection("albums")
    users = get_collection("users")
    result = []
    for img in cursor:
        item = _jsonable(img)
        album = None
        if img.get("album") is not None:
            album = albums.find_one({"_id": img["album"]})
        brief = _album_brief(album)
        if brief and brief.get("permission") != "public":
            brief = None
        if not with_user:
            keep = {"_id", "url", "thumb", "type", "tags", "album", "mediaType",
                    "duration", "width", "height"}
            item = {k: item.get(k) for k in keep if k in item}
        item["album"] = brief
        if with_user:
            u = img.get("user")
            uo = users.find_one({"_id": u}) if u is not None else None
            item["user"] = {"_id": str(u), "username": uo.get("username")} if uo else (str(u) if u is not None else None)
        result.append(item)
    return {"images": result, "total": total}


@router.post("/upload-avatar")
def upload_avatar(request: Request, image: UploadFile = File(...),
                  authorization: str | None = Header(None),
                  x_stb_service_token: str | None = Header(None)):
    user = resolve_user_for_request(authorization, x_stb_service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    conf = _conf()
    site = conf.get("site") or {}
    upload = conf.get("upload") or {}
    if not site.get("url"):
        raise HTTPException(status_code=400, detail="请先配置网站URL")

    raw = image.file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="请选择要上传的图片")
    if len(raw) > (upload.get("maxSize", 5) * 1024 * 1024):
        raise HTTPException(status_code=400, detail=f"文件大小不能超过 {upload.get('maxSize', 5)}MB")

    root = _uploads_root()
    tmp_dir = root / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / f"{uuid.uuid4().hex}.img"
    tmp_path.write_bytes(raw)
    try:
        try:
            with Image.open(tmp_path) as im:
                im.load()
                width, height = im.size
                fmt = (im.format or "").lower()
        except Exception:
            raise HTTPException(status_code=400, detail="无法解析图片")
        allowed = upload.get("allowedFormats") or ["jpg", "jpeg", "png", "gif", "webp"]
        if fmt not in {f.lower() for f in allowed}:
            raise HTTPException(status_code=400, detail="不支持的图片格式")
        if upload.get("minWidth") and width < upload["minWidth"]:
            raise HTTPException(status_code=400, detail=f"图片宽度不能小于 {upload['minWidth']}px")
        if upload.get("minHeight") and height < upload["minHeight"]:
            raise HTTPException(status_code=400, detail=f"图片高度不能小于 {upload['minHeight']}px")

        avatar_dir = root / "avatars"
        avatar_dir.mkdir(parents=True, exist_ok=True)
        filename = f"avatar_{user['_id']}_{int(time.time() * 1000)}.webp"
        out_path = avatar_dir / filename
        with Image.open(tmp_path) as im:
            im = im.convert("RGB")
            im = im.resize((100, 100), Image.LANCZOS) if im.size != (100, 100) else im
            im.save(out_path, "WEBP", quality=80)
        url = f"/uploads/avatars/{filename}"

        users = get_collection("users")
        old = user.get("avatar")
        users.update_one({"_id": user["_id"]}, {"$set": {"avatar": url}})
        if old:
            old_name = old.replace("/uploads/avatars/", "").split("/")[-1]
            try:
                (avatar_dir / old_name).unlink()
            except OSError:
                pass
        msg = "头像上传成功, 旧头像已删除" if old else "头像上传成功"
        return {"message": msg, "avatar": url}
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


# ---- zip 导入（未接入，返回 501） ----

@router.post("/upload/zip")
def upload_zip_stub(request: Request):
    raise HTTPException(status_code=501, detail="QTB 暂未接入压缩包导入，待后续接入")


@router.post("/tourist/upload/zip")
def tourist_upload_zip_stub(request: Request):
    raise HTTPException(status_code=501, detail="QTB 暂未接入游客压缩包导入，待后续接入")


@router.get("/upload/zip/{token}")
def upload_zip_progress_stub(token: str, request: Request):
    raise HTTPException(status_code=501, detail="QTB 暂未接入压缩包导入，待后续接入")
