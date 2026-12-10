"""移植 server/src/services/xhsClient.js 的核心子集。

目前只移植 QTB 内部仍会用到的「审核结果回传」notifyMiniReview。
完整的 XHS 解析/代理逻辑在 FastAPI 侧已有实现，这里仅保留 STB→XHS 的回调能力。
"""

from __future__ import annotations

import os
from typing import Optional

import httpx


def _api_base() -> str:
    return (os.getenv("XHS_API_BASE") or "").strip().rstrip("/")


def _service_token() -> str:
    return (os.getenv("STB_SERVICE_TOKEN") or "").strip()


def notify_mini_review(
    *,
    album_id,
    image_id,
    image_name,
    status,
    reason: str = "",
    uploader_email: Optional[str] = None,
    timeout: float = 8.0,
) -> dict:
    """把审核结果回传给 XHS 服务的小程序审核回调。

    缺少 XHS_API_BASE 或 STB_SERVICE_TOKEN 时抛错且不发请求，与 JS 版一致。
    """
    base = _api_base()
    if not base:
        raise RuntimeError("服务端未配置 XHS 服务地址（XHS_API_BASE）")
    token = _service_token()
    if not token:
        raise RuntimeError("服务端未配置 STB_SERVICE_TOKEN")

    payload = {
        "album_id": album_id,
        "image_id": image_id,
        "image_name": image_name,
        "status": status,
        "reason": reason,
        "uploader_email": uploader_email,
    }
    try:
        resp = httpx.post(
            f"{base}/api/wechat/mini/review-callback",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "X-STB-Service-Token": token,
            },
            timeout=timeout,
        )
    except httpx.TimeoutException:
        raise RuntimeError("XHS 审核回调超时")
    except httpx.HTTPError:
        raise RuntimeError("无法连接 XHS 服务")

    try:
        data = resp.json()
    except Exception:
        data = {}
    if not resp.is_success:
        detail = data.get("detail") if isinstance(data, dict) else None
        raise RuntimeError(detail or f"XHS 审核回调 HTTP {resp.status_code}")
    return data
