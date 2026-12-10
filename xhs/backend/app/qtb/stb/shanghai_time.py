"""移植 server/src/utils/shanghaiTime.js 的核心子集（统一统计接口所需）。

用标准库 zoneinfo 实现，避免第三方依赖。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

SHANGHAI_TZ = "Asia/Shanghai"

try:
    from zoneinfo import ZoneInfo

    _TZ = ZoneInfo(SHANGHAI_TZ)
except Exception:  # pragma: no cover
    _TZ = timezone(timedelta(hours=8))


def shanghai_day_key(dt: datetime) -> str:
    return dt.astimezone(_TZ).strftime("%Y-%m-%d")


def start_of_shanghai_day(dt: datetime) -> datetime:
    local = dt.astimezone(_TZ)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc)


def shanghai_day_range(days: int, end: datetime | None = None) -> dict:
    if not isinstance(days, int) or days <= 0:
        raise ValueError("days 必须是正整数")
    end = end or datetime.now(timezone.utc)
    end_key = shanghai_day_key(end)
    base = datetime.strptime(end_key, "%Y-%m-%d")
    keys: List[str] = []
    for i in range(days - 1, -1, -1):
        keys.append((base - timedelta(days=i)).strftime("%Y-%m-%d"))
    first = datetime.strptime(keys[0], "%Y-%m-%d").replace(tzinfo=_TZ)
    start = first.astimezone(timezone.utc)
    return {"start": start, "end": end, "days": days, "keys": keys}


def day_key_of(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return shanghai_day_key(dt)
