"""移植 server/src/routes/parse.js —— 链接解析与小红书导入。

已移植（DB / 本地可测）：
- GET  /api/parse/config                       解析服务状态
- POST /api/parse/check-imported               按 originUrl 批量查重
- POST /api/parse/xhs-import/config            XHS 服务配置 + 备用存储源
- POST /api/parse/xhs-import/commit            小红书 notes 直链/备份入库
- GET  /api/parse/xhs-import/receive-records   接收记录列表
- POST /api/parse/xhs-import/receive           推送接收（XHS_PUSH_SECRET 鉴权）

未移植（返回 501）：cloud-import（云端导入，依赖 QTB 尚未接入的
云端存储层）。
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
from loguru import logger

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
            if s and s.get("enabled") and s.get("type") == "b2":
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


def _download_image_bytes(image_url: str) -> bytes | None:
    import urllib.request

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
        logger.warning("xhs-import download failed {}: {}", image_url[:80], last_error)
    return data


def _b2_cfg_from_configs(source_id: str | None = None) -> dict:
    """从 configs.storage.sources 中挑一个可用的 B2 源（指定源 > 默认源 > 首个可用 B2）。"""
    conf = get_collection("configs").find_one() or {}
    storage = conf.get("storage") or {}
    base_b2 = storage.get("b2") if isinstance(storage.get("b2"), dict) else {}
    default_id = storage.get("defaultSourceId")
    sources = [s for s in (storage.get("sources") or []) if isinstance(s, dict)]
    wanted: list[dict] = []
    want_id = str(source_id or "").strip()
    if want_id:
        wanted.extend(s for s in sources if str(s.get("id") or "") == want_id)
    if default_id:
        wanted.extend(s for s in sources if s.get("id") == default_id)
    wanted.extend(sources)
    seen: set[str] = set()
    for source in wanted:
        sid = str(source.get("id") or "")
        if sid in seen:
            continue
        seen.add(sid)
        if source.get("type") != "b2" or not source.get("enabled"):
            continue
        src_b2 = source.get("b2") if isinstance(source.get("b2"), dict) else {}
        # 源自身配置完整时不再混入顶层 legacy b2，避免 cdnProvider/cdnBases 串到别的桶
        cfg = {**src_b2, "sourceId": sid} if src_b2 else {**base_b2, "sourceId": sid}
        if (cfg.get("publicBase") or "").strip() and (cfg.get("applicationKey") or "").strip():
            return cfg
    return {}


def _upload_xhs_original_b2(data: bytes, ext: str, b2_cfg: dict) -> str:
    """把小红书导入的原图字节上传到 B2，返回公开原图 URL（按内容 md5 命名）。"""
    from backend.app.qtb.stb import b2storage

    safe_ext = (ext or "jpg").lower()
    if safe_ext not in ("jpg", "jpeg", "png", "webp", "gif"):
        safe_ext = "jpg"
    key = f"xhs/xhs-import-{hashlib.md5(data).hexdigest()}.{safe_ext}"
    b2storage.upload_bytes(b2_cfg, key, data, b2storage.content_type_for(safe_ext))
    return b2storage.public_url(b2_cfg, key)


def _make_thumb_url(data: bytes, width: int, height: int, fallback: str,
                    b2_cfg: dict | None = None) -> str:
    """生成缩略图并上传到指定/B2 源（默认源优先）；失败时退化为回退链接。"""
    try:
        import io
        import time

        from PIL import Image

        from backend.app.qtb.stb import b2storage

        cfg = b2_cfg if b2_cfg is not None else _b2_cfg_from_configs()
        if not cfg:
            return fallback
        with Image.open(io.BytesIO(data)) as im:
            thumb = im.convert("RGB") if im.mode not in ("RGB", "RGBA") else im
            thumb.thumbnail((max(1, width // 2), max(1, height // 2)))
            buf = io.BytesIO()
            thumb.save(buf, "JPEG", quality=80)
        key = f"thumbnails/thumb_{int(time.time() * 1000)}.jpg"
        b2storage.upload_bytes(cfg, key, buf.getvalue(), "image/jpeg")
        return b2storage.public_url(cfg, key)
    except Exception as exc:
        logger.warning("xhs-import thumb upload failed: {}", exc)
        return fallback


def _warm_thumb_async(thumb_url: str) -> None:
    """入库后预热缩略图：源站缓存 + EdgeOne 边缘缓存，避免首个访客等冷回源。"""
    url = str(thumb_url or "").strip()
    if not url.startswith("http"):
        return
    base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    proxy = ""
    if base:
        from urllib.parse import quote

        proxy = base + "/api/notes/assets/thumb?url=" + quote(url, safe="")

    def run() -> None:
        try:
            from backend.app.api.notes import _ensure_thumb
            from backend.app.services.thumb_settings import load_thumb_settings

            settings = load_thumb_settings()
            if settings.get("enabled", True):
                width = int(settings.get("listWidth") or 480)
                quality = max(50, min(85, int(settings.get("quality") or 80)))
                _ensure_thumb(url, width, quality, "x")
            if proxy:
                import urllib.request

                request = urllib.request.Request(proxy, headers={"User-Agent": "parse-thumb-warm"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    response.read(1024)
        except Exception:  # noqa: BLE001 - 预热失败不影响入库
            pass

    import threading

    threading.Thread(target=run, daemon=True, name="parse-thumb-warm").start()


_VIDEO_EXTS = ("mp4", "mov", "m4v", "webm", "mkv", "avi")


def _download_video_file(video_url: str, dest: Path, *, max_bytes: int, referer: str = "", timeout: int = 120) -> int:
    """流式下载视频到本地文件，返回字节数；超过上限抛 ValueError。"""
    import urllib.request

    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
        "Accept": "video/*,*/*;q=0.8",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(video_url, headers=headers)
    total = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        declared = int(resp.headers.get("Content-Length") or 0)
        if declared and declared > max_bytes:
            raise ValueError("视频大小超过上限")
        with open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("视频大小超过上限")
                fh.write(chunk)
    return total


def _file_md5_sha1(path: Path) -> tuple[str, str]:
    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            md5.update(chunk)
            sha1.update(chunk)
    return md5.hexdigest(), sha1.hexdigest()


def _probe_video_and_poster(path: Path, poster_path: Path) -> tuple[int, int, int]:
    """用 OpenCV 探测视频宽高/时长并抽取首帧保存为 JPEG 封面；失败返回 0。"""
    try:
        import cv2
    except Exception:
        return 0, 0, 0
    capture = None
    try:
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            return 0, 0, 0
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = int(round(frames / fps)) if fps > 0 and frames > 0 else 0
        for position in (1, max(0, frames // 10), 0):
            capture.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, frame = capture.read()
            if ok and frame is not None and frame.size:
                fh, fw = frame.shape[:2]
                if fw > 640:
                    frame = cv2.resize(frame, (640, max(1, int(fh * 640 / fw))), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(poster_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
                break
        return width, height, duration
    except Exception as exc:  # noqa: BLE001
        logger.warning("xhs-import video probe failed: {}", exc)
        return 0, 0, 0
    finally:
        if capture is not None:
            capture.release()


def _store_xhs_video(video_url, album, user, tags, note_title, note_url, index, remarks,
                     author_name, author_id, source_id=None):
    """下载并保存推送的视频到 STB 相册（B2 优先，失败回退本地 /uploads）。"""
    import shutil
    import uuid

    images = get_collection("images")
    config = get_collection("configs").find_one({}) or {}
    max_video_mb = int((config.get("parse") or {}).get("maxVideoSizeMb") or 500)
    max_bytes = max(1, max_video_mb) * 1024 * 1024
    root = _uploads_root()
    tmp_dir = root / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    tmp_path = tmp_dir / f"xhs_video_{token}.bin"
    poster_path = tmp_dir / f"xhs_video_{token}.jpg"
    try:
        try:
            size = _download_video_file(
                video_url, tmp_path, max_bytes=max_bytes, referer=note_url or video_url
            )
        except Exception as exc:  # noqa: BLE001
            return {"status": "failed", "error": f"视频下载失败：{exc}"}
        if not size:
            return {"status": "failed", "error": "视频下载失败"}
        md5, sha1 = _file_md5_sha1(tmp_path)
        existing = images.find_one({"md5": md5})
        if existing:
            return {"status": "skipped", "reason": "已存在相同视频", "id": str(existing.get("_id"))}
        ext = _url_ext(video_url)
        if ext not in _VIDEO_EXTS:
            ext = "mp4"
        try:
            base_name = os.path.basename(urlparse(video_url).path)
        except Exception:
            base_name = ""
        display_name = (base_name or f"xhs_{_ts36()}_{index}.{ext}")[:120]
        width, height, duration = _probe_video_and_poster(tmp_path, poster_path)
        has_poster = poster_path.is_file() and poster_path.stat().st_size > 0
        b2_cfg = _b2_cfg_from_configs(source_id)
        stored_url = ""
        thumb = ""
        stored_type = "local"
        source_key = ""
        if b2_cfg:
            from backend.app.qtb.stb import b2storage

            try:
                source_key = f"xhs/xhs-video-{md5}.{ext}"
                b2storage.upload_file(b2_cfg, source_key, tmp_path, b2storage.content_type_for(ext))
                stored_url = b2storage.public_url(b2_cfg, source_key)
                if has_poster:
                    thumb_key = f"thumbnails/video-{md5}.jpg"
                    b2storage.upload_file(b2_cfg, thumb_key, poster_path, "image/jpeg")
                    thumb = b2storage.public_url(b2_cfg, thumb_key)
                stored_type = "b2"
            except Exception as exc:  # noqa: BLE001
                logger.warning("xhs-import video upload failed {}: {}", video_url[:80], exc)
                stored_url = ""
        if not stored_url:
            video_dir = root / "videos"
            video_dir.mkdir(parents=True, exist_ok=True)
            filename = f"xhs_video_{md5}.{ext}"
            shutil.copyfile(tmp_path, video_dir / filename)
            stored_url = f"/uploads/videos/{filename}"
            if has_poster:
                thumb_dir = root / "thumbnails"
                thumb_dir.mkdir(parents=True, exist_ok=True)
                thumb_name = f"video_{md5}.jpg"
                shutil.copyfile(poster_path, thumb_dir / thumb_name)
                thumb = f"/uploads/thumbnails/{thumb_name}"
            stored_type = "local"
        doc = {
            "name": display_name, "filename": display_name, "url": stored_url, "thumb": thumb,
            "md5": md5, "sha1": sha1, "type": stored_type,
            "width": width, "height": height, "duration": duration,
            "size": size, "ip": user.get("_ip") or "", "filePath": stored_url,
            "user": user.get("_id"), "album": album.get("_id"), "isPublic": True, "status": "approved",
            "source": "parse", "platform": "xhs", "originUrl": video_url,
            "authorName": author_name or None, "authorId": author_id or None,
            "sourcePageUrl": note_url or None, "sourcePageTitle": note_title or None,
            "originAlt": str(note_title)[:300] if note_title else None,
            "tags": tags or [], "remarks": remarks or "", "capturedAt": _now(), "createdAt": _now(),
            "mediaType": "video", "date": int(_now().timestamp() * 1000),
        }
        if stored_type == "b2" and b2_cfg:
            doc["storageSourceId"] = b2_cfg.get("sourceId")
        res = images.insert_one(doc)
        doc["_id"] = res.inserted_id
        return {"status": "success", "id": str(res.inserted_id), "name": display_name, "_doc": doc}
    finally:
        for path in (tmp_path, poster_path):
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass


def _store_xhs_link(image_url, album, user, tags, note_title, note_url, index, source_index, remarks,
                    author_name, author_id, source_id=None):
    images = get_collection("images")
    existing_by_origin = images.find_one({"originUrl": image_url})
    if existing_by_origin:
        return {"status": "skipped", "reason": "该图片已导入过", "id": str(existing_by_origin.get("_id"))}

    data = _download_image_bytes(image_url)
    if data:
        md5 = hashlib.md5(data).hexdigest()
        if images.find_one({"md5": md5}):
            return {"status": "skipped", "reason": "已存在相同图片"}
        width = height = 0
        try:
            import io

            from PIL import Image

            with Image.open(io.BytesIO(data)) as im:
                width, height = im.size
        except Exception:
            pass
        ext = _url_ext(image_url)
        try:
            base_name = os.path.basename(urlparse(image_url).path)
        except Exception:
            base_name = ""
        display_name = (base_name or f"xhs_{_ts36()}_{index}.{ext}")[:120]
        b2_cfg = _b2_cfg_from_configs(source_id)
        stored_url = ""
        if b2_cfg:
            try:
                stored_url = _upload_xhs_original_b2(data, ext, b2_cfg)
            except Exception as exc:
                logger.warning("xhs-import original upload failed {}: {}", image_url[:80], exc)
        thumb = _make_thumb_url(data, width or 400, height or 400, stored_url or image_url, b2_cfg=b2_cfg)
        _warm_thumb_async(thumb)
        doc = {
            "name": display_name, "filename": display_name, "url": stored_url or image_url, "thumb": thumb,
            "md5": md5, "sha1": hashlib.sha1(data).hexdigest(), "type": "b2" if stored_url else "cloud",
            "width": width, "height": height, "ip": user.get("_ip") or "", "size": len(data),
            "filePath": stored_url or image_url,
            "user": user.get("_id"), "album": album.get("_id"), "isPublic": True, "status": "approved",
            "source": "parse", "platform": "xhs", "originUrl": image_url,
            "authorName": author_name or None, "authorId": author_id or None,
            "sourcePageUrl": note_url or None, "sourcePageTitle": note_title or None,
            "sourceIndex": source_index if isinstance(source_index, int) else (index if isinstance(index, int) else None),
            "sourceImageId": extract_xhs_image_id(image_url) or None,
            "originAlt": str(note_title)[:300] if note_title else None,
            "tags": tags or [], "remarks": remarks or "", "capturedAt": _now(), "createdAt": _now(),
            "mediaType": "image", "date": int(_now().timestamp() * 1000),
        }
        if stored_url:
            doc["storageSourceId"] = b2_cfg.get("sourceId")
        res = images.insert_one(doc)
        doc["_id"] = res.inserted_id
        return {"status": "success", "id": str(res.inserted_id), "name": display_name,
                "linkOnly": not bool(stored_url), "_doc": doc}

    md5 = _image_md5_by_url(image_url)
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
        "tags": tags or [], "remarks": remarks or "", "capturedAt": _now(), "createdAt": _now(),
        "mediaType": "image", "date": int(_now().timestamp() * 1000),
    }
    res = images.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"status": "success", "id": str(res.inserted_id), "name": display_name, "linkOnly": True,
            "_doc": doc}


def _store_xhs_backup(image_url, album, user, tags, note_title, note_url, index, source_index,
                      remarks, author_name, author_id, source_id=None):
    images = get_collection("images")
    url_md5 = _image_md5_by_url(image_url)
    existing = images.find_one({"md5": url_md5})
    if existing:
        return {"status": "skipped", "reason": "已存在相同链接", "id": str(existing.get("_id"))}
    ext = _url_ext(image_url)
    filename = f"xhs_{_ts36()}_{index}.{ext}"
    data = _download_image_bytes(image_url)
    if not data:
        return {"status": "failed", "error": "图片下载失败"}
    md5 = hashlib.md5(data).hexdigest()
    if md5 != url_md5:
        existing = images.find_one({"md5": md5})
        if existing:
            return {"status": "skipped", "reason": "已存在相同图片", "id": str(existing.get("_id"))}
    width = height = 0
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
    except Exception:
        pass
    b2_cfg = _b2_cfg_from_configs(source_id)
    if b2_cfg:
        try:
            url = _upload_xhs_original_b2(data, ext, b2_cfg)
        except Exception as exc:
            logger.warning("xhs-import backup upload failed {}: {}", image_url[:80], exc)
            return {"status": "failed", "error": f"B2 上传失败 {exc}"}
        thumb = _make_thumb_url(data, width or 400, height or 400, url, b2_cfg=b2_cfg)
        _warm_thumb_async(thumb)
        stored_type = "b2"
    else:
        root = _uploads_root()
        root.mkdir(parents=True, exist_ok=True)
        dest = root / filename
        try:
            dest.write_bytes(data)
        except OSError as exc:
            return {"status": "failed", "error": f"保存失败 {exc}"}
        url = f"/uploads/{filename}"
        thumb = url
        stored_type = "local"
    doc = {
        "name": filename, "filename": filename, "url": url, "thumb": thumb,
        "md5": md5, "sha1": hashlib.sha1(data).hexdigest(), "type": stored_type,
        "width": width, "height": height, "ip": user.get("_ip") or "", "size": len(data),
        "filePath": url, "user": user.get("_id"), "album": album.get("_id"),
        "isPublic": True, "status": "approved", "source": "parse", "platform": "xhs",
        "originUrl": image_url, "authorName": author_name or None, "authorId": author_id or None,
        "sourcePageUrl": note_url or None, "sourcePageTitle": note_title or None,
        "sourceIndex": source_index if isinstance(source_index, int) else (index if isinstance(index, int) else None),
        "sourceImageId": extract_xhs_image_id(image_url) or None,
        "originAlt": str(note_title)[:300] if note_title else None,
        "tags": tags or [], "remarks": remarks or "", "capturedAt": _now(), "createdAt": _now(),
        "mediaType": "image", "date": int(_now().timestamp() * 1000),
    }
    if stored_type == "b2":
        doc["storageSourceId"] = b2_cfg.get("sourceId")
    res = images.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"status": "success", "id": str(res.inserted_id), "_doc": doc}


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
    backup_source_id = _str(body.get("backupSourceId"))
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
                    outcome = _store_xhs_backup(image_url, album, user, source_id=backup_source_id, **kwargs)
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

        # 视频作品：图片墙/推送里选的视频也一并存入 STB 相册（mediaType=video）
        video_urls = note.get("video_urls") if isinstance(note.get("video_urls"), list) else []
        for v_index, raw_video in enumerate(video_urls):
            video_url = str(raw_video or "").strip()
            if not video_url.startswith(("http://", "https://")) or video_url in seen:
                if video_url:
                    skipped += 1
                continue
            seen.add(video_url)
            try:
                outcome = _store_xhs_video(
                    video_url, album, owner,
                    tags=note_tags, note_title=note.get("title"), note_url=note.get("note_url"),
                    index=len(urls) + v_index,
                    remarks=str(note.get("content") or note.get("title") or "")[:2000],
                    author_name=note.get("author_name"), author_id=note.get("author_id"),
                )
            except Exception as exc:  # noqa: BLE001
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


# ---- 通用分享解析（对齐 parse.js：/parse/ 与 /parse/store）----

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_XHS_API_DEFAULT = "https://jxapi.wo58.cn/xhs"
_XHS_CI_CATEGORY_PREFIXES = ("notes_pre_post", "spectrum", "note_pre_post_uhdr")


def _guess_platform(raw: str) -> str:
    lower = str(raw or "").lower()
    try:
        host = urlparse(raw).hostname.lower() if urlparse(raw).hostname else ""
    except Exception:
        host = ""
    if "douyin" in host or "iesdouyin" in lower:
        return "douyin"
    if "kuaishou" in host or "ksurl" in lower:
        return "kuaishou"
    if "xiaohongshu" in host or "xhslink" in host:
        return "xhs"
    if "bilibili" in host or "b23.tv" in host:
        return "bilibili"
    if "weibo" in host:
        return "weibo"
    if "ixigua" in host or "toutiao" in host:
        return "toutiao"
    if "pipix" in host:
        return "pipix"
    if "huoshan" in host:
        return "huoshan"
    if "zhihu" in host:
        return "zhihu"
    if "shipinhao" in host:
        return "shipinhao"
    if "qq.com" in host or "weixin" in host:
        return "weixin"
    if "youtube" in host:
        return "youtube"
    if "tiktok" in host:
        return "tiktok"
    return host or "other"


def _xhs_image_to_direct(raw_url) -> str:
    value = str(raw_url or "").strip()
    if not value:
        return ""
    try:
        from urllib.parse import urlparse as _urlparse

        u = _urlparse(value)
        if u.hostname != "xhscdn.com" and not (u.hostname or "").endswith(".xhscdn.com"):
            return value
        m = re.search(r"/(notes_pre_post|note_pre_post_uhdr|spectrum)/[A-Za-z0-9]+", u.path)
        if not m:
            return value
        return f"https://ci.xiaohongshu.com{m.group(0)}"
    except Exception:
        return value


def _xhs_fallback_url(url: str) -> str:
    try:
        from urllib.parse import urlparse as _urlparse

        u = _urlparse(url)
        if (u.hostname or "") != "ci.xiaohongshu.com":
            return ""
        m = re.match(r"^/(notes_pre_post|note_pre_post_uhdr|spectrum)/([^/]+?)(?:\.jpg)?$", u.path)
        if not m:
            return ""
        return f"https://ci.xiaohongshu.com/{m.group(1)}/{m.group(2)}"
    except Exception:
        return ""


def _extract_share_url(text) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    if re.match(r"^https?://", value, re.I) and not re.search(r"\s", value):
        return value
    matches = re.findall(r"https?://[^\s\"'`<>，。！？、；：）】」』]+", value, re.I)
    if not matches:
        return value
    for candidate in matches:
        if re.search(r"xhslink\.|xiaohongshu\.com", candidate, re.I):
            return candidate
    return matches[0]


def _get_parse_base():
    config = get_collection("configs").find_one() or {}
    parse_cfg = config.get("parse") or {}
    base = _str(parse_cfg.get("baseUrl") or os.getenv("PARSE_BASE_URL"))
    return config, base.rstrip("/")


def _expand_xhs_short_url(url: str) -> str:
    if not re.search(r"xhslink\.|link\.xiaohongshu\.com", url, re.I):
        return url
    import httpx

    try:
        resp = httpx.head(
            url,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15"},
            timeout=10,
        )
        final_url = str(resp.url) if resp.url else ""
        if final_url and final_url != url and re.search(r"xiaohongshu\.com", final_url, re.I):
            return final_url
    except Exception:
        pass
    return url


def _request_xhs_parse(url: str, fmt: str, endpoint: str):
    import httpx

    is_get = fmt == "get"
    try:
        if is_get:
            resp = httpx.get(
                endpoint,
                params={"url": url},
                headers={"User-Agent": _UA},
                timeout=25,
            )
        else:
            is_json = fmt == "json"
            resp = httpx.post(
                endpoint,
                json={"url": url} if is_json else None,
                data=None if is_json else {"url": url},
                headers={
                    "User-Agent": _UA,
                    **({} if is_json else {"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"}),
                },
                timeout=25,
            )
        text = resp.text
        if resp.status_code != 200:
            return {"ok": False, "error": f"专用解析接口返回 {resp.status_code}：{text[:200]}" if text else f"专用解析接口返回 {resp.status_code}"}
        try:
            json_data = resp.json()
        except Exception:
            return {"ok": False, "error": "专用解析接口返回非标准 JSON"}
        if json_data.get("code") is not None and int(json_data.get("code")) != 200:
            return {"ok": False, "error": f"专用解析失败：{json_data.get('msg')}" if json_data.get("msg") else f"专用解析返回 code {json_data.get('code')}"}
        if not isinstance(json_data.get("data"), dict):
            return {"ok": False, "error": json_data.get("msg") or "专用解析无数据，链接可能失效或受平台风控"}
        return {"ok": True, "json": json_data}
    except Exception as error:
        return {"ok": False, "error": f"专用解析请求失败：{error}"}


def _parse_jxapi_share_url(share_url: str, endpoint: str) -> dict:
    target = str(endpoint or _XHS_API_DEFAULT).rstrip("/")
    expanded = _expand_xhs_short_url(share_url)
    result = _request_xhs_parse(expanded, "get", target)
    if not result["ok"]:
        first_error = result
        result = _request_xhs_parse(expanded, "json", target)
        if not result["ok"]:
            fallback = _request_xhs_parse(expanded, "form", target)
            result = fallback if fallback["ok"] else first_error
    if not result["ok"]:
        raise HTTPException(status_code=502, detail=result["error"])
    payload = result["json"]["data"]
    raw_images_raw = payload.get("images") or []
    raw_cover = ""
    if raw_images_raw:
        first = raw_images_raw[0]
        raw_cover = first if isinstance(first, str) else (first.get("url") or "")
    raw_images = [
        item if isinstance(item, str) else (item.get("url") or item.get("src") or "")
        for item in raw_images_raw
        if item
    ]
    normalized = {
        "platform": _guess_platform(share_url),
        "title": payload.get("title") or "",
        "author": (payload.get("author").get("name") if isinstance(payload.get("author"), dict) else payload.get("author")) or "",
        "videoUrl": payload.get("url") or payload.get("video") or "",
        "coverUrl": _xhs_image_to_direct(raw_cover) if raw_cover else "",
        "coverOrigin": raw_cover or "",
        "images": [_xhs_image_to_direct(item) for item in raw_images],
        "origins": raw_images,
        "musicUrl": "",
    }
    if not normalized["videoUrl"] and not normalized["coverUrl"] and not normalized["images"]:
        raise HTTPException(status_code=422, detail="未能解析出媒体内容，请检查链接是否有效")
    return normalized


def _normalize_result(data, share_url: str) -> dict:
    payload = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else data
    payload = payload or {}
    raw_cover = payload.get("cover_url") or payload.get("coverUrl") or ""
    raw_images = []
    for item in payload.get("images") or []:
        if isinstance(item, str):
            raw_images.append(item)
        elif isinstance(item, dict):
            raw_images.append(item.get("url") or item.get("src") or "")
    raw_images = [item for item in raw_images if item]
    author = payload.get("author")
    if isinstance(author, dict):
        author = author.get("nickname") or author.get("name") or ""
    return {
        "platform": _guess_platform(share_url),
        "title": payload.get("title") or "",
        "author": author or "",
        "videoUrl": payload.get("video_url") or payload.get("videoUrl") or "",
        "coverUrl": _xhs_image_to_direct(raw_cover) if raw_cover else "",
        "coverOrigin": raw_cover or "",
        "images": [_xhs_image_to_direct(item) for item in raw_images],
        "origins": raw_images,
        "musicUrl": payload.get("music_url") or "",
    }


def _run_ichq_parse(share_url: str, config, fallback_base: str, endpoint=None, credentials=None) -> dict:
    import base64

    import httpx

    base = str(endpoint or fallback_base or "").rstrip("/")
    if not base:
        raise HTTPException(status_code=501, detail="解析服务未配置")
    headers = {"User-Agent": _UA}
    source = credentials or (config.get("parse") or {})
    if source.get("username") and source.get("password"):
        token = base64.b64encode(f"{source.get('username')}:{source.get('password')}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    try:
        resp = httpx.get(
            f"{base}/video/share/url/parse",
            params={"url": share_url},
            headers=headers,
            timeout=30,
        )
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"解析服务连接失败：{error}")
    if resp.status_code in (401, 403):
        raise HTTPException(status_code=502, detail="解析服务凭据错误，请联系管理员检查配置")
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"解析服务返回 {resp.status_code}：{resp.text[:200]}")
    try:
        data = resp.json()
    except Exception:
        raise HTTPException(status_code=502, detail="解析服务返回非标准 JSON")
    result = _normalize_result(data, share_url)
    if not result["videoUrl"] and not result["coverUrl"] and not result["images"]:
        raise HTTPException(status_code=422, detail="未能解析出媒体内容，请检查链接是否有效")
    return result


def _match_parse_rules(share_url: str, rules) -> list:
    if not rules:
        return []
    try:
        host = (urlparse(share_url).hostname or "").lower()
    except Exception:
        return []
    platform = _guess_platform(share_url)
    matched = []
    for rule in rules:
        if not rule or rule.get("enabled") is False:
            continue
        patterns = [p.strip() for p in str(rule.get("pattern") or "").lower().split(",") if p.strip()]
        if not patterns:
            continue
        if any(p == "*" or p == platform or (host and p in host) for p in patterns):
            matched.append(rule)
    return matched


def _parse_share_url(raw_input, config, base: str) -> dict:
    share_url = _extract_share_url(raw_input)
    if not share_url or not re.match(r"^https?://", share_url, re.I):
        raise HTTPException(status_code=400, detail="请粘贴 http(s) 分享链接")
    parse_cfg = (config or {}).get("parse") or {}
    rules = _match_parse_rules(share_url, parse_cfg.get("rules"))
    if rules:
        last_error = None
        for rule in rules:
            try:
                if rule.get("type") == "jxapi":
                    return _parse_jxapi_share_url(share_url, rule.get("endpoint"))
                return _run_ichq_parse(share_url, config, base, rule.get("endpoint"), rule)
            except HTTPException as error:
                if error.status_code == 400:
                    raise
                last_error = error
        raise last_error or HTTPException(status_code=502, detail="解析失败")
    if _guess_platform(share_url) == "xhs":
        return _parse_jxapi_share_url(share_url, os.getenv("XHS_PARSE_API") or _XHS_API_DEFAULT)
    return _run_ichq_parse(share_url, config, base)


@router.post("/parse/")
def parse_root(body: dict, request: Request,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token)
    config, base = _get_parse_base()
    parse_cfg = config.get("parse") or {}
    has_rules = any(r and r.get("enabled") is not False for r in (parse_cfg.get("rules") or []))
    if not base and not has_rules:
        raise HTTPException(status_code=501, detail="解析服务未配置")
    result = _parse_share_url((body or {}).get("url"), config, base)
    public_result = dict(result)
    public_result.pop("origins", None)
    return public_result


def _download_media(url: str, dest_path: Path, referer: str, max_bytes: int, origin_url: str = ""):
    import time

    import httpx

    attempts = [url]
    for candidate in xhs_ci_candidates(url):
        if candidate not in attempts:
            attempts.append(candidate)
    fallback = _xhs_fallback_url(url)
    if fallback and fallback not in attempts:
        attempts.append(fallback)
    if origin_url and origin_url != url and origin_url not in attempts:
        attempts.append(origin_url)
    last_error = None
    for attempt in attempts:
        for try_index in range(1, 4):
            try:
                with httpx.stream(
                    "GET",
                    attempt,
                    headers={"User-Agent": _UA, "Referer": referer or ""},
                    timeout=120,
                    follow_redirects=True,
                ) as resp:
                    if resp.status_code != 200:
                        error = RuntimeError(f"媒体下载失败：HTTP {resp.status_code}")
                        error.status = resp.status_code
                        raise error
                    content_type = (resp.headers.get("content-type") or "").lower()
                    if "text/html" in content_type or "application/json" in content_type:
                        error = RuntimeError("媒体内容为空（返回网页）" if "text/html" in content_type else "媒体内容为空（返回 JSON）")
                        error.invalid_media = True
                        raise error
                    received = 0
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(dest_path, "wb") as handle:
                        for chunk in resp.iter_bytes():
                            received += len(chunk)
                            if max_bytes and received > max_bytes:
                                handle.close()
                                raise RuntimeError("文件超过大小上限")
                            handle.write(chunk)
                    if dest_path.stat().st_size == 0:
                        raise RuntimeError("媒体内容为空（无数据），已忽略")
                    return dest_path.stat()
            except Exception as error:
                last_error = error
                status = getattr(error, "status", 0) or 0
                if getattr(error, "invalid_media", False):
                    raise HTTPException(status_code=422, detail=str(error))
                transient = status in (408, 429) or status >= 500 or re.search(
                    r"timeout|timed out|abort|econn|enotfound|eai_again|socket|network|fetch failed",
                    str(error), re.I,
                )
                if status == 404:
                    break
                if not transient or try_index >= 3:
                    if status:
                        raise HTTPException(status_code=502, detail=str(error))
                    raise HTTPException(status_code=502, detail=f"媒体下载失败：{error}")
                time.sleep(try_index)
    raise HTTPException(status_code=502, detail=f"媒体下载失败：{last_error}")


def _media_ext(url: str, content_type: str, fallback: str) -> str:
    try:
        ext = Path(urlparse(url).path).suffix.lower().lstrip(".")
        if re.match(r"^(jpe?g|png|webp|gif|avif|mp4|mov|webm|m4v)$", ext):
            return "jpg" if ext == "jpeg" else ext
    except Exception:
        pass
    ct = str(content_type or "").lower()
    if "png" in ct:
        return "png"
    if "webp" in ct:
        return "webp"
    if "gif" in ct:
        return "gif"
    if "mp4" in ct:
        return "mp4"
    if "webm" in ct:
        return "webm"
    return fallback


def _sanitize_filename(name, fallback: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "")).strip()[:80]
    return cleaned or fallback


@router.post("/parse/store")
def parse_store(body: dict, request: Request,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    import io

    from starlette.datastructures import UploadFile

    from backend.app.qtb.stb.routers.upload import _handle_upload

    user = _user(request, authorization, x_stb_service_token)
    b = body or {}
    url = _str(b.get("url"))
    items = b.get("items")
    album_id = _str(b.get("albumId")) or None
    is_public = str(b.get("isPublic") if b.get("isPublic") is not None else "true").lower() != "false"

    config, base = _get_parse_base()
    if not base:
        raise HTTPException(status_code=501, detail="解析服务未配置")
    if not isinstance(items) or not items:
        raise HTTPException(status_code=400, detail="请勾选要存入的媒体")

    if album_id:
        try:
            album_oid = ObjectId(album_id)
        except Exception:
            raise HTTPException(status_code=400, detail="目标相册不存在或不属于你")
        album = get_collection("albums").find_one({"_id": album_oid, "user": user["_id"]})
        if not album:
            raise HTTPException(status_code=400, detail="目标相册不存在或不属于你")

    result = _parse_share_url(url, config, base)

    selected = []
    if any((item or {}).get("type") == "video" for item in items) and result["videoUrl"]:
        if result["videoUrl"]:
            selected.append({"type": "video", "index": 0, "mediaUrl": result["videoUrl"], "originUrl": result["videoUrl"]})
    if any((item or {}).get("type") == "cover" for item in items) and result["coverUrl"]:
        selected.append({"type": "cover", "index": 0, "mediaUrl": result["coverUrl"], "originUrl": result.get("coverOrigin") or result["coverUrl"]})
    for item in items:
        if (item or {}).get("type") == "image":
            index = int(item.get("index") or 0)
            if index < len(result["images"]):
                selected.append({
                    "type": "image",
                    "index": index,
                    "mediaUrl": result["images"][index],
                    "originUrl": (result["origins"][index] if index < len(result["origins"]) else result["images"][index]),
                })
    if not selected:
        raise HTTPException(status_code=400, detail="所选媒体在解析结果中不存在，请重新解析")

    upload_conf = config.get("upload") or {}
    max_video_mb = (config.get("parse") or {}).get("maxVideoSizeMb") or 500
    max_image_bytes = int(upload_conf.get("maxSize") or 5) * 1024 * 1024
    platform = result["platform"]
    succeeded = []
    failed = []

    for entry in selected:
        import tempfile

        try:
            if entry["type"] == "video":
                raise HTTPException(status_code=501, detail="QTB 视频入库待接入")
            with tempfile.NamedTemporaryFile(prefix="parse_", suffix=".bin", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                _download_media(entry["mediaUrl"], tmp_path, url, max_image_bytes, entry.get("originUrl") or "")
                data = tmp_path.read_bytes()
            finally:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            ext = _media_ext(entry["mediaUrl"], "", "jpg")
            original_name = (
                f"{_sanitize_filename(result['title'], 'cover')}.jpg"
                if entry["type"] == "cover"
                else f"{_sanitize_filename(result['title'], 'image')}_{entry['index']}.{ext}"
            )
            pseudo = UploadFile(filename=original_name, file=io.BytesIO(data))
            form = {"albumId": album_id, "ip": "", "tags": [], "email": "", "isPublic": is_public}
            upload_result = _handle_upload(pseudo, request, form, True, user, x_stb_service_token)
            image = upload_result["image"]
            image_id = image.get("_id")
            updates = {"source": "parse", "platform": platform}
            if entry.get("originUrl"):
                updates["originUrl"] = entry["originUrl"]
            updates["sourcePageUrl"] = url
            updates["sourcePageTitle"] = result.get("title") or None
            updates["sourceIndex"] = entry["index"] if entry["type"] == "image" else None
            updates["sourceImageId"] = extract_xhs_image_id(entry.get("originUrl") or entry["mediaUrl"]) or None
            updates["sourceImageCount"] = len(result["images"]) if result["images"] else None
            if image_id:
                get_collection("images").update_one({"_id": ObjectId(image_id)}, {"$set": updates})
                image.update(updates)
            succeeded.append({
                "_id": image_id,
                "url": image.get("url"),
                "name": image.get("name"),
                "type": image.get("type"),
                "source": "parse",
                "platform": platform,
            })
        except HTTPException as error:
            failed.append({"index": entry["index"], "type": entry["type"], "error": error.detail})
        except Exception as error:
            failed.append({"index": entry["index"], "type": entry["type"], "error": str(error)})

    return {"succeeded": succeeded, "failed": failed}


# ---- 外部依赖：501 ----

def _stub(detail):
    def _handler(*args, **kwargs):
        raise HTTPException(status_code=501, detail=detail)
    return _handler


def _require_admin_stub(request, authorization, service_token):
    _user(request, authorization, service_token, need_admin=True)


@router.post("/parse/admin/resolve")
def parse_admin_resolve(body: dict, request: Request,
                        authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token, need_admin=True)
    config, base = _get_parse_base()
    parse_cfg = config.get("parse") or {}
    has_rules = any(r and r.get("enabled") is not False for r in (parse_cfg.get("rules") or []))
    if not base and not has_rules:
        raise HTTPException(status_code=501, detail="解析服务未配置")
    result = _parse_share_url((body or {}).get("url"), config, base)
    return {
        "platform": result.get("platform"),
        "title": result.get("title"),
        "author": result.get("author"),
        "coverUrl": result.get("coverUrl"),
        "coverOrigin": result.get("coverOrigin"),
        "videoUrl": result.get("videoUrl"),
        "images": result.get("images"),
        "origins": result.get("origins"),
    }


def _import_web_image(image_url_raw, alt, index, source_url, page_title, album, is_public,
                      request, user, service_token, max_bytes, seen, force=False):
    import hashlib
    import io
    import tempfile

    from fastapi import UploadFile

    from backend.app.qtb.stb.routers.upload import _handle_upload

    image_url = _to_original_image_url(image_url_raw)
    item_base = {"index": index, "url": image_url}
    if image_url in seen:
        return "skipped", {**item_base, "reason": "本批次内重复"}
    seen.add(image_url)
    images_col = get_collection("images")
    existing = None if force else images_col.find_one({"originUrl": image_url}, {"name": 1, "thumb": 1, "url": 1})
    if existing:
        return "skipped", {
            **item_base,
            "id": str(existing["_id"]),
            "reason": "来源地址已导入过，可查看已有图片确认是否相同",
            "existing": {
                "name": existing.get("name") or "",
                "thumb": existing.get("thumb") or existing.get("url") or "",
            },
        }
    tmp_path = Path(tempfile.gettempdir()) / f"webimp_{_ts36()}_{index}"
    try:
        stat = _download_media(image_url, tmp_path, source_url, max_bytes, image_url)
        digest = hashlib.md5()
        with open(tmp_path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        md5 = digest.hexdigest()
        dup = images_col.find_one({"md5": md5}, {"name": 1, "thumb": 1, "url": 1})
        if dup:
            return "skipped", {
                **item_base,
                "id": str(dup["_id"]),
                "reason": "已存在相同图片，可查看已有图片确认；如判定不同可强制下载",
                "existing": {
                    "name": dup.get("name") or "",
                    "thumb": dup.get("thumb") or dup.get("url") or "",
                },
            }
        ext = _media_ext(image_url, "", "jpg")
        original_name = f"{_sanitize_filename(album['name'], 'album')}_{_ts36()}_{index + 1}.{ext}"
        pseudo = UploadFile(filename=original_name, file=io.BytesIO(tmp_path.read_bytes()))
        form = {
            "albumId": str(album["_id"]),
            "ip": "",
            "tags": [],
            "email": "",
            "isPublic": is_public,
            "md5": md5,
        }
        upload_result = _handle_upload(pseudo, request, form, True, user, service_token)
        image = upload_result["image"]
        image_id = image.get("_id")
        updates = {
            "source": "parse",
            "platform": "web_import",
            "originUrl": image_url,
            "sourcePageUrl": source_url,
            "sourcePageTitle": page_title,
            "originAlt": (str(alt)[:300] if alt else None),
            "sourceIndex": index + 1,
        }
        if image_id:
            images_col.update_one({"_id": ObjectId(image_id)}, {"$set": updates})
            image.update(updates)
        return "success", {**item_base, "id": str(image_id), "name": image.get("name")}
    except HTTPException as error:
        detail = str(error.detail)
        if "内容为空" in detail or "返回网页" in detail or "返回 JSON" in detail:
            return "ignored", {**item_base, "reason": detail}
        return "failed", {**item_base, "error": detail}
    except Exception as error:
        return "failed", {**item_base, "error": str(error)}
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


def _web_import_inputs(body: dict):
    b = body or {}
    raw_url = str(b.get("url") or "").strip()
    if not raw_url:
        raise HTTPException(status_code=400, detail="请提供来源网页地址")
    parsed = urlparse(raw_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="网页地址格式错误")
    list_items = []
    for item in (b.get("imageUrls") or []):
        if isinstance(item, str):
            entry = {"url": item, "alt": ""}
        elif isinstance(item, dict) and isinstance(item.get("url"), str):
            entry = {"url": item["url"], "alt": str(item.get("alt") or "")}
        else:
            entry = None
        if entry and re.match(r"^https?://", entry["url"], re.I):
            list_items.append(entry)
    if not list_items:
        raise HTTPException(status_code=400, detail="请选择要导入的图片")
    if len(list_items) > 1000:
        raise HTTPException(status_code=400, detail="单次最多导入 1000 张图片")
    album_id = str(b.get("albumId") or "")
    if not re.match(r"^[0-9a-fA-F]{24}$", album_id):
        raise HTTPException(status_code=400, detail="目标相册不存在或不属于你")
    config = get_collection("configs").find_one() or {}
    max_bytes = int(((config.get("upload") or {}).get("maxSize") or 5) * 1024 * 1024)
    is_public = str(b.get("isPublic") if b.get("isPublic") is not None else "true").lower() != "false"
    return {
        "source_url": parsed._replace(params="", query="", fragment="").geturl(),
        "page_title": (str(b.get("pageTitle") or "").strip()[:300] or None),
        "items": list_items,
        "album_id": album_id,
        "max_bytes": max_bytes,
        "is_public": is_public,
    }


@router.post("/parse/store-urls")
def parse_store_urls(body: dict, request: Request,
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    user = _user(request, authorization, x_stb_service_token, need_admin=True)
    inputs = _web_import_inputs(body)
    album = get_collection("albums").find_one({"_id": ObjectId(inputs["album_id"]), "user": user["_id"]})
    if not album:
        raise HTTPException(status_code=400, detail="目标相册不存在或不属于你")
    seen = set()
    buckets = {"succeeded": [], "skipped": [], "failed": [], "ignored": []}
    for index, item in enumerate(inputs["items"]):
        status, payload = _import_web_image(
            item["url"], item["alt"], index, inputs["source_url"], inputs["page_title"],
            album, inputs["is_public"], request, user, x_stb_service_token,
            inputs["max_bytes"], seen,
        )
        bucket = {"success": "succeeded", "skipped": "skipped", "failed": "failed", "ignored": "ignored"}[status]
        buckets[bucket].append(payload)
    return buckets


def _import_tasks_coll():
    return get_collection("importtasks")


def _valid_oid(value):
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def _writeback_link_entry(meta: dict, results: list, progress: dict):
    link_url = str((meta or {}).get("linkUrl") or (meta or {}).get("sourceUrl") or "").strip()
    if not link_url:
        return
    succeeded = int((progress or {}).get("succeeded") or 0)
    failed = int((progress or {}).get("failed") or 0)
    skipped = sum(1 for r in results if r.get("status") == "skipped")
    ignored = sum(1 for r in results if r.get("status") == "ignored")
    imported = succeeded + skipped
    total = len(results or [])
    effective_total = max(total - ignored, 0)
    if imported <= 0:
        status = "unimported"
    elif failed > 0 or imported < effective_total:
        status = "partial"
    else:
        status = "imported"
    try:
        get_collection("linkentries").update_one(
            {"url": link_url},
            {"$set": {"status": status, "importedCount": imported, "failedCount": failed,
                      "importedAt": _now() if imported > 0 else None}},
        )
    except Exception:
        pass


def _run_web_import_task(task_id):
    coll = _import_tasks_coll()
    task = coll.find_one({"_id": task_id})
    if not task or task.get("status") == "cancelled":
        return
    coll.update_one({"_id": task_id}, {"$set": {"status": "running", "updatedAt": _now()}})
    try:
        meta = task.get("meta") or {}
        album = get_collection("albums").find_one({"_id": ObjectId(meta.get("albumId")), "user": task.get("createdBy")})
        if not album:
            raise RuntimeError("目标相册不存在或不属于你")
        source_url = str(meta.get("sourceUrl") or "")
        if not re.match(r"^https?://", source_url, re.I):
            raise RuntimeError("来源网页地址无效")
        creator = get_collection("users").find_one({"_id": task.get("createdBy")})
        if not creator:
            raise RuntimeError("未找到执行用户")
        config = get_collection("configs").find_one() or {}
        max_bytes = int(((config.get("upload") or {}).get("maxSize") or 5) * 1024 * 1024)
        results = task.get("results") or []
        progress = task.get("progress") or {"total": len(results), "processed": 0, "succeeded": 0, "failed": 0, "ignored": 0}
        seen = set()

        class _WebImportRequest:
            client = None

        for index, entry in enumerate(results):
            fresh = coll.find_one({"_id": task_id}, {"status": 1})
            if not fresh or fresh.get("status") == "cancelled":
                return
            force = bool(entry.get("forceRequested"))
            if not force and entry.get("status") in ("success", "skipped", "ignored"):
                continue
            status, payload = _import_web_image(
                entry.get("link"), entry.get("alt") or "", index, source_url,
                meta.get("pageTitle"), album, meta.get("isPublic") is not False,
                _WebImportRequest(), creator, None, max_bytes, seen, force,
            )
            entry["status"] = {"success": "success"}.get(status, status)
            entry["forceRequested"] = False
            entry["imageId"] = payload.get("id")
            existing = payload.get("existing") or {}
            entry["existingThumb"] = existing.get("thumb") or ""
            entry["existingName"] = existing.get("name") or ""
            if status == "failed":
                entry["error"] = payload.get("error")
            else:
                entry["error"] = "" if status == "success" else payload.get("reason")
            progress["processed"] = int(progress.get("processed") or 0) + 1
            if status == "success":
                progress["succeeded"] = int(progress.get("succeeded") or 0) + 1
            elif status == "failed":
                progress["failed"] = int(progress.get("failed") or 0) + 1
            elif status == "ignored":
                progress["ignored"] = int(progress.get("ignored") or 0) + 1
            coll.update_one({"_id": task_id}, {"$set": {
                "results": results, "progress": progress, "updatedAt": _now()}})
        current = coll.find_one({"_id": task_id}, {"status": 1})
        if current and current.get("status") != "cancelled":
            final = "completed" if (progress.get("succeeded") or 0) > 0 or (progress.get("failed") or 0) == 0 else "failed"
            coll.update_one({"_id": task_id}, {"$set": {"status": final, "updatedAt": _now()}})
        _writeback_link_entry(meta, results, progress)
    except Exception as error:
        coll.update_one({"_id": task_id}, {"$set": {
            "status": "failed", "meta": {**(task.get("meta") or {}), "error": str(error)},
            "updatedAt": _now()}})


def _web_import_task_action(task_id: str, mode: str, index: int | None = None):
    coll = _import_tasks_coll()
    oid = _valid_oid(task_id)
    if oid is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    task = coll.find_one({"_id": oid, "type": "web", "deletedAt": None})
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.get("status") in ("running", "pending"):
        raise HTTPException(status_code=409, detail="任务正在执行中，请稍后再试")
    results = task.get("results") or []
    if mode == "retry":
        pending = 0
        for entry in results:
            if entry.get("status") == "failed":
                entry.update({"status": "pending", "error": "", "imageId": None})
                pending += 1
        if pending == 0:
            return {"taskId": task_id, "status": task.get("status"), "retried": 0,
                    "message": "没有可重试的失败条目"}
        retried = pending
    else:
        if index is None or index < 0 or index >= len(results):
            raise HTTPException(status_code=404, detail="条目不存在")
        entry = results[index]
        if entry.get("status") != "skipped":
            raise HTTPException(status_code=400, detail="仅已跳过的条目可以强制重新下载")
        entry.update({"status": "pending", "forceRequested": True, "error": "",
                      "imageId": None, "existingThumb": "", "existingName": ""})
        retried = index
    progress = {
        "total": len(results),
        "processed": sum(1 for r in results if r.get("status") in ("success", "skipped", "ignored")),
        "succeeded": sum(1 for r in results if r.get("status") == "success"),
        "failed": 0,
        "ignored": sum(1 for r in results if r.get("status") == "ignored"),
    }
    coll.update_one({"_id": oid}, {"$set": {"results": results, "progress": progress,
                                            "status": "pending", "updatedAt": _now()}})
    import threading

    threading.Thread(target=_run_web_import_task, args=(oid,), daemon=True).start()
    if mode == "retry":
        return {"taskId": task_id, "status": "running", "retried": retried}
    return {"taskId": task_id, "status": "running", "index": index}


@router.post("/parse/web-import")
def parse_web_import(body: dict, request: Request,
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    user = _user(request, authorization, x_stb_service_token, need_admin=True)
    inputs = _web_import_inputs(body)
    album = get_collection("albums").find_one({"_id": ObjectId(inputs["album_id"]), "user": user["_id"]})
    if not album:
        raise HTTPException(status_code=400, detail="目标相册不存在或不属于你")
    now = _now()
    doc = {
        "name": f"网页导入：{inputs['page_title'] or urlparse(inputs['source_url']).hostname}".strip()[:64],
        "type": "web",
        "createdBy": user["_id"],
        "links": [item["url"] for item in inputs["items"]],
        "deletedAt": None,
        "status": "pending",
        "progress": {"total": len(inputs["items"]), "processed": 0, "succeeded": 0, "failed": 0, "ignored": 0},
        "results": [{"link": item["url"], "status": "pending", "alt": item["alt"]} for item in inputs["items"]],
        "meta": {
            "sourceUrl": inputs["source_url"],
            "pageTitle": inputs["page_title"],
            "albumId": str(album["_id"]),
            "albumName": album.get("name"),
            "isPublic": inputs["is_public"],
        },
        "createdAt": now,
        "updatedAt": now,
    }
    import threading

    res = _import_tasks_coll().insert_one(doc)
    threading.Thread(target=_run_web_import_task, args=(res.inserted_id,), daemon=True).start()
    return {"taskId": str(res.inserted_id), "status": "pending", "total": len(inputs["items"])}


@router.post("/parse/web-import/{task_id}/retry")
def parse_web_import_retry(task_id: str, request: Request,
                           authorization: str | None = Header(None),
                           x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token, need_admin=True)
    return _web_import_task_action(task_id, "retry")


@router.post("/parse/web-import/{task_id}/force/{index}")
def parse_web_import_force(task_id: str, index: int, request: Request,
                           authorization: str | None = Header(None),
                           x_stb_service_token: str | None = Header(None)):
    _user(request, authorization, x_stb_service_token, need_admin=True)
    return _web_import_task_action(task_id, "force", index)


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
def parse_collect_links(body: dict, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.webcollect import start_collect_task

    user = _user(request, authorization, x_stb_service_token, need_admin=True)
    b = body or {}
    raw_url = str(b.get("url") or "").strip()
    try:
        parsed = urlparse(raw_url)
    except Exception:
        parsed = None
    if not parsed or parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="请提供有效的列表页地址")
    try:
        page_from = int(b.get("pageFrom") or 1)
        page_to = int(b.get("pageTo") or 1)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="页码范围无效，起始页需小于等于结束页且从 1 开始")
    if page_from < 1 or page_to < page_from:
        raise HTTPException(status_code=400, detail="页码范围无效，起始页需小于等于结束页且从 1 开始")
    if page_to - page_from + 1 > 1000:
        raise HTTPException(status_code=400, detail="单个收集任务最多 1000 页，请分批提交")
    pattern = str(b.get("pageUrlPattern") or "").strip()
    if pattern and "{page}" not in pattern:
        raise HTTPException(status_code=400, detail="页码模板需包含 {page} 占位符")
    result = start_collect_task(
        list_url=raw_url,
        page_from=page_from,
        page_to=page_to,
        page_url_pattern=pattern,
        selector=str(b.get("selector") or "")[:200],
        early_stop=b.get("earlyStop") is not False,
        created_by=user["_id"],
    )
    return {"taskId": result["taskId"], "status": "pending", "total": result["total"]}


@router.post("/parse/browser")
def parse_browser(body: dict, request: Request,
                  authorization: str | None = Header(None),
                  x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.webcollect import fetch_page

    _user(request, authorization, x_stb_service_token, need_admin=True)
    b = body or {}
    url = str(b.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="请提供 URL")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="URL 格式错误")
    try:
        return fetch_page(url, timeout=30, screenshot=b.get("screenshot") is not False,
                          extract_images=b.get("extractImages") is not False,
                          extract_links=bool(b.get("extractLinks")),
                          link_selector=str(b.get("linkSelector") or ""))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc) or "无法访问该页面")


def _is_google_photos_share(raw: str) -> bool:
    try:
        parsed = urlparse(raw)
    except Exception:
        return False
    host = (parsed.netloc or "").lower()
    if host in ("photos.app.goo.gl", "goo.gl"):
        return True
    return host == "photos.google.com" and (parsed.path or "").startswith("/share/")


def _extract_google_image_urls(html: str) -> list:
    tokens = []
    seen = set()
    for match in re.finditer(r"https://lh[0-9]\.googleusercontent\.com/pw/([A-Za-z0-9_-]+)", html):
        token = match.group(1)
        if token in seen:
            continue
        seen.add(token)
        tokens.append(f"https://lh3.googleusercontent.com/pw/{token}=d")
    return tokens


def _extract_page_title(html: str) -> str:
    match = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
    if not match:
        return ""
    title = match.group(1).strip()
    title = re.sub(r"\s+", "-", title)
    title = re.sub(r"[\[\](){}]", "", title)
    title = re.sub(r'[\\/?%*:|"<>#&=]', "", title)
    title = re.sub(r"-+", "-", title)
    return title.strip("-")


@router.post("/parse/google-photos")
def parse_google_photos(body: dict, request: Request,
                        authorization: str | None = Header(None),
                        x_stb_service_token: str | None = Header(None)):
    import httpx

    _user(request, authorization, x_stb_service_token, need_admin=True)
    url = str((body or {}).get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="请提供 URL")
    if not _is_google_photos_share(url):
        raise HTTPException(status_code=400, detail="不是谷歌相册分享链接")
    try:
        resp = httpx.get(
            url,
            follow_redirects=True,
            timeout=30,
            headers={"User-Agent": _UA, "Accept": "text/html,application/xhtml+xml"},
        )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="谷歌相册解析超时，请稍后重试")
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"谷歌相册解析失败: {error}")
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"谷歌相册页面打开失败: HTTP {resp.status_code}")
    html = resp.text
    srcs = _extract_google_image_urls(html)
    if not srcs:
        raise HTTPException(status_code=404, detail="未从谷歌相册解析到图片，请确认链接可公开访问")
    return {"title": _extract_page_title(html), "images": [{"src": src} for src in srcs]}


def _sanitize_note_images(note: dict) -> list:
    raw = note.get("image_urls") if isinstance(note, dict) else None
    raw = raw if isinstance(raw, list) else []
    cleaned = []
    seen = set()
    for item in raw:
        candidate = sanitize_image_url(item)
        if candidate and candidate not in seen:
            seen.add(candidate)
            cleaned.append(candidate)
    return cleaned


def _normalize_note(note: dict) -> dict:
    return {
        "note_id": str(note.get("note_id") or ""),
        "note_url": note.get("note_url") or "",
        "title": str(note.get("title") or "")[:200],
        "content": str(note.get("content") or "")[:500],
        "author_name": str(note.get("author_name") or ""),
        "author_id": str(note.get("author_id") or ""),
        "tags": (note.get("tags") or [])[:10] if isinstance(note.get("tags"), list) else [],
        "image_urls": _sanitize_note_images(note),
    }


@router.post("/parse/xhs-import/resolve")
def xhs_import_resolve(body: dict, request: Request,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.xhs_client import (get_xhs_account_id, resolve_note,
                                                resolve_user_page, xhs_configured)

    _user(request, authorization, x_stb_service_token, need_admin=True)
    b = body or {}
    kind = "user" if b.get("kind") == "user" else "note"
    url = str(b.get("url") or "").strip()
    cursor = str(b.get("cursor") or "")
    incremental = bool(b.get("incremental"))
    if not url:
        raise HTTPException(status_code=400, detail="请提供链接")
    if not xhs_configured():
        raise HTTPException(status_code=501, detail="服务端未配置 XHS 服务（XHS_API_BASE / 服务账号）")
    try:
        if kind == "note":
            account_id = get_xhs_account_id()
            normalized = resolve_note(account_id, url)
            images = _sanitize_note_images(normalized)
            if not images:
                raise HTTPException(status_code=404, detail="链接无效或笔记不存在（未解析到图片）")
            note = _normalize_note(normalized)
            note["note_url"] = note["note_url"] or url
            return {"kind": "note", "notes": [note], "next_cursor": "", "has_more": False}
        account_id = get_xhs_account_id()
        page = resolve_user_page(account_id, url, cursor)
        all_items = page.get("items") if isinstance(page, dict) else None
        all_items = all_items if isinstance(all_items, list) else []
        notes = []
        for index, item in enumerate(all_items):
            if not isinstance(item, dict):
                continue
            note = _normalize_note(item)
            if note["note_id"] and note["image_urls"]:
                notes.append(note)
        filtered = False
        if incremental:
            user_id = extract_xhs_user_id(url)
            record = (get_collection("xhsimportrecords").find_one({"userId": user_id})
                      if user_id else None)
            known = set((record or {}).get("importedNoteIds") or [])
            if known:
                before = len(notes)
                notes = [n for n in notes if n["note_id"] not in known]
                filtered = before != len(notes)
        return {"kind": "user", "notes": notes,
                "next_cursor": str((page or {}).get("next_cursor") or ""),
                "has_more": bool((page or {}).get("has_more")),
                "incremental_filtered": filtered}
    except HTTPException:
        raise
    except RuntimeError as error:
        message = str(error)
        if "超时" in message:
            raise HTTPException(status_code=504, detail=message)
        if "Cookie" in message:
            raise HTTPException(status_code=502, detail=message)
        if "频繁" in message or "限流" in message:
            raise HTTPException(status_code=429, detail=message)
        raise HTTPException(status_code=502, detail=message)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error) or "解析失败")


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
def xhs_import_push(body: dict, request: Request,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.xhs_client import (get_xhs_account_id, trigger_push,
                                                xhs_configured)

    _user(request, authorization, x_stb_service_token, need_admin=True)
    b = body or {}
    url = str(b.get("url") or "").strip()
    kind = "user" if b.get("kind") == "user" else "note"
    album_name = str(b.get("albumName") or "").strip()
    push_secret = (os.getenv("XHS_PUSH_SECRET") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="请提供链接")
    if not push_secret:
        raise HTTPException(status_code=503, detail="未配置 XHS_PUSH_SECRET")
    if not xhs_configured():
        raise HTTPException(status_code=503, detail="XHS 服务未配置")
    stb_base = (os.getenv("STB_BASE_URL") or "").strip().rstrip("/")
    if not stb_base:
        stb_base = str(request.base_url).rstrip("/")
    try:
        from backend.app.qtb.stb.xhs_client import _expand_if_needed

        account_id = get_xhs_account_id()
        real_url = _expand_if_needed(url)
        result = trigger_push(
            account_id=account_id, url=real_url, stb_base_url=stb_base,
            stb_push_secret=push_secret, album_name=album_name,
            incremental=kind == "user")
        result = result if isinstance(result, dict) else {}
        return {"kind": kind, "pushed": result.get("pushed") or 0,
                "skipped": result.get("skipped") or 0, "failed": result.get("failed") or 0,
                "album_id": result.get("album_id") or "",
                "notes": len(result.get("notes")) if isinstance(result.get("notes"), list) else 0}
    except RuntimeError as error:
        message = str(error)
        if "超时" in message:
            raise HTTPException(status_code=504, detail=message)
        if "Cookie" in message:
            raise HTTPException(status_code=502, detail=message)
        raise HTTPException(status_code=502, detail=message)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error) or "推送失败")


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