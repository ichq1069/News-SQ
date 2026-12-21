from __future__ import annotations

import copy
import threading
import time
from typing import Any, Callable, Optional

_MISS = object()


class TTLCache:
    """线程安全的轻量内存 TTL 缓存，用于高频只读运营统计接口。"""

    def __init__(
        self,
        *,
        ttl_seconds: float = 15.0,
        max_items: int = 128,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self._ttl = max(0.1, float(ttl_seconds))
        self._max_items = max(1, int(max_items))
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._items: dict[str, tuple[float, Any]] = {}

    def _prune_locked(self, now: float) -> None:
        expired = [key for key, (expires, _value) in self._items.items() if expires <= now]
        for key in expired:
            self._items.pop(key, None)
        while len(self._items) > self._max_items:
            oldest = min(self._items, key=lambda key: self._items[key][0])
            self._items.pop(oldest, None)

    def get(self, key: str) -> Any:
        now = self._clock()
        with self._lock:
            row = self._items.get(key)
            if row is None:
                return _MISS
            expires, value = row
            if expires <= now:
                self._items.pop(key, None)
                return _MISS
            return copy.deepcopy(value)

    def set(self, key: str, value: Any) -> None:
        now = self._clock()
        with self._lock:
            self._items[key] = (now + self._ttl, copy.deepcopy(value))
            self._prune_locked(now)

    def delete(self, key: str) -> None:
        with self._lock:
            self._items.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def get_or_set(self, key: str, producer: Callable[[], Any]) -> Any:
        cached = self.get(key)
        if cached is not _MISS:
            return cached
        produced = producer()
        self.set(key, produced)
        return copy.deepcopy(produced)
