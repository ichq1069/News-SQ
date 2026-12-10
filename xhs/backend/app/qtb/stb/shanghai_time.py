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


def start_of_shanghai_week(dt: datetime) -> datetime:
    local = dt.astimezone(_TZ)
    # 周一为一周起点（isoweekday: 周一=1 ... 周日=7）
    monday = local - timedelta(days=local.isoweekday() - 1)
    start = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc)


def start_of_shanghai_month(dt: datetime) -> datetime:
    local = dt.astimezone(_TZ)
    start = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc)


def add_shanghai_days(day_key: str, amount: int = 0) -> str:
    base = datetime.strptime(str(day_key).strip(), "%Y-%m-%d")
    return (base + timedelta(days=int(amount))).strftime("%Y-%m-%d")


def format_shanghai(dt, options: dict | None = None) -> str:
    """近似 Intl.DateTimeFormat('zh-CN') 的展示格式。

    仅支持 numeric/2-digit 的年月日时分秒，用 '/' 分隔日期、':' 分隔时间，
    与前端 zh-CN 常见输出（2026/10/27 01:30）一致。
    """
    target = _coerce_dt(dt)
    if target is None:
        return ""
    options = options or {}
    local = target.astimezone(_TZ)
    date_part = []
    if options.get("year"):
        date_part.append(str(local.year))
    if options.get("month"):
        date_part.append(f"{local.month:02d}")
    if options.get("day"):
        date_part.append(f"{local.day:02d}")
    time_part = []
    if options.get("hour"):
        time_part.append(f"{local.hour:02d}")
    if options.get("minute"):
        time_part.append(f"{local.minute:02d}")
    if options.get("second"):
        time_part.append(f"{local.second:02d}")
    text = "/".join(date_part)
    if time_part:
        text = (text + " " + ":".join(time_part)).strip()
    return text


def _coerce_dt(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None
