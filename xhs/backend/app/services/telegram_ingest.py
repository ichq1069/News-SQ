"""Telegram 群/频道消息入库：getUpdates 轮询 → 提取链接 → quick_save 队列。

与出站 telegram_sync 分离；仅处理 ingest_enabled 且 chat 命中的用户配置。
"""

from __future__ import annotations

import json
import re
import time
from collections import deque
from threading import Event, Lock, Thread
from typing import Any, Optional

import requests
from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.models import Note, NoteAsset, TelegramSetting, User
from backend.app.services import telegram_sync as tg

_POLL_INTERVAL_IDLE = 5.0
_POLL_INTERVAL_ACTIVE = 2.0
_MAX_UPDATES_PER_CALL = 100
_SEEN_MESSAGE_CAP = 4000

_seen_update_ids: deque[int] = deque(maxlen=_SEEN_MESSAGE_CAP)
_seen_lock = Lock()
_poll_lock = Lock()
_stop = Event()
_thread: Optional[Thread] = None


def _remember_update(update_id: int) -> bool:
    """True if newly seen."""
    with _seen_lock:
        if update_id in _seen_update_ids:
            return False
        _seen_update_ids.append(update_id)
        return True


def _message_text(msg: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("text", "caption"):
        value = msg.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    # 网页链接实体兜底
    entities = msg.get("entities") or msg.get("caption_entities") or []
    text = msg.get("text") or msg.get("caption") or ""
    if isinstance(text, str) and text:
        for ent in entities:
            if str(ent.get("type") or "") in ("url", "text_link"):
                if ent.get("url"):
                    parts.append(str(ent["url"]))
                elif ent.get("offset") is not None and ent.get("length") is not None:
                    try:
                        start = int(ent["offset"])
                        length = int(ent["length"])
                        parts.append(text[start : start + length])
                    except Exception:
                        pass
    return "\n".join(dict.fromkeys(p for p in parts if p))


_TG_GETFILE_MAX_BYTES = 19_500_000


def _media_descriptor(msg: dict[str, Any]) -> Optional[dict[str, Any]]:
    """从 Telegram 消息提取可直接入库的媒体（视频优先，其次图片）。"""
    if isinstance(msg.get("video"), dict):
        value = dict(msg["video"])
        kind = "video"
    elif isinstance(msg.get("animation"), dict):
        value = dict(msg["animation"])
        kind = "video"
    elif isinstance(msg.get("document"), dict):
        value = dict(msg["document"])
        mime = str(value.get("mime_type") or "").lower()
        if mime.startswith("video/"):
            kind = "video"
        elif mime.startswith("image/"):
            kind = "image"
        else:
            return None
    elif isinstance(msg.get("photo"), list) and msg["photo"]:
        value = dict(msg["photo"][-1])
        kind = "image"
    else:
        return None
    file_id = str(value.get("file_id") or "")
    if not file_id:
        return None
    return {
        "kind": kind,
        "file_id": file_id,
        "file_unique_id": str(value.get("file_unique_id") or file_id),
        "file_size": int(value.get("file_size") or 0),
        "mime_type": str(value.get("mime_type") or ""),
        "file_name": str(value.get("file_name") or ""),
        "duration": int(value.get("duration") or 0),
        "media_group_id": str(msg.get("media_group_id") or ""),
        "message_id": str(msg.get("message_id") or ""),
    }


def _telegram_file_url(row: TelegramSetting, file_id: str) -> tuple[str, str]:
    """file_id -> 可下载 URL；返回 (url, proxy)。"""
    token = tg.get_bot_token(row)
    if not token:
        return "", ""
    base = tg._api_base(row)
    timeout = int(row.timeout or 30)
    resp = requests.get(
        f"{base}/getFile",
        params={"file_id": file_id},
        timeout=timeout + 5,
    )
    payload = resp.json() if resp.content else {}
    file_path = str(((payload.get("result") or {}).get("file_path")) or "")
    if not file_path:
        return "", ""
    proxy_prefix = (row.file_proxy_url or "").strip().rstrip("/")
    root = (row.base_api_url or "https://api.telegram.org").rstrip("/")
    prefix = proxy_prefix or root
    return f"{prefix}/file/bot{token}/{file_path}", (row.file_proxy_url or row.proxy or "")


def _author_name(msg: dict[str, Any]) -> str:
    sender = msg.get("from") if isinstance(msg.get("from"), dict) else {}
    parts = [str(sender.get("first_name") or ""), str(sender.get("last_name") or "")]
    name = " ".join(part for part in parts if part).strip()
    if name:
        return name[:128]
    username = str(sender.get("username") or "").strip()
    if username:
        return username[:128]
    chat = msg.get("chat") if isinstance(msg.get("chat"), dict) else {}
    return str(chat.get("title") or chat.get("username") or "")[:128]


def ingest_media_for_user(
    db: Session,
    user: User,
    row: TelegramSetting,
    msg: dict[str, Any],
    media: dict[str, Any],
) -> dict[str, Any]:
    """下载 TG 群媒体，写入 SQ 内容库；视频直达 STB，图片走每日中间库。"""
    chat_id = _chat_id_str(msg.get("chat"))
    media_group_id = str(media.get("media_group_id") or "")
    unique_id = str(media.get("file_unique_id") or media.get("file_id") or "")
    note_id = f"tg:{chat_id}:{media_group_id or unique_id}"[:128]
    marker = f"tg://file/{unique_id}"

    existing_asset = db.scalar(
        select(NoteAsset.id)
        .join(Note, NoteAsset.note_id == Note.id)
        .where(Note.user_id == user.id, Note.note_id == note_id, NoteAsset.url == marker)
        .limit(1)
    )
    if existing_asset:
        return {"skipped": 1, "reason": "duplicate"}

    file_size = int(media.get("file_size") or 0)
    if file_size > _TG_GETFILE_MAX_BYTES and not (row.file_proxy_url or "").strip():
        logger.info(f"tg ingest media skipped (>{_TG_GETFILE_MAX_BYTES}B) user={user.id} size={file_size}")
        return {"skipped": 1, "reason": "too_large"}

    try:
        url, proxy = _telegram_file_url(row, str(media.get("file_id") or ""))
        if not url:
            return {"ok": False, "error": "getFile 失败"}
        content = tg._download_bytes(url, int(row.timeout or 30), proxy)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"tg ingest media download failed user={user.id}: {tg._scrub(str(exc))}")
        return {"ok": False, "error": tg._scrub(str(exc))}
    if not content:
        return {"ok": False, "error": "媒体下载为空"}

    from backend.app.services.asset_downloader import save_asset_bytes

    ext = ""
    file_name = str(media.get("file_name") or "")
    if "." in file_name:
        ext = "." + file_name.rsplit(".", 1)[-1].lower()[:6]
    elif media.get("kind") == "video":
        ext = ".mp4"
    local_name = save_asset_bytes(content, user.id, str(media.get("kind") or "image"), ext, platform="telegram")
    if not local_name:
        return {"ok": False, "error": "媒体保存失败"}

    caption = ""
    for key in ("caption", "text"):
        value = msg.get(key)
        if isinstance(value, str) and value.strip():
            caption = value.strip()
            break
    title = caption.splitlines()[0][:255] if caption else (file_name[:255] or local_name)

    note = db.scalars(
        select(Note).where(Note.user_id == user.id, Note.platform == "telegram", Note.note_id == note_id)
    ).first()
    if note is None:
        note = Note(
            user_id=user.id,
            platform_account_id=None,
            platform="telegram",
            note_id=note_id,
            source="telegram_ingest",
        )
        db.add(note)
        db.flush()
    note.title = title or note.title
    note.content = caption or note.content
    note.author_name = _author_name(msg) or note.author_name
    raw = dict(note.raw_json or {}) if isinstance(note.raw_json, dict) else {}
    raw.update(
        {
            "telegram_chat_id": chat_id,
            "telegram_message_id": media.get("message_id") or "",
            "telegram_media_group_id": media_group_id,
            "telegram_file_id": media.get("file_id") or "",
            "telegram_file_unique_id": unique_id,
            "telegram_media_type": media.get("kind") or "",
        }
    )
    note.raw_json = raw

    next_order = db.scalar(
        select(NoteAsset.sort_order).where(NoteAsset.note_id == note.id).order_by(NoteAsset.sort_order.desc()).limit(1)
    )
    db.add(
        NoteAsset(
            note_id=note.id,
            asset_type=str(media.get("kind") or "image"),
            url=marker,
            local_path=local_name,
            sort_order=int(next_order or 0) + 1,
            file_size=len(content),
        )
    )
    db.commit()
    db.refresh(note)

    try:
        from backend.app.services.library_storage import enqueue_notes_storage

        enqueue_notes_storage(db, [note.id], user.id)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"tg ingest enqueue storage skipped: {exc}")

    item = {
        "note_id": note_id,
        "media_type": str(media.get("kind") or "image"),
        "local_path": local_name,
        "cover_url": "",
        "note_url": "",
        "title": title,
        "content": caption,
        "author_name": _author_name(msg),
        "tags": [],
        "asset_id": "",
    }
    push_result: dict[str, Any] = {}
    try:
        from backend.app.services.stb_intermediate import push_videos_direct, queue_items, resolve_public_target

        target = resolve_public_target()
        album_id = str((target or {}).get("id") or "")
        album_name = str((target or {}).get("name") or "")
        if media.get("kind") == "video":
            push_result = push_videos_direct(
                db,
                user_id=user.id,
                items=[item],
                album_id=album_id,
                album_name=album_name,
            )
        else:
            queued = queue_items(
                db,
                user_id=user.id,
                items=[item],
                album_id=album_id,
                album_name=album_name,
            )
            push_result = {"queued": queued}
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"tg ingest push STB skipped user={user.id}: {exc}")
        push_result = {"error": str(exc)[:300]}

    return {"ok": True, "note_db_id": note.id, "asset": local_name, "push": push_result}


def _chat_id_str(chat: dict[str, Any] | None) -> str:
    if not chat:
        return ""
    cid = chat.get("id")
    return str(cid) if cid is not None else ""


def _enabled_targets(db: Session) -> list[tuple[TelegramSetting, set[str]]]:
    rows = list(db.scalars(select(TelegramSetting)).all())
    targets: list[tuple[TelegramSetting, set[str]]] = []
    for row in rows:
        if not getattr(row, "ingest_enabled", False):
            continue
        token = tg.get_bot_token(row)
        chat_ids = set(tg.parse_ingest_chat_ids(getattr(row, "ingest_chat_ids", "") or ""))
        if not token or not chat_ids:
            continue
        targets.append((row, chat_ids))
    return targets


def enqueue_links_for_user(db: Session, user: User, text: str) -> dict[str, Any]:
    """Reuse quick_save pipeline for extracted platform links."""
    from backend.app.api import quick_save as qs

    links = qs._extract_links(text or "")
    if not links:
        return {"queued": 0, "links": []}

    queued = 0
    seen: set[str] = set()
    account_map: dict[str, int] = {}
    for link in links:
        platform = qs._detect_platform(link)
        note_id_hint = ""
        if platform == "xhs":
            _, note_id_hint = qs._normalize_xhs_url(link)
        dedupe_key = f"{platform}:{note_id_hint or link.lower()}"
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        if not platform:
            continue
        preferred_id = account_map.get(platform)
        sub_type = "pc" if platform == "xhs" else None
        accounts = qs._account_candidates(db, user, platform, sub_type=sub_type, preferred_id=preferred_id)
        if not accounts:
            logger.info(f"tg ingest: no account for {platform} user={user.id}")
            continue
        if platform in ("xhs", "douyin", "weibo"):
            qs._create_quick_task(
                db,
                user,
                platform=platform,
                original_url=link,
                account=accounts[0],
            )
            queued += 1
        else:
            resolved_url, resolved_platform = qs._resolve_link(link)
            qs._queued_save(
                db,
                user,
                resolved_platform or platform,
                resolved_url,
                preferred_id=preferred_id,
            )
            queued += 1
    return {"queued": queued, "links": links}


def _persist_offset(offset: int) -> None:
    if offset <= 0:
        return
    db = SessionLocal()
    try:
        rows = list(db.scalars(select(TelegramSetting)).all())
        changed = False
        for row in rows:
            current = int(getattr(row, "ingest_offset", 0) or 0)
            if offset > current:
                row.ingest_offset = offset
                changed = True
        if changed:
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(f"tg ingest persist offset failed: {exc}")
    finally:
        db.close()


def poll_once() -> dict[str, Any]:
    """One getUpdates cycle. Safe to call from scheduler; skips if already running."""
    if not _poll_lock.acquire(blocking=False):
        return {"ok": False, "error": "busy"}
    try:
        db = SessionLocal()
        try:
            targets = _enabled_targets(db)
            if not targets:
                return {"ok": True, "idle": True, "queued": 0}

            # 同一 bot 多配置时共用一份 offset（取最大）
            offset = max(int(getattr(row, "ingest_offset", 0) or 0) for row, _ in targets)
            # 任一配置的 token/proxy 即可发起 getUpdates（同一 bot 场景）
            row0 = targets[0][0]
            token = tg.get_bot_token(row0)
            base = tg._api_base(row0)
            proxies = tg._proxies(row0.proxy or "")
            timeout = max(5, min(int(row0.timeout or 30), 60))

            params: dict[str, Any] = {
                "timeout": 0,
                "limit": _MAX_UPDATES_PER_CALL,
                "allowed_updates": json.dumps(["message", "channel_post"]),
            }
            if offset > 0:
                params["offset"] = offset

            resp = requests.get(
                f"{base}/getUpdates",
                params=params,
                timeout=(5, timeout + 5),
                proxies=proxies,
            )
            data = resp.json()
            if not isinstance(data, dict) or not data.get("ok"):
                desc = str((data or {}).get("description") or f"http_{resp.status_code}") if isinstance(data, dict) else "bad_response"
                logger.warning(f"tg ingest getUpdates failed: {tg._scrub_with_token(desc, token)}")
                return {"ok": False, "error": tg._scrub_with_token(desc, token)}

            updates = data.get("result") or []
            max_update_id = offset
            queued_total = 0
            skipped_total = 0
            matched = 0

            # chat_id → users
            chat_to_users: dict[str, list[TelegramSetting]] = {}
            for t_row, chat_ids in targets:
                for cid in chat_ids:
                    chat_to_users.setdefault(cid, []).append(t_row)

            for upd in updates:
                uid = int(upd.get("update_id") or 0)
                if uid > max_update_id:
                    max_update_id = uid
                if uid <= 0:
                    continue
                if not _remember_update(uid):
                    continue
                msg = upd.get("message") or upd.get("channel_post") or None
                if not isinstance(msg, dict):
                    continue
                # 忽略 bot 自己消息
                if msg.get("from", {}).get("is_bot"):
                    continue
                cid = _chat_id_str(msg.get("chat"))
                if not cid or cid not in chat_to_users:
                    continue
                text = _message_text(msg)
                media = _media_descriptor(msg)
                if not text and media is None:
                    continue
                matched += 1
                for t_row in chat_to_users[cid]:
                    if t_row.user_id is None:
                        continue
                    user = db.get(User, t_row.user_id)
                    if user is None:
                        continue
                    try:
                        if text:
                            result = enqueue_links_for_user(db, user, text)
                            queued_total += int(result.get("queued") or 0)
                        if media is not None:
                            media_result = ingest_media_for_user(db, user, t_row, msg, media)
                            if media_result.get("ok"):
                                queued_total += 1
                            elif media_result.get("skipped"):
                                skipped_total += 1
                    except Exception as exc:
                        db.rollback()
                        logger.warning(f"tg ingest enqueue failed user={t_row.user_id}: {exc}")

            if max_update_id > offset:
                _persist_offset(max_update_id + 1)

            return {
                "ok": True,
                "updates": len(updates),
                "matched": matched,
                "queued": queued_total,
                "skipped": skipped_total,
                "offset": max_update_id + 1 if max_update_id > offset else offset,
            }
        finally:
            db.close()
    except Exception as exc:
        logger.warning(f"tg ingest poll failed: {tg._scrub(str(exc))}")
        return {"ok": False, "error": tg._scrub(str(exc))}
    finally:
        _poll_lock.release()


def _loop() -> None:
    while not _stop.is_set():
        try:
            result = poll_once()
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"tg ingest loop error: {exc}")
            result = {"ok": False}
        interval = _POLL_INTERVAL_IDLE if result.get("idle") else _POLL_INTERVAL_ACTIVE
        if not result.get("ok"):
            interval = 10.0
        _stop.wait(interval)


def start_telegram_ingest_scheduler() -> Thread:
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread
    _stop.clear()
    _thread = Thread(target=_loop, name="telegram-ingest", daemon=True)
    _thread.start()
    logger.info("telegram ingest scheduler started")
    return _thread


def shutdown_telegram_ingest_scheduler() -> None:
    global _thread
    _stop.set()
    if _thread is not None and _thread.is_alive():
        _thread.join(timeout=2)
    _thread = None


def ingest_status(db: Session) -> dict[str, Any]:
    targets = _enabled_targets(db)
    rows = list(db.scalars(select(TelegramSetting)).all())
    return {
        "enabled": bool(targets),
        "targets": [
            {
                "user_id": row.user_id,
                "chat_ids": sorted(chat_ids),
                "offset": int(getattr(row, "ingest_offset", 0) or 0),
            }
            for row, chat_ids in targets
        ],
        "configured_rows": sum(1 for r in rows if getattr(r, "ingest_enabled", False)),
    }
