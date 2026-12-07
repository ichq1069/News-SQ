from __future__ import annotations

import re
from threading import Lock

# 认证失效类错误特征：命中才允许直接判定 Cookie 过期。
# 限流/风控特征：命中时禁止判定 Cookie 过期，避免机房 IP 被限流误杀账号。
_THROTTLE_RE = re.compile(
    r"spam|限流|操作频繁|rate\s*limit|too many requests|wait a few minutes|429",
    re.IGNORECASE,
)

_AUTH_ERROR_RE = re.compile(
    r"401|unauthorized|forbidden|invalid.*cookie|cookie.*invalid|login|登录|未登录|签名|a1.*empty|expired",
    re.IGNORECASE,
)

# 连续瞬时失败达到该次数才判过期（scheduler 每 2h 一次，3 次 ≈ 6 小时观察窗）。
CONSECUTIVE_FAIL_THRESHOLD = 3

_lock = Lock()
_consecutive_fails: dict[int, int] = {}


def is_auth_failure(exc: BaseException) -> bool:
    """仅当异常信息明确指向认证失效时返回 True；网络/风控/接口抖动返回 False。"""
    text = str(exc)
    if _THROTTLE_RE.search(text):
        return False
    return bool(_AUTH_ERROR_RE.search(text))


def register_transient_failure(account_id: int) -> int:
    with _lock:
        count = _consecutive_fails.get(account_id, 0) + 1
        _consecutive_fails[account_id] = count
        return count


def reset_failures(account_id: int) -> None:
    with _lock:
        _consecutive_fails.pop(account_id, None)
