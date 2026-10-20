from __future__ import annotations

import hashlib
import os
import random
import re
import threading
import time
from contextlib import contextmanager

DEFAULT_INTERVALS = {
    "ins": 6.0,
    "x": 4.0,
    "weibo": 4.0,
    "xhs": 3.0,
}
MAX_BACKOFF_SECONDS = 300.0
DEFAULT_MAX_BATCH_ITEMS = 50
DEFAULT_MAX_LIST_PAGES = 20

_RATE_LIMIT_RE = re.compile(
    r"\b429\b|rate[_ ]limit|too many requests|限流|请求过于频繁|操作过于频繁|访问频繁|请稍后再试",
    re.IGNORECASE,
)
_BLOCK_RE = re.compile(
    r"\b(?:401|403)\b|checkpoint|captcha|人机校验|风控|spider|suspended|账号受限|登录已过期|cookie 已失效|cookie 缺少",
    re.IGNORECASE,
)

_last_call: dict[str, float] = {}
_lock = threading.Lock()
_platform_locks = {name: threading.Lock() for name in DEFAULT_INTERVALS}


def _disabled() -> bool:
    return os.environ.get("CRAWL_GUARD_DISABLED", "").strip() in ("1", "true", "yes")


def interval_for(platform: str) -> float:
    env_key = f"CRAWL_MIN_INTERVAL_{platform.upper()}"
    raw = os.environ.get(env_key, "").strip()
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return DEFAULT_INTERVALS.get(platform, 3.0)


def max_batch_items() -> int:
    raw = os.environ.get("CRAWL_MAX_BATCH_ITEMS", "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return DEFAULT_MAX_BATCH_ITEMS


def max_list_pages() -> int:
    raw = os.environ.get("CRAWL_MAX_LIST_PAGES", "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return DEFAULT_MAX_LIST_PAGES


def account_key(platform: str, account: str | int | None = None) -> str:
    if account is None or str(account) == "":
        return platform
    return f"{platform}:{account}"


def key_for_cookie(platform: str, cookie: str) -> str:
    digest = hashlib.sha1((cookie or "").encode("utf-8")).hexdigest()[:12]
    return account_key(platform, digest)


def pace(platform: str, key: str | None = None) -> None:
    """Block until the per-key minimum interval has elapsed."""
    if _disabled():
        return
    wait_seconds = interval_for(platform)
    slot = key or platform
    with _lock:
        now = time.monotonic()
        last = _last_call.get(slot, 0.0)
        target = last + wait_seconds
        delay = target - now
        if delay > 0:
            time.sleep(delay)
            now = time.monotonic()
        _last_call[slot] = now


@contextmanager
def serialize(platform: str):
    """Serialize background crawl jobs for a platform."""
    if _disabled():
        yield
        return
    lock = _platform_locks.setdefault(platform, threading.Lock())
    lock.acquire()
    try:
        yield
    finally:
        lock.release()


def is_rate_limited(value: object) -> bool:
    return bool(_RATE_LIMIT_RE.search(str(value)))


def is_blocked(value: object) -> bool:
    return bool(_BLOCK_RE.search(str(value)))


def backoff_seconds(attempt: int) -> float:
    base = min(30.0 * (2 ** max(0, attempt)), MAX_BACKOFF_SECONDS)
    return base + random.uniform(0, 3)


def backoff_sleep(attempt: int) -> None:
    if _disabled():
        return
    time.sleep(backoff_seconds(attempt))
