from __future__ import annotations

import os
import random
import secrets
import threading
import time
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import PublicApiKey, PublicRandomImageConfig
from backend.app.services.wechat import sources

FIELD_LABELS: dict[str, str] = {
    "id": "图片 ID",
    "url": "原图链接",
    "raw_url": "源站链接",
    "thumb": "缩略图",
    "width": "宽度",
    "height": "高度",
    "title": "标题",
    "filename": "文件名",
    "remarks": "备注",
    "author_name": "作者",
    "album_id": "相册 ID",
    "album_name": "相册名称",
    "media_type": "媒体类型",
    "created_at": "上传时间",
    "captured_at": "拍摄时间",
}

DEFAULT_FIELD_ORDER = ["url", "thumb", "width", "height", "title"]

_FORMATS = ("json", "image")
_TOTAL_TTL_SECONDS = 60
_PAGE_SIZE = 24
_MAX_PICK_TRIES = 4
_TOTAL_CACHE: dict[str, tuple[int, float]] = {}
_CACHE_LOCK = threading.Lock()


def default_fields() -> list[dict[str, Any]]:
    return [
        {"source": key, "target": key, "enabled": True} for key in DEFAULT_FIELD_ORDER
    ]


def sanitize_fields(raw: Any) -> list[dict[str, Any]]:
    items = raw if isinstance(raw, list) else []
    seen: set[str] = set()
    fields: list[dict[str, Any]] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        source = str(entry.get("source") or "").strip()
        if source not in FIELD_LABELS or source in seen:
            continue
        target = str(entry.get("target") or "").strip() or source
        target = "".join(
            char for char in target if char.isalnum() or char in ("_", "-")
        )[:32]
        if not target:
            target = source
        seen.add(source)
        fields.append(
            {"source": source, "target": target, "enabled": bool(entry.get("enabled", True))}
        )
    if not any(item["enabled"] for item in fields):
        return default_fields()
    return fields


def _env_album_id() -> str:
    return (os.getenv("SQ_RANDOM_IMAGE_ALBUM_ID") or "").strip()


def _env_api_key() -> str:
    return (os.getenv("SQ_RANDOM_IMAGE_API_KEY") or "").strip()


def _get_row(db: Session) -> PublicRandomImageConfig:
    row = db.get(PublicRandomImageConfig, 1)
    if row is not None:
        return row
    row = PublicRandomImageConfig(
        id=1,
        enabled=True,
        album_id=_env_album_id(),
        album_name="",
        default_format="json",
        fields=default_fields(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.get(PublicRandomImageConfig, 1)
        if row is None:
            raise
    return row


def load_config(db: Session) -> dict[str, Any]:
    row = _get_row(db)
    album_id = (row.album_id or "").strip() or _env_album_id()
    default_format = row.default_format if row.default_format in _FORMATS else "json"
    return {
        "enabled": bool(row.enabled),
        "album_id": album_id,
        "album_name": row.album_name or "",
        "default_format": default_format,
        "fields": sanitize_fields(row.fields),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_config(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    row = _get_row(db)
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
    if "album_id" in payload:
        row.album_id = str(payload.get("album_id") or "").strip()[:32]
        row.album_name = str(payload.get("album_name") or "").strip()[:128]
    if "album_name" in payload and "album_id" not in payload:
        row.album_name = str(payload.get("album_name") or "").strip()[:128]
    if "default_format" in payload:
        value = str(payload.get("default_format") or "json").strip().lower()
        row.default_format = value if value in _FORMATS else "json"
    if "fields" in payload:
        row.fields = sanitize_fields(payload.get("fields"))
    row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return load_config(db)


def ensure_key_seed(db: Session) -> None:
    existing = db.scalar(select(func.count()).select_from(PublicApiKey)) or 0
    if existing:
        return
    env_key = _env_api_key()
    if not env_key:
        return
    db.add(
        PublicApiKey(
            name="默认 Key",
            api_key=env_key,
            note="由系统环境变量 SQ_RANDOM_IMAGE_API_KEY 初始化",
            enabled=True,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def list_keys(db: Session) -> list[dict[str, Any]]:
    ensure_key_seed(db)
    rows = db.scalars(select(PublicApiKey).order_by(PublicApiKey.id.desc())).all()
    return [_serialize_key(row) for row in rows]


def _serialize_key(row: PublicApiKey) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name or "",
        "key": row.api_key or "",
        "masked": _mask_key(row.api_key or ""),
        "note": row.note or "",
        "enabled": bool(row.enabled),
        "request_count": int(row.request_count or 0),
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _mask_key(value: str) -> str:
    if len(value) <= 10:
        return value
    return f"{value[:6]}...{value[-4:]}"


def create_key(db: Session, *, name: str, note: str = "") -> dict[str, Any]:
    row = PublicApiKey(
        name=(name or "").strip()[:64] or "未命名 Key",
        api_key=secrets.token_hex(24),
        note=(note or "").strip(),
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_key(row)


def update_key(db: Session, key_id: int, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    row = db.get(PublicApiKey, key_id)
    if row is None:
        return None
    if "name" in payload:
        row.name = str(payload.get("name") or "").strip()[:64]
    if "note" in payload:
        row.note = str(payload.get("note") or "").strip()
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
    if payload.get("rotate"):
        row.api_key = secrets.token_hex(24)
    row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return _serialize_key(row)


def delete_key(db: Session, key_id: int) -> bool:
    row = db.get(PublicApiKey, key_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def authenticate(db: Session, provided: str) -> Optional[PublicApiKey]:
    value = (provided or "").strip()
    if not value:
        return None
    ensure_key_seed(db)
    row = db.scalar(
        select(PublicApiKey).where(
            PublicApiKey.api_key == value, PublicApiKey.enabled.is_(True)
        )
    )
    if row is None:
        return None
    db.execute(
        update(PublicApiKey)
        .where(PublicApiKey.id == row.id)
        .values(
            request_count=PublicApiKey.request_count + 1,
            last_used_at=shanghai_now(),
        )
    )
    db.commit()
    return row


def _total(album_id: str) -> int:
    now = time.time()
    with _CACHE_LOCK:
        cached = _TOTAL_CACHE.get(album_id)
        if cached and cached[1] > now:
            return cached[0]
    data = sources.list_stb_media(album_id=album_id, page=1, page_size=1)
    total = int(data.get("total") or 0)
    with _CACHE_LOCK:
        if len(_TOTAL_CACHE) > 32:
            _TOTAL_CACHE.clear()
        _TOTAL_CACHE[album_id] = (total, now + _TOTAL_TTL_SECONDS)
    return total


def pick_item(album_id: str) -> Optional[dict[str, Any]]:
    value = (album_id or "").strip()
    if not value:
        return None
    total = _total(value)
    if total <= 0:
        return None
    pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    for _ in range(_MAX_PICK_TRIES):
        page = random.randint(1, pages)
        data = sources.list_stb_media(
            album_id=value, page=page, page_size=_PAGE_SIZE
        )
        items = [item for item in data.get("items") or [] if item.get("url")]
        if items:
            item = dict(random.choice(items))
            item["album_name"] = item.get("album_name") or _album_name(value)
            return item
    return None


def _album_name(album_id: str) -> str:
    try:
        for item in sources.list_stb_albums():
            if item.get("id") == album_id:
                return str(item.get("name") or "")
    except Exception:
        return ""
    return ""


def build_payload(item: dict[str, Any], fields: list[dict[str, Any]]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for field in fields:
        if not field.get("enabled"):
            continue
        source = field.get("source") or ""
        if source not in FIELD_LABELS:
            continue
        value = item.get(source)
        if source in ("width", "height"):
            value = int(value or 0)
        elif value is None:
            value = ""
        payload[field.get("target") or source] = value
    return payload


def album_options() -> list[dict[str, str]]:
    try:
        return sources.list_stb_albums()
    except Exception:
        return []
