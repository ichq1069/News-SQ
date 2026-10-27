from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict

import httpx
from loguru import logger
from sqlalchemy.orm import Session

from backend.app.models import WechatAccount
from backend.app.services.wechat.client import WechatClient

QR_CACHE_TTL_SECONDS = 7200
QR_MAX_BYTES = 2 * 1024 * 1024
QR_CACHE_MAX_ITEMS = 256

_CONTENT_TYPE_KIND = {
    "image/jpeg": "jpeg",
    "image/jpg": "jpeg",
    "image/png": "png",
}

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# 进程内缓存：多 worker 部署时每个进程各存一份，只用于减少重复上传，不承担一致性职责。
_CACHE: "OrderedDict[tuple[int, str], tuple[str, float]]" = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _sniff_image_kind(content: bytes) -> str:
    """按文件头复核真实类型，替代已弃用的 imghdr（Python 3.13 移除）。"""
    if content.startswith(_PNG_SIGNATURE):
        return "png"
    if content[:3] == b"\xff\xd8\xff":
        return "jpeg"
    return ""


def _cache_key(account: WechatAccount, qr_url: str) -> tuple[int, str]:
    digest = hashlib.sha256(qr_url.encode("utf-8")).hexdigest()
    return int(account.id or 0), digest


def _cache_get(key: tuple[int, str]) -> str:
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry is None:
            return ""
        media_id, expires_at = entry
        if expires_at <= now:
            _CACHE.pop(key, None)
            return ""
        _CACHE.move_to_end(key)
        return media_id


def _cache_set(key: tuple[int, str], media_id: str) -> None:
    expires_at = time.monotonic() + QR_CACHE_TTL_SECONDS
    with _CACHE_LOCK:
        _CACHE[key] = (media_id, expires_at)
        _CACHE.move_to_end(key)
        while len(_CACHE) > QR_CACHE_MAX_ITEMS:
            _CACHE.popitem(last=False)


def clear_qr_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def download_qrcode(qr_url: str, *, timeout: float = 1.2) -> tuple[bytes, str]:
    if not qr_url.strip():
        raise ValueError("二维码地址为空")
    budget = max(float(timeout), 0.1)
    deadline_at = time.monotonic() + budget
    with httpx.stream("GET", qr_url, follow_redirects=True, timeout=budget) as response:
        response.raise_for_status()
        content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
        if content_type not in _CONTENT_TYPE_KIND:
            raise ValueError("二维码素材类型不受支持")
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_bytes():
            if not chunk:
                continue
            total += len(chunk)
            if total > QR_MAX_BYTES:
                raise ValueError("二维码素材超过 2MB")
            if time.monotonic() > deadline_at:
                raise TimeoutError("二维码素材下载超时")
            chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise ValueError("二维码素材为空")
    kind = _sniff_image_kind(content)
    if kind != _CONTENT_TYPE_KIND[content_type]:
        raise ValueError("二维码素材真实类型与声明不符")
    return content, content_type


def qrcode_media_id(
    db: Session,
    account: WechatAccount,
    qr_url: str,
    *,
    deadline: float = 2.5,
) -> str:
    if not qr_url.strip():
        return ""
    key = _cache_key(account, qr_url)
    cached = _cache_get(key)
    if cached:
        return cached
    budget = max(float(deadline), 0.1)
    deadline_at = time.monotonic() + budget
    download_timeout = max(min(budget * 0.45, deadline_at - time.monotonic()), 0.1)
    try:
        content, content_type = download_qrcode(qr_url, timeout=download_timeout)
        remaining = deadline_at - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("二维码素材上传预算不足")
        upload_timeout = max(min(remaining, 2.0), 0.1)
        suffix = "png" if content_type == "image/png" else "jpg"
        upload_content_type = "image/jpeg" if content_type == "image/jpg" else content_type
        payload = WechatClient(db, account).upload(
            "/cgi-bin/media/upload",
            filename=f"qrcode.{suffix}",
            content=content,
            content_type=upload_content_type,
            params={"type": "image"},
            timeout=upload_timeout,
        )
        media_id = str(payload.get("media_id") or "")
        if not media_id:
            raise ValueError("微信未返回临时素材 media_id")
    except Exception as exc:
        logger.warning(f"二维码图片素材处理失败 account={account.id} error={type(exc).__name__}")
        return ""
    _cache_set(key, media_id)
    return media_id
