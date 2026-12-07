from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlparse

import requests
from loguru import logger
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.services.wechat import sources

_MAX_ARCHIVE_BYTES = 19 * 1024 * 1024
_ARCHIVE_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tg-original")


def _scrub(value: str) -> str:
    import re

    return re.sub(r"bot\d{6,}:[A-Za-z0-9_-]{20,}", "bot***", str(value or ""))


def _filename(image_id: str, url: str = "") -> str:
    suffix = ""
    try:
        suffix = urlparse(url).path.rsplit(".", 1)[-1].lower()
    except Exception:
        suffix = ""
    if suffix not in ("jpg", "jpeg", "png", "webp", "gif", "heic", "avif", "bmp"):
        suffix = "jpg"
    safe_id = "".join(ch for ch in str(image_id or "") if ch.isalnum())[:40] or "image"
    return f"original-{safe_id}.{suffix}"


def archive_original_bytes(
    db: Session,
    *,
    album_id: str,
    image_id: str,
    content: bytes,
    platform: str = "",
    url: str = "",
) -> dict[str, Any]:
    """把原图以 document 形式存入 Telegram，并回写 file_id 到 STB。"""
    if not album_id or not image_id or not content:
        return {"ok": False, "error": "missing_args"}
    try:
        existing = sources.get_stb_image_original(album_id, image_id)
        if str(existing.get("telegramOriginalFileId") or "").strip():
            return {"ok": True, "skipped": True}
    except Exception:
        pass
    if len(content) > _MAX_ARCHIVE_BYTES:
        logger.info("telegram original skipped image={} size={} over_limit", image_id, len(content))
        return {"ok": False, "error": "too_large"}
    from backend.app.services import telegram_sync as tg

    row = tg.get_setting_row(db, user_id=None, create=False)
    if row is None:
        return {"ok": False, "error": "not_configured"}
    token = tg.get_bot_token(row)
    chat_id = tg.chat_id_for(row, platform or "xhs")
    if not token or not chat_id:
        return {"ok": False, "error": "not_configured"}
    result = tg._send_document(
        row,
        chat_id=chat_id,
        document=content,
        caption=f"原图备份 {image_id}",
        filename=_filename(image_id, url),
    )
    if not result.get("ok"):
        logger.warning("telegram original archive failed image={} err={}", image_id, _scrub(str(result.get("error") or "")))
        return result
    payload = {
        "fileId": str(result.get("file_id") or ""),
        "messageId": str(result.get("message_id") or ""),
        "chatId": chat_id,
        "size": len(content),
    }
    try:
        sources.set_stb_telegram_original(album_id, image_id, payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram original metadata write failed image={} err={}", image_id, _scrub(str(exc)))
    logger.info("telegram original archived image={} bytes={}", image_id, len(content))
    return {"ok": True, **payload}


def archive_original_url(
    db: Session,
    *,
    album_id: str,
    image_id: str,
    url: str,
    platform: str = "",
) -> dict[str, Any]:
    target = str(url or "").strip()
    if not target:
        return {"ok": False, "error": "missing_url"}
    from backend.app.services import telegram_sync as tg

    row = tg.get_setting_row(db, user_id=None, create=False)
    if row is None:
        return {"ok": False, "error": "not_configured"}
    timeout = row.timeout or 30
    content = tg._download_bytes(target, timeout, row.proxy or "")
    if not content:
        logger.info("telegram original download failed image={} url={}", image_id, target[:120])
        return {"ok": False, "error": "download_failed"}
    return archive_original_bytes(
        db,
        album_id=album_id,
        image_id=image_id,
        content=content,
        platform=platform,
        url=target,
    )


def _run_job(
    *,
    album_id: str,
    image_id: str,
    platform: str,
    url: str,
    content: bytes | None,
) -> None:
    db = SessionLocal()
    try:
        if content:
            archive_original_bytes(
                db,
                album_id=album_id,
                image_id=image_id,
                content=content,
                platform=platform,
                url=url,
            )
        else:
            archive_original_url(
                db,
                album_id=album_id,
                image_id=image_id,
                url=url,
                platform=platform,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram original job failed image={} err={}", image_id, _scrub(str(exc)))
    finally:
        db.close()


def schedule_archive_bytes(
    *, album_id: str, image_id: str, content: bytes, platform: str = "", url: str = ""
) -> None:
    if not album_id or not image_id or not content:
        return
    _ARCHIVE_POOL.submit(
        _run_job,
        album_id=album_id,
        image_id=image_id,
        platform=platform,
        url=url,
        content=content,
    )


def schedule_archive_url(
    *, album_id: str, image_id: str, url: str, platform: str = ""
) -> None:
    if not album_id or not image_id or not str(url or "").strip():
        return
    _ARCHIVE_POOL.submit(
        _run_job,
        album_id=album_id,
        image_id=image_id,
        platform=platform,
        url=str(url),
        content=None,
    )


def fetch_original_bytes(
    db: Session, *, album_id: str, image_id: str
) -> tuple[bytes, str] | None:
    """按 STB 记录的 file_id 从 Telegram 拉取原始 document。"""
    meta = sources.get_stb_image_original(album_id, image_id)
    file_id = str(meta.get("telegramOriginalFileId") or "").strip()
    if not file_id:
        return None
    from backend.app.services import telegram_sync as tg

    row = tg.get_setting_row(db, user_id=None, create=False)
    if row is None:
        return None
    token = tg.get_bot_token(row)
    if not token:
        return None
    base = tg._api_base(row)
    timeout = row.timeout or 30
    proxies = tg._proxies(row.proxy or "")
    try:
        resp = requests.get(
            f"{base}/getFile",
            params={"file_id": file_id},
            timeout=timeout + 5,
            proxies=proxies,
        )
        payload = resp.json() if resp.content else {}
        file_path = str(((payload.get("result") or {}).get("file_path")) or "")
        if not file_path:
            logger.warning("telegram original getFile failed image={} err={}", image_id, _scrub(str(payload.get("description") or resp.status_code)))
            return None
        proxy_prefix = (row.file_proxy_url or "").strip().rstrip("/")
        root = (row.base_api_url or "https://api.telegram.org").rstrip("/")
        prefix = proxy_prefix or root
        file_url = f"{prefix}/file/bot{token}/{file_path}"
        media = requests.get(file_url, timeout=timeout + 20, proxies=proxies)
        if media.status_code >= 400 or not media.content:
            logger.warning("telegram original download failed image={} status={}", image_id, media.status_code)
            return None
        content_type = (media.headers.get("content-type") or "application/octet-stream").split(";")[0].strip()
        return media.content, content_type
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram original fetch failed image={} err={}", image_id, _scrub(str(exc)))
        return None
