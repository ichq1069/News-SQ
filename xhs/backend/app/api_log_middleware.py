from __future__ import annotations

import json
import queue
import threading
import time
from typing import Callable
from urllib.parse import parse_qsl, urlencode

from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import ApiLog

_SKIP_PREFIX = ("/api/health", "/api/client-metrics", "/api/frontend-version", "/docs", "/openapi.json", "/redoc")

_MAX_ROWS = 200_000
_RETENTION_DAYS = 1
_MAX_BYTES = 100 * 1024 * 1024
_SENSITIVE_QUERY_KEYS = {
    "token",
    "sig",
    "signature",
    "challenge",
    "code",
    "key",
    "api_key",
    "apikey",
    "password",
    "secret",
    "access_token",
    "refresh_token",
    "auth",
    "session",
}


def _is_sensitive_query_key(name: str) -> bool:
    key = (name or "").strip().lower()
    if key in _SENSITIVE_QUERY_KEYS:
        return True
    if key.endswith(("_token", "_sig", "_signature", "_secret", "_key", "_password")):
        return True
    return "password" in key


def redact_query_string(raw: str) -> str:
    """Remove credential-like query values before persisting request logs."""
    text = str(raw or "")
    if not text:
        return ""
    try:
        pairs = parse_qsl(text, keep_blank_values=True)
    except Exception:
        return "<redacted>"
    redacted = [
        (key, "<redacted>" if _is_sensitive_query_key(key) else value)
        for key, value in pairs
    ]
    return urlencode(redacted, doseq=True)[:500]


def _estimate_row_bytes(row: ApiLog) -> int:
    meta = row.meta if isinstance(row.meta, dict) else {}
    try:
        meta_s = json.dumps(meta, ensure_ascii=False)
    except Exception:
        meta_s = str(meta)
    return (
        len(row.endpoint or "")
        + len(str(row.status or ""))
        + len(meta_s)
        + len(str(row.platform or ""))
        + 64
    )


def prune_api_logs(db) -> int:
    from datetime import timedelta

    deleted = 0
    try:
        cutoff = shanghai_now() - timedelta(days=_RETENTION_DAYS)
        res = db.query(ApiLog).filter(ApiLog.created_at < cutoff).delete(synchronize_session=False)
        deleted += int(res or 0)
        db.commit()
    except Exception as exc:
        logger.warning(f"api_logs age prune failed: {exc}")
        db.rollback()
    try:
        # 仅按行数上限删除最旧记录，避免每轮拉取大量 ORM 对象估算字节
        total = db.query(ApiLog).count()
        if total > _MAX_ROWS:
            overflow = total - _MAX_ROWS
            ids = [row[0] for row in db.query(ApiLog.id).order_by(ApiLog.id.asc()).limit(overflow).all()]
            if ids:
                res = db.query(ApiLog).filter(ApiLog.id.in_(ids)).delete(synchronize_session=False)
                deleted += int(res or 0)
                db.commit()
    except Exception as exc:
        logger.warning(f"api_logs size prune failed: {exc}")
        db.rollback()
    return deleted


def start_api_log_pruner(interval_seconds: int = 300):
    import threading

    stop = threading.Event()

    def _loop():
        while not stop.is_set():
            db = SessionLocal()
            try:
                prune_api_logs(db)
            except Exception as exc:
                logger.error(f"api_log pruner: {exc}")
            finally:
                db.close()
            stop.wait(interval_seconds)

    t = threading.Thread(target=_loop, name="api-log-pruner", daemon=True)
    t.start()
    return stop


_API_LOG_QUEUE: "queue.Queue[dict]" = queue.Queue(maxsize=4000)
_API_LOG_WRITER_LOCK = threading.Lock()
_API_LOG_WRITER: threading.Thread | None = None
_API_LOG_BATCH_SIZE = 100
_API_LOG_FLUSH_SECONDS = 0.5


def _write_api_log_batch(rows: list[dict]) -> None:
    if not rows:
        return
    db = SessionLocal()
    try:
        db.add_all([ApiLog(**row) for row in rows])
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.debug(f"api log batch write skipped: {exc}")
    finally:
        db.close()


def _api_log_writer_loop() -> None:
    while True:
        try:
            first = _API_LOG_QUEUE.get(timeout=1.0)
        except queue.Empty:
            continue
        batch = [first]
        deadline = time.monotonic() + _API_LOG_FLUSH_SECONDS
        while len(batch) < _API_LOG_BATCH_SIZE:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                batch.append(_API_LOG_QUEUE.get(timeout=remaining))
            except queue.Empty:
                break
        try:
            _write_api_log_batch(batch)
        finally:
            for _ in batch:
                _API_LOG_QUEUE.task_done()


def _ensure_api_log_writer() -> None:
    global _API_LOG_WRITER
    if _API_LOG_WRITER is not None and _API_LOG_WRITER.is_alive():
        return
    with _API_LOG_WRITER_LOCK:
        if _API_LOG_WRITER is not None and _API_LOG_WRITER.is_alive():
            return
        _API_LOG_WRITER = threading.Thread(target=_api_log_writer_loop, name="api-log-writer", daemon=True)
        _API_LOG_WRITER.start()


def enqueue_api_log(row: dict) -> bool:
    _ensure_api_log_writer()
    try:
        _API_LOG_QUEUE.put_nowait(row)
        return True
    except queue.Full:
        return False


def flush_api_logs(timeout: float = 3.0) -> bool:
    """测试或优雅关闭时等待队列中的日志写入完成。"""
    if _API_LOG_WRITER is None:
        return True
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if getattr(_API_LOG_QUEUE, "unfinished_tasks", 0) <= 0:
            return True
        time.sleep(0.05)
    return getattr(_API_LOG_QUEUE, "unfinished_tasks", 0) <= 0


class ApiLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        if not path.startswith("/api") or path.startswith(_SKIP_PREFIX):
            return await call_next(request)
        start = time.perf_counter()
        status_code = 500
        body_snip = ""
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception as exc:
            body_snip = str(exc)[:200]
            raise
        finally:
            duration_ms = int((time.perf_counter() - start) * 1000)
            now = shanghai_now()
            try:
                enqueue_api_log(
                    {
                        "user_id": None,
                        "platform": None,
                        "endpoint": f"{request.method} {path}",
                        "status": "success" if status_code < 400 else "error",
                        "meta": {
                            "status_code": status_code,
                            "duration_ms": duration_ms,
                            "query": redact_query_string(request.url.query or ""),
                            "ip": request.client.host if request.client else "",
                            "user_agent": (request.headers.get("user-agent") or "")[:300],
                            "error": body_snip,
                            "ts": now.isoformat(),
                        },
                        "created_at": now,
                    }
                )
            except Exception as exc:
                logger.debug(f"api log enqueue skipped: {exc}")
