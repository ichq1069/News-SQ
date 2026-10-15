from __future__ import annotations

import os
import time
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
    "chat_id": "-1003848996181",
    "proxy": "",
    "timeout": 30,
}

_SEND_LOCK = Lock()
_VALID_STATUS = {"success", "failed", "skipped"}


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


def get_setting_row(db: Session, create: bool = True) -> TelegramSetting | None:
    row = db.scalars(select(TelegramSetting).order_by(TelegramSetting.id.asc())).first()
    if row is None and create:
        row = TelegramSetting(
            enabled=False,
            auto_sync=False,
            bot_token_encrypted=encrypt_text(_env_override("TELEGRAM_BOT_TOKEN", _SEED["bot_token"])),
            bot_token_masked=mask_token(_env_override("TELEGRAM_BOT_TOKEN", _SEED["bot_token"])),
            chat_id=_env_override("TELEGRAM_CHAT_ID", _SEED["chat_id"]),
            proxy=_env_override("TELEGRAM_PROXY", _SEED["proxy"]),
            timeout=_SEED["timeout"],
            base_api_url="https://api.telegram.org",
            file_proxy_url="",
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def get_bot_token(row: TelegramSetting | None) -> str:
    if row is None or not row.bot_token_encrypted:
        return _env_override("TELEGRAM_BOT_TOKEN", _SEED["bot_token"])
    try:
        return decrypt_text(row.bot_token_encrypted)
    except Exception:
        return ""


def serialize_setting(row: TelegramSetting | None) -> dict[str, Any]:
    if row is None:
        return {
            "enabled": False,
            "auto_sync": False,
            "bot_token_masked": "",
            "has_bot_token": False,
            "chat_id": "",
            "proxy": "",
            "timeout": 30,
            "base_api_url": "https://api.telegram.org",
            "file_proxy_url": "",
            "updated_at": None,
        }
    token = get_bot_token(row)
    return {
        "enabled": bool(row.enabled),
        "auto_sync": bool(row.auto_sync),
        "bot_token_masked": mask_token(token),
        "has_bot_token": bool(token),
        "chat_id": row.chat_id or "",
        "proxy": row.proxy or "",
        "timeout": int(row.timeout or 30),
        "base_api_url": row.base_api_url or "https://api.telegram.org",
        "file_proxy_url": row.file_proxy_url or "",
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_setting(
    db: Session,
    *,
    enabled: Optional[bool] = None,
    auto_sync: Optional[bool] = None,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    proxy: Optional[str] = None,
    timeout: Optional[int] = None,
    base_api_url: Optional[str] = None,
    file_proxy_url: Optional[str] = None,
) -> TelegramSetting:
    row = get_setting_row(db, create=True)
    assert row is not None
    if enabled is not None:
        row.enabled = bool(enabled)
    if auto_sync is not None:
        row.auto_sync = bool(auto_sync)
    if bot_token is not None and bot_token.strip() and not bot_token.strip().startswith("****"):
        token = bot_token.strip()
        row.bot_token_encrypted = encrypt_text(token)
        row.bot_token_masked = mask_token(token)
    if chat_id is not None:
        row.chat_id = str(chat_id).strip()
    if proxy is not None:
        row.proxy = proxy.strip()
    if timeout is not None:
        row.timeout = max(5, min(int(timeout), 120))
    if base_api_url is not None and base_api_url.strip():
        row.base_api_url = base_api_url.strip().rstrip("/")
    if file_proxy_url is not None:
        row.file_proxy_url = file_proxy_url.strip()
    token = get_bot_token(row)
    if row.enabled and (not token or not row.chat_id):
        db.rollback()
        raise ValueError("enabled 时 botToken 与 chatId 不能为空")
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


def test_connection(db: Session) -> dict[str, Any]:
    row = get_setting_row(db, create=True)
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
        if row.chat_id:
            try:
                r2 = requests.get(
                    f"{base}/getChat",
                    params={"chat_id": row.chat_id},
                    timeout=timeout,
                    proxies=proxies,
                )
                d2 = r2.json()
                if d2.get("ok"):
                    chat = d2.get("result") or {}
                    result["chat"] = chat.get("title") or chat.get("username") or str(row.chat_id)
                else:
                    result["chat_error"] = str(d2.get("description") or "")
            except Exception as exc:
                result["chat_error"] = _scrub_with_token(str(exc), token)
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
                    data["caption"] = caption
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
                    data["caption"] = caption
                    data["parse_mode"] = "HTML"
                r = requests.post(f"{base}/sendPhoto", data=data, timeout=timeout + 15, proxies=proxies)
            payload = r.json() if r.content else {}
            if payload.get("ok"):
                msg_id = str((payload.get("result") or {}).get("message_id") or "")
                return {"ok": True, "message_id": msg_id}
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


def _needs_sync(db: Session, asset: NoteAsset, force: bool) -> tuple[bool, str]:
    if asset.asset_type != "image":
        return False, "not_image"
    if not asset.cloud_marked_at:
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
) -> dict[str, Any]:
    db = SessionLocal()
    try:
        row = get_setting_row(db, create=True)
        if row is None or not row.enabled:
            return {"ok": False, "error": "telegram_disabled"}
        token = get_bot_token(row)
        if not token or not row.chat_id:
            return {"ok": False, "error": "telegram_misconfigured"}

        q = select(NoteAsset).where(NoteAsset.asset_type == "image", NoteAsset.cloud_marked_at.is_not(None))
        if note_ids:
            q = q.where(NoteAsset.note_id.in_(note_ids))
        if asset_ids:
            q = q.where(NoteAsset.id.in_(asset_ids))
        assets = list(db.scalars(q.order_by(NoteAsset.note_id.asc(), NoteAsset.sort_order.asc(), NoteAsset.id.asc())).all())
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
        return _execute_batch(db, row, batch, assets, force=force, only_unsynced=only_unsynced)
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
) -> dict[str, Any]:
    from backend.app.models import Note

    # 同 chat 串行
    with _SEND_LOCK:
        for asset in assets:
            need, reason = _needs_sync(db, asset, force=force if not only_unsynced else force)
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

            source = _asset_source_url(db, asset)
            photo: bytes | str
            content = None
            if asset.local_path:
                # 优先公网可读 URL 字节
                content = _download_bytes(source, row.timeout or 30, row.file_proxy_url or row.proxy or "")
            if content is None and asset.url:
                content = _download_bytes(asset.url, row.timeout or 30, row.file_proxy_url or row.proxy or "")
            if content:
                photo = content
            else:
                # 降级：发图片 URL（Telegram 可能拉不到）或仅 caption
                photo = asset.url or source
                if not photo:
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

            result = _send_photo(
                row,
                chat_id=row.chat_id,
                photo=photo,
                caption=caption[:1000],
                filename=f"asset-{asset.id}.jpg",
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
                        error=str(result.get("error") or "send_failed")[:500],
                    )
                )
            db.commit()

        batch.status = "success" if batch.failed == 0 else ("partial" if batch.success else "failed")
        batch.finished_at = shanghai_now()
        db.commit()
        db.refresh(batch)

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
) -> dict[str, Any]:
    """创建 running batch 并后台执行，立即返回 batch_id。"""
    db = SessionLocal()
    try:
        row = get_setting_row(db, create=True)
        if row is None or not row.enabled:
            return {"ok": False, "error": "telegram_disabled"}
        q = select(NoteAsset).where(NoteAsset.asset_type == "image", NoteAsset.cloud_marked_at.is_not(None))
        if note_ids:
            q = q.where(NoteAsset.note_id.in_(note_ids))
        if asset_ids:
            q = q.where(NoteAsset.id.in_(asset_ids))
        assets = list(db.scalars(q.order_by(NoteAsset.note_id.asc(), NoteAsset.sort_order.asc(), NoteAsset.id.asc())).all())
        if limit:
            assets = assets[: int(limit)]
        # 预筛选已同步
        selected = []
        for a in assets:
            if not force and a.telegram_synced_at is not None:
                continue
            selected.append(a)
        batch = TelegramSyncBatch(
            user_id=user_id,
            status="running",
            trigger=trigger,
            total=len(selected),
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
            wrow = get_setting_row(wdb, create=True)
            wbatch = wdb.get(TelegramSyncBatch, batch_id)
            if wrow is None or wbatch is None:
                return
            assets = list(wdb.scalars(select(NoteAsset).where(NoteAsset.id.in_(asset_ids_sel))).all()) if asset_ids_sel else []
            if not asset_ids_sel:
                wbatch.total = 0
                wbatch.status = "success"
                wbatch.finished_at = shanghai_now()
                wdb.commit()
                return
            _execute_batch(wdb, wrow, wbatch, assets, force=force, only_unsynced=True)
        except Exception as exc:
            logger.error(f"telegram background sync failed: {exc}")
            try:
                wdb.rollback()
            except Exception:
                pass
        finally:
            wdb.close()

    threading.Thread(target=_worker, name="telegram-sync", daemon=True).start()
    return {"ok": True, "batch_id": batch_id, "queued": len(asset_ids_sel)}


def maybe_auto_sync(user_id: Optional[int], *, note_ids: Optional[list[int]] = None) -> dict[str, Any] | None:
    """云存成功后自动同步；未启用返回 None。"""
    db = SessionLocal()
    try:
        row = get_setting_row(db, create=True)
        if row is None or not row.enabled or not row.auto_sync:
            return None
        return run_sync_background(user_id, note_ids=note_ids, trigger="auto")
    except Exception as exc:
        logger.warning(f"telegram auto sync skip: {exc}")
        return None
    finally:
        db.close()


def list_batches(page: int = 1, page_size: int = 20) -> dict[str, Any]:
    from sqlalchemy import func

    db = SessionLocal()
    try:
        total = int(db.scalar(select(func.count()).select_from(TelegramSyncBatch)) or 0)
        rows = db.scalars(
            select(TelegramSyncBatch).order_by(TelegramSyncBatch.id.desc()).offset((page - 1) * page_size).limit(page_size)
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


def get_batch_detail(batch_id: int, page: int = 1, page_size: int = 50) -> dict[str, Any]:
    from sqlalchemy import func

    db = SessionLocal()
    try:
        b = db.get(TelegramSyncBatch, batch_id)
        if b is None:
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
