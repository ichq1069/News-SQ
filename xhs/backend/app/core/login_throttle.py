from __future__ import annotations

import hashlib
import math
import threading
import time
from dataclasses import dataclass
from typing import Callable

from fastapi import HTTPException, Request, status

WINDOW_SECONDS = 300.0
MAX_IDENTITY_FAILURES = 8
MAX_IP_FAILURES = 120
MAX_TRACKED_KEYS = 5000


@dataclass(frozen=True)
class LoginThrottleDecision:
    allowed: bool
    retry_after: int = 0


class LoginThrottle:
    """内存滑动窗口登录限流器。

    只记录失败尝试的时间戳，不保存密码或令牌。键按 scope + 客户端 IP + 账号
    拆分，既能阻止单账号暴力尝试，也限制单 IP 的失败总量；成功登录只清掉
    当前 IP+账号桶，不会清掉 IP 失败总量。
    """

    def __init__(
        self,
        *,
        window_seconds: float = WINDOW_SECONDS,
        max_identity_failures: int = MAX_IDENTITY_FAILURES,
        max_ip_failures: int = MAX_IP_FAILURES,
        max_keys: int = MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.window_seconds = float(window_seconds)
        self.max_identity_failures = int(max_identity_failures)
        self.max_ip_failures = int(max_ip_failures)
        self.max_keys = int(max_keys)
        self._clock = clock
        self._lock = threading.Lock()
        self._events: dict[str, list[float]] = {}

    @staticmethod
    def _hash_key(*parts: str) -> str:
        raw = "|".join(parts).encode("utf-8", "replace")
        return hashlib.sha256(raw).hexdigest()[:32]

    def _identity_key(self, scope: str, ip: str, identity: str) -> str:
        return self._hash_key("identity", scope, ip, identity.strip().lower()[:128])

    def _ip_key(self, scope: str, ip: str) -> str:
        return self._hash_key("ip", scope, ip)

    def _prune_locked(self, key: str, now: float) -> list[float]:
        cutoff = now - self.window_seconds
        events = [ts for ts in self._events.get(key, []) if ts > cutoff]
        if events:
            self._events[key] = events
        else:
            self._events.pop(key, None)
        return events

    def _prune_stale_locked(self, now: float) -> None:
        if len(self._events) <= self.max_keys:
            return
        for key in list(self._events):
            self._prune_locked(key, now)
        while len(self._events) > self.max_keys:
            self._events.pop(next(iter(self._events)))

    @staticmethod
    def _retry_after(events: list[float], now: float, window: float) -> int:
        if not events:
            return 1
        return max(1, math.ceil(events[0] + window - now))

    def check(self, *, ip: str, identity: str, scope: str = "admin") -> LoginThrottleDecision:
        now = self._clock()
        with self._lock:
            self._prune_stale_locked(now)
            identity_events = self._prune_locked(self._identity_key(scope, ip, identity), now)
            ip_events = self._prune_locked(self._ip_key(scope, ip), now)
            if len(identity_events) >= self.max_identity_failures:
                return LoginThrottleDecision(
                    False, self._retry_after(identity_events, now, self.window_seconds)
                )
            if len(ip_events) >= self.max_ip_failures:
                return LoginThrottleDecision(
                    False, self._retry_after(ip_events, now, self.window_seconds)
                )
            return LoginThrottleDecision(True, 0)

    def record_failure(self, *, ip: str, identity: str, scope: str = "admin") -> None:
        now = self._clock()
        with self._lock:
            for key in (self._identity_key(scope, ip, identity), self._ip_key(scope, ip)):
                events = self._prune_locked(key, now)
                events.append(now)
                self._events[key] = events
            self._prune_stale_locked(now)

    def reset_identity(self, *, ip: str, identity: str, scope: str = "admin") -> None:
        with self._lock:
            self._events.pop(self._identity_key(scope, ip, identity), None)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


_login_throttle = LoginThrottle()


def client_ip_from_request(request: Request) -> str:
    """取客户端 IP。

    线上所有流量先经过 Nginx，Nginx 会把 X-Real-IP 覆盖为 $remote_addr；
    不直接信任客户端可伪造的 X-Forwarded-For。本地/测试环境回落到连接地址。
    """
    real_ip = (request.headers.get("x-real-ip") or "").strip()
    if real_ip:
        return real_ip[:64]
    host = getattr(getattr(request, "client", None), "host", "") or ""
    return str(host)[:64]


def ensure_login_allowed(request: Request, identity: str, *, scope: str) -> None:
    ip = client_ip_from_request(request)
    decision = _login_throttle.check(ip=ip, identity=identity, scope=scope)
    if not decision.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登录尝试过于频繁，请稍后再试",
            headers={"Retry-After": str(decision.retry_after)},
        )


def record_login_failure(request: Request, identity: str, *, scope: str) -> None:
    _login_throttle.record_failure(ip=client_ip_from_request(request), identity=identity, scope=scope)


def record_login_success(request: Request, identity: str, *, scope: str) -> None:
    _login_throttle.reset_identity(ip=client_ip_from_request(request), identity=identity, scope=scope)


def reset_login_throttle() -> None:
    _login_throttle.clear()
