from __future__ import annotations

import threading
import time
import uuid
from copy import deepcopy
from typing import Any, Optional

from backend.app.core.time import shanghai_now


class TaskManager:
    """轻量内存后台任务管理器：记录任务状态与进度，供后台页面轮询。"""

    def __init__(self, *, ttl_seconds: float = 24 * 3600, max_tasks: int = 200) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._ttl = ttl_seconds
        self._max_tasks = max_tasks

    def _apply_locked(self, task: dict[str, Any], fields: dict[str, Any]) -> None:
        for key, value in fields.items():
            if key.startswith("_"):
                continue
            if key == "meta":
                if isinstance(value, dict):
                    task["meta"] = {**(task.get("meta") or {}), **value}
                continue
            if key in ("total", "processed", "success", "failed"):
                task[key] = max(0, int(value or 0))
            else:
                task[key] = value

    def _public(self, task: dict[str, Any]) -> dict[str, Any]:
        return {key: deepcopy(value) for key, value in task.items() if not key.startswith("_")}

    def _cleanup_locked(self, now_ts: float) -> None:
        while self._order and len(self._order) > self._max_tasks:
            task_id = self._order.pop(0)
            self._tasks.pop(task_id, None)
        for task_id in list(self._order):
            task = self._tasks.get(task_id) or {}
            finished_ts = float(task.get("_finished_ts") or 0)
            if task.get("state") in ("done", "failed") and finished_ts and now_ts - finished_ts > self._ttl:
                self._tasks.pop(task_id, None)
                try:
                    self._order.remove(task_id)
                except ValueError:
                    pass

    def create(
        self,
        *,
        kind: str,
        title: str,
        total: int = 0,
        meta: Optional[dict[str, Any]] = None,
        key: str = "",
    ) -> dict[str, Any]:
        now_iso = shanghai_now().isoformat()
        task_id = uuid.uuid4().hex[:16]
        task: dict[str, Any] = {
            "id": task_id,
            "kind": kind,
            "title": title,
            "state": "running",
            "total": max(0, int(total or 0)),
            "processed": 0,
            "success": 0,
            "failed": 0,
            "message": "",
            "error": "",
            "last_error": "",
            "meta": dict(meta or {}),
            "key": str(key or ""),
            "result": {},
            "created_at": now_iso,
            "started_at": now_iso,
            "finished_at": "",
            "updated_at": now_iso,
            "_finished_ts": 0.0,
        }
        with self._lock:
            self._cleanup_locked(time.time())
            self._tasks[task_id] = task
            self._order.append(task_id)
            return self._public(task)

    def update(self, task_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            self._apply_locked(task, fields)
            task["updated_at"] = shanghai_now().isoformat()
            return self._public(task)

    def increment(self, task_id: str, field: str, delta: int = 1, **extra: Any) -> Optional[dict[str, Any]]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            task[field] = max(0, int(task.get(field) or 0) + int(delta))
            self._apply_locked(task, extra)
            task["updated_at"] = shanghai_now().isoformat()
            return self._public(task)

    def finish(
        self,
        task_id: str,
        *,
        state: str = "done",
        message: str = "",
        error: str = "",
        **fields: Any,
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            self._apply_locked(task, fields)
            task["state"] = state
            if message:
                task["message"] = message
            task["error"] = error or ""
            task["finished_at"] = shanghai_now().isoformat()
            task["updated_at"] = task["finished_at"]
            task["_finished_ts"] = time.time()
            return self._public(task)

    def get(self, task_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            task = self._tasks.get(str(task_id or ""))
            return self._public(task) if task is not None else None

    def list(self, *, kinds: Optional[tuple[str, ...]] = None, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            tasks = [
                self._public(self._tasks[task_id])
                for task_id in reversed(self._order)
                if task_id in self._tasks
            ]
        if kinds:
            tasks = [task for task in tasks if task.get("kind") in kinds]
        tasks.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return tasks[: max(1, min(100, int(limit or 20)))]

    def find_running(self, *, kind: str, key: str = "") -> Optional[dict[str, Any]]:
        with self._lock:
            for task_id in reversed(self._order):
                task = self._tasks.get(task_id)
                if not task or task.get("state") != "running" or task.get("kind") != kind:
                    continue
                if key and str(task.get("key") or "") != str(key):
                    continue
                return self._public(task)
        return None


task_manager = TaskManager()
