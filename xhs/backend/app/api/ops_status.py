from __future__ import annotations

import os
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.core.time import shanghai_now
from backend.app.models import User
from backend.app.services import web_vitals
from backend.app.services.background_tasks import task_manager
from backend.app.services.wechat import broken_images

router = APIRouter(prefix="/ops", tags=["ops"])
_STARTED_AT = time.time()


def _rss_mb() -> Optional[float]:
    try:
        with open("/proc/self/statm", "r", encoding="utf-8") as handle:
            pages = int(handle.read().split()[1])
        return round(pages * os.sysconf("SC_PAGE_SIZE") / 1024 / 1024, 1)
    except Exception:  # noqa: BLE001
        return None


@router.get("/status")
def ops_status(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """管理员运维概览：数据库连通性、后台任务、失效图片扫描与运行环境开关。"""
    settings = get_settings()
    started = time.perf_counter()
    db_ok = True
    db_error = ""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        db_ok = False
        db_error = str(exc)[:200]
    db_latency_ms = round((time.perf_counter() - started) * 1000, 1)

    bind = db.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    broken = broken_images.latest_scan()
    recent_tasks = task_manager.list(kinds=broken_images.TASK_KINDS, limit=100)
    running_tasks = [task for task in recent_tasks if task.get("state") == "running"]
    failed_tasks = [task for task in recent_tasks if task.get("state") == "failed"][:5]

    return {
        "status": "ok" if db_ok else "degraded",
        "service": "sq-hub",
        "time": shanghai_now().isoformat(),
        "uptime_seconds": int(time.time() - _STARTED_AT),
        "process": {"pid": os.getpid(), "rss_mb": _rss_mb()},
        "database": {
            "ok": db_ok,
            "dialect": dialect_name,
            "latency_ms": db_latency_ms,
            "error": db_error,
        },
        "features": {
            "scheduler_enabled": bool(settings.scheduler_enabled),
            "public_registration_enabled": bool(settings.public_registration_enabled),
            "enable_api_docs": bool(settings.enable_api_docs),
        },
        "tasks": {
            "running": [
                {
                    "id": task.get("id"),
                    "kind": task.get("kind"),
                    "title": task.get("title"),
                    "processed": task.get("processed"),
                    "total": task.get("total"),
                }
                for task in running_tasks[:10]
            ],
            "failed_recent": [
                {
                    "id": task.get("id"),
                    "kind": task.get("kind"),
                    "title": task.get("title"),
                    "error": task.get("error") or task.get("last_error") or "",
                }
                for task in failed_tasks
            ],
        },
        "broken_image_scan": {
            "finished_at": broken.get("finished_at") or "",
            "total": int(broken.get("total") or 0),
            "albums": len(broken.get("items") or []),
            "scanned_bindings": int(broken.get("scanned_bindings") or 0),
            "failed_bindings": int(broken.get("failed_bindings") or 0),
        },
        "web_vitals": web_vitals.store.snapshot(limit=20),
    }
