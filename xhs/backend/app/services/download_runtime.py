from __future__ import annotations

import threading
from datetime import datetime

from backend.app.core.time import shanghai_now

_lock = threading.Lock()
_active: dict[int, datetime] = {}


def mark_active(job_id: int) -> None:
    with _lock:
        _active[job_id] = shanghai_now()


def heartbeat(job_id: int) -> None:
    with _lock:
        if job_id in _active:
            _active[job_id] = shanghai_now()


def clear_active(job_id: int) -> None:
    with _lock:
        _active.pop(job_id, None)


def active_since(job_id: int) -> datetime | None:
    with _lock:
        return _active.get(job_id)
