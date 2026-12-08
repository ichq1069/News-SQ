"""Telegram 群/频道消息入库：getUpdates 轮询 → 提取链接 → quick_save 队列。

与出站 telegram_sync 分离；仅处理 ingest_enabled 且 chat 命中的用户配置。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from collections import deque
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any, Optional

import requests
from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.models import Note, NoteAsset, TelegramSetting, User
from backend.app.services import telegram_sync as tg

_POLL_INTERVAL_IDLE = 5.0
_POLL_INTERVAL_ACTIVE = 2.0
_MAX_UPDATES_PER_CALL = 100
_SEEN_MESSAGE_CAP = 4000
_WEBHOOK_CHECK_SECONDS = 120
_DEFAULT_FORWARD_WEBHOOK = "https://teleup.wo58.cn/index.php?act=webhook"
_webhook_state: dict[str, Any] = {"checked_at": 0.0, "url": "", "forward": ""}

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

    note = None
    for _attempt in range(3):
        note = db.scalars(
            select(Note).where(Note.user_id == user.id, Note.platform == "telegram", Note.note_id == note_id)
        ).first()
        if note is not None:
            break
        try:
            note = Note(
                user_id=user.id,
                platform_account_id=None,
                platform="telegram",
                note_id=note_id,
                source="telegram_ingest",
            )
            db.add(note)
            db.flush()
            break
        except IntegrityError:
            # 相册多图并发入库时另一线程已建好同 note_id 笔记，回滚后重查即可
            db.rollback()
            note = None
    if note is None:
        return {"ok": False, "error": "note_create_conflict"}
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
                source="telegram_link",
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


def webhook_token() -> str:
    """由服务端密钥派生的 webhook 路径/校验令牌。"""
    from backend.app.core.config import get_settings

    return hmac.new(
        get_settings().secret_key.encode("utf-8"),
        b"telegram-ingest-webhook",
        hashlib.sha256,
    ).hexdigest()[:40]


def webhook_url() -> str:
    from backend.app.core.config import get_settings

    settings = get_settings()
    base = (
        os.getenv("TELEGRAM_WEBHOOK_BASE")
        or getattr(settings, "telegram_webhook_base", "")
        or settings.public_media_base
        or ""
    ).strip().rstrip("/")
    if not base.startswith("https://"):
        return ""
    return f"{base}/api/telegram-sync/ingest-webhook/{webhook_token()}"


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]


def _forward_store_path() -> Path:
    from backend.app.core.config import get_settings

    return Path(get_settings().storage_dir) / "telegram_webhook_forward.json"


def _load_forward_map() -> dict[str, str]:
    try:
        path = _forward_store_path()
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items() if v}
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"tg ingest read forward map failed: {exc}")
    return {}


def _remember_forward_url(token: str, url: str) -> None:
    value = (url or "").strip()
    if not value or value == webhook_url():
        return
    data = _load_forward_map()
    data[_token_key(token)] = value
    try:
        path = _forward_store_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"tg ingest write forward map failed: {exc}")


def forward_url_for(token: str) -> str:
    override = (os.getenv("TELEGRAM_WEBHOOK_FORWARD_URL") or "").strip()
    if override:
        return override
    return _load_forward_map().get(_token_key(token), "") or _DEFAULT_FORWARD_WEBHOOK


def _chat_user_map(targets: list[tuple[TelegramSetting, set[str]]]) -> dict[str, list[TelegramSetting]]:
    chat_to_users: dict[str, list[TelegramSetting]] = {}
    for t_row, chat_ids in targets:
        for cid in chat_ids:
            chat_to_users.setdefault(cid, []).append(t_row)
    return chat_to_users


_own_bot_ids: dict[str, int] = {}


def _is_own_bot_sender(sender: dict[str, Any], row: TelegramSetting) -> bool:
    """sender 是否为本设置对应的自家 bot（getMe 结果按 token 缓存）。"""
    if not sender.get("is_bot"):
        return False
    token = tg.get_bot_token(row)
    if not token:
        return False
    key = _token_key(token)
    bot_id = _own_bot_ids.get(key)
    if bot_id is None:
        try:
            resp = requests.get(
                f"{tg._api_base(row)}/getMe",
                timeout=15,
                proxies=tg._proxies(row.proxy or ""),
            )
            bot_id = int((resp.json().get("result") or {}).get("id") or 0)
        except Exception:  # noqa: BLE001
            bot_id = 0
        _own_bot_ids[key] = bot_id
    return bool(bot_id) and sender.get("id") == bot_id


def _handle_update(
    db: Session,
    upd: dict[str, Any],
    chat_to_users: dict[str, list[TelegramSetting]],
) -> dict[str, int]:
    uid = int(upd.get("update_id") or 0)
    if uid <= 0 or not _remember_update(uid):
        logger.info(f"tg ingest skip update id={uid} (invalid or duplicate)")
        return {"matched": 0, "queued": 0, "skipped": 0}
    msg = upd.get("message") or upd.get("channel_post") or None
    if not isinstance(msg, dict):
        logger.info(f"tg ingest skip update id={uid} (no message keys={sorted(upd.keys())})")
        return {"matched": 0, "queued": 0, "skipped": 0}
    sender = msg.get("from") or {}
    cid = _chat_id_str(msg.get("chat"))
    if not cid or cid not in chat_to_users:
        logger.info(
            f"tg ingest skip update id={uid} chat={cid or '?'} (not in targets={sorted(chat_to_users.keys())})"
        )
        return {"matched": 0, "queued": 0, "skipped": 0}
    text = _message_text(msg)
    media = _media_descriptor(msg)
    if not text and media is None:
        present = [
            k
            for k in ("text", "caption", "photo", "video", "document", "animation", "sticker", "voice", "audio")
            if msg.get(k)
        ]
        logger.info(f"tg ingest skip update id={uid} chat={cid} (no text/media present={present})")
        return {"matched": 0, "queued": 0, "skipped": 0}

    sender_desc = f"{sender.get('id')}:{sender.get('username') or sender.get('first_name') or ''}"
    queued = 0
    skipped = 0
    own_skipped = False
    for t_row in chat_to_users[cid]:
        if t_row.user_id is None:
            continue
        # 只忽略自家 bot 自己发的消息；其他 bot（如提交机器人）照常入库
        if sender.get("is_bot") and _is_own_bot_sender(sender, t_row):
            own_skipped = True
            continue
        user = db.get(User, t_row.user_id)
        if user is None:
            continue
        try:
            if text:
                result = enqueue_links_for_user(db, user, text)
                queued += int(result.get("queued") or 0)
            if media is not None:
                media_result = ingest_media_for_user(db, user, t_row, msg, media)
                if media_result.get("ok"):
                    queued += 1
                elif media_result.get("skipped"):
                    skipped += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(f"tg ingest enqueue failed user={t_row.user_id}: {exc}")
    if own_skipped and not queued and not skipped:
        logger.info(f"tg ingest skip update id={uid} chat={cid} sender={sender_desc} (own bot message)")
        return {"matched": 0, "queued": 0, "skipped": 0}
    logger.info(f"tg ingest update id={uid} chat={cid} sender={sender_desc} queued={queued} skipped={skipped}")
    return {"matched": 1, "queued": queued, "skipped": skipped}


def process_webhook_update(update: dict[str, Any]) -> dict[str, int]:
    """Webhook 入口：在后台线程处理单个 update。"""
    if not isinstance(update, dict):
        return {"matched": 0, "queued": 0, "skipped": 0}
    db = SessionLocal()
    try:
        targets = _enabled_targets(db)
        if not targets:
            logger.info("tg ingest no enabled targets (check ingest_enabled/chat ids/token)")
            return {"matched": 0, "queued": 0, "skipped": 0}
        return _handle_update(db, update, _chat_user_map(targets))
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"tg ingest webhook update failed: {tg._scrub(str(exc))}")
        return {"matched": 0, "queued": 0, "skipped": 0}
    finally:
        db.close()


def forward_raw_update(body: bytes) -> None:
    """把 update 原样转发给原先的 webhook（teleup），保证旧链路不断。"""
    if not body:
        return
    db = SessionLocal()
    try:
        targets = _enabled_targets(db)
        if not targets:
            return
        token = tg.get_bot_token(targets[0][0])
        if not token:
            return
        target = forward_url_for(token)
        if not target or target == webhook_url():
            return
        # 转发目标是本服务自己的 ingest-webhook 时会形成自循环，跳过
        if "/api/telegram-sync/ingest-webhook/" in target:
            return
        response = requests.post(
            target,
            data=body,
            headers={"Content-Type": "application/json", "X-SQ-Forwarded": "1"},
            timeout=15,
            proxies=tg._proxies(targets[0][0].proxy or ""),
        )
        if response.status_code >= 400:
            logger.warning(f"tg ingest forward failed: http_{response.status_code}")
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"tg ingest forward failed: {tg._scrub(str(exc))}")
    finally:
        db.close()


def ensure_ingest_webhook(targets: list[tuple[TelegramSetting, set[str]]]) -> dict[str, Any]:
    """把 bot webhook 指向 SQ，并记录原来的转发地址；节流避免频繁调用。"""
    url = webhook_url()
    if not url:
        return {"ok": False, "error": "public https base not configured"}
    now = time.time()
    if now - float(_webhook_state.get("checked_at") or 0) < _WEBHOOK_CHECK_SECONDS:
        return {"ok": True, "url": _webhook_state.get("url") or url, "forward": _webhook_state.get("forward") or ""}

    secret = webhook_token()
    seen: set[str] = set()
    forward = ""
    for row, _chat_ids in targets:
        token = tg.get_bot_token(row)
        if not token or token in seen:
            continue
        seen.add(token)
        base = tg._api_base(row)
        proxies = tg._proxies(row.proxy or "")
        try:
            info_resp = requests.get(f"{base}/getWebhookInfo", timeout=15, proxies=proxies)
            info = info_resp.json() if info_resp.content else {}
            current = str(((info.get("result") or {}).get("url")) or "")
            if current and current != url:
                _remember_forward_url(token, current)
                forward = current
            if current != url:
                set_resp = requests.post(
                    f"{base}/setWebhook",
                    data={
                        "url": url,
                        "secret_token": secret,
                        "allowed_updates": json.dumps(["message", "channel_post"]),
                        "drop_pending_updates": "false",
                    },
                    timeout=15,
                    proxies=proxies,
                )
                payload = set_resp.json() if set_resp.content else {}
                if not payload.get("ok"):
                    logger.warning(
                        "tg ingest setWebhook failed: %s",
                        tg._scrub_with_token(str(payload.get("description") or set_resp.status_code), token),
                    )
                    continue
            forward = forward or forward_url_for(token)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"tg ingest ensure webhook failed: {tg._scrub(str(exc))}")
            continue

    _webhook_state.update({"checked_at": now, "url": url, "forward": forward})
    return {"ok": True, "url": url, "forward": forward}


def poll_once() -> dict[str, Any]:
    """Webhook 模式下的看门狗；无公网 https 时回退 getUpdates。"""
    if not _poll_lock.acquire(blocking=False):
        return {"ok": False, "error": "busy"}
    try:
        db = SessionLocal()
        try:
            targets = _enabled_targets(db)
            if not targets:
                return {"ok": True, "idle": True, "queued": 0}

            if webhook_url():
                result = ensure_ingest_webhook(targets)
                return {"ok": bool(result.get("ok")), "mode": "webhook", **result}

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

            chat_to_users = _chat_user_map(targets)

            for upd in updates:
                uid = int(upd.get("update_id") or 0)
                if uid > max_update_id:
                    max_update_id = uid
                result = _handle_update(db, upd, chat_to_users)
                matched += int(result.get("matched") or 0)
                queued_total += int(result.get("queued") or 0)
                skipped_total += int(result.get("skipped") or 0)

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
    token = tg.get_bot_token(targets[0][0]) if targets else ""
    return {
        "enabled": bool(targets),
        "mode": "webhook" if webhook_url() else "polling",
        "webhook_url": webhook_url(),
        "forward_url": forward_url_for(token) if token else "",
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
