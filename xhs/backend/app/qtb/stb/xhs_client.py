"""移植 server/src/services/xhsClient.js —— 访问 XHS_ALL_IN_ONE 服务。

配置：XHS_API_BASE（服务地址）、XHS_SERVICE_TOKEN（服务账号 JWT，优先）
  或 XHS_SERVICE_USERNAME + XHS_SERVICE_PASSWORD（自动登录并缓存 Token，
  过期自动刷新一次）。前端不直连 XHS 服务。
"""

from __future__ import annotations

import os
import re
import threading
import time

import httpx

_lock = threading.Lock()
_cached_token: str | None = None
_token_expires_at: float = 0.0
_cached_account_id: int | None = None

_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
       "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1")

SHORT_DOMAINS = ("xhslink.cn", "xhslink.com")


def api_base() -> str:
    return (os.getenv("XHS_API_BASE") or "").strip().rstrip("/")


def xhs_configured() -> bool:
    if not api_base():
        return False
    if (os.getenv("XHS_SERVICE_TOKEN") or "").strip():
        return True
    return bool((os.getenv("XHS_SERVICE_USERNAME") or "").strip()
                and (os.getenv("XHS_SERVICE_PASSWORD") or "").strip())


def is_xhs_short_url(raw: str) -> bool:
    try:
        from urllib.parse import urlparse
        return (urlparse(raw).hostname or "").lower() in SHORT_DOMAINS
    except Exception:
        return False


def _login() -> str:
    global _cached_token, _token_expires_at

    base = api_base()
    username = (os.getenv("XHS_SERVICE_USERNAME") or "").strip()
    password = (os.getenv("XHS_SERVICE_PASSWORD") or "").strip()
    if not username or not password:
        raise RuntimeError("XHS 服务未配置账号密码（XHS_SERVICE_USERNAME/PASSWORD）")
    try:
        resp = httpx.post(f"{base}/api/auth/login",
                          json={"username": username, "password": password}, timeout=10)
    except Exception:
        raise RuntimeError("无法连接 XHS 服务")
    try:
        data = resp.json()
    except Exception:
        data = {}
    if resp.status_code != 200:
        raise RuntimeError(str(data.get("detail")) if data.get("detail") else f"XHS 登录失败 HTTP {resp.status_code}")
    token = data.get("access_token") or data.get("token") or ""
    if not token:
        raise RuntimeError("XHS 登录响应缺少 access_token")
    _cached_token = token
    _token_expires_at = time.time() + 50 * 60
    return token


def _auth_token() -> str:
    global _cached_token, _token_expires_at

    service_token = (os.getenv("XHS_SERVICE_TOKEN") or "").strip()
    if service_token:
        return service_token
    with _lock:
        if _cached_token and time.time() < _token_expires_at:
            return _cached_token
        return _login()


def xhs_fetch(path_and_query: str, *, method: str = "POST", body=None,
              timeout: float = 15, retried: bool = False):
    base = api_base()
    if not base:
        raise RuntimeError("服务端未配置 XHS 服务地址（XHS_API_BASE）")
    token = _auth_token()
    try:
        resp = httpx.request(method, f"{base}{path_and_query}",
                             json=body,
                             headers={"Content-Type": "application/json",
                                      "Authorization": f"Bearer {token}"},
                             timeout=timeout)
    except httpx.TimeoutException:
        raise RuntimeError("XHS 服务请求超时")
    except Exception:
        raise RuntimeError("无法连接 XHS 服务")
    if resp.status_code == 401 and not retried:
        global _cached_token, _token_expires_at
        with _lock:
            _cached_token = None
        _token_expires_at = 0.0
        return xhs_fetch(path_and_query, method=method, body=body, timeout=timeout, retried=True)
    try:
        data = resp.json()
    except Exception:
        data = {}
    if resp.status_code >= 400:
        detail = data.get("detail")
        if isinstance(detail, list):
            detail = "; ".join(str(d.get("msg") or d) for d in detail if isinstance(d, dict))
        raise RuntimeError(str(detail) if detail else f"XHS 服务返回 HTTP {resp.status_code}")
    return data


def get_xhs_account_id() -> int:
    global _cached_account_id

    env_id = 0
    try:
        env_id = int(os.getenv("XHS_ACCOUNT_ID") or 0)
    except ValueError:
        env_id = 0
    if env_id > 0:
        return env_id
    if _cached_account_id:
        return _cached_account_id
    data = xhs_fetch("/api/accounts", method="GET")
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        items = []
    first = next((a for a in items if isinstance(a, dict) and a.get("id")), None)
    if not first:
        raise RuntimeError("XHS 服务无可用平台账号，请先在 XHS 服务端绑定小红书账号")
    _cached_account_id = int(first["id"])
    return _cached_account_id


def trigger_push(*, account_id: int, url: str, stb_base_url: str, stb_push_secret: str,
                 album_name: str = "", incremental: bool = False) -> dict:
    return xhs_fetch("/api/xhs/crawl/push",
                     body={"account_id": account_id, "url": url,
                           "stb_base_url": stb_base_url,
                           "stb_push_secret": stb_push_secret,
                           "album_name": album_name, "incremental": incremental},
                     timeout=120)


def resolve_note(account_id: int, url: str) -> dict:
    real_url = _expand_if_needed(url)
    return xhs_fetch("/api/xhs/pc/notes/detail",
                     body={"account_id": account_id, "url": real_url}, timeout=20)


def resolve_user_page(account_id: int, user_url: str, cursor: str = "") -> dict:
    real_url = _expand_if_needed(user_url)
    return xhs_fetch("/api/xhs/crawl/user-notes-page",
                     body={"account_id": account_id, "user_url": real_url, "cursor": cursor},
                     timeout=30)


def _expand_if_needed(url: str) -> str:
    if not is_xhs_short_url(url):
        return url
    try:
        resp = httpx.head(url, follow_redirects=True, headers={"User-Agent": _UA}, timeout=10)
        final_url = str(resp.url) if resp.url else ""
        if final_url and final_url != url and re.search(r"xiaohongshu\.com", final_url, re.I):
            return final_url
    except Exception:
        pass
    return url
