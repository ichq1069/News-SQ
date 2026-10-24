from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "smallWidth": 160,
    "selectWidth": 240,
    "listWidth": 480,
    "coverWidth": 640,
    "detailWidth": 960,
    "largeWidth": 1600,
    "quality": 80,
}

RANGES = {
    "smallWidth": (64, 640),
    "selectWidth": (96, 640),
    "listWidth": (96, 1280),
    "coverWidth": (96, 1600),
    "detailWidth": (160, 1920),
    "largeWidth": (320, 1920),
    "quality": (50, 85),
}

_lock = threading.Lock()
_cache: dict[str, Any] | None = None
_cache_mtime: float = -1.0


def settings_path() -> Path:
    return Path(os.environ.get("THUMB_SETTINGS_PATH", "/opt/xhs/data/thumb-settings.json"))


def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
    data = dict(DEFAULTS)
    if isinstance(raw, dict):
        if isinstance(raw.get("enabled"), bool):
            data["enabled"] = raw["enabled"]
        for key, (low, high) in RANGES.items():
            try:
                value = int(raw.get(key))
            except (TypeError, ValueError):
                continue
            data[key] = max(low, min(high, value))
    return data


def load_thumb_settings() -> dict[str, Any]:
    global _cache, _cache_mtime
    path = settings_path()
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(DEFAULTS)
    with _lock:
        if _cache is not None and mtime == _cache_mtime:
            return dict(_cache)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        _cache = _normalize(raw)
        _cache_mtime = mtime
        return dict(_cache)


def save_thumb_settings(payload: dict[str, Any]) -> dict[str, Any]:
    global _cache, _cache_mtime
    data = _normalize(payload)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    with _lock:
        _cache = data
        try:
            _cache_mtime = path.stat().st_mtime
        except OSError:
            _cache_mtime = -1.0
    return dict(data)
