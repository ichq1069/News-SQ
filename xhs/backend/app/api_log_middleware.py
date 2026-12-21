from __future__ import annotations

import json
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

_SKIP_PREFIX = ("/api/health", "/api/client-metrics", "/docs", "/openapi.json", "/redoc")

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
        # size prune by estimated bytes
        rows = db.query(ApiLog).order_by(ApiLog.id.asc()).limit(50_000).all()
        total = sum(_estimate_row_bytes(r) for r in rows)
        if total > _MAX_BYTES:
            for r in rows:
                if total <= _MAX_BYTES:
                    break
                total -= _estimate_row_bytes(r)
                db.delete(r)
                deleted += 1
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
            try:
                db = SessionLocal()
                try:
                    db.add(
                        ApiLog(
                            user_id=None,
                            platform=None,
                            endpoint=f"{request.method} {path}",
                            status="success" if status_code < 400 else "error",
                            meta={
                                "status_code": status_code,
                                "duration_ms": duration_ms,
                                "query": redact_query_string(request.url.query or ""),
                                "ip": request.client.host if request.client else "",
                                "user_agent": (request.headers.get("user-agent") or "")[:300],
                                "error": body_snip,
                                "ts": shanghai_now().isoformat(),
                            },
                            created_at=shanghai_now(),
                        )
                    )
                    db.commit()
                finally:
                    db.close()
            except Exception as exc:
                logger.debug(f"api log write skipped: {exc}")
