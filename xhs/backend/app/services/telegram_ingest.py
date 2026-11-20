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
from backend.app.models import TelegramSetting, User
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
                if not text:
                    continue
                matched += 1
                for t_row in chat_to_users[cid]:
                    if t_row.user_id is None:
                        continue
                    user = db.get(User, t_row.user_id)
                    if user is None:
                        continue
                    try:
                        result = enqueue_links_for_user(db, user, text)
                        queued_total += int(result.get("queued") or 0)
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
