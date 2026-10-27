from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def shanghai_now() -> datetime:
    return datetime.now(SHANGHAI_TZ).replace(tzinfo=None)


def shanghai_day_start(moment: Optional[datetime] = None) -> datetime:
    """返回给定时刻所在北京自然日的 00:00（naive datetime）。"""
    value = moment or shanghai_now()
    if value.tzinfo is not None:
        value = value.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return value.replace(hour=0, minute=0, second=0, microsecond=0)


def shanghai_range(days: int, *, now: Optional[datetime] = None) -> tuple[datetime, datetime]:
    """返回最近 days 个北京自然日的左闭右开区间（含今天）。"""
    if days < 1:
        raise ValueError("days must be >= 1")
    current = shanghai_day_start(now)
    start = current - timedelta(days=days - 1)
    end = current + timedelta(days=1)
    return start, end


def to_shanghai_iso(value: Optional[datetime]) -> Optional[str]:
    """把时间转成带 +08:00 偏移的 ISO 字符串；naive 时间按北京时间解释。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=SHANGHAI_TZ)
    else:
        value = value.astimezone(SHANGHAI_TZ)
    return value.isoformat()
