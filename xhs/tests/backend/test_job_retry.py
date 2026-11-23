"""App job retry endpoints: x/ins retry-failed + quick-save job retry."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_quick_retry_endpoint_registered():
    mod = importlib.import_module("backend.app.api.quick_save")
    found = False
    for route in getattr(mod.router, "routes", []):
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", set())
        if path.endswith("/jobs/{job_id}/retry") and "POST" in methods:
            found = True
            break
    assert found, "POST /api/quick-save/jobs/{job_id}/retry not registered"


def test_x_and_ins_retry_failed_routes_registered():
    from backend.app.api.platforms.x import router as x_router
    from backend.app.api.platforms.ins import router as ins_router

    def has_retry(router) -> bool:
        for route in getattr(router.router, "routes", []):
            path = getattr(route, "path", "")
            methods = getattr(route, "methods", set())
            if path.endswith("/jobs/{job_id}/retry-failed") and "POST" in methods:
                return True
        return False

    assert has_retry(x_router)
    assert has_retry(ins_router)
