"""媒体基址解析与统一去重键（P2.4 / design 3.media_base）。

兼容三类旧配置：
- ``SQ_PUBLIC_BASE``：SQ 自身的对外地址
- ``STB_PUBLIC_BASE``：STB 图床对外地址
- ``XHS_MEDIA_BASE``：媒体相对路径的拼接基址

去重键与 ``services/stb_intermediate._dedupe_key`` 语义一致，但把 URL 归一到
scheme/端口无关的 ``host/path``，避免 ``http``/``https``、默认端口、query 抖动
导致同一张图被判成两条。
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip().rstrip("/")


def sq_public_base() -> str:
    return _env("SQ_PUBLIC_BASE")


def stb_public_base() -> str:
    return _env("STB_PUBLIC_BASE")


def media_base() -> str:
    return _env("XHS_MEDIA_BASE") or sq_public_base() or stb_public_base()


def absolute_url(ref: str, base: str | None = None) -> str:
    """把相对媒体路径拼成绝对地址；已是 http(s) 直连或空值原样返回。"""
    value = str(ref or "").strip()
    if not value:
        return ""
    if value.startswith(("http://", "https://")):
        return value
    resolved = (base if base is not None else media_base()).rstrip("/")
    if not resolved:
        return value
    if not value.startswith("/"):
        value = "/" + value
    return f"{resolved}{value}"


def url_key(url: str) -> str:
    """归一化 URL 为 ``host/path``，忽略 scheme、默认端口、query 与 fragment。"""
    value = str(url or "").strip()
    if not value:
        return ""
    if "://" not in value:
        return value.lstrip("/")
    parts = urlsplit(value)
    host = (parts.netloc or "").lower()
    if parts.scheme == "http" and host.endswith(":80"):
        host = host[:-3]
    elif parts.scheme == "https" and host.endswith(":443"):
        host = host[:-4]
    path = parts.path or "/"
    return f"{host}{path}"


def dedupe_key(item: dict[str, Any]) -> tuple[str, str, str]:
    """与 STB 中间库一致的去重键：优先 asset_id，其次归一化 source_url，最后本地路径。"""
    album_id = str(item.get("album_id") or "")
    asset_id = str(item.get("asset_id") or "").strip()
    note_id = str(item.get("note_id") or "").strip()
    source = url_key(item.get("source_url") or "")
    local = str(item.get("local_path") or "").strip()
    if asset_id:
        return (album_id, f"asset:{asset_id}")
    if source:
        return (album_id, f"note:{note_id}:{source}")
    return (album_id, f"note:{note_id}:local:{local}")
