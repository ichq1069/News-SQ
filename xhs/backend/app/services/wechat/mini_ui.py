from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import WechatMiniUiConfig
from backend.app.services.wechat import mini as mini_service

TOKEN_DEFAULTS: dict[str, Any] = {
    "primary": "#1878f3",
    "background": "#f8f8f8",
    "surface": "#ffffff",
    "ink": "#141414",
    "muted": "#9c9c9c",
    "line": "#ececec",
    "radius": 24,
    "page_x": 32,
    "loading_style": "cube",
    "loading_image": "",
}
COLOR_KEYS = ("primary", "background", "surface", "ink", "muted", "line")
NUMBER_KEYS = {"radius": (0, 48), "page_x": (12, 48)}
LOADING_STYLES = ("cube", "spinner", "skeleton", "image")


def _valid_color(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) == 7 and text.startswith("#"):
        try:
            int(text[1:], 16)
            return text.lower()
        except ValueError:
            return ""
    return ""


def _clean_tokens(raw: Any) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    tokens: dict[str, Any] = {}
    for key in COLOR_KEYS:
        color = _valid_color(data.get(key))
        tokens[key] = color or TOKEN_DEFAULTS[key]
    for key, (minimum, maximum) in NUMBER_KEYS.items():
        try:
            number = int(data.get(key))
        except (TypeError, ValueError):
            number = int(TOKEN_DEFAULTS[key])
        tokens[key] = max(minimum, min(maximum, number))
    style = str(data.get("loading_style") or "").strip()
    tokens["loading_style"] = style if style in LOADING_STYLES else TOKEN_DEFAULTS["loading_style"]
    image = str(data.get("loading_image") or "").strip()
    if image and not (image.startswith("http://") or image.startswith("https://") or image.startswith("/")):
        image = ""
    tokens["loading_image"] = image[:1024]
    return tokens


def _hash(enabled: bool, tokens: dict[str, Any]) -> str:
    payload = json.dumps({"enabled": enabled, "tokens": tokens}, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def _serialize(enabled: bool, tokens: dict[str, Any]) -> dict[str, Any]:
    return {"enabled": enabled, "tokens": tokens, "hash": _hash(enabled, tokens)}


def get_config(db: Session, account_id: int) -> dict[str, Any]:
    row = db.scalar(select(WechatMiniUiConfig).where(WechatMiniUiConfig.account_id == account_id))
    if row is None:
        return _serialize(True, dict(TOKEN_DEFAULTS))
    return _serialize(bool(row.enabled), _clean_tokens(row.config))


def set_config(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    enabled = bool(payload.get("enabled", True))
    tokens = _clean_tokens(payload.get("tokens"))
    row = db.scalar(select(WechatMiniUiConfig).where(WechatMiniUiConfig.account_id == account_id))
    if row is None:
        row = WechatMiniUiConfig(account_id=account_id, enabled=enabled, config=tokens)
        db.add(row)
    else:
        row.enabled = enabled
        row.config = tokens
    db.commit()
    db.refresh(row)
    return _serialize(bool(row.enabled), _clean_tokens(row.config))


def public_config(db: Session, app_id: str = "") -> dict[str, Any]:
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        return _serialize(False, dict(TOKEN_DEFAULTS))
    return get_config(db, account.id)
