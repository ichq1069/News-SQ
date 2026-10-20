from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

from loguru import logger

from backend.app.core.time import shanghai_now

_lock = threading.Lock()
_history: deque[dict[str, Any]] = deque(maxlen=50)
_cache: dict[str, Any] | None = None
_cache_at = 0.0
_CACHE_SECONDS = 60

_IP_URLS = ("https://api.ipify.org?format=json", "https://ifconfig.me/ip")
_IG_PROBE = "https://i.instagram.com/api/v1/users/web_profile_info/?username=instagram"
_UA = (
    "Instagram 275.0.0.27.98 Android (33/13; 420dpi; 1080x2400; samsung; SM-G991B; o1s; exynos2100; en_US; 458229237)"
)


def mask_proxy(proxy: str) -> str:
    value = (proxy or "").strip()
    if not value or "@" not in value:
        return value
    head, _, tail = value.rpartition("@")
    scheme = ""
    if "://" in head:
        scheme, _, _ = head.partition("://")
        scheme += "://"
    return f"{scheme}***:***@{tail}"


def _proxies(proxy: str) -> dict[str, str] | None:
    value = (proxy or "").strip()
    return {"http": value, "https": value} if value else None


def _fetch_ip(proxy: str) -> dict[str, Any]:
    import requests

    last = ""
    for url in _IP_URLS:
        try:
            resp = requests.get(
                url,
                timeout=(5, 8),
                proxies=_proxies(proxy),
                headers={"User-Agent": "Mozilla/5.0"},
            )
            resp.raise_for_status()
            text = resp.text.strip()
            if text.startswith("{"):
                import json

                text = str(json.loads(text).get("ip") or "")
            if text:
                return {"ip": text[:64], "error": ""}
        except Exception as exc:
            last = str(exc)[:200]
            continue
    return {"ip": "", "error": last}


def _probe_instagram(proxy: str) -> dict[str, Any]:
    import requests

    try:
        resp = requests.get(
            _IG_PROBE,
            timeout=(6, 10),
            proxies=_proxies(proxy),
            headers={"User-Agent": _UA, "Accept": "*/*"},
        )
        text = (resp.text or "")[:2000]
        lowered = text.lower()
        if resp.status_code == 429 or any(
            key in lowered
            for key in ("wait a few minutes", "rate limit", "too many requests", "spam")
        ):
            state = "throttled"
            detail = "Instagram 返回限流信号"
        elif resp.status_code in (401, 403) and "require_login" in lowered:
            state = "ok"
            detail = "接口可达（未登录探测，返回 require_login 属正常）"
        elif resp.status_code < 500:
            state = "ok"
            detail = f"接口可达（HTTP {resp.status_code}）"
        else:
            state = "blocked"
            detail = f"Instagram 服务异常（HTTP {resp.status_code}）"
        return {"state": state, "status": resp.status_code, "detail": detail}
    except Exception as exc:
        return {"state": "blocked", "status": 0, "detail": str(exc)[:300]}


def check(proxy: str, force: bool = False) -> dict[str, Any]:
    global _cache, _cache_at
    value = (proxy or "").strip()
    now = time.monotonic()
    with _lock:
        if not force and _cache is not None and now - _cache_at < _CACHE_SECONDS:
            return _cache

    direct = _fetch_ip("")
    proxied = _fetch_ip(value) if value else {"ip": "", "error": ""}
    instagram = _probe_instagram(value)

    with _lock:
        previous = _history[-1] if _history else None
        entry = {
            "checked_at": shanghai_now().isoformat(timespec="seconds"),
            "direct_ip": direct["ip"],
            "proxy_ip": proxied["ip"],
            "instagram_state": instagram["state"],
        }
        if (
            previous is None
            or previous["direct_ip"] != entry["direct_ip"]
            or previous["proxy_ip"] != entry["proxy_ip"]
        ):
            _history.append(entry)
        direct_changed = bool(previous and direct["ip"] and previous["direct_ip"] != direct["ip"])
        proxy_changed = bool(
            previous
            and proxied["ip"]
            and previous["proxy_ip"]
            and previous["proxy_ip"] != proxied["ip"]
        )
        payload = {
            "checked_at": entry["checked_at"],
            "proxy": mask_proxy(value),
            "proxy_configured": bool(value),
            "direct": direct,
            "proxied": proxied,
            "instagram": instagram,
            "direct_changed": direct_changed,
            "proxy_changed": proxy_changed,
            "history": list(_history)[-20:],
        }
        _cache = payload
        _cache_at = now
        logger.info(
            "egress check: direct={} proxy={} ig={}",
            direct["ip"] or direct["error"],
            proxied["ip"] or proxied["error"],
            instagram["state"],
        )
    return payload
