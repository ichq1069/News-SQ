from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.app.qtb.stb.shanghai_time import (
    SHANGHAI_TZ,
    add_shanghai_days,
    format_shanghai,
    shanghai_day_key,
    shanghai_day_range,
    start_of_shanghai_day,
    start_of_shanghai_month,
    start_of_shanghai_week,
)


def _dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def test_shanghai_tz_is_asia_shanghai():
    assert SHANGHAI_TZ == "Asia/Shanghai"


def test_shanghai_day_key_uses_beijing_day():
    assert shanghai_day_key(_dt("2026-10-26T15:59:59Z")) == "2026-10-26"
    assert shanghai_day_key(_dt("2026-10-26T16:00:00Z")) == "2026-10-27"
    assert shanghai_day_key(_dt("2026-10-26T16:00:01Z")) == "2026-10-27"


def test_start_of_shanghai_day_is_midnight_utc_boundary():
    assert _iso(start_of_shanghai_day(_dt("2026-10-27T05:30:00Z"))) == "2026-10-26T16:00:00Z"
    assert _iso(start_of_shanghai_day(_dt("2026-10-26T15:59:59Z"))) == "2026-10-25T16:00:00Z"


def test_start_of_shanghai_day_crosses_month_and_year():
    assert _iso(start_of_shanghai_day(_dt("2026-11-01T00:00:00Z"))) == "2026-10-31T16:00:00Z"
    assert _iso(start_of_shanghai_day(_dt("2027-01-01T03:00:00Z"))) == "2026-12-31T16:00:00Z"


def test_start_of_shanghai_week_starts_monday():
    assert _iso(start_of_shanghai_week(_dt("2026-10-27T03:00:00Z"))) == "2026-10-25T16:00:00Z"
    assert _iso(start_of_shanghai_week(_dt("2026-11-01T03:00:00Z"))) == "2026-10-25T16:00:00Z"


def test_start_of_shanghai_month_first_day():
    assert _iso(start_of_shanghai_month(_dt("2026-11-15T03:00:00Z"))) == "2026-10-31T16:00:00Z"
    assert _iso(start_of_shanghai_month(_dt("2026-01-01T00:00:00Z"))) == "2025-12-31T16:00:00Z"


def test_add_shanghai_days_cross_bounds_and_negative():
    assert add_shanghai_days("2026-12-31", 1) == "2027-01-01"
    assert add_shanghai_days("2026-03-01", -1) == "2026-02-28"
    assert add_shanghai_days("2026-10-27", 0) == "2026-10-27"


def test_shanghai_day_range_half_open_and_zero_filled():
    end = _dt("2026-10-27T03:00:00Z")
    rng = shanghai_day_range(7, end)
    assert rng["days"] == 7
    assert len(rng["keys"]) == 7
    assert rng["keys"][0] == "2026-10-21"
    assert rng["keys"][-1] == "2026-10-27"
    assert _iso(rng["start"]) == "2026-10-20T16:00:00Z"
    assert rng["end"].timestamp() == end.timestamp()
    assert rng["start"] < rng["end"]


def test_functions_do_not_mutate_input():
    value = _dt("2026-10-27T05:30:00Z")
    before = value.timestamp()
    shanghai_day_key(value)
    start_of_shanghai_day(value)
    start_of_shanghai_week(value)
    start_of_shanghai_month(value)
    shanghai_day_range(7, value)
    assert value.timestamp() == before


def test_format_shanghai_renders_beijing_time():
    assert (
        format_shanghai(
            _dt("2026-10-26T17:30:00Z"),
            {
                "year": "numeric",
                "month": "2-digit",
                "day": "2-digit",
                "hour": "2-digit",
                "minute": "2-digit",
            },
        )
        == "2026/10/27 01:30"
    )
    assert format_shanghai("not-a-date") == ""


def test_day_range_rejects_non_positive():
    with pytest.raises(ValueError):
        shanghai_day_range(0)
