from __future__ import annotations

import html
import os
import time
from datetime import timedelta
from pathlib import Path
from threading import Lock
from typing import Any, Optional

import requests
from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.signed_url import sign_media_url
from backend.app.core.database import SessionLocal
from backend.app.core.security import decrypt_text, encrypt_text
from backend.app.core.time import shanghai_now
from backend.app.models import (
    Note,
    NoteAsset,
    TelegramSetting,
    TelegramSyncBatch,
    TelegramSyncItem,
)

# STB 现网种子默认（管理员可在后台覆盖；env 可再覆盖）
_SEED = {
    "bot_token": "",
    "chat_id": "",
    "proxy": "",
    "timeout": 30,
}

_SEND_LOCK = Lock()
_VALID_STATUS = {"success", "failed", "skipped"}

# 手动取消：记录请求取消的批次，worker 在每个素材处理前检查
_CANCEL_LOCK = Lock()
_CANCEL_REQUESTED: set[int] = set()


def _is_cancel_requested(batch_id: int) -> bool:
    with _CANCEL_LOCK:
        return batch_id in _CANCEL_REQUESTED


def _clear_cancel(batch_id: int) -> None:
    with _CANCEL_LOCK:
        _CANCEL_REQUESTED.discard(batch_id)


def request_cancel(batch_id: int, user_id: Optional[int] = None) -> dict[str, Any]:
    """请求取消运行中的批次；worker 会在下一个素材前停止。"""
    db = SessionLocal()
    try:
        batch = db.get(TelegramSyncBatch, batch_id)
        if batch is None or (user_id is not None and batch.user_id != user_id):
            return {"ok": False, "error": "not_found"}
        if batch.status not in ("running", "pending"):
            return {"ok": False, "error": "not_running"}
        with _CANCEL_LOCK:
            _CANCEL_REQUESTED.add(batch_id)
        batch.status = "cancelled"
        batch.error = "cancelled_by_user"
        batch.finished_at = shanghai_now()
        db.commit()
        return {"ok": True, "batch_id": batch_id, "status": "cancelled"}
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning(f"telegram cancel failed: {exc}")
        return {"ok": False, "error": str(exc)}
    finally:
        db.close()



def mask_token(token: str) -> str:
    if not token:
        return ""
    if len(token) <= 8:
        return "****"
    return f"{token[:4]}...{token[-4:]}"


def _env_override(key: str, fallback: str) -> str:
    return (os.environ.get(key) or "").strip() or fallback


def _scrub(text: str) -> str:
    """Remove bot token from any string before logging/returning."""
    import re

    t = str(text or "")
    return re.sub(r"bot\d{6,}:[A-Za-z0-9_-]{20,}", "bot***", t)


def _scrub_with_token(text: str, token: str) -> str:
    import re

    t = str(text or "")
    if token:
        t = t.replace(token, "***")
    return re.sub(r"bot\d{6,}:[A-Za-z0-9_-]{20,}", "bot***", t)


PLATFORM_CHAT_FIELDS = {
    "xhs": "chat_id_xhs",
    "douyin": "chat_id_douyin",
    "ins": "chat_id_ins",
    "x": "chat_id_x",
    "weibo": "chat_id_weibo",
}


def _new_setting_row(user_id: Optional[int], seed: TelegramSetting | None = None) -> TelegramSetting:
    token = _env_override("TELEGRAM_BOT_TOKEN", _SEED["bot_token"])
    inherit = user_id is None
    return TelegramSetting(
        user_id=user_id,
        enabled=bool(seed.enabled) if seed and inherit else False,
        auto_sync=bool(seed.auto_sync) if seed and inherit else False,
        video_auto_sync=bool(seed.video_auto_sync) if seed and inherit else True,
        ins_auto_sync=bool(seed.ins_auto_sync) if seed and inherit else False,
        x_auto_sync=bool(seed.x_auto_sync) if seed and inherit else False,
        bot_token_encrypted=seed.bot_token_encrypted if seed else encrypt_text(token),
        bot_token_masked=seed.bot_token_masked if seed else mask_token(token),
        chat_id=(seed.chat_id if seed else _env_override("TELEGRAM_CHAT_ID", _SEED["chat_id"]))
        if user_id is None
        else "",
        proxy=seed.proxy if seed else _env_override("TELEGRAM_PROXY", _SEED["proxy"]),
        timeout=seed.timeout if seed else _SEED["timeout"],
        base_api_url=seed.base_api_url if seed else "https://api.telegram.org",
        file_proxy_url=seed.file_proxy_url if seed else "",
    )


def get_setting_row(
    db: Session,
    user_id: Optional[int] = None,
    create: bool = True,
) -> TelegramSetting | None:
    """按用户取配置；user_id 为空时复用最早一行（兼容单用户旧数据）。"""
    rows = list(db.scalars(select(TelegramSetting).order_by(TelegramSetting.id.asc())).all())
    if user_id is None:
        row = rows[0] if rows else None
        if row is None and create:
            row = _new_setting_row(None)
            db.add(row)
            db.commit()
            db.refresh(row)
        return row
    for row in rows:
        if row.user_id == user_id:
            return row
    if not create:
        return None
    seed = rows[0] if rows else None
    row = _new_setting_row(user_id, seed)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def chat_id_for(row: TelegramSetting | None, platform: str | None = None) -> str:
    """取平台群组 ID；未单独配置时回退到旧的 chat_id。"""
    if row is None:
        return ""
    field = PLATFORM_CHAT_FIELDS.get((platform or "xhs").lower())
    value = (getattr(row, field) or "").strip() if field else ""
    return value or (row.chat_id or "").strip()


def get_bot_token(row: TelegramSetting | None) -> str:
    if row is None or not row.bot_token_encrypted:
        return _env_override("TELEGRAM_BOT_TOKEN", _SEED["bot_token"])
    try:
        return decrypt_text(row.bot_token_encrypted)
    except Exception:
        return ""


def parse_ingest_chat_ids(raw: str | None) -> list[str]:
    """Accept JSON array or newline/comma separated chat ids."""
    import json
    import re

    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
    parts = re.split(r"[\s,，;；]+", text)
    return [p.strip() for p in parts if p.strip()]


def serialize_ingest_chat_ids(ids: list[str] | None) -> str:
    import json

    cleaned = [str(x).strip() for x in (ids or []) if str(x).strip()]
    return json.dumps(cleaned, ensure_ascii=False)


def serialize_setting(row: TelegramSetting | None) -> dict[str, Any]:
    if row is None:
        return {
            "enabled": False,
            "auto_sync": False,
            "video_auto_sync": True,
            "ins_auto_sync": False,
            "x_auto_sync": False,
            "bot_token_masked": "",
            "has_bot_token": False,
            "user_id": None,
            "chat_id": "",
            "chat_ids": {name: "" for name in PLATFORM_CHAT_FIELDS},
            "proxy": "",
            "timeout": 30,
            "base_api_url": "https://api.telegram.org",
            "file_proxy_url": "",
            "ingest_enabled": False,
            "ingest_chat_ids": [],
            "updated_at": None,
        }
    token = get_bot_token(row)
    return {
        "enabled": bool(row.enabled),
        "auto_sync": bool(row.auto_sync),
        "video_auto_sync": bool(row.video_auto_sync),
        "ins_auto_sync": bool(row.ins_auto_sync),
        "x_auto_sync": bool(row.x_auto_sync),
        "bot_token_masked": mask_token(token),
        "has_bot_token": bool(token),
        "user_id": row.user_id,
        "chat_id": row.chat_id or "",
        "chat_ids": {
            platform: (getattr(row, field) or "")
            for platform, field in PLATFORM_CHAT_FIELDS.items()
        },
        "proxy": row.proxy or "",
        "timeout": int(row.timeout or 30),
        "base_api_url": row.base_api_url or "https://api.telegram.org",
        "file_proxy_url": row.file_proxy_url or "",
        "ingest_enabled": bool(getattr(row, "ingest_enabled", False)),
        "ingest_chat_ids": parse_ingest_chat_ids(getattr(row, "ingest_chat_ids", "") or ""),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_setting(
    db: Session,
    *,
    user_id: Optional[int] = None,
    enabled: Optional[bool] = None,
    auto_sync: Optional[bool] = None,
    video_auto_sync: Optional[bool] = None,
    ins_auto_sync: Optional[bool] = None,
    x_auto_sync: Optional[bool] = None,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    chat_ids: Optional[dict[str, str]] = None,
    proxy: Optional[str] = None,
    timeout: Optional[int] = None,
    base_api_url: Optional[str] = None,
    file_proxy_url: Optional[str] = None,
    ingest_enabled: Optional[bool] = None,
    ingest_chat_ids: Optional[list[str] | str] = None,
) -> TelegramSetting:
    row = get_setting_row(db, user_id=user_id, create=True)
    assert row is not None
    if enabled is not None:
        row.enabled = bool(enabled)
    if auto_sync is not None:
        row.auto_sync = bool(auto_sync)
    if video_auto_sync is not None:
        row.video_auto_sync = bool(video_auto_sync)
    if ins_auto_sync is not None:
        row.ins_auto_sync = bool(ins_auto_sync)
    if x_auto_sync is not None:
        row.x_auto_sync = bool(x_auto_sync)
    if bot_token is not None and bot_token.strip() and not bot_token.strip().startswith("****"):
        token = bot_token.strip()
        row.bot_token_encrypted = encrypt_text(token)
        row.bot_token_masked = mask_token(token)
    if chat_id is not None:
        row.chat_id = str(chat_id).strip()
    for platform, value in (chat_ids or {}).items():
        field = PLATFORM_CHAT_FIELDS.get(platform)
        if field and value is not None:
            setattr(row, field, str(value).strip())
    if proxy is not None:
        row.proxy = proxy.strip()
    if timeout is not None:
        row.timeout = max(5, min(int(timeout), 120))
    if base_api_url is not None and base_api_url.strip():
        row.base_api_url = base_api_url.strip().rstrip("/")
    if file_proxy_url is not None:
        row.file_proxy_url = file_proxy_url.strip()
    if ingest_enabled is not None:
        row.ingest_enabled = bool(ingest_enabled)
    if ingest_chat_ids is not None:
        if isinstance(ingest_chat_ids, str):
            ids = parse_ingest_chat_ids(ingest_chat_ids)
        else:
            ids = [str(x).strip() for x in ingest_chat_ids if str(x).strip()]
        row.ingest_chat_ids = serialize_ingest_chat_ids(ids)
    token = get_bot_token(row)
    if row.enabled and (
        not token or not (row.chat_id or any(getattr(row, field) for field in PLATFORM_CHAT_FIELDS.values()))
    ):
        db.rollback()
        raise ValueError("enabled 时 botToken 与 chatId 不能为空")
    if getattr(row, "ingest_enabled", False):
        if not token:
            db.rollback()
            raise ValueError("开启群消息入库需要 botToken")
        if not parse_ingest_chat_ids(getattr(row, "ingest_chat_ids", "") or ""):
            db.rollback()
            raise ValueError("开启群消息入库需要至少一个 ingestChatIds")
    db.commit()
    db.refresh(row)
    return row


def _proxies(proxy: str) -> dict[str, str] | None:
    if not proxy:
        return None
    return {"http": proxy, "https": proxy}


def _api_base(row: TelegramSetting) -> str:
    base = (row.base_api_url or "https://api.telegram.org").rstrip("/")
    token = get_bot_token(row)
    return f"{base}/bot{token}"


def test_connection(db: Session, user_id: Optional[int] = None) -> dict[str, Any]:
    row = get_setting_row(db, user_id=user_id, create=True)
    assert row is not None
    token = get_bot_token(row)
    if not token:
        return {"ok": False, "error": "bot_token_missing"}
    base = _api_base(row)
    proxies = _proxies(row.proxy or "")
    timeout = row.timeout or 30
    try:
        r = requests.get(f"{base}/getMe", timeout=timeout, proxies=proxies)
        data = r.json()
        if not data.get("ok"):
            return {"ok": False, "error": str(data.get("description") or f"http_{r.status_code}")}
        result: dict[str, Any] = {
            "ok": True,
            "bot": (data.get("result") or {}).get("username") or "",
        }
        chats: dict[str, str] = {}
        errors: dict[str, str] = {}
        for platform in PLATFORM_CHAT_FIELDS:
            chat_id = chat_id_for(row, platform)
            if not chat_id:
                continue
            try:
                r2 = requests.get(
                    f"{base}/getChat",
                    params={"chat_id": chat_id},
                    timeout=timeout,
                    proxies=proxies,
                )
                d2 = r2.json()
                if d2.get("ok"):
                    chat = d2.get("result") or {}
                    chats[platform] = chat.get("title") or chat.get("username") or str(chat_id)
                else:
                    errors[platform] = str(d2.get("description") or "")
            except Exception as exc:
                errors[platform] = _scrub_with_token(str(exc), token)
        if chats:
            result["chats"] = chats
            result["chat"] = chats.get("xhs") or next(iter(chats.values()))
        if errors:
            result["chat_errors"] = errors
        return result
    except Exception as exc:
        return {"ok": False, "error": _scrub_with_token(str(exc), token)}


def _download_bytes(url: str, timeout: int, proxy: str) -> bytes | None:
    try:
        r = requests.get(url, timeout=timeout, proxies=_proxies(proxy), headers={"Referer": "https://www.xiaohongshu.com/"})
        if r.ok and len(r.content) >= 100:
            return r.content
    except Exception as exc:
        logger.warning(f"telegram sync download failed: {_scrub(str(exc))}")
    # 浏览器拉流兜底
    try:
        from backend.app.services.browser_transfer import fetch_bytes_via_browser

        return fetch_bytes_via_browser(url, timeout=min(timeout, 45))
    except Exception:
        return None


def _probe_media_url(url: str, timeout: int, proxy: str) -> bool:
    try:
        r = requests.get(
            url,
            timeout=min(timeout, 15),
            proxies=_proxies(proxy),
            headers={"Referer": "https://www.xiaohongshu.com/", "Range": "bytes=0-1023"},
            stream=True,
        )
        try:
            return r.ok and bool(r.raw.read(64))
        finally:
            r.close()
    except Exception:
        return False


TELEGRAM_PHOTO_MAX_BYTES = 9_500_000
TELEGRAM_PHOTO_MAX_SUM = 10000
TELEGRAM_PHOTO_MAX_SIDE = 4096


def _normalize_photo_bytes(content: bytes) -> bytes:
    """把图片处理成 Telegram sendPhoto 可接受的 jpg。

    - webp 等非 jpg/png 转 jpeg
    - 宽高和超过 10000 或单边超过 4096 时等比缩小，避免 PHOTO_INVALID_DIMENSIONS
    - 体积超过约 9.5MB（Telegram 上限 10MB）时逐级降低质量与尺寸
    """
    if not content or len(content) < 16:
        return content
    try:
        from io import BytesIO

        from PIL import Image

        with Image.open(BytesIO(content)) as im:
            converted = im.convert("RGB")
            width, height = converted.size
            needs_resize = (
                width + height > TELEGRAM_PHOTO_MAX_SUM
                or max(width, height) > TELEGRAM_PHOTO_MAX_SIDE
            )
            if needs_resize:
                scale = min(
                    TELEGRAM_PHOTO_MAX_SIDE / max(width, height),
                    TELEGRAM_PHOTO_MAX_SUM / (width + height),
                    1.0,
                )
                converted = converted.resize(
                    (max(1, int(width * scale)), max(1, int(height * scale))),
                    Image.LANCZOS,
                )
            is_jpeg = content[:3] == b"\xff\xd8\xff"
            if (
                not needs_resize
                and is_jpeg
                and len(content) <= TELEGRAM_PHOTO_MAX_BYTES
            ):
                return content
            for quality in (92, 86, 80, 72, 64):
                buf = BytesIO()
                converted.save(buf, format="JPEG", quality=quality, optimize=True)
                data = buf.getvalue()
                if len(data) <= TELEGRAM_PHOTO_MAX_BYTES:
                    return data
            for _ in range(6):
                width, height = converted.size
                converted = converted.resize(
                    (max(1, int(width * 0.75)), max(1, int(height * 0.75))),
                    Image.LANCZOS,
                )
                buf = BytesIO()
                converted.save(buf, format="JPEG", quality=72, optimize=True)
                data = buf.getvalue()
                if len(data) <= TELEGRAM_PHOTO_MAX_BYTES:
                    return data
            return data
    except Exception as exc:
        logger.warning(f"telegram photo normalize failed: {_scrub(str(exc))}")
        return content


def _read_local_media(asset: NoteAsset) -> bytes | None:
    if not asset.local_path:
        return None
    settings = get_settings()
    media_file = Path(settings.storage_dir) / "media" / asset.local_path
    try:
        if media_file.is_file() and media_file.stat().st_size >= 100:
            return media_file.read_bytes()
    except Exception as exc:
        logger.warning(f"telegram sync read local failed: {_scrub(str(exc))}")
    return None


def _resolve_r2_url(asset: NoteAsset) -> str:
    try:
        from backend.app.services.r2down import query_hash, query_r2_url, r2_enabled

        if not r2_enabled():
            return ""
        if asset.url:
            url = query_r2_url(asset.url)
            if url:
                return url
        if asset.md5 or asset.sha1 or asset.sha256:
            info = query_hash(
                md5=asset.md5 or "",
                sha1=asset.sha1 or "",
                sha256=asset.sha256 or "",
            )
            return str(info.get("r2_url") or "")
    except Exception as exc:
        logger.warning(f"telegram sync resolve r2 failed: {_scrub(str(exc))}")
    return ""


def _collect_raw_image_urls(raw: Any, limit: int = 30) -> list[str]:
    urls: list[str] = []

    def walk(node: Any, depth: int) -> None:
        if len(urls) >= limit or depth > 6:
            return
        if isinstance(node, str):
            text = node.strip()
            if text.startswith(("http://", "https://")) and any(
                ext in text for ext in (".jpg", ".jpeg", ".png", ".webp", "xhscdn", "sinaimg", "weibocdn")
            ):
                if text not in urls:
                    urls.append(text)
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
            return
        if isinstance(node, (list, tuple)):
            for item in node:
                walk(item, depth + 1)

    walk(raw, 0)
    return urls


def _asset_source_url(db: Session, asset: NoteAsset) -> str:
    settings = get_settings()
    if asset.local_path:
        from pathlib import Path as _Path

        media_file = _Path(settings.storage_dir) / "media" / asset.local_path
        if media_file.is_file():
            base = (settings.public_media_base or "").rstrip("/")
            return f"{base}{sign_media_url(asset.local_path)}"
    return asset.url


def _send_photo(
    row: TelegramSetting,
    *,
    chat_id: str,
    photo: bytes | str,
    caption: str = "",
    filename: str = "image.jpg",
) -> dict[str, Any]:
    """带 429 重试的 sendPhoto。photo 为 bytes 时 multipart，否则传 URL。"""
    base = _api_base(row)
    proxies = _proxies(row.proxy or "")
    timeout = row.timeout or 30
    last_err = ""
    for attempt in range(3):
        try:
            if isinstance(photo, (bytes, bytearray)):
                files = {"photo": (filename, photo, "image/jpeg")}
                data: dict[str, Any] = {"chat_id": chat_id}
                if caption:
                    data["caption"] = html.escape(caption)
                    data["parse_mode"] = "HTML"
                r = requests.post(
                    f"{base}/sendPhoto",
                    data=data,
                    files=files,
                    timeout=timeout + 30,
                    proxies=proxies,
                )
            else:
                data = {"chat_id": chat_id, "photo": photo}
                if caption:
                    data["caption"] = html.escape(caption)
                    data["parse_mode"] = "HTML"
                r = requests.post(f"{base}/sendPhoto", data=data, timeout=timeout + 15, proxies=proxies)
            payload = r.json() if r.content else {}
            if payload.get("ok"):
                result_obj = payload.get("result") or {}
                msg_id = str(result_obj.get("message_id") or "")
                return {"ok": True, "message_id": msg_id, "file_id": _extract_file_id(result_obj)}
            desc = str(payload.get("description") or f"http_{r.status_code}")
            if r.status_code == 429 or "429" in desc or "Too Many" in desc:
                retry_after = 1
                params = payload.get("parameters") or {}
                try:
                    retry_after = int(params.get("retry_after") or 1)
                except Exception:
                    retry_after = 1
                last_err = desc
                time.sleep(min(retry_after, 30))
                continue
            return {"ok": False, "error": desc}
        except Exception as exc:
            last_err = _scrub_with_token(str(exc), get_bot_token(row))
            time.sleep(1 + attempt)
    return {"ok": False, "error": last_err or "send_failed"}


def _send_document(
    row: TelegramSetting,
    *,
    chat_id: str,
    document: bytes | str,
    caption: str = "",
    filename: str = "file.bin",
) -> dict[str, Any]:
    """带 429 重试的 sendDocument，用作视频超限 fallback。"""
    base = _api_base(row)
    proxies = _proxies(row.proxy or "")
    timeout = row.timeout or 30
    last_err = ""
    for attempt in range(3):
        try:
            if isinstance(document, (bytes, bytearray)):
                files = {"document": (filename, document, "application/octet-stream")}
                data: dict[str, Any] = {"chat_id": chat_id}
                if caption:
                    data["caption"] = html.escape(caption)
                    data["parse_mode"] = "HTML"
                r = requests.post(
                    f"{base}/sendDocument",
                    data=data,
                    files=files,
                    timeout=timeout + 60,
                    proxies=proxies,
                )
            else:
                data = {"chat_id": chat_id, "document": document}
                if caption:
                    data["caption"] = html.escape(caption)
                    data["parse_mode"] = "HTML"
                r = requests.post(f"{base}/sendDocument", data=data, timeout=timeout + 15, proxies=proxies)
            payload = r.json() if r.content else {}
            if payload.get("ok"):
                result_obj = payload.get("result") or {}
                msg_id = str(result_obj.get("message_id") or "")
                return {"ok": True, "message_id": msg_id, "file_id": _extract_file_id(result_obj)}
            desc = str(payload.get("description") or f"http_{r.status_code}")
            if r.status_code == 429 or "429" in desc or "Too Many" in desc:
                retry_after = 1
                params = payload.get("parameters") or {}
                try:
                    retry_after = int(params.get("retry_after") or 1)
                except Exception:
                    retry_after = 1
                last_err = desc
                time.sleep(min(retry_after, 30))
                continue
            return {"ok": False, "error": desc}
        except Exception as exc:
            last_err = _scrub_with_token(str(exc), get_bot_token(row))
            time.sleep(1 + attempt)
    return {"ok": False, "error": last_err or "send_document_failed"}


def _send_video(
    row: TelegramSetting,
    *,
    chat_id: str,
    video: bytes | str,
    caption: str = "",
    filename: str = "video.mp4",
) -> dict[str, Any]:
    """sendVideo；格式/大小受限时 fallback sendDocument。"""
    base = _api_base(row)
    proxies = _proxies(row.proxy or "")
    timeout = row.timeout or 30
    last_err = ""
    for attempt in range(3):
        try:
            if isinstance(video, (bytes, bytearray)):
                files = {"video": (filename, video, "video/mp4")}
                data: dict[str, Any] = {"chat_id": chat_id}
                if caption:
                    data["caption"] = html.escape(caption)
                    data["parse_mode"] = "HTML"
                r = requests.post(
                    f"{base}/sendVideo",
                    data=data,
                    files=files,
                    timeout=timeout + 60,
                    proxies=proxies,
                )
            else:
                data = {"chat_id": chat_id, "video": video}
                if caption:
                    data["caption"] = html.escape(caption)
                    data["parse_mode"] = "HTML"
                r = requests.post(f"{base}/sendVideo", data=data, timeout=timeout + 15, proxies=proxies)
            payload = r.json() if r.content else {}
            if payload.get("ok"):
                result_obj = payload.get("result") or {}
                msg_id = str(result_obj.get("message_id") or "")
                return {"ok": True, "message_id": msg_id, "file_id": _extract_file_id(result_obj)}
            desc = str(payload.get("description") or f"http_{r.status_code}")
            if r.status_code == 429 or "429" in desc or "Too Many" in desc:
                retry_after = 1
                params = payload.get("parameters") or {}
                try:
                    retry_after = int(params.get("retry_after") or 1)
                except Exception:
                    retry_after = 1
                last_err = desc
                time.sleep(min(retry_after, 30))
                continue
            fb = _send_document(row, chat_id=chat_id, document=video, caption=caption, filename=filename)
            if fb.get("ok"):
                fb["fallback"] = "document"
                return fb
            return {"ok": False, "error": desc}
        except Exception as exc:
            last_err = _scrub_with_token(str(exc), get_bot_token(row))
            time.sleep(1 + attempt)
    return {"ok": False, "error": last_err or "send_video_failed"}


def _friendly_send_error(error: str) -> str:
    text = (error or "").strip()
    lowered = text.lower()
    if "failed to get http url content" in lowered or "wrong url" in lowered:
        return f"{text}（Telegram 无法拉取该素材链接，请检查链接可访问性或代理）"
    if "webpage_curl_failed" in lowered or "webhook" in lowered:
        return f"{text}（素材链接抓取失败）"
    if "file is too big" in lowered:
        return f"{text}（文件超过 Telegram 50MB 上限）"
    if "no video in the request" in lowered:
        return f"{text}（视频格式不被 Telegram 识别，已尝试按文件发送）"
    return text


def _needs_sync(
    db: Session,
    asset: NoteAsset,
    force: bool,
    *,
    require_cloud_marked: bool = True,
) -> tuple[bool, str]:
    if asset.asset_type not in ("image", "video"):
        return False, "unsupported_type"
    if require_cloud_marked and not asset.cloud_marked_at:
        return False, "not_cloud_marked"
    if force:
        return True, "force"
    if asset.telegram_synced_at is not None:
        return False, "already_synced"
    return True, "ok"


def run_sync(
    user_id: Optional[int],
    *,
    note_ids: Optional[list[int]] = None,
    asset_ids: Optional[list[int]] = None,
    force: bool = False,
    trigger: str = "manual",
    only_unsynced: bool = True,
    limit: Optional[int] = None,
    asset_types: tuple[str, ...] = ("image", "video"),
    require_cloud_marked: bool = True,
    delivery: str = "server",
) -> dict[str, Any]:
    db = SessionLocal()
    try:
        row = get_setting_row(db, user_id=user_id, create=True)
        if row is None or not row.enabled:
            return {"ok": False, "error": "telegram_disabled"}
        token = get_bot_token(row)
        has_chat = bool(row.chat_id) or any(getattr(row, field) for field in PLATFORM_CHAT_FIELDS.values())
        if not token or not has_chat:
            return {"ok": False, "error": "telegram_misconfigured"}

        conditions = [
            NoteAsset.asset_type.in_(asset_types),
            NoteAsset.deleted_at.is_(None),
        ]
        if require_cloud_marked:
            conditions.append(NoteAsset.cloud_marked_at.is_not(None))
        q = select(NoteAsset).where(*conditions)
        if user_id is not None:
            q = q.join(Note, Note.id == NoteAsset.note_id).where(Note.user_id == user_id)
        if note_ids:
            q = q.where(NoteAsset.note_id.in_(note_ids))
        if asset_ids:
            q = q.where(NoteAsset.id.in_(asset_ids))
        assets = list(db.scalars(q.order_by(NoteAsset.asset_type.desc(), NoteAsset.note_id.asc(), NoteAsset.sort_order.asc(), NoteAsset.id.asc())).all())
        if limit:
            assets = assets[: int(limit)]

        batch = TelegramSyncBatch(
            user_id=user_id,
            status="running",
            trigger=trigger,
            total=len(assets),
            started_at=shanghai_now(),
        )
        db.add(batch)
        db.commit()
        db.refresh(batch)

        # 乐观：批量返回前只建 batch，由调用方在后台线程跑；此处同步执行
        return _execute_batch(
            db,
            row,
            batch,
            assets,
            force=force,
            only_unsynced=only_unsynced,
            require_cloud_marked=require_cloud_marked,
            delivery=delivery,
        )
    except Exception as exc:
        logger.error(f"telegram run_sync failed: {exc}")
        try:
            db.rollback()
        except Exception:
            pass
        return {"ok": False, "error": str(exc)}
    finally:
        db.close()


def _execute_batch(
    db: Session,
    row: TelegramSetting,
    batch: TelegramSyncBatch,
    assets: list[NoteAsset],
    *,
    force: bool,
    only_unsynced: bool,
    require_cloud_marked: bool = True,
    delivery: str = "server",
) -> dict[str, Any]:
    from backend.app.models import Note

    # 同 chat 串行
    with _SEND_LOCK:
        cancelled = False
        for asset in assets:
            if _is_cancel_requested(batch.id):
                cancelled = True
                break
            need, reason = _needs_sync(
                db,
                asset,
                force=force if not only_unsynced else force,
                require_cloud_marked=require_cloud_marked,
            )
            if only_unsynced and not force and asset.telegram_synced_at is not None:
                reason = "already_synced"
                need = False
            if not need:
                batch.skipped += 1
                db.add(
                    TelegramSyncItem(
                        batch_id=batch.id,
                        asset_id=asset.id,
                        note_id=asset.note_id,
                        status="skipped",
                        error=reason,
                    )
                )
                db.commit()
                continue

            note = db.get(Note, asset.note_id)
            title = (note.title if note else "") or ""
            note_url = ""
            if note and isinstance(note.raw_json, dict):
                note_url = str(note.raw_json.get("note_url") or note.raw_json.get("url") or "")
            caption = ""
            if title:
                caption = title
                if note_url:
                    caption = f"{title}\n{note_url}"

            target_chat = chat_id_for(row, note.platform if note is not None else None)
            if not target_chat:
                batch.failed += 1
                db.add(
                    TelegramSyncItem(
                        batch_id=batch.id,
                        asset_id=asset.id,
                        note_id=asset.note_id,
                        status="failed",
                        error="chat_not_configured",
                    )
                )
                db.commit()
                continue

            source = _asset_source_url(db, asset)
            media: bytes | str | None = None
            content = None
            if asset.asset_type == "video" and delivery == "direct":
                # 直传：把公网可读地址交给 Telegram 自行拉取，避免先落服务器
                media = source or asset.url
                if media and not _probe_media_url(media, row.timeout or 30, row.file_proxy_url or row.proxy or ""):
                    r2_url = _resolve_r2_url(asset)
                    content = _download_bytes(r2_url, row.timeout or 30, row.file_proxy_url or row.proxy or "") if r2_url else None
                    if content and len(content) <= 49 * 1024 * 1024:
                        media = content
                    else:
                        db.add(
                            TelegramSyncItem(
                                batch_id=batch.id,
                                asset_id=asset.id,
                                note_id=asset.note_id,
                                status="failed",
                                error="source_unavailable（视频原链与 R2 均不可用，请重新保存后再推送）",
                            )
                        )
                        batch.failed += 1
                        db.commit()
                        continue
            else:
                if asset.local_path:
                    # 已落盘素材直接读文件，避免再走公网自拉
                    content = _read_local_media(asset)
                    if content is None:
                        content = _download_bytes(source, row.timeout or 30, row.file_proxy_url or row.proxy or "")
                if content is None and asset.url:
                    content = _download_bytes(asset.url, row.timeout or 30, row.file_proxy_url or row.proxy or "")
                if content is None:
                    r2_url = _resolve_r2_url(asset)
                    if r2_url:
                        content = _download_bytes(r2_url, row.timeout or 30, row.file_proxy_url or row.proxy or "")
            if media is None and content is None and note is not None:
                # 云端链接可能已失效：从笔记原始数据重取候选图链再试一次
                raw = note.raw_json if isinstance(note.raw_json, dict) else {}
                for candidate in _collect_raw_image_urls(raw):
                    if not candidate or candidate == asset.url or "avatar" in candidate:
                        continue
                    if asset.asset_type == "video" and not any(ext in candidate for ext in (".mp4", ".m3u8", "video")):
                        continue
                    content = _download_bytes(candidate, row.timeout or 30, row.file_proxy_url or row.proxy or "")
                    if content:
                        asset.url = candidate
                        db.commit()
                        break
            if content:
                media = content
            if content is None and isinstance(media, str) and asset.asset_type != "video":
                # Telegram 拉不到远端图链时，改走服务端下载后 multipart 上传
                fetched = _download_bytes(media, row.timeout or 30, row.file_proxy_url or row.proxy or "")
                if fetched:
                    media = fetched
            if media is None:
                # 降级：发 URL（Telegram 可能拉不到）或仅 caption
                media = asset.url or source
                if not media:
                    db.add(
                        TelegramSyncItem(
                            batch_id=batch.id,
                            asset_id=asset.id,
                            note_id=asset.note_id,
                            status="failed",
                            error="no_source_url",
                        )
                    )
                    batch.failed += 1
                    db.commit()
                    continue
            if isinstance(media, str) and not (asset.asset_type == "video" and delivery == "direct"):
                # 服务端已确认该素材无法下载（原链失效且无本地文件），交给 Telegram 拉取只会得到 HTTP URL 错误
                db.add(
                    TelegramSyncItem(
                        batch_id=batch.id,
                        asset_id=asset.id,
                        note_id=asset.note_id,
                        status="failed",
                        error="source_unavailable（素材原链已失效且服务器无本地文件，请重新保存后再推送）",
                    )
                )
                batch.failed += 1
                db.commit()
                continue

            if asset.asset_type == "video":
                result = _send_video(
                    row,
                    chat_id=target_chat,
                    video=media,
                    caption=caption[:1000],
                    filename=f"asset-{asset.id}.mp4",
                )
            else:
                original_media = media
                if isinstance(media, (bytes, bytearray)):
                    media = _normalize_photo_bytes(bytes(media))
                result = _send_photo(
                    row,
                    chat_id=target_chat,
                    photo=media,
                    caption=caption[:1000],
                    filename=f"asset-{asset.id}.jpg",
                )
                if not result.get("ok"):
                    err = str(result.get("error") or "").lower()
                    if (
                        "too big" in err
                        or "photo_invalid_dimensions" in err
                        or "invalid_dimensions" in err
                    ):
                        fallback: bytes | None = None
                        if isinstance(original_media, (bytes, bytearray)):
                            fallback = bytes(original_media)
                        else:
                            fallback = _download_bytes(
                                str(original_media),
                                row.timeout or 30,
                                row.file_proxy_url or row.proxy or "",
                            )
                        if fallback:
                            result = _send_document(
                                row,
                                chat_id=target_chat,
                                document=fallback,
                                caption=caption[:1000],
                                filename=f"asset-{asset.id}.jpg",
                            )
            if not result.get("ok") and asset.asset_type == "video" and isinstance(media, str):
                # Telegram 拉取视频失败时，改由服务端下载后 multipart 上传（受 bot 50MB 限制）
                fetched = _download_bytes(media, row.timeout or 30, row.file_proxy_url or row.proxy or "")
                if fetched and len(fetched) <= 49 * 1024 * 1024:
                    media = fetched
                    result = _send_video(
                        row,
                        chat_id=target_chat,
                        video=media,
                        caption=caption[:1000],
                        filename=f"asset-{asset.id}.mp4",
                    )
            if result.get("ok"):
                asset.telegram_synced_at = shanghai_now()
                batch.success += 1
                db.add(
                    TelegramSyncItem(
                        batch_id=batch.id,
                        asset_id=asset.id,
                        note_id=asset.note_id,
                        status="success",
                        message_id=result.get("message_id"),
                        file_id=result.get("file_id") or "",
                    )
                )
            else:
                batch.failed += 1
                db.add(
                    TelegramSyncItem(
                        batch_id=batch.id,
                        asset_id=asset.id,
                        note_id=asset.note_id,
                        status="failed",
                        error=_friendly_send_error(str(result.get("error") or "send_failed"))[:500],
                    )
                )
            db.commit()

        if cancelled:
            batch.status = "cancelled"
            batch.error = batch.error or "cancelled_by_user"
        else:
            batch.status = "success" if batch.failed == 0 else ("partial" if batch.success else "failed")
        batch.finished_at = shanghai_now()
        db.commit()
        db.refresh(batch)
        _clear_cancel(batch.id)

    return {
        "ok": True,
        "batch_id": batch.id,
        "total": batch.total,
        "success": batch.success,
        "failed": batch.failed,
        "skipped": batch.skipped,
        "status": batch.status,
    }


def run_sync_background(
    user_id: Optional[int],
    *,
    note_ids: Optional[list[int]] = None,
    asset_ids: Optional[list[int]] = None,
    force: bool = False,
    trigger: str = "manual",
    limit: Optional[int] = None,
    asset_types: tuple[str, ...] = ("image", "video"),
    require_cloud_marked: bool = True,
    delivery: str = "server",
) -> dict[str, Any]:
    """创建 running batch 并后台执行，立即返回 batch_id。"""
    db = SessionLocal()
    try:
        row = get_setting_row(db, user_id=user_id, create=True)
        if row is None or not row.enabled:
            return {"ok": False, "error": "telegram_disabled"}
        conditions = [
            NoteAsset.asset_type.in_(asset_types),
            NoteAsset.deleted_at.is_(None),
        ]
        if require_cloud_marked:
            conditions.append(NoteAsset.cloud_marked_at.is_not(None))
        q = select(NoteAsset).where(*conditions)
        if user_id is not None:
            q = q.join(Note, Note.id == NoteAsset.note_id).where(Note.user_id == user_id)
        if note_ids:
            q = q.where(NoteAsset.note_id.in_(note_ids))
        if asset_ids:
            q = q.where(NoteAsset.id.in_(asset_ids))
        assets = list(db.scalars(q.order_by(NoteAsset.asset_type.desc(), NoteAsset.note_id.asc(), NoteAsset.sort_order.asc(), NoteAsset.id.asc())).all())
        if limit:
            assets = assets[: int(limit)]
        # 预筛选已同步
        selected = []
        for a in assets:
            if not force and a.telegram_synced_at is not None:
                continue
            selected.append(a)
        if not selected:
            db.close()
            return {"ok": True, "batch_id": None, "queued": 0, "total": len(assets)}
        batch = TelegramSyncBatch(
            user_id=user_id,
            status="running",
            trigger=trigger,
            total=len(selected),
            skipped=len(assets) - len(selected),
            started_at=shanghai_now(),
        )
        db.add(batch)
        db.commit()
        db.refresh(batch)
        batch_id = batch.id
        asset_ids_sel = [a.id for a in selected]
    except Exception as exc:
        db.close()
        return {"ok": False, "error": str(exc)}
    db.close()

    import threading

    def _worker() -> None:
        wdb = SessionLocal()
        try:
            wrow = get_setting_row(wdb, user_id=user_id, create=True)
            wbatch = wdb.get(TelegramSyncBatch, batch_id)
            if wrow is None or wbatch is None:
                return
            assets = list(wdb.scalars(select(NoteAsset).where(NoteAsset.id.in_(asset_ids_sel))).all()) if asset_ids_sel else []
            if not asset_ids_sel:
                wbatch.status = "success"
                wbatch.finished_at = shanghai_now()
                wdb.commit()
                return
            _execute_batch(
                wdb,
                wrow,
                wbatch,
                assets,
                force=force,
                only_unsynced=True,
                require_cloud_marked=require_cloud_marked,
                delivery=delivery,
            )
        except Exception as exc:
            logger.error(f"telegram background sync failed: {exc}")
            try:
                wdb.rollback()
            except Exception:
                pass
        finally:
            _clear_cancel(batch_id)
            wdb.close()

    threading.Thread(target=_worker, name="telegram-sync", daemon=True).start()
    return {"ok": True, "batch_id": batch_id, "queued": len(asset_ids_sel)}


_AUTO_DEFER_LOCK = Lock()
_AUTO_DEFER_KEYS: set[tuple[int, tuple[int, ...]]] = set()


def _auto_counts(db: Session, user_id: int, note_ids: list[int], asset_types: tuple[str, ...]) -> tuple[int, int]:
    from sqlalchemy import func

    if not note_ids or not asset_types:
        return 0, 0
    base = (
        select(func.count())
        .select_from(NoteAsset)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            Note.user_id == user_id,
            NoteAsset.note_id.in_(note_ids),
            NoteAsset.deleted_at.is_(None),
            NoteAsset.asset_type.in_(asset_types),
        )
    )
    unmarked = int(db.scalar(base.where(NoteAsset.cloud_marked_at.is_(None))) or 0)
    pending = int(
        db.scalar(
            base.where(
                NoteAsset.cloud_marked_at.is_not(None),
                NoteAsset.telegram_synced_at.is_(None),
            )
        )
        or 0
    )
    return pending, unmarked


def _schedule_auto_sync(user_id: int, note_ids: list[int]) -> None:
    key = (user_id, tuple(sorted(note_ids)))
    with _AUTO_DEFER_LOCK:
        if key in _AUTO_DEFER_KEYS:
            return
        _AUTO_DEFER_KEYS.add(key)

    def _worker() -> None:
        try:
            for _ in range(24):
                time.sleep(5)
                result = maybe_auto_sync(user_id, note_ids=list(key[1]), _schedule=False)
                if result and (result.get("queued") or result.get("total")):
                    return
            logger.warning(f"telegram auto sync deferred timeout: user={user_id} notes={note_ids[:20]}")
        finally:
            with _AUTO_DEFER_LOCK:
                _AUTO_DEFER_KEYS.discard(key)

    import threading

    threading.Thread(target=_worker, name="telegram-auto-wait", daemon=True).start()


def maybe_auto_sync(
    user_id: Optional[int],
    *,
    note_ids: Optional[list[int]] = None,
    _schedule: bool = True,
) -> dict[str, Any] | None:
    """云存成功后自动同步；图片/视频开关控制常规平台，ins/x 用独立开关。"""
    db = SessionLocal()
    try:
        row = get_setting_row(db, user_id=user_id, create=True)
        if row is None or not row.enabled:
            return None
        allowed: list[str] = []
        if row.auto_sync:
            allowed.append("image")
        if row.video_auto_sync:
            allowed.append("video")
        ins_allowed = bool(row.ins_auto_sync)
        x_allowed = bool(row.x_auto_sync)
        if not allowed and not ins_allowed and not x_allowed:
            return None

        normal_ids: list[int] = []
        ins_ids: list[int] = []
        x_ids: list[int] = []
        if note_ids:
            from backend.app.models import Note

            rows = db.execute(
                select(Note.id, Note.platform).where(Note.id.in_(note_ids), Note.user_id == user_id)
            ).all()
            for note_id, platform in rows:
                if platform == "ins":
                    ins_ids.append(int(note_id))
                elif platform == "x":
                    x_ids.append(int(note_id))
                else:
                    normal_ids.append(int(note_id))
        else:
            normal_ids = []
            ins_ids = []
            x_ids = []

        groups: list[tuple[list[int], tuple[str, ...]]] = []
        if normal_ids and allowed:
            groups.append((normal_ids, tuple(allowed)))
        if ins_ids and ins_allowed:
            groups.append((ins_ids, ("image", "video")))
        if x_ids and x_allowed:
            groups.append((x_ids, ("image", "video")))

        pending = 0
        unmarked = 0
        for ids, types in groups:
            p, u = _auto_counts(db, int(user_id or 0), ids, types)
            pending += p
            unmarked += u
        if note_ids and groups:
            if pending == 0 and unmarked > 0:
                if _schedule:
                    _schedule_auto_sync(int(user_id or 0), list(note_ids))
                return {"ok": True, "queued": 0, "deferred": _schedule}
            if pending == 0 and unmarked == 0:
                return None

        results: list[dict[str, Any]] = []
        if note_ids:
            for ids, types in groups:
                results.append(run_sync_background(user_id, note_ids=ids, trigger="auto", asset_types=types))
        else:
            asset_types = tuple(allowed) if allowed else ("image", "video")
            results.append(run_sync_background(user_id, note_ids=None, trigger="auto", asset_types=asset_types))
        return results[-1] if results else None
    except Exception as exc:
        logger.warning(f"telegram auto sync skip: {exc}")
        return None
    finally:
        db.close()

def list_batches(page: int = 1, page_size: int = 20, user_id: Optional[int] = None) -> dict[str, Any]:
    from sqlalchemy import func

    db = SessionLocal()
    try:
        count_stmt = select(func.count()).select_from(TelegramSyncBatch)
        rows_stmt = select(TelegramSyncBatch)
        if user_id is not None:
            count_stmt = count_stmt.where(TelegramSyncBatch.user_id == user_id)
            rows_stmt = rows_stmt.where(TelegramSyncBatch.user_id == user_id)
        total = int(db.scalar(count_stmt) or 0)
        rows = db.scalars(
            rows_stmt.order_by(TelegramSyncBatch.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
        items = [
            {
                "id": b.id,
                "user_id": b.user_id,
                "status": b.status,
                "trigger": b.trigger,
                "total": b.total,
                "success": b.success,
                "failed": b.failed,
                "skipped": b.skipped,
                "error": b.error,
                "started_at": b.started_at.isoformat() if b.started_at else None,
                "finished_at": b.finished_at.isoformat() if b.finished_at else None,
            }
            for b in rows
        ]
        return {"total": total, "page": page, "page_size": page_size, "items": items}
    finally:
        db.close()


def get_batch_detail(
    batch_id: int, page: int = 1, page_size: int = 50, user_id: Optional[int] = None
) -> dict[str, Any]:
    from sqlalchemy import func

    db = SessionLocal()
    try:
        b = db.get(TelegramSyncBatch, batch_id)
        if b is None or (user_id is not None and b.user_id != user_id):
            return {"error": "not_found"}
        total = int(
            db.scalar(select(func.count()).select_from(TelegramSyncItem).where(TelegramSyncItem.batch_id == batch_id)) or 0
        )
        rows = db.scalars(
            select(TelegramSyncItem)
            .where(TelegramSyncItem.batch_id == batch_id)
            .order_by(TelegramSyncItem.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return {
            "batch": {
                "id": b.id,
                "status": b.status,
                "trigger": b.trigger,
                "total": b.total,
                "success": b.success,
                "failed": b.failed,
                "skipped": b.skipped,
                "error": b.error,
                "started_at": b.started_at.isoformat() if b.started_at else None,
                "finished_at": b.finished_at.isoformat() if b.finished_at else None,
            },
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": [
                {
                    "id": i.id,
                    "asset_id": i.asset_id,
                    "note_id": i.note_id,
                    "status": i.status,
                    "error": i.error,
                    "message_id": i.message_id,
                    "created_at": i.created_at.isoformat() if i.created_at else None,
                }
                for i in rows
            ],
        }
    finally:
        db.close()


def retry_failed(batch_id: int, user_id: Optional[int]) -> dict[str, Any]:
    db = SessionLocal()
    try:
        batch = db.get(TelegramSyncBatch, batch_id)
        if batch is None or (user_id is not None and batch.user_id != user_id):
            return {"ok": False, "error": "not_found"}
        items = db.scalars(
            select(TelegramSyncItem).where(
                TelegramSyncItem.batch_id == batch_id,
                TelegramSyncItem.status == "failed",
            )
        ).all()
        asset_ids = [i.asset_id for i in items]
        if not asset_ids:
            return {"ok": False, "error": "no_failed_items"}
        return run_sync_background(
            user_id,
            asset_ids=asset_ids,
            force=True,
            trigger="retry",
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        db.close()


def _extract_file_id(message: dict[str, Any]) -> str:
    for key in ("photo", "document", "video", "animation", "audio", "voice"):
        value = message.get(key)
        if isinstance(value, dict) and value.get("file_id"):
            return str(value["file_id"])
        if isinstance(value, list) and value:
            last = value[-1]
            if isinstance(last, dict) and last.get("file_id"):
                return str(last["file_id"])
    return ""


def _asset_owner_id(db: Session, asset_id: int) -> Optional[int]:
    return db.scalar(
        select(Note.user_id).join(NoteAsset, NoteAsset.note_id == Note.id).where(NoteAsset.id == asset_id)
    )


def resolve_telegram_file_url(db: Session, asset_id: int) -> dict[str, Any]:
    """按同步记录反查 Telegram 可访问文件 URL（内容库切源用）。

    Bot API 无法读取历史消息（无 getMessages），因此依赖同步时持久化的 file_id：
    file_id -> getFile -> /file/bot<token>/<file_path> 形式的短时有效地址；若配置了
    file_proxy_url 则以前缀地址拼接，便于经代理访问。
    """
    item = db.scalars(
        select(TelegramSyncItem)
        .where(
            TelegramSyncItem.asset_id == asset_id,
            TelegramSyncItem.status == "success",
            TelegramSyncItem.file_id.is_not(None),
            TelegramSyncItem.file_id != "",
        )
        .order_by(TelegramSyncItem.id.desc())
    ).first()
    if item is None or not item.file_id:
        return {"ok": False, "error": "该素材缺少 Telegram 文件 ID（旧同步记录），请重新同步后再切源"}
    row = get_setting_row(db, user_id=_asset_owner_id(db, asset_id), create=False)
    token = get_bot_token(row)
    if not row or not token:
        return {"ok": False, "error": "Telegram 未配置 bot token"}
    base = _api_base(row)
    timeout = row.timeout or 30
    proxies = _proxies(row.proxy or "")
    try:
        file_resp = requests.get(
            f"{base}/getFile",
            params={"file_id": item.file_id},
            timeout=timeout + 5,
            proxies=proxies,
        )
        file_payload = file_resp.json() if file_resp.content else {}
        file_path = str(((file_payload.get("result") or {}).get("file_path")) or "")
        if not file_path:
            return {"ok": False, "error": f"getFile 失败: {file_payload.get('description') or file_resp.status_code}"}
        proxy_prefix = (row.file_proxy_url or "").strip().rstrip("/")
        root = (row.base_api_url or "https://api.telegram.org").rstrip("/")
        prefix = proxy_prefix or root
        file_url = f"{prefix}/file/bot{token}/{file_path}"
        return {
            "ok": True,
            "url": file_url,
            "message_id": str(item.message_id or ""),
        }
    except Exception as exc:
        logger.warning(f"resolve_telegram_file_url asset={asset_id}: {exc}")
        return {"ok": False, "error": str(exc)}


def delete_telegram_messages(db: Session, asset_id: int) -> int:
    """Delete synced Telegram messages for an asset and clear its sync records.

    Returns the number of messages actually removed from Telegram. Records are
    cleared even when the API call fails so no orphan rows remain; callers own
    the surrounding transaction.
    """
    items = db.scalars(
        select(TelegramSyncItem).where(
            TelegramSyncItem.asset_id == asset_id,
            TelegramSyncItem.status == "success",
            TelegramSyncItem.message_id.is_not(None),
            TelegramSyncItem.message_id != "",
        )
    ).all()
    total_records = db.scalars(
        select(TelegramSyncItem).where(TelegramSyncItem.asset_id == asset_id)
    ).all()
    if not total_records:
        return 0

    row = get_setting_row(db, user_id=_asset_owner_id(db, asset_id), create=False)
    token = get_bot_token(row) if row else ""
    base = _api_base(row) if row else ""
    chat_id = ((row.chat_id if row else "") or "").strip()
    proxies = _proxies((row.proxy if row else "") or "")
    timeout = (row.timeout if row else 30) or 30

    removed = 0
    for item in items:
        ok = False
        if token and base and chat_id:
            try:
                resp = requests.post(
                    f"{base}/deleteMessage",
                    json={"chat_id": chat_id, "message_id": int(item.message_id)},
                    timeout=timeout + 5,
                    proxies=proxies,
                )
                payload = resp.json() if resp.content else {}
                ok = bool(payload.get("ok"))
                desc = str(payload.get("description") or "").lower()
                if not ok and ("message to delete not found" in desc or "message can't be deleted" in desc):
                    # 消息已不存在或超期不可删：视同已处理，避免反复重试
                    ok = True
                if not ok:
                    logger.warning(
                        f"deleteMessage asset={asset_id} msg={item.message_id}: {payload.get('description')}"
                    )
            except Exception as exc:
                logger.warning(f"deleteMessage asset={asset_id} msg={item.message_id}: {exc}")
        if ok:
            removed += 1
        db.delete(item)
    if removed:
        logger.info(f"telegram delete: asset={asset_id} removed={removed}")
    return removed


# ---- 持续补推：已云存但未同步的积压素材 ----

_BACKLOG_LOCK = Lock()
_BACKLOG_LIMIT = int(os.environ.get("TELEGRAM_BACKLOG_LIMIT", "50") or "50")
_BACKLOG_INTERVAL = int(os.environ.get("TELEGRAM_BACKLOG_INTERVAL_SECONDS", "180") or "180")


def _reap_stale_running(db: Session, hours: int = 2) -> int:
    cutoff = shanghai_now() - timedelta(hours=hours)
    stale = db.scalars(
        select(TelegramSyncBatch).where(
            TelegramSyncBatch.status == "running",
            TelegramSyncBatch.started_at < cutoff,
        )
    ).all()
    for b in stale:
        b.status = "failed"
        b.error = "stale_running_reaped"
        b.finished_at = shanghai_now()
    if stale:
        db.commit()
        logger.warning(f"telegram reaped stale running batches: {len(stale)}")
    return len(stale)


def _reap_interrupted_running(db: Session) -> int:
    """服务重启后无存活 worker，把遗留 running 批次标失败，避免调度被永久卡住。"""
    stale = db.scalars(
        select(TelegramSyncBatch).where(TelegramSyncBatch.status == "running")
    ).all()
    for b in stale:
        b.status = "failed"
        b.error = "interrupted_by_restart"
        b.finished_at = shanghai_now()
    if stale:
        db.commit()
        logger.warning(f"telegram reaped interrupted running batches: {len(stale)}")
    return len(stale)


def drain_telegram_backlog(limit: Optional[int] = None) -> dict[str, Any]:
    """每轮从积压里取一批已云存、未同步素材开跑（trigger=backlog）。"""
    if not _BACKLOG_LOCK.acquire(blocking=False):
        return {"ok": True, "skipped": True, "reason": "already_running"}
    try:
        limit = int(limit or _BACKLOG_LIMIT)
        db = SessionLocal()
        try:
            _reap_stale_running(db)
            row = db.scalars(
                select(TelegramSetting).where(TelegramSetting.enabled.is_(True))
            ).first()
            if row is None:
                return {"ok": True, "queued": 0, "reason": "disabled"}
            user_id = row.user_id

            # 已有 running/pending 批次时跳过，避免叠跑
            active = int(
                db.scalar(
                    select(TelegramSyncBatch.id).where(
                        TelegramSyncBatch.status.in_(("running", "pending")),
                        TelegramSyncBatch.trigger.in_(("backlog", "auto", "auto_direct", "manual", "retry")),
                    ).limit(1)
                )
                or 0
            )
            # 只认近期 running（刚 reap 过；>2h 已标 failed）
            recent_running = db.scalars(
                select(TelegramSyncBatch).where(
                    TelegramSyncBatch.status == "running",
                    TelegramSyncBatch.started_at >= shanghai_now().replace(
                        hour=0, minute=0, second=0, microsecond=0
                    ),
                ).limit(5)
            ).all()
            # 当天 backlog 已在跑则跳过；其它 trigger 的 running 也跳过防止抢带宽
            if any(b.trigger in ("backlog", "auto", "auto_direct", "manual", "retry") for b in recent_running):
                return {"ok": True, "skipped": True, "reason": "active_batch"}

            # 近期已判定 source_unavailable 的素材跳过，避免每轮空转同一批死链
            dead_cutoff = shanghai_now().replace(
                hour=0, minute=0, second=0, microsecond=0
            ) - timedelta(days=7)
            dead_ids = {
                int(x)
                for x in db.scalars(
                    select(TelegramSyncItem.asset_id)
                    .join(TelegramSyncBatch, TelegramSyncBatch.id == TelegramSyncItem.batch_id)
                    .where(
                        TelegramSyncItem.status == "failed",
                        TelegramSyncItem.error.like("source_unavailable%"),
                        TelegramSyncBatch.started_at >= dead_cutoff,
                    )
                    .distinct()
                ).all()
                if x is not None
            }
            q = (
                select(NoteAsset.id)
                .join(Note, Note.id == NoteAsset.note_id)
                .where(
                    Note.user_id == user_id,
                    NoteAsset.deleted_at.is_(None),
                    NoteAsset.cloud_marked_at.is_not(None),
                    NoteAsset.telegram_synced_at.is_(None),
                    NoteAsset.asset_type.in_(("image", "video")),
                )
                .order_by(NoteAsset.id.asc())
            )
            if dead_ids:
                q = q.where(NoteAsset.id.not_in(dead_ids))
            asset_ids = [int(x) for x in db.scalars(q.limit(limit)).all()]
            if not asset_ids:
                return {
                    "ok": True,
                    "queued": 0,
                    "reason": "all_dead_sources" if dead_ids else "empty",
                }
        finally:
            db.close()

        result = run_sync_background(
            user_id,
            asset_ids=asset_ids,
            trigger="backlog",
            limit=limit,
            require_cloud_marked=True,
        )
        if isinstance(result, dict):
            result.setdefault("ok", True)
        return result if isinstance(result, dict) else {"ok": True}
    except Exception as exc:
        logger.warning(f"telegram backlog drain failed: {exc}")
        return {"ok": False, "error": str(exc)}
    finally:
        _BACKLOG_LOCK.release()


def start_telegram_backlog_scheduler(interval_seconds: Optional[int] = None) -> Any:
    from apscheduler.schedulers.background import BackgroundScheduler

    # 重启会打断 worker，先清掉遗留 running，否则 recent_running 会一直跳过
    try:
        db = SessionLocal()
        try:
            _reap_interrupted_running(db)
        finally:
            db.close()
    except Exception as exc:
        logger.warning(f"telegram reap on start failed: {exc}")

    seconds = int(interval_seconds or _BACKLOG_INTERVAL)
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(
        drain_telegram_backlog,
        "interval",
        seconds=seconds,
        id="telegram_backlog_drain",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    # 启动后立刻补一轮
    try:
        scheduler.add_job(drain_telegram_backlog, "date", id="telegram_backlog_bootstrap")
    except Exception:
        pass
    logger.info(f"telegram backlog scheduler started (every {seconds}s, limit={_BACKLOG_LIMIT})")
    return scheduler


def shutdown_telegram_backlog_scheduler(scheduler: Any) -> None:
    if scheduler is not None and getattr(scheduler, "running", False):
        scheduler.shutdown(wait=False)
