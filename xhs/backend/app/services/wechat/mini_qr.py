from __future__ import annotations

import threading
import time
from typing import Any

import httpx

from backend.app.services.wechat.errors import WechatError, raise_for_payload
from backend.app.services.wechat.mini_client import API_BASE, get_access_token

CACHE_TTL = 3600 * 12
_TOKEN_CODES = (40001, 42001)
_CACHE: dict[str, tuple[bytes, float]] = {}
_LOCK = threading.Lock()


def _request_code(scene: str, page: str, width: int, token: str) -> bytes:
    body: dict[str, Any] = {
        "scene": scene[:32],
        "width": width,
        "check_path": False,
        "is_hyaline": False,
    }
    if page:
        body["page"] = page
    try:
        response = httpx.post(
            f"{API_BASE}/wxa/getwxacodeunlimit",
            params={"access_token": token},
            json=body,
            timeout=30,
        )
    except Exception as exc:
        raise WechatError(-1, f"小程序码请求失败: {exc}", retryable=True) from exc

    content_type = response.headers.get("content-type", "")
    if "json" in content_type:
        payload = response.json()
        raise_for_payload(payload)
        raise WechatError(-1, "微信未返回小程序码")

    data = response.content or b""
    if not data:
        raise WechatError(-1, "小程序码为空")
    return data


def brand_code(scene: str = "home", page: str = "", width: int = 430) -> bytes:
    clean_scene = (scene or "home").strip()[:32] or "home"
    clean_page = (page or "").strip()
    clean_width = max(280, min(1280, int(width or 430)))
    key = f"{clean_scene}|{clean_page}|{clean_width}"

    now = time.time()
    with _LOCK:
        cached = _CACHE.get(key)
        if cached and cached[1] > now:
            return cached[0]

    def _fetch(page: str) -> bytes:
        try:
            return _request_code(clean_scene, page, clean_width, get_access_token())
        except WechatError as exc:
            if exc.code not in _TOKEN_CODES:
                raise
            return _request_code(clean_scene, page, clean_width, get_access_token(force=True))

    try:
        data = _fetch(clean_page)
    except WechatError:
        if not clean_page:
            raise
        # 指定页面在小程序未发布时会被微信拒绝，回退到默认页面
        data = _fetch("")

    with _LOCK:
        if len(_CACHE) > 32:
            _CACHE.clear()
        _CACHE[key] = (data, now + CACHE_TTL)
    return data
