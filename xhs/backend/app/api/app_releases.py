from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.core.deps import get_current_admin

router = APIRouter(prefix="/admin/app-releases", tags=["app-releases"])

DL_DIR = Path(
    os.getenv(
        "APP_DL_DIR",
        "/www/wwwroot/xhs-down.wo58.cn/dl",
    )
)
CHANNEL_FILES = {
    "user": "gallery-version.json",
    "admin": "version.json",
}
CHANNEL_META = {
    "user": {
        "label": "用户端 APP",
        "package": "com.shequn.gallery",
        "apk_prefix": "gallery-",
        "default_url": "https://xhs-down.wo58.cn/dl/gallery-version.json",
    },
    "admin": {
        "label": "管理端 APP",
        "package": "com.shequn.quicksave",
        "apk_prefix": "quicksave-",
        "default_url": "https://xhs-down.wo58.cn/dl/version.json",
    },
}


class AppReleasePayload(BaseModel):
    versionName: str = Field(min_length=1, max_length=32)
    versionCode: int = Field(ge=1, le=999999)
    url: str = Field(min_length=1, max_length=512)
    notes: str = Field(default="", max_length=2000)
    md5: str = Field(default="", max_length=64)
    size: int = Field(default=0, ge=0)
    force: bool = False
    publishedAt: str = Field(default="")


def _now_cn() -> str:
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _channel_path(channel: str) -> Path:
    name = CHANNEL_FILES.get(channel)
    if not name:
        raise HTTPException(status_code=404, detail="未知渠道")
    return DL_DIR / name


def _read_channel(channel: str) -> dict[str, Any]:
    path = _channel_path(channel)
    if not path.exists():
        return {
            "channel": channel,
            **CHANNEL_META[channel],
            "versionName": "",
            "versionCode": 0,
            "url": CHANNEL_META[channel]["default_url"],
            "notes": "",
            "md5": "",
            "size": 0,
            "force": False,
            "publishedAt": "",
            "exists": False,
        }
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"读取发布文件失败: {exc}") from exc
    if not isinstance(raw, dict):
        raise HTTPException(status_code=500, detail="发布文件格式错误")
    return {
        "channel": channel,
        **CHANNEL_META[channel],
        "versionName": str(raw.get("versionName") or raw.get("version_name") or ""),
        "versionCode": int(raw.get("versionCode") or raw.get("version_code") or 0),
        "url": str(raw.get("url") or ""),
        "notes": str(raw.get("notes") or raw.get("note") or ""),
        "md5": str(raw.get("md5") or ""),
        "size": int(raw.get("size") or 0),
        "force": bool(raw.get("force") or False),
        "publishedAt": str(raw.get("publishedAt") or ""),
        "exists": True,
    }


@router.get("")
def list_releases(_: Any = Depends(get_current_admin)):
    return {
        "items": [_read_channel("user"), _read_channel("admin")],
        "dl_dir": str(DL_DIR),
    }


@router.get("/{channel}")
def get_release(channel: str, _: Any = Depends(get_current_admin)):
    return _read_channel(channel)


@router.put("/{channel}")
def put_release(channel: str, payload: AppReleasePayload, _: Any = Depends(get_current_admin)):
    path = _channel_path(channel)
    meta = CHANNEL_META[channel]
    body = {
        "versionName": payload.versionName,
        "versionCode": payload.versionCode,
        "url": payload.url,
        "notes": payload.notes,
        "md5": payload.md5,
        "size": payload.size,
        "force": payload.force,
        "publishedAt": payload.publishedAt or _now_cn(),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(body, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        # 可读性：nginx 目录通常 root 可写
        os.chmod(path, 0o644)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"写入发布文件失败: {exc}") from exc
    return {
        "channel": channel,
        **meta,
        **body,
        "exists": True,
        "path": str(path),
    }
