from __future__ import annotations

import hashlib
import json
import random
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Any, Optional

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import SessionLocal
from backend.app.core.security import decrypt_text, encrypt_text
from backend.app.core.time import shanghai_now
from backend.app.models import Note, NoteAsset
from backend.app.models.yike_sync import YikeSyncItem, YikeSyncSetting

API_URL = "https://photo.baidu.com/youai"
USER_API_URL = f"{API_URL}/user/v1"
ALBUM_API_URL = f"{API_URL}/album/v1"
FILE_API_URL_V1 = f"{API_URL}/file/v1"
FILE_API_URL_V2 = f"{API_URL}/file/v2"
SUPERFILE_URL = "https://c3.pcs.baidu.com/rest/2.0/pcs/superfile2"
BDSTOKEN_URL = (
    'https://pan.baidu.com/api/gettemplatevariable?fields=["bdstoken","token","uk"]'
)
DEFAULT_ALBUM_ID = "3633993379688873735"
# 一刻备份白名单策略：这些平台的笔记不进一刻
SQ_SYNC_EXCLUDED_PLATFORMS = ("x",)
# STB 镜像跳过网页导入内容（igay69/xemtrai 等站点抓取）
STB_MIRROR_EXCLUDED_PLATFORMS = ("web_import",)
CHUNK_SIZE = 1 << 22  # 4MiB
SLICE_SIZE = 1 << 18  # 256KiB
IN_RUN_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 1.0
MAX_ATTEMPTS = 6
# 一刻对单图体积有限制，上传前超过该值会按最长边+质量逐档压缩
YIKE_MAX_IMAGE_BYTES = 12 * 1024 * 1024
# 下载阶段仅拦截病态超大响应，真正的压缩在 _shrink_image 完成
_DOWNLOAD_HARD_LIMIT_BYTES = 64 * 1024 * 1024
_UA = (
    "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
    "Chrome/124 Mobile Safari/537.36"
)
_RUN_LOCK = threading.Lock()


def _referer_for_host(host: str) -> str:
    host = (host or "").lower()
    if host.endswith("xhscdn.com") or host.endswith("xiaohongshu.com"):
        return "https://www.xiaohongshu.com/"
    if host.endswith("weibocdn.com") or host.endswith("sinaimg.cn") or host.endswith("sinaimg.com"):
        return "https://weibo.com/"
    if host.endswith("douyinpic.com") or host.endswith("douyincdn.com") or host.endswith("byteimg.com"):
        return "https://www.douyin.com/"
    if host.endswith("hdslb.com"):
        return "https://www.bilibili.com/"
    if host.endswith("qpic.cn") or host.endswith("qpic.com"):
        return "https://mp.weixin.qq.com/"
    if host.endswith("cdninstagram.com") or host.endswith("fbcdn.net"):
        return "https://www.instagram.com/"
    if host.endswith("googleusercontent.com") or host.endswith("gstatic.com"):
        return "https://photos.google.com/"
    if host.endswith("postimg.cc"):
        return "https://postimages.org/"
    return ""


def _is_permanent_error(exc: Exception) -> bool:
    """404/403/超限等不可恢复失败不再做 3 次重试或进入自动重试队列。"""
    if isinstance(exc, LookupError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        try:
            code = int(exc.response.status_code)
        except Exception:  # noqa: BLE001
            code = 0
        if code in (400, 401, 403, 404, 410, 413, 415):
            return True
    text = str(exc or "")
    if any(token in text for token in ("image too large", "原图已失效", "404 Not Found", "403 Forbidden", "410 Gone")):
        return True
    return False


def mask_cookie(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if len(value) <= 12:
        return "****"
    # 只保留 BDUSS 前后特征，避免回显整段
    head = value[:8]
    tail = value[-4:]
    return f"{head}...{tail} (len={len(value)})"


def get_setting_row(
    db: Session, user_id: Optional[int] = None, create: bool = True
) -> Optional[YikeSyncSetting]:
    """按用户取配置；user_id 为空时复用最早一行（兼容单用户旧数据）。"""
    rows = list(db.scalars(select(YikeSyncSetting).order_by(YikeSyncSetting.id.asc())).all())
    if user_id is None:
        row = rows[0] if rows else None
        if row is None and create:
            row = YikeSyncSetting(user_id=None, album_id=DEFAULT_ALBUM_ID)
            db.add(row)
            db.commit()
            db.refresh(row)
        return row
    for row in rows:
        if row.user_id == user_id:
            return row
    if not create:
        return None
    row = YikeSyncSetting(user_id=user_id, album_id=DEFAULT_ALBUM_ID)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_cookie(row: Optional[YikeSyncSetting]) -> str:
    if row is None or not row.cookie_encrypted:
        return ""
    try:
        return decrypt_text(row.cookie_encrypted) or ""
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike cookie decrypt failed: {}", exc)
        return ""


def serialize_setting(row: Optional[YikeSyncSetting]) -> dict[str, Any]:
    if row is None:
        return {
            "enabled": False,
            "auto_sync": False,
            "sync_stb": True,
            "sync_sq": True,
            "cookie_masked": "",
            "has_cookie": False,
            "album_id": DEFAULT_ALBUM_ID,
            "last_error": "",
            "last_sync_at": None,
            "updated_at": None,
        }
    return {
        "enabled": bool(row.enabled),
        "auto_sync": bool(row.auto_sync),
        "sync_stb": bool(row.sync_stb),
        "sync_sq": bool(row.sync_sq),
        "cookie_masked": row.cookie_masked or "",
        "has_cookie": bool(row.cookie_encrypted),
        "album_id": row.album_id or DEFAULT_ALBUM_ID,
        "last_error": row.last_error or "",
        "last_sync_at": row.last_sync_at.isoformat() if row.last_sync_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_setting(
    db: Session,
    *,
    user_id: Optional[int],
    enabled: Optional[bool] = None,
    auto_sync: Optional[bool] = None,
    sync_stb: Optional[bool] = None,
    sync_sq: Optional[bool] = None,
    cookie: Optional[str] = None,
    album_id: Optional[str] = None,
) -> YikeSyncSetting:
    row = get_setting_row(db, user_id=user_id, create=True)
    if row is None:
        raise ValueError("一刻相册设置初始化失败")
    if enabled is not None:
        row.enabled = bool(enabled)
    if auto_sync is not None:
        row.auto_sync = bool(auto_sync)
    if sync_stb is not None:
        row.sync_stb = bool(sync_stb)
    if sync_sq is not None:
        row.sync_sq = bool(sync_sq)
    if album_id is not None:
        cleaned = str(album_id).strip()
        if cleaned:
            row.album_id = cleaned[:64]
    if cookie is not None:
        raw = cookie.strip()
        # empty / masked value keeps the existing cookie; only a real new value replaces it
        if raw and not raw.startswith("****") and "..." not in raw[:20]:
            row.cookie_encrypted = encrypt_text(raw)
            row.cookie_masked = mask_cookie(raw)
    if row.enabled and not row.cookie_encrypted:
        raise ValueError("启用一刻相册同步前请先保存 Cookie")
    if row.enabled and not (row.album_id or "").strip():
        raise ValueError("启用一刻相册同步前请填写目标相册 ID")
    row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return row


def _headers(cookie: str) -> dict[str, str]:
    return {
        "Cookie": cookie,
        "User-Agent": _UA,
        "Referer": "https://photo.baidu.com/",
        "Accept": "application/json,text/plain,*/*",
    }


def _errno(resp_json: Any) -> int:
    if not isinstance(resp_json, dict):
        return -1
    for key in ("errno", "error_code", "err_no"):
        if key in resp_json:
            try:
                return int(resp_json[key])
            except (TypeError, ValueError):
                return -1
    return 0


_ERRNO_MSG = {
    2: "目标相册或文件不存在（album_id/tid 不匹配）",
    50805: "该相册已加入过",
    50820: "未找到可加入的共享相册",
    50100: "标题非法（仅支持 50 字符内）",
}


def _raise_errno(errno: int, context: str) -> None:
    msg = _ERRNO_MSG.get(errno, f"errno={errno}")
    raise RuntimeError(f"{context}: {msg}")


def _album_payload(body: Any) -> dict[str, Any]:
    """一刻相册响应可能把字段放在 data，也可能与 errno 同层。"""
    if not isinstance(body, dict):
        return {}
    data = body.get("data")
    if isinstance(data, dict):
        return data
    return body


def _gen_tid() -> str:
    """与一刻相册前端一致：3 + 秒级时间戳 + 7 位随机数。"""
    return f"3{int(time.time())}{random.randint(1000000, 9999999)}"


def get_album_detail(cookie: str, album_id: str) -> dict[str, str]:
    """查询相册详情，返回 {album_id, tid, title}；tid 是 addfile 必需参数。"""
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.get(
            f"{ALBUM_API_URL}/detail",
            headers=_headers(cookie),
            params={"album_id": str(album_id)},
        )
        resp.raise_for_status()
        body = resp.json()
    errno = _errno(body)
    if errno != 0:
        _raise_errno(errno, "album detail")
    data = _album_payload(body)
    tid = data.get("tid")
    if tid is None or str(tid).strip() == "":
        raise RuntimeError("album detail: missing tid")
    return {
        "album_id": str(data.get("album_id") or album_id),
        "tid": str(tid),
        "title": str(data.get("title") or ""),
    }


def list_albums(cookie: str) -> list[dict[str, str]]:
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.get(
            f"{ALBUM_API_URL}/list",
            headers=_headers(cookie),
            params={"need_amount": "1", "limit": "100"},
        )
        resp.raise_for_status()
        body = resp.json()
    errno = _errno(body)
    if errno != 0:
        _raise_errno(errno, "album list")
    data = _album_payload(body)
    albums: list[dict[str, str]] = []
    for item in data.get("list") or []:
        if not isinstance(item, dict):
            continue
        aid = item.get("album_id")
        if not aid:
            continue
        albums.append(
            {
                "album_id": str(aid),
                "tid": str(item.get("tid") or ""),
                "title": str(item.get("title") or ""),
            }
        )
    return albums


def create_album(cookie: str, title: str) -> dict[str, str]:
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.post(
            f"{ALBUM_API_URL}/create",
            headers=_headers(cookie),
            params={"title": title, "tid": _gen_tid(), "source": "0"},
        )
        resp.raise_for_status()
        body = resp.json()
    errno = _errno(body)
    if errno != 0:
        _raise_errno(errno, "album create")
    data = _album_payload(body)
    album_id = data.get("album_id") or body.get("album_id")
    if not album_id:
        raise RuntimeError("album create: missing album_id")
    return get_album_detail(cookie, str(album_id))


def resolve_album(
    cookie: str, album_id: str, *, create_title: str = "SQ同步"
) -> dict[str, str]:
    """解析目标相册：存在则取真实 tid；不存在则自动创建后直传。

    依赖真实 tid：addfile 需要 (album_id, tid) 匹配，传 tid=0 会得到 errno=2。
    """
    album_id = str(album_id).strip()
    try:
        return get_album_detail(cookie, album_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike album detail failed album_id={}: {}", album_id, exc)

    for album in list_albums(cookie):
        if album["album_id"] == album_id:
            if album.get("tid"):
                return album
            return get_album_detail(cookie, album_id)

    logger.info("yike album {} not found, creating '{}'", album_id, create_title)
    return create_album(cookie, create_title)


def get_bdstoken(cookie: str) -> tuple[str, int]:
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        info = client.get(USER_API_URL + "/getuinfo", headers=_headers(cookie))
        info.raise_for_status()
        info_json = info.json()
        errno = _errno(info_json)
        if errno != 0:
            _raise_errno(errno, "getuinfo")
        youa_id = str(
            (info_json.get("result") or info_json).get("youa_id")
            or (info_json.get("result") or info_json).get("youaID")
            or "0"
        )
        try:
            uk = int(youa_id)
        except (TypeError, ValueError):
            uk = 0

        tok = client.get(BDSTOKEN_URL, headers=_headers(cookie))
        tok.raise_for_status()
        tok_json = tok.json()
        errno = _errno(tok_json)
        if errno != 0:
            _raise_errno(errno, "gettemplatevariable")
        result = tok_json.get("result") or {}
        bdstoken = str(result.get("bdstoken") or "")
        if not bdstoken:
            raise RuntimeError("get bdstoken: empty")
        return bdstoken, uk


def _md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _slice_md5_hex(data: bytes) -> str:
    h = hashlib.md5()
    for i in range(0, len(data), SLICE_SIZE):
        h.update(data[i : i + SLICE_SIZE])
    return h.hexdigest()


def upload_bytes_to_root(
    cookie: str,
    filename: str,
    content: bytes,
    *,
    bdstoken: str,
) -> int:
    """分片上传到一刻相册根目录，返回 fsid。"""
    if not content:
        raise RuntimeError("file size cannot be zero")
    size = len(content)
    content_md5 = _md5_bytes(content)
    slice_md5 = _slice_md5_hex(content)
    count = (size + CHUNK_SIZE - 1) // CHUNK_SIZE or 1
    block_list = [
        _md5_bytes(content[i : i + CHUNK_SIZE]) for i in range(0, size, CHUNK_SIZE)
    ]
    path = f"/{filename}"

    params = {
        "autoinit": "1",
        "isdir": "0",
        "rtype": "1",
        "ctype": "11",
        "path": path,
        "size": str(size),
        "slice-md5": slice_md5,
        "content-md5": content_md5,
        "block_list": json.dumps(block_list),
    }

    with httpx.Client(timeout=60, follow_redirects=True) as client:
        pre = client.post(
            f"{FILE_API_URL_V1}/precreate",
            headers=_headers(cookie),
            data=params,
            params={"bdstoken": bdstoken},
        )
        pre.raise_for_status()
        pre_json = pre.json()
        errno = _errno(pre_json)
        if errno != 0:
            _raise_errno(errno, "precreate")
        return_type = int(pre_json.get("return_type") or pre_json.get("returnType") or 0)
        upload_id = str(
            pre_json.get("uploadid") or (pre_json.get("info") or {}).get("uploadid") or ""
        )
        block_list_resp = pre_json.get("block_list") or []
        need_blocks = [int(x) for x in block_list_resp if int(x) >= 0] if return_type == 1 else []

        if return_type == 1:
            for partseq in need_blocks:
                offset = partseq * CHUNK_SIZE
                chunk = content[offset : offset + CHUNK_SIZE]
                up = client.post(
                    SUPERFILE_URL,
                    headers=_headers(cookie),
                    params={
                        "method": "upload",
                        "path": path,
                        "partseq": str(partseq),
                        "uploadid": upload_id,
                        "app_id": "16051585",
                    },
                    files={"file": (filename, chunk, "application/octet-stream")},
                )
                up.raise_for_status()
            params["uploadid"] = upload_id
            create = client.post(
                f"{FILE_API_URL_V1}/create",
                headers=_headers(cookie),
                data=params,
                params={"bdstoken": bdstoken},
            )
            create.raise_for_status()
            create_json = create.json()
            errno = _errno(create_json)
            if errno != 0:
                _raise_errno(errno, "create")
            data = create_json.get("data") or create_json.get("info") or {}
            fsid = int(data.get("fsid") or data.get("fs_id") or 0)
            if not fsid:
                # 部分响应嵌在 list
                items = create_json.get("list") or []
                if items:
                    fsid = int(items[0].get("fsid") or items[0].get("fs_id") or 0)
            if not fsid:
                raise RuntimeError("create: missing fsid")
            return fsid

        if return_type == 2:
            # 已有 uploadid，直接 create
            params["uploadid"] = upload_id
            create = client.post(
                f"{FILE_API_URL_V1}/create",
                headers=_headers(cookie),
                data=params,
                params={"bdstoken": bdstoken},
            )
            create.raise_for_status()
            create_json = create.json()
            errno = _errno(create_json)
            if errno != 0:
                _raise_errno(errno, "create")
            data = create_json.get("data") or create_json.get("info") or {}
            fsid = int(data.get("fsid") or data.get("fs_id") or 0)
            if not fsid:
                raise RuntimeError("create: missing fsid")
            return fsid

        if return_type == 3:
            data = pre_json.get("data") or {}
            fsid = int(data.get("fsid") or data.get("fs_id") or 0)
            if fsid:
                return fsid

        # return_type 0：秒传或需完整流程，再试一次 create 无 uploadid 会失败 → 走切片
        # 回退：当作需要上传全部分片
        raise RuntimeError(f"precreate unexpected return_type={return_type}")


def add_to_album(
    cookie: str, album_id: str, fsid: int, *, tid: Optional[str] = None
) -> None:
    if tid is None or str(tid).strip() == "":
        tid = get_album_detail(cookie, album_id)["tid"]
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.get(
            f"{ALBUM_API_URL}/addfile",
            headers=_headers(cookie),
            params={
                "album_id": str(album_id),
                "tid": str(tid),
                "list": json.dumps([{"fsid": int(fsid)}]),
            },
        )
        resp.raise_for_status()
        body = resp.json()
        errno = _errno(body)
        if errno != 0:
            _raise_errno(errno, "addfile")


def upload_image_to_album(
    cookie: str,
    album_id: str,
    filename: str,
    content: bytes,
    *,
    tid: Optional[str] = None,
) -> int:
    bdstoken, _uk = get_bdstoken(cookie)
    fsid = upload_bytes_to_root(
        cookie, filename, content, bdstoken=bdstoken
    )
    add_to_album(cookie, album_id, fsid, tid=tid)
    return fsid


def resolve_direct_link(cookie: str, fsid: int) -> str:
    """fsid → 下载直链：GET file/v2/download 返回 JSON {dlink}。"""
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.get(
            f"{FILE_API_URL_V2}/download",
            headers=_headers(cookie),
            params={"fsid": str(int(fsid))},
        )
        resp.raise_for_status()
        body = resp.json()
    errno = _errno(body)
    if errno != 0:
        _raise_errno(errno, "download")
    data = _album_payload(body)
    dlink = str(data.get("dlink") or body.get("dlink") or "").strip()
    if not dlink:
        raise RuntimeError("download: missing dlink")
    return dlink


def fetch_fsid_bytes(
    cookie: str, fsid: int, *, max_bytes: int = 60 * 1024 * 1024
) -> tuple[bytes, str]:
    """按 fsid 拉原图字节，返回 (bytes, content_type)。直链不回传 Cookie。"""
    dlink = resolve_direct_link(cookie, fsid)
    headers = {
        "User-Agent": _UA,
        "Referer": "https://photo.baidu.com/",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        with client.stream("GET", dlink, headers=headers) as resp:
            resp.raise_for_status()
            content_type = (
                (resp.headers.get("content-type") or "image/jpeg").split(";")[0].strip()
            )
            buffer = bytearray()
            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                buffer.extend(chunk)
                if len(buffer) > max_bytes:
                    raise RuntimeError("yike download too large")
    if not buffer:
        raise RuntimeError("yike download empty")
    return bytes(buffer), content_type


def find_synced_backup(
    db: Session,
    *,
    asset_id: Optional[int] = None,
    source_url: Optional[str] = None,
    url_contains: Optional[str] = None,
) -> Optional[tuple[YikeSyncItem, str]]:
    """找已同步的一刻备份（synced + fsid + 有效 cookie），供原图回读。"""
    stmt = (
        select(YikeSyncItem)
        .where(
            YikeSyncItem.status == "synced",
            YikeSyncItem.fsid.is_not(None),
        )
        .order_by(YikeSyncItem.id.desc())
    )
    if asset_id is not None:
        stmt = stmt.where(
            YikeSyncItem.source_type == "note",
            YikeSyncItem.source_key == f"asset:{int(asset_id)}",
        )
    elif source_url:
        stmt = stmt.where(YikeSyncItem.source_url == source_url)
    elif url_contains:
        token = str(url_contains).strip()
        if not token:
            return None
        stmt = stmt.where(YikeSyncItem.source_url.like(f"%{token}%"))
    else:
        return None
    for item in db.scalars(stmt.limit(5)).all():
        cookie = get_cookie_setting(db, item.setting_id)
        if cookie:
            return item, cookie
    return None


def get_cookie_setting(db: Session, setting_id: int) -> str:
    setting = db.get(YikeSyncSetting, setting_id)
    return get_cookie(setting) if setting is not None else ""


def fetch_backup_bytes_for_url(url: str) -> Optional[tuple[bytes, str]]:
    """源图彻底拉不到时，按 source_url 找一刻备份回读原图字节。"""
    target = (url or "").strip()
    if not target:
        return None
    db = SessionLocal()
    try:
        found = find_synced_backup(db, source_url=target)
        if found is None:
            return None
        item, cookie = found
        return fetch_fsid_bytes(cookie, int(item.fsid))
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike backup fetch skip for {}: {}", target[:80], exc)
        return None
    finally:
        db.close()


def _asset_local_bytes(asset: NoteAsset) -> bytes | None:
    """读取 SQ 素材的服务器本地文件，供无公网 URL 的图片也能同步。"""
    local_path = str(getattr(asset, "local_path", "") or "")
    if not local_path:
        return None
    try:
        media_file = Path(get_settings().storage_dir) / "media" / local_path
        if media_file.is_file() and media_file.stat().st_size >= 100:
            return media_file.read_bytes()
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike read local failed: {}", exc)
    return None


def _shrink_image(body: bytes, max_bytes: int = YIKE_MAX_IMAGE_BYTES) -> bytes:
    """把超过上限的图片按最长边与质量逐档压缩为 JPEG；无法处理时原样返回。"""
    if not body or len(body) <= max_bytes:
        return body
    try:
        from PIL import Image

        with Image.open(BytesIO(body)) as src:
            image = src.convert("RGB")
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike shrink skip (open failed): {}", exc)
        return body
    best = body
    for max_dim in (4096, 3200, 2560, 2048, 1600, 1280, 1024, 768, 512, 384, 256):
        frame = image.copy()
        frame.thumbnail((max_dim, max_dim), Image.LANCZOS)
        for quality in (90, 85, 80, 72, 64, 56, 48):
            buffer = BytesIO()
            frame.save(buffer, format="JPEG", quality=quality, optimize=True)
            data = buffer.getvalue()
            if len(data) < len(best):
                best = data
            if len(data) <= max_bytes:
                return data
    logger.warning("yike shrink could not reach {}B (best={}B)", max_bytes, len(best))
    return best


def _download(url: str, *, timeout: int = 45) -> bytes:
    headers = {
        "User-Agent": _UA,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }
    # 历史数据里存在 ci.xiaohongshu.com 裸 token（缺品类目录）链接，会 404；
    # 用带 notes_pre_post/spectrum 等前缀的候选逐个探测，取第一个可用者。
    from backend.app.services.url_clean import extract_xhs_token, xhs_ci_fallback_urls

    body: bytes | None = None
    token = extract_xhs_token(url)
    if token:
        # 小红书原图走 media_proxy 的 Range 多 CDN 候选（含 note_pre_post_uhdr 等
        # 已带品类但会 404 的历史链接），比固定三条 ci 候选更稳。
        try:
            from backend.app.api.media_proxy import fetch_xhs_original

            data, _media_type = fetch_xhs_original(token)
            if data:
                body = data
        except Exception as exc:  # noqa: BLE001
            logger.debug("yike xhs original fetch failed token={}: {}", token[:24], exc)

    if body is None:
        candidates = xhs_ci_fallback_urls(url)
        last_exc: Exception | None = None
        for candidate in candidates:
            host = (httpx.URL(candidate).host or "").lower()
            req_headers = dict(headers)
            referer = _referer_for_host(host)
            if referer:
                req_headers["Referer"] = referer
            try:
                with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                    resp = client.get(candidate, headers=req_headers)
                    resp.raise_for_status()
                    candidate_body = resp.content
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if len(candidates) > 1:
                    continue
                raise
            if not candidate_body:
                last_exc = RuntimeError("empty image body")
                if len(candidates) > 1:
                    continue
                raise last_exc
            body = candidate_body
            break
        if body is None:
            if last_exc is not None:
                raise last_exc
            raise RuntimeError("empty image body")

    if len(body) > _DOWNLOAD_HARD_LIMIT_BYTES:
        raise RuntimeError("image too large")
    return body


def _ensure_item(
    db: Session,
    setting: YikeSyncSetting,
    source_type: str,
    source_key: str,
    source_url: str = "",
) -> YikeSyncItem:
    row = db.scalar(
        select(YikeSyncItem).where(
            YikeSyncItem.setting_id == setting.id,
            YikeSyncItem.source_type == source_type,
            YikeSyncItem.source_key == source_key,
        )
    )
    if row is None:
        row = YikeSyncItem(
            setting_id=setting.id,
            source_type=source_type,
            source_key=source_key[:128],
            status="pending",
            source_url=source_url,
        )
        db.add(row)
        db.flush()
    elif source_url and not row.source_url:
        row.source_url = source_url
    return row


def _iter_note_targets(
    db: Session,
    user_id: Optional[int],
    note_ids: Optional[list[int]],
    *,
    after_id: Optional[int] = None,
    limit: int = 500,
) -> list[NoteAsset]:
    # X 平台笔记不进一刻（内容库其余平台照常备份）
    stmt = (
        select(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            NoteAsset.asset_type == "image",
            NoteAsset.deleted_at.is_(None),
            Note.deleted_at.is_(None),
            Note.platform.notin_(SQ_SYNC_EXCLUDED_PLATFORMS),
        )
    )
    if user_id is not None:
        stmt = stmt.where(Note.user_id == user_id)
    if note_ids:
        stmt = stmt.where(NoteAsset.note_id.in_(note_ids))
    if after_id is not None:
        stmt = stmt.where(NoteAsset.id < int(after_id))
    stmt = stmt.order_by(NoteAsset.id.desc()).limit(max(1, int(limit)))
    return list(db.scalars(stmt).all())


def _stb_image_urls(
    db: Session,
    *,
    skip_keys: Optional[set[str]] = None,
    target: int = 60,
    request_budget: int = 24,
) -> list[str]:
    """从 STB 相册分页拉取未同步/未永久失败的图片 URL（source_type=stb）。"""
    from backend.app.services.wechat.sources import list_stb_albums, list_stb_images

    urls: list[str] = []
    try:
        albums = list_stb_albums()
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike list_stb_albums failed: {}", exc)
        return urls
    budget = max(1, int(request_budget))
    for album in albums[:30]:
        album_id = str(album.get("id") or album.get("_id") or album.get("album_id") or "")
        if not album_id:
            continue
        page = 1
        while budget > 0:
            budget -= 1
            try:
                data = list_stb_images(
                    album_id=album_id, page=page, page_size=50, media_type="image"
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("yike list_stb_images failed {}: {}", album_id, str(exc)[:160])
                break
            items = data.get("items") or []
            for item in items:
                url = str(item.get("url") or "").strip()
                if not url:
                    continue
                platform = str(item.get("platform") or "").strip().lower()
                if platform in STB_MIRROR_EXCLUDED_PLATFORMS:
                    continue
                key = "stb:" + hashlib.md5(url.encode("utf-8")).hexdigest()[:32]
                if skip_keys and f"stb:{key}" in skip_keys:
                    continue
                urls.append(url)
                if len(urls) >= target:
                    return urls
            if len(items) < 50 or budget <= 0:
                break
            page += 1
    return urls


def _run_sync_impl(
    db: Session,
    *,
    user_id: Optional[int] = None,
    trigger: str = "manual",
    note_ids: Optional[list[int]] = None,
    force: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    setting = get_setting_row(db, user_id=user_id, create=True)
    if setting is None:
        return {"ok": False, "error": "no setting", "synced": 0, "failed": 0, "skipped": 0}
    if not setting.enabled:
        return {"ok": False, "error": "disabled", "synced": 0, "failed": 0, "skipped": 0}
    cookie = get_cookie(setting)
    if not cookie:
        return {"ok": False, "error": "no cookie", "synced": 0, "failed": 0, "skipped": 0}
    album_id = (setting.album_id or DEFAULT_ALBUM_ID).strip()
    if not album_id:
        return {"ok": False, "error": "no album_id", "synced": 0, "failed": 0, "skipped": 0}

    # 先解析相册，拿到真实 tid；相册不存在则自动创建后直传，避免逐条 addfile errno=2。
    try:
        album = resolve_album(cookie, album_id)
    except Exception as exc:  # noqa: BLE001
        msg = f"resolve album: {exc}"[:500]
        setting.last_error = msg
        setting.last_sync_at = shanghai_now()
        db.commit()
        logger.warning("yike resolve album failed: {}", exc)
        return {
            "ok": False,
            "trigger": trigger,
            "error": str(exc)[:200],
            "synced": 0,
            "failed": 0,
            "skipped": 0,
            "errors": [msg],
            "last_error": msg,
            "album_id": album_id,
        }
    album_id = album["album_id"]
    album_tid = album["tid"]
    if album_id != (setting.album_id or ""):
        setting.album_id = album_id

    synced = failed = skipped = 0
    errors: list[str] = []
    last_error = ""
    attempted: set[str] = set()
    done_keys: set[str] = set()
    if not force:
        for src_type, src_key, src_status, src_attempts in db.execute(
            select(
                YikeSyncItem.source_type,
                YikeSyncItem.source_key,
                YikeSyncItem.status,
                YikeSyncItem.attempts,
            ).where(YikeSyncItem.setting_id == setting.id)
        ).all():
            if src_status == "synced" or (
                src_status == "failed" and int(src_attempts or 0) >= MAX_ATTEMPTS
            ):
                done_keys.add(f"{src_type}:{src_key}")

    def _source_name(source_type: str, source_key: str) -> str:
        if source_type == "note":
            return f"sq_{source_key.split(':', 1)[-1]}.jpg"
        return f"stb_{source_key[-12:]}.jpg"

    def _try_upload(
        source_type: str,
        source_key: str,
        url: str,
        filename: str,
        payload: bytes | None = None,
    ) -> None:
        nonlocal synced, failed, skipped, last_error
        dedupe = f"{source_type}:{source_key[:128]}"
        if dedupe in attempted:
            return
        attempted.add(dedupe)
        if payload is None and not (
            url.lower().startswith("http://") or url.lower().startswith("https://")
        ):
            # tg://file 等标记链接没有可直接下载的公网地址，且本地也无缓存文件
            skipped += 1
            return
        if not force:
            existing = db.scalar(
                select(YikeSyncItem).where(
                    YikeSyncItem.setting_id == setting.id,
                    YikeSyncItem.source_type == source_type,
                    YikeSyncItem.source_key == source_key[:128],
                    YikeSyncItem.status == "synced",
                )
            )
            if existing is not None:
                skipped += 1
                return
        item = _ensure_item(db, setting, source_type, source_key, source_url=url)
        if item.status == "synced" and not force:
            skipped += 1
            return
        if item.status == "failed" and (item.attempts or 0) >= MAX_ATTEMPTS and not force:
            skipped += 1
            return
        item.source_url = url
        last_exc: Exception | None = None
        fsid: int | None = None
        permanent_failure = False
        for attempt in range(1, IN_RUN_ATTEMPTS + 1):
            try:
                body = payload if payload is not None else _download(url)
                body = _shrink_image(body)
                fsid = upload_image_to_album(
                    cookie, album_id, filename, body, tid=album_tid
                )
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                permanent_failure = _is_permanent_error(exc)
                if permanent_failure:
                    logger.warning(
                        "yike sync permanent fail type={} key={}: {}",
                        source_type,
                        source_key,
                        str(exc)[:180],
                    )
                    break
                logger.warning(
                    "yike sync attempt {}/{} fail type={} key={}: {}",
                    attempt,
                    IN_RUN_ATTEMPTS,
                    source_type,
                    source_key,
                    str(exc)[:180],
                )
                if attempt < IN_RUN_ATTEMPTS:
                    time.sleep(RETRY_BACKOFF_SECONDS * attempt)
            else:
                last_exc = None
                break
        if last_exc is None and fsid is not None:
            item.status = "synced"
            item.fsid = int(fsid)
            item.source_url = url
            item.attempts = 0
            item.error = ""
            item.updated_at = shanghai_now()
            db.commit()
            synced += 1
            return
        db.rollback()
        item = _ensure_item(db, setting, source_type, source_key, source_url=url)
        item.status = "failed"
        item.source_url = url
        if permanent_failure:
            item.attempts = MAX_ATTEMPTS
        else:
            item.attempts = min(MAX_ATTEMPTS, (item.attempts or 0) + 1)
        item.error = str(last_exc)[:500]
        item.updated_at = shanghai_now()
        db.commit()
        failed += 1
        last_error = str(last_exc)[:500]
        errors.append(last_error)

    # 先重试历史失败项：即使已滑出本轮候选窗口，也按记录的 source_url 再试一次。
    retry_limit = min(limit, 20)
    if retry_limit > 0:
        retry_conditions = [
            YikeSyncItem.setting_id == setting.id,
            YikeSyncItem.status == "failed",
        ]
        if not force:
            retry_conditions.append(YikeSyncItem.attempts < MAX_ATTEMPTS)
        failed_rows = list(
            db.scalars(
                select(YikeSyncItem)
                .where(*retry_conditions)
                .order_by(YikeSyncItem.updated_at.asc())
                .limit(retry_limit)
            ).all()
        )
        for row in failed_rows:
            key = f"{row.source_type}:{row.source_key}"
            if key in attempted:
                continue
            url = (row.source_url or "").strip()
            payload: bytes | None = None
            asset = None
            if row.source_type == "note" and row.source_key.startswith("asset:"):
                try:
                    asset_id = int(row.source_key.split(":", 1)[1])
                except (TypeError, ValueError):
                    asset_id = 0
                if asset_id:
                    asset = db.scalar(
                        select(NoteAsset).where(
                            NoteAsset.id == asset_id,
                            NoteAsset.deleted_at.is_(None),
                        )
                    )
            if asset is not None:
                asset_url = str(asset.url or "").strip()
                if asset_url:
                    url = asset_url
                # tg://file/... 之类无公网地址的素材，回退到本地已下载文件
                if not url or not (
                    url.lower().startswith("http://")
                    or url.lower().startswith("https://")
                ):
                    payload = _asset_local_bytes(asset)
            if payload is None and not (
                url and (url.lower().startswith("http://") or url.lower().startswith("https://"))
            ):
                skipped += 1
                continue
            _try_upload(
                row.source_type,
                row.source_key,
                url,
                _source_name(row.source_type, row.source_key),
                payload=payload,
            )

    # SQ / 内容库图片：分批向后扫描并跳过已同步/永久失败项，避免最新 30 条已同步后永远不前进
    if setting.sync_sq:
        scanned = 0
        after_id: Optional[int] = None
        while scanned < limit:
            assets = _iter_note_targets(
                db, user_id, note_ids, after_id=after_id, limit=500
            )
            if not assets:
                break
            after_id = assets[-1].id
            progressed = False
            for asset in assets:
                if scanned >= limit:
                    break
                key = f"asset:{asset.id}"
                if not force and f"note:{key}" in done_keys:
                    continue
                url = str(asset.url or "").strip()
                payload: bytes | None = None
                # tg://file/... 等标记链接改读本地文件，避免 httpx 不支持协议报错
                if not url or not (
                    url.lower().startswith("http://") or url.lower().startswith("https://")
                ):
                    payload = _asset_local_bytes(asset)
                    if payload is None:
                        continue
                scanned += 1
                progressed = True
                name = f"sq_{asset.id}.jpg"
                _try_upload("note", key, url, name, payload=payload)
            if not progressed and len(assets) < 500:
                break

    # STB 相册图片
    if setting.sync_stb and not note_ids:
        tried_stb = 0
        for url in _stb_image_urls(db, skip_keys=None if force else done_keys, target=max(limit * 2, 60)):
            if tried_stb >= limit:
                break
            key = "stb:" + hashlib.md5(url.encode("utf-8")).hexdigest()[:32]
            if not force and f"stb:{key}" in done_keys:
                continue
            tried_stb += 1
            name = f"stb_{key[-12:]}.jpg"
            _try_upload("stb", key, url, name)

    setting.last_sync_at = shanghai_now()
    if last_error:
        setting.last_error = last_error
    elif failed == 0:
        setting.last_error = ""
    db.commit()
    db.refresh(setting)

    return {
        "ok": failed == 0,
        "trigger": trigger,
        "synced": synced,
        "failed": failed,
        "skipped": skipped,
        "errors": errors[:5],
        "last_error": setting.last_error or "",
        "album_id": album_id,
    }


def run_sync(
    db: Session,
    *,
    user_id: Optional[int] = None,
    trigger: str = "manual",
    note_ids: Optional[list[int]] = None,
    force: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    """串行化同步入口：后台自动/手动/重试并发时直接跳过，避免唯一键冲突。"""
    if not _RUN_LOCK.acquire(blocking=False):
        logger.info("yike sync already running, skip trigger={}", trigger)
        return {
            "ok": True,
            "busy": True,
            "trigger": trigger,
            "synced": 0,
            "failed": 0,
            "skipped": 0,
            "errors": [],
            "last_error": "同步进行中，请稍后",
            "album_id": "",
        }
    try:
        return _run_sync_impl(
            db,
            user_id=user_id,
            trigger=trigger,
            note_ids=note_ids,
            force=force,
            limit=limit,
        )
    finally:
        _RUN_LOCK.release()


def pending_count(db: Session, setting: Optional[YikeSyncSetting]) -> dict[str, int]:
    if setting is None:
        return {"pending": 0, "failed": 0, "synced": 0}
    pending = int(
        db.scalar(
            select(func.count(YikeSyncItem.id)).where(
                YikeSyncItem.setting_id == setting.id,
                YikeSyncItem.status == "pending",
            )
        )
        or 0
    )
    failed = int(
        db.scalar(
            select(func.count(YikeSyncItem.id)).where(
                YikeSyncItem.setting_id == setting.id,
                YikeSyncItem.status == "failed",
            )
        )
        or 0
    )
    synced = int(
        db.scalar(
            select(func.count(YikeSyncItem.id)).where(
                YikeSyncItem.setting_id == setting.id,
                YikeSyncItem.status == "synced",
            )
        )
        or 0
    )
    return {"pending": pending, "failed": failed, "synced": synced}


def maybe_auto_sync(
    user_id: Optional[int],
    *,
    note_ids: Optional[list[int]] = None,
) -> dict[str, Any] | None:
    """新图入库后自动推送；开关关闭或未配置则静默返回 None。"""
    db = SessionLocal()
    try:
        row = get_setting_row(db, user_id=user_id, create=False)
        if row is None or not row.enabled or not row.auto_sync:
            return None
        if not get_cookie(row):
            return None
        return run_sync(
            db,
            user_id=user_id,
            trigger="auto",
            note_ids=note_ids,
            force=False,
            limit=20 if note_ids else 30,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike auto sync skip: {}", exc)
        return None
    finally:
        db.close()


def maybe_auto_sync_background(
    user_id: Optional[int],
    *,
    note_ids: Optional[list[int]] = None,
) -> None:
    """后台线程触发自动同步，避免阻塞解析请求路径。"""
    def _run() -> None:
        try:
            maybe_auto_sync(user_id, note_ids=note_ids)
        except Exception as exc:  # noqa: BLE001
            logger.debug("yike background auto sync skipped: {}", exc)

    try:
        threading.Thread(target=_run, name="yike-auto-sync", daemon=True).start()
    except Exception as exc:  # noqa: BLE001
        logger.debug("yike background auto sync start failed: {}", exc)


SWEEP_INTERVAL_SECONDS = 300


def sweep_once() -> None:
    """定时兜底：补同步各解析/抓取流程入库的新图，并重试历史失败项。"""
    db = SessionLocal()
    try:
        rows = list(db.scalars(select(YikeSyncSetting)).all())
        enabled = [row for row in rows if row.enabled and row.auto_sync and get_cookie(row)]
        if not enabled:
            return
        # user_id 为空的全局行已覆盖全部笔记，此时不再重复跑各用户行，避免重复上传
        global_rows = [row for row in enabled if row.user_id is None]
        targets = global_rows[:1] if global_rows else enabled
        for row in targets:
            try:
                run_sync(db, user_id=row.user_id, trigger="scheduled", force=False, limit=30)
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                logger.warning("yike sweep run failed user={}: {}", row.user_id, exc)
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike sweep skipped: {}", exc)
    finally:
        db.close()


def start_yike_sweep_scheduler(
    interval_seconds: int = SWEEP_INTERVAL_SECONDS,
) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        sweep_once,
        "interval",
        seconds=int(interval_seconds),
        id="yike_auto_sweep",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("yike auto sweep scheduler started interval={}s", interval_seconds)
    return scheduler


def shutdown_yike_sweep_scheduler(scheduler: Optional[BackgroundScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
