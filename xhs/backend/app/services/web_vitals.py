from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from typing import Any, Deque, Optional

ALLOWED_METRICS = ("fcp", "lcp", "cls", "ttfb", "dcl", "load")
_METRIC_MAX = {"fcp": 120000.0, "lcp": 120000.0, "cls": 100.0, "ttfb": 60000.0, "dcl": 120000.0, "load": 180000.0}


def normalize_path(path: str) -> str:
    raw = str(path or "").strip().split("?", 1)[0].split("#", 1)[0][:160]
    if not raw.startswith("/"):
        raw = "/" + raw if raw else "/"
    parts = []
    for part in raw.split("/")[:10]:
        text = part.strip()
        if text.isdigit() or (len(text) >= 16 and all(ch in "0123456789abcdefABCDEF-" for ch in text)):
            text = ":id"
        parts.append(text)
    normalized = "/".join(parts) or "/"
    return normalized[:120]


class WebVitalsStore:
    """进程内真实用户性能样本聚合，按路由模板与指标维护有界窗口。"""

    def __init__(self, *, max_per_key: int = 400, max_keys: int = 200, window_seconds: float = 24 * 3600) -> None:
        self._max_per_key = max(10, int(max_per_key))
        self._max_keys = max(10, int(max_keys))
        self._window = max(60.0, float(window_seconds))
        self._lock = threading.Lock()
        self._samples: dict[tuple[str, str], Deque[tuple[float, float]]] = defaultdict(
            lambda: deque(maxlen=self._max_per_key)
        )
        self._rejected = 0

    def record(
        self,
        path: str,
        metric: str,
        value: float,
        *,
        rating: str = "",
        now: Optional[float] = None,
    ) -> bool:
        key_metric = str(metric or "").strip().lower()
        if key_metric not in ALLOWED_METRICS:
            return False
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(numeric) or numeric < 0:
            return False
        numeric = min(numeric, _METRIC_MAX.get(key_metric, 120000.0))
        route = normalize_path(path)
        moment = float(now) if now is not None else time.monotonic()
        key = (route, key_metric)
        with self._lock:
            if key not in self._samples and len(self._samples) >= self._max_keys:
                oldest_key = min(
                    self._samples,
                    key=lambda item: self._samples[item][-1][0] if self._samples[item] else 0.0,
                )
                self._samples.pop(oldest_key, None)
            bucket = self._samples[key]
            cutoff = moment - self._window
            while bucket and bucket[0][0] < cutoff:
                bucket.popleft()
            bucket.append((moment, numeric))
        return True

    def _prune_locked(self, cutoff: float) -> None:
        for key in list(self._samples):
            bucket = self._samples[key]
            while bucket and bucket[0][0] < cutoff:
                bucket.popleft()
            if not bucket:
                self._samples.pop(key, None)

    @staticmethod
    def _percentile(values: list[float], ratio: float) -> float:
        if not values:
            return 0.0
        index = min(len(values) - 1, max(0, int(round((len(values) - 1) * ratio))))
        return round(float(values[index]), 2)

    def snapshot(self, *, limit: int = 40, now: Optional[float] = None) -> dict[str, Any]:
        cutoff = (float(now) if now is not None else time.monotonic()) - self._window
        with self._lock:
            self._prune_locked(cutoff)
            rows: list[dict[str, Any]] = []
            total = 0
            for (route, metric), bucket in self._samples.items():
                values = sorted(value for _ts, value in bucket)
                if not values:
                    continue
                total += len(values)
                rows.append(
                    {
                        "path": route,
                        "metric": metric,
                        "count": len(values),
                        "p50": self._percentile(values, 0.50),
                        "p75": self._percentile(values, 0.75),
                        "p95": self._percentile(values, 0.95),
                        "latest": round(float(values[-1]), 2),
                    }
                )
            rows.sort(key=lambda item: (item["path"], item["metric"]))
            return {
                "total_samples": total,
                "tracked_keys": len(self._samples),
                "metrics": rows[: max(1, min(200, int(limit or 40)))],
            }

    def clear(self) -> None:
        with self._lock:
            self._samples.clear()


class SlidingWindowLimiter:
    def __init__(self, *, limit: int = 120, window_seconds: float = 60.0) -> None:
        self._limit = max(1, int(limit))
        self._window = max(1.0, float(window_seconds))
        self._lock = threading.Lock()
        self._hits: dict[str, Deque[float]] = {}

    def allow(self, key: str, *, now: Optional[float] = None) -> bool:
        moment = float(now) if now is not None else time.monotonic()
        cutoff = moment - self._window
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                return False
            bucket.append(moment)
            if len(self._hits) > 5000:
                for stale in [item for item, rows in self._hits.items() if not rows or rows[-1] < cutoff]:
                    self._hits.pop(stale, None)
            return True


store = WebVitalsStore()
limiter = SlidingWindowLimiter(limit=120, window_seconds=60.0)
