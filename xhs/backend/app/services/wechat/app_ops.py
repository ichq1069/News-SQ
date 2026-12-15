from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now

logger = logging.getLogger(__name__)

_SCHEMA_READY = False


def _ensure_schema(db: Session) -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS wechat_app_config (
              id INT NOT NULL PRIMARY KEY,
              splash_url TEXT NULL,
              splash_enabled TINYINT(1) NOT NULL DEFAULT 0,
              splash_seconds INT NOT NULL DEFAULT 2,
              splash_updated_at DATETIME NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS wechat_app_notices (
              id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
              title VARCHAR(120) NOT NULL DEFAULT '',
              body TEXT NULL,
              image_url TEXT NULL,
              action_label VARCHAR(40) NOT NULL DEFAULT '',
              action_url TEXT NULL,
              display_mode VARCHAR(16) NOT NULL DEFAULT 'popup',
              page_key VARCHAR(40) NOT NULL DEFAULT '',
              trigger_key VARCHAR(40) NOT NULL DEFAULT '',
              target VARCHAR(16) NOT NULL DEFAULT 'all',
              target_ref VARCHAR(64) NOT NULL DEFAULT '',
              freq VARCHAR(16) NOT NULL DEFAULT 'once',
              active TINYINT(1) NOT NULL DEFAULT 1,
              start_at DATETIME NULL,
              end_at DATETIME NULL,
              created_at DATETIME NULL,
              created_by INT NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
    )
    try:
        db.execute(text("ALTER TABLE wechat_app_notices ADD COLUMN freq VARCHAR(16) NOT NULL DEFAULT 'once'"))
    except Exception:  # noqa: BLE001 列已存在
        db.rollback()
    try:
        db.execute(text("ALTER TABLE wechat_app_config ADD COLUMN splash_seconds INT NOT NULL DEFAULT 2"))
    except Exception:  # noqa: BLE001 列已存在
        db.rollback()
    db.commit()
    _SCHEMA_READY = True


def get_splash(db: Session) -> dict[str, Any]:
    _ensure_schema(db)
    row = db.execute(
        text("SELECT splash_url, splash_enabled, splash_seconds FROM wechat_app_config WHERE id = 1")
    ).first()
    if row is None:
        return {"splash_url": "", "splash_enabled": False, "splash_seconds": 2}
    return {
        "splash_url": row[0] or "",
        "splash_enabled": bool(row[1]),
        "splash_seconds": int(row[2] or 2),
    }


def set_splash(db: Session, *, url: str, enabled: bool, seconds: int = 2) -> dict[str, Any]:
    _ensure_schema(db)
    db.execute(
        text(
            """
            INSERT INTO wechat_app_config (id, splash_url, splash_enabled, splash_seconds, splash_updated_at)
            VALUES (1, :url, :enabled, :seconds, :now)
            ON DUPLICATE KEY UPDATE splash_url = :url, splash_enabled = :enabled,
              splash_seconds = :seconds, splash_updated_at = :now
            """
        ),
        {
            "url": url or "",
            "enabled": 1 if enabled else 0,
            "seconds": max(0, min(int(seconds or 0), 15)),
            "now": shanghai_now(),
        },
    )
    db.commit()
    return get_splash(db)


def save_splash_image(content: bytes, filename: str) -> str:
    """把启动页图片落到 /uploads/app/ 下，返回可公开访问的相对路径。"""
    from backend.app.core.config import settings

    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        ext = ".png"
    target_dir = os.path.join(settings.qtb_uploads_dir, "app")
    os.makedirs(target_dir, exist_ok=True)
    name = f"splash_{int(time.time())}{ext}"
    with open(os.path.join(target_dir, name), "wb") as handle:
        handle.write(content)
    return f"/uploads/app/{name}"


def _serialize(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title or "",
        "body": row.body or "",
        "image_url": row.image_url or "",
        "action_label": row.action_label or "",
        "action_url": row.action_url or "",
        "display_mode": row.display_mode or "popup",
        "page_key": row.page_key or "",
        "trigger_key": row.trigger_key or "",
        "target": row.target or "all",
        "target_ref": row.target_ref or "",
        "freq": getattr(row, "freq", None) or "once",
        "active": bool(row.active),
        "start_at": row.start_at.strftime("%Y-%m-%d %H:%M:%S") if row.start_at else "",
        "end_at": row.end_at.strftime("%Y-%m-%d %H:%M:%S") if row.end_at else "",
        "created_at": row.created_at.strftime("%Y-%m-%d %H:%M:%S") if row.created_at else "",
    }


def list_notices(db: Session) -> list[dict[str, Any]]:
    _ensure_schema(db)
    rows = db.execute(text("SELECT * FROM wechat_app_notices ORDER BY id DESC LIMIT 200")).fetchall()
    return [_serialize(row) for row in rows]


def create_notice(db: Session, payload: dict[str, Any], *, created_by: Optional[int] = None) -> dict[str, Any]:
    _ensure_schema(db)
    db.execute(
        text(
            """
            INSERT INTO wechat_app_notices
              (title, body, image_url, action_label, action_url, display_mode, page_key,
               trigger_key, target, target_ref, freq, active, start_at, end_at, created_at, created_by)
            VALUES
              (:title, :body, :image_url, :action_label, :action_url, :display_mode, :page_key,
               :trigger_key, :target, :target_ref, :freq, :active, :start_at, :end_at, :created_at, :created_by)
            """
        ),
        {
            "title": (payload.get("title") or "").strip()[:120],
            "body": payload.get("body") or "",
            "image_url": payload.get("image_url") or "",
            "action_label": (payload.get("action_label") or "").strip()[:40],
            "action_url": payload.get("action_url") or "",
            "display_mode": (payload.get("display_mode") or "popup").strip()[:16],
            "page_key": (payload.get("page_key") or "").strip()[:40],
            "trigger_key": (payload.get("trigger_key") or "").strip()[:40],
            "target": (payload.get("target") or "all").strip()[:16],
            "target_ref": (payload.get("target_ref") or "").strip()[:64],
            "freq": (payload.get("freq") or "once").strip()[:16],
            "active": 1 if payload.get("active", True) else 0,
            "start_at": payload.get("start_at") or None,
            "end_at": payload.get("end_at") or None,
            "created_at": shanghai_now(),
            "created_by": created_by,
        },
    )
    db.commit()
    row = db.execute(text("SELECT * FROM wechat_app_notices ORDER BY id DESC LIMIT 1")).first()
    return _serialize(row) if row else {}


def update_notice(db: Session, notice_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    _ensure_schema(db)
    row = db.execute(
        text("SELECT * FROM wechat_app_notices WHERE id = :id"), {"id": notice_id}
    ).first()
    if row is None:
        raise ValueError("通知不存在")
    merged = {
        "id": notice_id,
        "title": payload.get("title", row.title),
        "body": payload.get("body", row.body),
        "image_url": payload.get("image_url", row.image_url),
        "action_label": payload.get("action_label", row.action_label),
        "action_url": payload.get("action_url", row.action_url),
        "display_mode": payload.get("display_mode", row.display_mode),
        "page_key": payload.get("page_key", row.page_key),
        "trigger_key": payload.get("trigger_key", row.trigger_key),
        "target": payload.get("target", row.target),
        "target_ref": payload.get("target_ref", row.target_ref),
        "freq": payload.get("freq", getattr(row, "freq", "once")),
        "active": 1 if payload.get("active", bool(row.active)) else 0,
        "start_at": payload.get("start_at", row.start_at),
        "end_at": payload.get("end_at", row.end_at),
    }
    db.execute(
        text(
            """
            UPDATE wechat_app_notices SET
              title = :title, body = :body, image_url = :image_url,
              action_label = :action_label, action_url = :action_url,
              display_mode = :display_mode, page_key = :page_key, trigger_key = :trigger_key,
              target = :target, target_ref = :target_ref, freq = :freq, active = :active,
              start_at = :start_at, end_at = :end_at
            WHERE id = :id
            """
        ),
        merged,
    )
    db.commit()
    row = db.execute(
        text("SELECT * FROM wechat_app_notices WHERE id = :id"), {"id": notice_id}
    ).first()
    return _serialize(row) if row else {}


def delete_notice(db: Session, notice_id: int) -> dict[str, Any]:
    _ensure_schema(db)
    db.execute(text("DELETE FROM wechat_app_notices WHERE id = :id"), {"id": notice_id})
    db.commit()
    return {"id": notice_id, "deleted": True}


def active_notices(
    db: Session, *, page: str = "", trigger: str = ""
) -> list[dict[str, Any]]:
    """App 拉取当前应展示的通知：弹窗(全局/页面)、机制触发、以及页面提示。"""
    _ensure_schema(db)
    now = shanghai_now()
    rows = db.execute(
        text(
            """
            SELECT * FROM wechat_app_notices
            WHERE active = 1
              AND (start_at IS NULL OR start_at <= :now)
              AND (end_at IS NULL OR end_at >= :now)
            ORDER BY id DESC LIMIT 50
            """
        ),
        {"now": now},
    ).fetchall()
    wanted: list[dict[str, Any]] = []
    page_key = (page or "").strip().lower()
    trigger_key = (trigger or "").strip().lower()
    for row in rows:
        mode = (row.display_mode or "popup").lower()
        if mode == "popup":
            if not row.page_key or (page_key and row.page_key.lower() == page_key):
                wanted.append(_serialize(row))
        elif mode == "page":
            if page_key and (row.page_key or "").lower() == page_key:
                wanted.append(_serialize(row))
        elif mode == "trigger":
            if trigger_key and (row.trigger_key or "").lower() == trigger_key:
                wanted.append(_serialize(row))
    return wanted
