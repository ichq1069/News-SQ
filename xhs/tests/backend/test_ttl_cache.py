from __future__ import annotations

import pytest

from backend.app.core.ttl_cache import TTLCache


def test_ttl_cache_hits_and_expires():
    now = [100.0]
    cache = TTLCache(ttl_seconds=15.0, clock=lambda: now[0])
    calls = []

    def producer():
        calls.append(1)
        return {"count": len(calls)}

    assert cache.get_or_set("stats", producer) == {"count": 1}
    assert cache.get_or_set("stats", producer) == {"count": 1}
    assert len(calls) == 1

    now[0] = 114.9
    assert cache.get_or_set("stats", producer) == {"count": 1}
    now[0] = 115.1
    assert cache.get_or_set("stats", producer) == {"count": 2}
    assert len(calls) == 2
    cache.clear()
    assert cache.get_or_set("stats", producer) == {"count": 3}


def test_ttl_cache_returns_isolated_copies():
    cache = TTLCache(ttl_seconds=30.0)
    original = {"items": [{"count": 1}]}
    cache.set("k", original)
    fetched = cache.get("k")
    fetched["items"][0]["count"] = 99
    assert cache.get("k") == {"items": [{"count": 1}]}
