from __future__ import annotations

import json
import logging
from typing import Any, Optional
from urllib.parse import quote, urlencode

import httpx

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)

_REQUEST_TIMEOUT = 30.0


def r2_enabled() -> bool:
    settings = get_settings()
    return bool(settings.r2_down_secret.strip())


def _base_url() -> str:
    return get_settings().r2_down_base.rstrip("/")


def _secret() -> str:
    return get_settings().r2_down_secret.strip()


def _cloud_url(path: str) -> str:
    sep = "&" if "?" in path else "?"
    return f"{_base_url()}{path}{sep}{urlencode({'secret': _secret()})}"


def _unwrap(payload: Any) -> dict[str, Any]:
    """兼容新旧响应：新版 {success, data}，旧版直接是业务字段。"""
    if not isinstance(payload, dict):
        return {}
    if "success" in payload:
        if payload.get("success") is False:
            raise RuntimeError(f"r2-down error: {payload.get('error') or payload.get('code') or payload}")
        data = payload.get("data")
        return data if isinstance(data, dict) else {}
    return payload


def _post_text(path: str, payload: dict[str, Any], timeout: float = _REQUEST_TIMEOUT) -> dict[str, Any]:
    # r2-down Worker 使用 request.json() 解析 body，不校验 Content-Type
    response = httpx.post(
        _cloud_url(path),
        content=json.dumps(payload),
        headers={"Content-Type": "text/plain;charset=UTF-8"},
        timeout=timeout,
    )
    raw = response.json() if response.content else {}
    if response.status_code == 401:
        raise RuntimeError("r2-down secret invalid or not configured")
    if response.is_error:
        err = raw.get("error") if isinstance(raw, dict) else None
        raise RuntimeError(f"r2-down HTTP {response.status_code}: {err or raw}")
    return _unwrap(raw)


def _get(path: str, timeout: float = _REQUEST_TIMEOUT) -> dict[str, Any]:
    response = httpx.get(_cloud_url(path), timeout=timeout)
    raw = response.json() if response.content else {}
    if response.status_code == 401:
        raise RuntimeError("r2-down secret invalid or not configured")
    if response.is_error:
        err = raw.get("error") if isinstance(raw, dict) else None
        raise RuntimeError(f"r2-down HTTP {response.status_code}: {err or raw}")
    return _unwrap(raw)


def submit_batch(urls: list[str], path: str = "") -> str:
    body: dict[str, Any] = {"urls": urls}
    if path:
        body["path"] = path
    data = _post_text("/api/submit", body, timeout=120.0)
    batch_id = str(data.get("batch_id") or "").strip()
    if not batch_id:
        raise RuntimeError(f"r2-down submit returned no batch_id: {data}")
    return batch_id


def get_status(batch_id: str) -> dict[str, Any]:
    data = _get(f"/api/status?batch_id={quote(batch_id, safe='')}")
    # 新版 items / 旧版 tasks 统一成 tasks 供轮询器使用
    items = data.get("items")
    if not data.get("tasks") and isinstance(items, list):
        data["tasks"] = items
    return data


def query_r2_url(source_url: str) -> Optional[str]:
    data = _get(f"/api/query?url={quote(source_url, safe='')}")
    stored = data.get("stored") is True or data.get("已存储") is True
    link = str(data.get("r2_url") or data.get("R2链接") or "").strip()
    if stored and link:
        return link
    return link or None


def query_asset(source_url: str) -> dict[str, Any]:
    """查询单链接，返回含 r2_url/file_size/md5/sha1/sha256/status 的字典。"""
    return _get(f"/api/query?url={quote(source_url, safe='')}")


def query_hash(
    *,
    md5: str = "",
    sha1: str = "",
    sha256: str = "",
) -> dict[str, Any]:
    """按 hash 查重：任一参数，返回 {exists, r2_url, md5, sha1, sha256, ...}。"""
    params: dict[str, str] = {}
    if sha256:
        params["sha256"] = sha256
    elif md5:
        params["md5"] = md5
    elif sha1:
        params["sha1"] = sha1
    else:
        raise ValueError("need md5/sha1/sha256")
    q = urlencode(params)
    return _get(f"/api/hash?{q}")


def get_batch_hashes(batch_id: str) -> list[dict[str, Any]]:
    """一次取回批次全部文件的 md5/sha1/sha256。"""
    data = _get(f"/api/batch-hashes?batch_id={quote(batch_id, safe='')}")
    items = data.get("items")
    return items if isinstance(items, list) else []


def retry_batch(batch_id: str) -> dict[str, Any]:
    return _post_text("/api/retry", {"batch_id": batch_id})
