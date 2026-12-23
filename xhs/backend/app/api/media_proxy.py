from __future__ import annotations

import hashlib
import mimetypes
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from loguru import logger

from backend.app.core.config import get_settings

router = APIRouter(prefix="/media", tags=["media"])

# 仅代理公开 CDN 素材，避免被当成任意 URL 出口
_ALLOWED_SUFFIXES = (
    "twimg.com",
    "cdninstagram.com",
    "fbcdn.net",
    "sinaimg.cn",
    "sinaimg.com",
    "weibocdn.com",
    "xhscdn.com",
    "xiaohongshu.com",
    "douyinpic.com",
    "douyincdn.com",
    "byteimg.com",
    "hdslb.com",
    "tiktokcdn.com",
    "tiktokcdn-us.com",
    "stbfile.wo58.cn",
    "xhs-b2.wo58.cn",
    "b2.gcore.dhso.top",
    "b2.wo58.cn",
    "mmbiz.qpic.cn",
    "mmbiz.qpic.com",
    "postimg.cc",
    "googleusercontent.com",
    "gstatic.com",
)
_CACHE_TTL_SECONDS = 7 * 24 * 3600
_MAX_BYTES = 30 * 1024 * 1024
_ALLOWED_CONTENT_PREFIX = ("image/", "video/", "application/octet-stream")
_XHS_FAIL_TTL_SECONDS = 600
_SIZE_FAIL_TTL_SECONDS = 300
_PROXY_FAIL_TTL_SECONDS = 120
_cache_state_guard = threading.Lock()
_xhs_fail_cache: dict[str, float] = {}
_xhs_orig_locks: dict[str, threading.Lock] = {}
_size_fail_cache: dict[str, float] = {}
_proxy_fail_cache: dict[str, float] = {}


def _cache_entry_active(store: dict[str, float], key: str, now: float | None = None) -> bool:
    current = time.time() if now is None else now
    with _cache_state_guard:
        expires = store.get(key)
        if expires is None:
            return False
        if expires <= current:
            store.pop(key, None)
            return False
        return True


def _cache_entry_set(store: dict[str, float], key: str, ttl: float) -> None:
    current = time.time()
    with _cache_state_guard:
        if len(store) > 4096:
            for stale in [name for name, expires in store.items() if expires <= current]:
                store.pop(stale, None)
        store[key] = current + ttl


def _xhs_orig_lock(token: str) -> threading.Lock:
    with _cache_state_guard:
        lock = _xhs_orig_locks.get(token)
        if lock is None:
            lock = threading.Lock()
            _xhs_orig_locks[token] = lock
        return lock


_xhs_probe_pool = None
_xhs_probe_pool_guard = threading.Lock()


def _get_xhs_probe_pool():
    from concurrent.futures import ThreadPoolExecutor

    global _xhs_probe_pool
    if _xhs_probe_pool is None:
        with _xhs_probe_pool_guard:
            if _xhs_probe_pool is None:
                _xhs_probe_pool = ThreadPoolExecutor(max_workers=12, thread_name_prefix="xhs-probe")
    return _xhs_probe_pool


def _host_allowed(host: str) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host or "." not in host or host.replace(".", "").isdigit():
        return False
    return any(host == suffix or host.endswith("." + suffix) for suffix in _ALLOWED_SUFFIXES)


def _site_referer(host: str) -> str:
    """防盗链站点需要站点首页 Referer，裸 host 根路径常被拒。"""
    host = (host or "").lower()
    if host.endswith("douyinpic.com") or host.endswith("douyincdn.com") or host.endswith("byteimg.com"):
        return "https://www.douyin.com/"
    if host.endswith("xhscdn.com") or host.endswith("xiaohongshu.com"):
        return "https://www.xiaohongshu.com/"
    if host.endswith("sinaimg.cn") or host.endswith("sinaimg.com") or host.endswith("weibocdn.com"):
        return "https://weibo.com/"
    if host.endswith("twimg.com"):
        return "https://x.com/"
    if host.endswith("cdninstagram.com") or host.endswith("fbcdn.net"):
        return "https://www.instagram.com/"
    if host.endswith("hdslb.com"):
        return "https://www.bilibili.com/"
    if host.endswith("mmbiz.qpic.cn") or host.endswith("mmbiz.qpic.com"):
        return "https://mp.weixin.qq.com/"
    if host.endswith("googleusercontent.com") or host.endswith("gstatic.com"):
        return "https://photos.google.com/"
    if host.endswith("postimg.cc"):
        return "https://postimages.org/"
    return f"https://{host}/"


def _proxy_for(platform: str) -> dict[str, str] | None:
    key = (platform or "").strip().lower()
    if key not in ("ins", "x"):
        return None
    try:
        from sqlalchemy import select

        from backend.app.core.database import SessionLocal
        from backend.app.models import InsSetting, XSetting

        db = SessionLocal()
        try:
            model = InsSetting if key == "ins" else XSetting
            row = db.scalars(select(model).order_by(model.id.asc())).first()
            proxy = ((row.proxy if row else "") or "").strip()
            return {"http": proxy, "https": proxy} if proxy else None
        finally:
            db.close()
    except Exception:
        return None


def _cache_dir() -> Path:
    path = Path(get_settings().storage_dir) / "media_cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


_cache_prune_lock = threading.RLock()


def _prune_media_cache_locked(*, incoming_bytes: int = 0, max_bytes: int | None = None, now: float | None = None) -> int:
    cache_dir = _cache_dir()
    limit = int(get_settings().media_cache_max_bytes if max_bytes is None else max_bytes)
    if limit <= 0:
        return 0
    current_time = time.time() if now is None else float(now)
    entries: list[tuple[float, Path, int]] = []
    total = 0
    removed = 0
    for path in cache_dir.iterdir():
        if not path.is_file() or path.name.endswith(".part"):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        if current_time - stat.st_mtime > _CACHE_TTL_SECONDS:
            try:
                path.unlink()
                removed += 1
                continue
            except OSError:
                pass
        entries.append((stat.st_mtime, path, int(stat.st_size)))
        total += int(stat.st_size)
    target_limit = max(0, limit - max(0, int(incoming_bytes)))
    if total <= target_limit:
        return removed
    entries.sort(key=lambda item: item[0])
    for _mtime, path, size in entries:
        if total <= target_limit:
            break
        try:
            path.unlink()
            total -= size
            removed += 1
        except OSError:
            continue
    return removed


def _prune_media_cache(*, incoming_bytes: int = 0, max_bytes: int | None = None, now: float | None = None) -> int:
    with _cache_prune_lock:
        return _prune_media_cache_locked(incoming_bytes=incoming_bytes, max_bytes=max_bytes, now=now)


def _store_cache(target: Path, data: bytes) -> None:
    with _cache_prune_lock:
        _prune_media_cache_locked(incoming_bytes=len(data))
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(target)


def _validate_upstream_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="unsupported scheme")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="userinfo not allowed")
    if not _host_allowed(parsed.hostname or ""):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="host not allowed")
    return parsed.geturl()


@contextmanager
def _guarded_get(
    url: str,
    *,
    headers: dict[str, str],
    timeout: tuple[float, float],
    proxies: dict[str, str] | None = None,
    max_redirects: int = 3,
):
    import requests

    current = _validate_upstream_url(url)
    response = None
    try:
        for _ in range(max_redirects + 1):
            response = requests.get(
                current,
                headers=headers,
                timeout=timeout,
                proxies=proxies,
                allow_redirects=False,
                stream=True,
            )
            if response.status_code in (301, 302, 303, 307, 308):
                location = (response.headers.get("location") or "").strip()
                if not location:
                    response.close()
                    response = None
                    raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="redirect missing location")
                response.close()
                response = None
                current = _validate_upstream_url(urljoin(current, location))
                continue
            break
        else:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="too many redirects")
        yield response
    finally:
        if response is not None:
            response.close()


def _guarded_head(
    url: str,
    *,
    headers: dict[str, str],
    timeout: tuple[float, float],
    max_redirects: int = 3,
):
    import requests

    current = _validate_upstream_url(url)
    for _ in range(max_redirects + 1):
        response = requests.head(current, headers=headers, timeout=timeout, allow_redirects=False)
        if response.status_code in (301, 302, 303, 307, 308):
            location = (response.headers.get("location") or "").strip()
            response.close()
            if not location:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="redirect missing location")
            current = _validate_upstream_url(urljoin(current, location))
            continue
        return response
    raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="too many redirects")


def public_probe_size(url: str) -> int:
    """对外暴露的体积探测：HEAD/Range 只取 Content-Length，失败返回 0。结果短缓存 1 小时。"""
    if not url:
        return 0
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    now = time.time()
    hit = _size_cache.get(key)
    if hit and now - hit[0] < _SIZE_TTL_SECONDS:
        return hit[1]
    try:
        size = max(int(_probe_content_length(url) or 0), 0)
    except Exception:  # noqa: BLE001
        size = 0
    if size > 0:
        _size_cache[key] = (now, size)
    return size


def remote_cache_info(kind: str, ident: str) -> dict[str, Any]:
    """查询 /api/media 的 7 天磁盘缓存命中情况，供下载信息展示。"""
    key_text = str(ident or "").strip()
    if not key_text:
        return {"available": False, "cached": False, "size": 0, "cached_at": 0}
    kind = (kind or "").strip().lower()
    if kind == "xhs":
        raw = f"xhs-original:{key_text}"
    elif kind == "telegram":
        raw = f"telegram-original:{key_text}"
    elif kind == "yike":
        raw = f"yike-original:{key_text}"
    else:
        raw = key_text
    key = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    expired = False
    for cached in _cache_dir().glob(f"{key}.*"):
        try:
            stat = cached.stat()
        except OSError:
            continue
        if stat.st_size <= 0:
            continue
        if time.time() - stat.st_mtime < _CACHE_TTL_SECONDS:
            return {
                "available": True,
                "cached": True,
                "size": int(stat.st_size),
                "cached_at": int(stat.st_mtime),
            }
        expired = True
    return {"available": True, "cached": False, "size": 0, "expired": expired}


def _yike_fallback_bytes(
    *, url: str = "", token: str = ""
) -> tuple[bytes, str] | None:
    """源图失效时按 source_url / token 找一刻备份并回读原图字节。"""
    if not url and not token:
        return None
    try:
        from backend.app.core.database import SessionLocal
        from backend.app.services.yike_sync import fetch_fsid_bytes, find_synced_backup

        db = SessionLocal()
        try:
            found = find_synced_backup(
                db, source_url=url or None, url_contains=token or None
            )
        finally:
            db.close()
        if found is None:
            return None
        item, cookie = found
        return fetch_fsid_bytes(cookie, int(item.fsid))
    except Exception as exc:  # noqa: BLE001
        logger.warning("yike fallback skip ({}): {}", token or url[:60], exc)
        return None


def _guess_ext(content_type: str, url: str) -> str:
    guessed = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ""
    if guessed and guessed != ".bin":
        return ".jpg" if guessed == ".jpe" else guessed
    suffix = Path(url.split("?")[0]).suffix.lower()
    return suffix if suffix and len(suffix) <= 6 else ".img"


@router.get("/proxy")
def proxy_media(
    url: str = Query(..., min_length=8, max_length=4096),
    platform: str = Query("", max_length=16),
):
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="unsupported scheme")
    if not _host_allowed(parsed.hostname or ""):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="host not allowed")

    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    for cached in _cache_dir().glob(f"{key}.*"):
        if time.time() - cached.stat().st_mtime < _CACHE_TTL_SECONDS and cached.stat().st_size > 0:
            media_type = mimetypes.guess_type(cached.name)[0] or "image/jpeg"
            return FileResponse(
                cached,
                media_type=media_type,
                headers={"Cache-Control": "public, max-age=604800, immutable"},
            )
    if _cache_entry_active(_proxy_fail_cache, key):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="media fetch failed recently")

    import requests

    host = (parsed.hostname or "").lower()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Referer": _site_referer(host),
    }
    buffer: bytearray | None = None
    content_type = "image/jpeg"
    fallback_eligible = False
    origin_error: HTTPException | None = None
    # 历史数据里存在 ci.xiaohongshu.com 裸 token（缺品类目录）链接会 404；
    # 按 notes_pre_post/spectrum 等候选前缀逐个探测，取第一个可用者。
    from backend.app.services.url_clean import xhs_ci_fallback_urls

    fetch_urls = xhs_ci_fallback_urls(url)
    for fetch_url in fetch_urls:
        for attempt in range(2):
            try:
                with _guarded_get(
                    fetch_url,
                    timeout=(4, 10),
                    headers=headers,
                    proxies=_proxy_for(platform),
                ) as resp:
                    if resp.status_code in (403, 404, 410):
                        fallback_eligible = True
                        origin_error = HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="远程图片已失效",
                        )
                        break
                    if resp.status_code >= 400:
                        fallback_eligible = True
                        origin_error = HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=f"upstream {resp.status_code}",
                        )
                        break
                    content_type = (resp.headers.get("content-type") or "image/jpeg").split(";")[0].strip()
                    if not content_type.startswith(_ALLOWED_CONTENT_PREFIX):
                        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="unsupported media")
                    buffer = bytearray()
                    for chunk in resp.iter_content(chunk_size=64 * 1024):
                        if not chunk:
                            continue
                        buffer.extend(chunk)
                        if len(buffer) > _MAX_BYTES:
                            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="media too large")
                break
            except HTTPException:
                raise
            except Exception as exc:
                buffer = None
                if attempt == 0:
                    time.sleep(0.4)
                    continue
                logger.warning(f"media proxy failed for {fetch_url[:100]}: {exc}")
                fallback_eligible = True
                origin_error = HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="media fetch failed")
                break
        if buffer:
            break

    if buffer and content_type == "application/octet-stream":
        guessed = (mimetypes.guess_type(url.split("?")[0])[0] or "").strip().lower()
        if guessed.startswith(("image/", "video/")):
            content_type = guessed
        else:
            _sniff_ext, content_type = _sniff_image_type(bytes(buffer))

    if not buffer:
        # 源图失效/拉取失败 → 一刻相册回读兜底（fsid→dlink）
        if fallback_eligible:
            backup = _yike_fallback_bytes(url=url)
            if backup is not None:
                content, content_type = backup
                ext = _guess_ext(content_type, url)
                target = _cache_dir() / f"{key}{ext}"
                _store_cache(target, content)
                logger.info(f"yike fallback served for {url[:80]} {len(content)}B")
                return Response(
                    content=content,
                    media_type=content_type,
                    headers={"Cache-Control": "public, max-age=604800, immutable"},
                )
        _cache_entry_set(_proxy_fail_cache, key, _PROXY_FAIL_TTL_SECONDS)
        if origin_error is not None:
            raise origin_error
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="empty media")
    target = _cache_dir() / f"{key}{_guess_ext(content_type, url)}"
    _store_cache(target, bytes(buffer))
    return Response(
        content=bytes(buffer),
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )


_size_cache: dict[str, tuple[float, int]] = {}
_SIZE_TTL_SECONDS = 3600


def _probe_content_length(url: str) -> int:
    """用 HEAD（失败回退 Range GET）探测远端体积，不下载正文。"""
    from urllib.parse import parse_qs, urlparse

    import requests

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.path.endswith("/api/media/proxy"):
        inner = (parse_qs(parsed.query).get("url") or [""])[0]
        if inner:
            return _probe_content_length(inner)
    if parsed.path.startswith("/api/notes/assets/thumb") or parsed.path.startswith("/api/notes/assets/video-thumb"):
        inner = (parse_qs(parsed.query).get("url") or [""])[0]
        if inner:
            return _probe_content_length(inner)
    if parsed.path.endswith("/api/media/xhs-original"):
        token = (parse_qs(parsed.query).get("token") or [""])[0].strip()
        if token and _XHS_TOKEN_RE.match(token):
            cached = _cached_xhs_original(
                hashlib.sha256(f"xhs-original:{token}".encode("utf-8")).hexdigest()
            )
            return cached.stat().st_size if cached is not None else 0
        return 0
    if parsed.scheme not in ("http", "https") or not _host_allowed(host):
        return 0
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Referer": _site_referer(host),
    }
    try:
        head_resp = _guarded_head(url, headers=headers, timeout=(3, 6))
        try:
            size = int(head_resp.headers.get("content-length") or 0)
            status_code = head_resp.status_code
        finally:
            head_resp.close()
        if size <= 0 and status_code >= 400:
            with _guarded_get(
                url,
                timeout=(3, 6),
                headers={**headers, "Range": "bytes=0-0"},
            ) as ranged:
                match = re.search(r"/(\d+)\s*$", ranged.headers.get("content-range") or "")
                size = int(match.group(1)) if match else int(ranged.headers.get("content-length") or 0)
        return max(size, 0)
    except Exception:
        return 0


@router.get("/size")
def media_size(
    response: Response,
    url: str = Query(..., min_length=8, max_length=4096),
):
    """只回体积，供小程序避免为取大小而整包下载原图。"""
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="unsupported scheme")
    response.headers["Cache-Control"] = "public, max-age=3600"
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    now = time.time()
    hit = _size_cache.get(key)
    if hit and now - hit[0] < _SIZE_TTL_SECONDS:
        return {"size": hit[1]}
    if _cache_entry_active(_size_fail_cache, key, now):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="size unknown")
    if parsed.path.endswith("/api/media/xhs-original"):
        from urllib.parse import parse_qs

        token = (parse_qs(parsed.query).get("token") or [""])[0].strip()
        if token and _XHS_TOKEN_RE.match(token):
            orig_key = hashlib.sha256(f"xhs-original:{token}".encode("utf-8")).hexdigest()
            cached = _cached_xhs_original(orig_key)
            size = cached.stat().st_size if cached is not None else 0
            if size <= 0 and not _cache_entry_active(_xhs_fail_cache, token, now):
                try:
                    candidates = _ranked_xhs_candidates(token)
                except Exception:
                    candidates = []
                if candidates:
                    size = int(candidates[0].get("size") or 0)
                if size <= 0:
                    _cache_entry_set(_xhs_fail_cache, token, _XHS_FAIL_TTL_SECONDS)
            if size > 0:
                _size_cache[key] = (now, size)
                return {"size": size}
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="size unknown")
    size = _probe_content_length(url)
    if size <= 0:
        _cache_entry_set(_size_fail_cache, key, _SIZE_FAIL_TTL_SECONDS)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="size unknown")
    _size_cache[key] = (now, size)
    return {"size": size}


_XHS_TOKEN_RE = re.compile(r"^[A-Za-z0-9]{16,80}$")
_XHS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    "Accept-Encoding": "identity",
    "Referer": "https://www.xiaohongshu.com/",
}


def _xhs_candidates(token: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """返回 (原始图候选, 转码候选)。用 Range 探测体积后取最大可用项。"""
    raw: list[dict[str, str]] = []
    if token.startswith("1040g2jo"):
        raw.append({"url": f"https://sns-avatar-qc.xhscdn.com/avatar/{token}", "kind": "raw"})
    raw.extend(
        [
            {"url": f"https://ci.xiaohongshu.com/notes_pre_post/{token}", "kind": "raw"},
            {"url": f"https://sns-img-qc.xhscdn.com/{token}", "kind": "raw"},
            {"url": f"https://sns-img-hw.xhscdn.com/{token}", "kind": "raw"},
            {"url": f"https://sns-img-bd.xhscdn.com/{token}", "kind": "raw"},
        ]
    )
    jpg = [
        {
            "url": f"https://ci.xiaohongshu.com/notes_pre_post/{token}?imageView2/2/w/0/format/jpg",
            "kind": "jpg",
        },
        {
            "url": f"https://ci.xiaohongshu.com/notes_pre_post/{token}?imageView2/2/w/3000/format/jpg",
            "kind": "jpg",
        },
        {
            "url": f"https://ci.xiaohongshu.com/notes_pre_post/{token}?imageView2/0/format/jpg",
            "kind": "jpg",
        },
        {
            "url": f"https://ci.xiaohongshu.com/note_pre_post_uhdr/{token}"
            "?imageView2/2/w/0/format/jpg/q/95",
            "kind": "jpg",
        },
        {
            "url": f"https://sns-img-qc.xhscdn.com/{token}?imageView2/2/w/0/format/jpg/q/95",
            "kind": "jpg",
        },
        {
            "url": f"https://sns-img-hw.xhscdn.com/{token}?imageView2/2/w/0/format/jpg/q/95",
            "kind": "jpg",
        },
    ]
    seen: set[str] = set()
    for group in (raw, jpg):
        for item in list(group):
            if item["url"] in seen:
                group.remove(item)
            else:
                seen.add(item["url"])
    return raw, jpg


def _probe_xhs(url: str) -> dict[str, Any] | None:
    import requests

    try:
        with _guarded_get(
            url,
            headers={**_XHS_HEADERS, "Range": "bytes=0-0"},
            timeout=(3, 5),
        ) as resp:
            if resp.status_code not in (200, 206):
                return None
            content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            if content_type.startswith("text/"):
                return None
            size = 0
            match = re.search(r"/(\d+)\s*$", resp.headers.get("content-range") or "")
            if match:
                size = int(match.group(1))
            else:
                try:
                    size = int(resp.headers.get("content-length") or 0)
                except ValueError:
                    size = 0
            if size <= 0:
                return None
            return {"url": url, "size": size, "content_type": content_type}
    except Exception:
        return None


def _ranked_xhs_candidates(token: str) -> list[dict[str, Any]]:
    """按兼容格式优先、体积其次排序候选，尽量返回手机可直接保存的 JPEG/PNG。"""
    raw, jpg = _xhs_candidates(token)
    items = raw + jpg
    if not items:
        return []
    pool = _get_xhs_probe_pool()
    probed = list(pool.map(lambda item: _probe_xhs(item["url"]), items))
    seen: set[str] = set()
    hits: list[dict[str, Any]] = []
    for hit in probed:
        if not hit or hit["url"] in seen:
            continue
        seen.add(hit["url"])
        hits.append(hit)

    def _tier(hit: dict[str, Any]) -> int:
        ct = str(hit.get("content_type") or "").lower()
        if ct in ("image/jpeg", "image/png"):
            return 0
        if ct.startswith("image/") and ct not in ("image/heic", "image/avif"):
            return 1
        return 2

    if any(_tier(hit) < 2 for hit in hits):
        hits = [hit for hit in hits if _tier(hit) < 2]
    hits.sort(key=lambda item: (_tier(item), -int(item.get("size") or 0)))
    return hits


def _cached_xhs_original(key: str) -> Path | None:
    for cached in _cache_dir().glob(f"{key}.*"):
        if cached.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        if time.time() - cached.stat().st_mtime < _CACHE_TTL_SECONDS and cached.stat().st_size > 0:
            return cached
    return None


def fetch_xhs_original(token: str) -> tuple[bytes, str]:
    """按小红书图片 token 取最大可用原图字节，带 7 天磁盘缓存。"""
    token = (token or "").strip()
    if not _XHS_TOKEN_RE.match(token):
        raise ValueError("invalid token")

    key = hashlib.sha256(f"xhs-original:{token}".encode("utf-8")).hexdigest()
    cached = _cached_xhs_original(key)
    if cached is not None:
        media_type = mimetypes.guess_type(cached.name)[0] or "image/jpeg"
        return cached.read_bytes(), media_type
    if _cache_entry_active(_xhs_fail_cache, token):
        raise LookupError("原图暂时无法获取")

    with _xhs_orig_lock(token):
        cached = _cached_xhs_original(key)
        if cached is not None:
            media_type = mimetypes.guess_type(cached.name)[0] or "image/jpeg"
            return cached.read_bytes(), media_type
        if _cache_entry_active(_xhs_fail_cache, token):
            raise LookupError("原图暂时无法获取")

        candidates = _ranked_xhs_candidates(token)
        if not candidates:
            _cache_entry_set(_xhs_fail_cache, token, _XHS_FAIL_TTL_SECONDS)
            raise LookupError("原图已失效")

        last_error = "media fetch failed"
        for chosen in candidates:
            expected = int(chosen.get("size") or 0)
            content_type = (
                chosen["content_type"]
                if chosen["content_type"].startswith("image/")
                else "image/jpeg"
            )
            for attempt in range(2):
                try:
                    with _guarded_get(
                        chosen["url"],
                        timeout=(4, 12),
                        headers=_XHS_HEADERS,
                    ) as resp:
                        if resp.status_code in (404, 410):
                            last_error = f"upstream {resp.status_code}"
                            break
                        if resp.status_code >= 400:
                            last_error = f"upstream {resp.status_code}"
                            break
                        upstream_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                        if upstream_type.startswith("text/"):
                            last_error = f"upstream type {upstream_type}"
                            break
                        if upstream_type.startswith("image/"):
                            content_type = upstream_type
                        buffer = bytearray()
                        for chunk in resp.iter_content(chunk_size=64 * 1024):
                            if not chunk:
                                continue
                            buffer.extend(chunk)
                            if len(buffer) > _MAX_BYTES:
                                raise HTTPException(
                                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                    detail="media too large",
                                )
                    if expected > 0 and len(buffer) != expected:
                        raise IOError(f"incomplete {len(buffer)}/{expected}")
                    if not buffer:
                        raise IOError("empty media")
                    target = _cache_dir() / f"{key}{_guess_ext(content_type, chosen['url'])}"
                    _store_cache(target, bytes(buffer))
                    with _cache_state_guard:
                        _xhs_fail_cache.pop(token, None)
                    logger.info(
                        f"xhs original {token[:16]}… {len(buffer)}B {content_type} <- {chosen['url'][:80]}"
                    )
                    return bytes(buffer), content_type
                except HTTPException:
                    raise
                except Exception as exc:
                    last_error = str(exc)
                    if attempt == 0:
                        time.sleep(0.3)
                        continue
                    logger.warning(
                        f"xhs original candidate failed for {token[:24]} url={chosen['url'][:70]}: {exc}"
                    )
                    break
        _cache_entry_set(_xhs_fail_cache, token, _XHS_FAIL_TTL_SECONDS)
        raise RuntimeError(last_error)


@router.get("/yike-original")
def yike_original(asset_id: int = Query(..., gt=0)):
    """按素材 id 从一刻相册回读原图（fsid→dlink），带 7 天磁盘缓存。"""
    from backend.app.core.database import SessionLocal
    from backend.app.services.yike_sync import fetch_fsid_bytes, find_synced_backup

    db = SessionLocal()
    try:
        found = find_synced_backup(db, asset_id=asset_id)
    finally:
        db.close()
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="一刻备份不存在")
    item, cookie = found
    fsid = int(item.fsid or 0)
    if not fsid:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="一刻备份不存在")

    key = hashlib.sha256(f"yike-original:{fsid}".encode("utf-8")).hexdigest()
    for cached in _cache_dir().glob(f"{key}.*"):
        if time.time() - cached.stat().st_mtime < _CACHE_TTL_SECONDS and cached.stat().st_size > 0:
            media_type = mimetypes.guess_type(cached.name)[0] or "image/jpeg"
            return FileResponse(
                cached,
                media_type=media_type,
                headers={"Cache-Control": "public, max-age=604800, immutable"},
            )

    try:
        content, content_type = fetch_fsid_bytes(cookie, fsid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=f"yike fetch failed: {exc}"
        ) from exc
    if not content_type.startswith(_ALLOWED_CONTENT_PREFIX):
        _ext, content_type = _sniff_image_type(content)
    target = _cache_dir() / f"{key}{_guess_ext(content_type, f'asset{asset_id}')}"
    _store_cache(target, content)
    logger.info(f"yike original asset={asset_id} fsid={fsid} {len(content)}B {content_type}")
    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )


@router.get("/xhs-original")
def xhs_original(token: str = Query(..., min_length=16, max_length=80)):
    """按小红书 token 挑选最大可用原图，兼容不同批次的 CDN 与 HEIC。"""
    try:
        content, media_type = fetch_xhs_original(token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid token") from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


def _sniff_image_type(content: bytes) -> tuple[str, str]:
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if content.startswith(b"GIF8"):
        return ".gif", "image/gif"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp", "image/webp"
    if len(content) >= 12 and content[4:8] == b"ftyp":
        brand = content[8:12]
        if brand in (b"avif", b"avis"):
            return ".avif", "image/avif"
        if brand in (b"heic", b"heix", b"hevc", b"mif1"):
            return ".heic", "image/heic"
    return ".jpg", "image/jpeg"


_TELEGRAM_BOT_FILE_RE = re.compile(r"^https?://api\.telegram\.org/file/bot[^/]+/", re.I)


def _stb_image_telegram_url(album_id: str, image_id: str) -> str:
    """从 STB 图片记录取 Telegram 直链，仅服务端使用，不返回给客户端。"""
    try:
        from bson import ObjectId

        from backend.app.qtb.stb.db import get_collection

        doc = get_collection("images").find_one(
            {"_id": ObjectId(image_id), "album": ObjectId(album_id)},
            {"telegramUrl": 1, "url": 1, "originalUrl": 1, "r2Url": 1},
        )
    except Exception:
        return ""
    if not doc:
        return ""
    for field in ("telegramUrl", "url", "originalUrl", "r2Url"):
        raw = str(doc.get(field) or "").strip()
        if raw and _TELEGRAM_BOT_FILE_RE.match(raw):
            return raw
    return ""


def _fetch_telegram_bot_url(url: str) -> bytes:
    import requests

    if not _TELEGRAM_BOT_FILE_RE.match(str(url or "").strip()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid telegram file url")
    try:
        with requests.get(url, timeout=(5, 30), stream=True, allow_redirects=False) as resp:
            if resp.status_code != 200:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="telegram file unavailable")
            buffer = bytearray()
            for chunk in resp.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                buffer.extend(chunk)
                if len(buffer) > _MAX_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="media too large"
                    )
            return bytes(buffer)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram file proxy failed: %s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="telegram fetch failed")


@router.get("/telegram-original")
def telegram_original(
    album_id: str = Query(..., min_length=8, max_length=64),
    image_id: str = Query(..., min_length=8, max_length=64),
):
    """原图缺失时从 Telegram document 冷备/历史直链按需拉取并落本地缓存；bot token 仅在服务端使用。"""
    from backend.app.core.database import SessionLocal
    from backend.app.services.telegram_archive import fetch_original_bytes
    from backend.app.services.wechat.sources import get_stb_image_original

    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", album_id or "") or not re.fullmatch(
        r"[A-Za-z0-9_-]{8,64}", image_id or ""
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid id")
    meta = get_stb_image_original(album_id, image_id)
    file_id = str(meta.get("telegramOriginalFileId") or "").strip()
    source_url = "" if file_id else _stb_image_telegram_url(album_id, image_id)
    if not file_id and not source_url:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="原图备份不存在")

    cache_ident = f"telegram-original:{file_id}" if file_id else f"telegram-url:{album_id}:{image_id}"
    key = hashlib.sha256(cache_ident.encode("utf-8")).hexdigest()
    for cached in _cache_dir().glob(f"{key}.*"):
        if time.time() - cached.stat().st_mtime < _CACHE_TTL_SECONDS and cached.stat().st_size > 0:
            media_type = mimetypes.guess_type(cached.name)[0] or "image/jpeg"
            if media_type == "application/octet-stream":
                media_type = "image/jpeg"
            return FileResponse(
                cached,
                media_type=media_type,
                headers={"Cache-Control": "public, max-age=604800, immutable"},
            )

    if file_id:
        db = SessionLocal()
        try:
            fetched = fetch_original_bytes(db, album_id=album_id, image_id=image_id)
        finally:
            db.close()
        if not fetched:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="原图备份拉取失败")
        content, _ = fetched
    else:
        content = _fetch_telegram_bot_url(source_url)
        if not content:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="telegram file empty")
    ext, media_type = _sniff_image_type(content)
    target = _cache_dir() / f"{key}{ext}"
    _store_cache(target, content)
    logger.info(f"telegram original {album_id}/{image_id} {len(content)}B {media_type}")
    return Response(
        content=content,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )
