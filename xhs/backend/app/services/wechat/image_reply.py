from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict

import httpx
from loguru import logger
from sqlalchemy.orm import Session

from backend.app.models import WechatAccount, WechatMessage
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
    deadline: float = 15.0,
) -> str:
    if not qr_url.strip():
        return ""
    key = _cache_key(account, qr_url)
    cached = _cache_get(key)
    if cached:
        return cached
    budget = max(float(deadline), 0.1)
    deadline_at = time.monotonic() + budget
    # 后台发送不受被动回复 5 秒限制，给微信素材下载与上传留足时间。
    download_timeout = max(min(5.0, deadline_at - time.monotonic()), 0.1)
    try:
        content, content_type = download_qrcode(qr_url, timeout=download_timeout)
        remaining = deadline_at - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("二维码素材上传预算不足")
        upload_timeout = max(min(remaining, 10.0), 0.1)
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


def deliver_qrcode_image(
    db: Session,
    subscription: WechatAccount,
    openid: str,
    code: str,
    *,
    qr_url: str = "",
) -> bool:
    """后台生成带参二维码并作为客服图片消息发送，失败只记录日志。"""
    from backend.app.services.wechat.bridge import bind_qr_url, service_account

    service = service_account(db)
    if service is None:
        logger.warning(f"绑定二维码发送跳过：未配置服务号 subscription={subscription.id}")
        return False
    if not qr_url:
        qr_url = bind_qr_url(db, service, code)
    if not qr_url:
        logger.warning(f"绑定二维码生成失败 subscription={subscription.id}")
        return False
    media_id = qrcode_media_id(db, subscription, qr_url)
    if not media_id:
        logger.warning(f"绑定二维码素材不可用 subscription={subscription.id}")
        return False

    outbound = WechatMessage(
        account_id=subscription.id,
        openid=openid.strip(),
        direction="out",
        msg_type="image",
        content="绑定二维码",
        status="sending",
        raw_json={"bind_code": code},
    )
    db.add(outbound)
    db.commit()
    db.refresh(outbound)
    try:
        WechatClient(db, subscription).post(
            "/cgi-bin/message/custom/send",
            {"touser": openid.strip(), "msgtype": "image", "image": {"media_id": media_id}},
            timeout=10,
        )
    except Exception as exc:
        outbound.status = "failed"
        outbound.raw_json = {**(outbound.raw_json or {}), "error": type(exc).__name__}
        db.commit()
        logger.warning(
            f"绑定二维码客服消息发送失败 account={subscription.id} message={outbound.id} "
            f"error={type(exc).__name__}"
        )
        return False
    outbound.status = "sent"
    db.commit()
    return True


def send_qrcode_message(
    subscription_id: int,
    openid: str,
    code: str,
    *,
    qr_url: str = "",
    runner=None,
) -> None:
    """异步发送绑定二维码，避免阻塞微信被动回复。"""

    def job() -> None:
        from backend.app.core.database import SessionLocal

        db = SessionLocal()
        try:
            subscription = db.get(WechatAccount, subscription_id)
            if subscription is None:
                return
            deliver_qrcode_image(db, subscription, openid, code, qr_url=qr_url)
        except Exception as exc:
            logger.warning(
                f"绑定二维码后台任务失败 subscription={subscription_id} error={type(exc).__name__}"
            )
        finally:
            db.close()

    if runner is not None:
        runner(job)
        return
    threading.Thread(target=job, daemon=True, name=f"wechat-qr-{subscription_id}").start()
