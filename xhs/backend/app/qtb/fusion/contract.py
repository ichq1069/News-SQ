"""契约回归套件定义（P3.2）。

录制式回放：按用例的 method/path/期望状态码/关键字段，对 QTB 应用发起请求，
断言状态码与 JSON 顶层字段是否与 legacy 契约一致。用例覆盖相册、小程序展示、
App 端与 SQ 后台四类关键路径。

使用：把已挂载 QTB 路由、并按需注入 fake 集合的 TestClient 传入 ``run_contract``。
"""

from __future__ import annotations

from typing import Any, Optional

CONTRACT_CASES: list[dict[str, Any]] = [
    {
        "name": "album.public_list",
        "method": "POST",
        "path": "/api/public/albums",
        "kwargs": {"json": {"page": 1, "limit": 12}},
        "expect_status": 200,
        "require_keys": ["total", "albums"],
    },
    {
        "name": "album.user_albums",
        "method": "POST",
        "path": "/api/public/users/507f1f77bcf86cd799439011/albums",
        "kwargs": {"json": {"page": 1, "limit": 10}},
        "expect_status": 200,
        "require_keys": ["total", "albums"],
    },
    {
        "name": "mini.display_requires_url",
        "method": "GET",
        "path": "/api/images/display",
        "kwargs": {},
        "expect_status": 400,
        "require_keys": ["error"],
    },
    {
        "name": "app.parse_config",
        "method": "GET",
        "path": "/api/parse/config",
        "kwargs": {},
        "expect_status": 200,
        "require_keys": ["enabled", "maxVideoSizeMb"],
    },
    {
        "name": "admin.unified_stats_requires_auth",
        "method": "GET",
        "path": "/api/admin/unified/stats",
        "kwargs": {"params": {"days": 7}},
        "expect_status": 401,
        "require_keys": [],
    },
    {
        "name": "admin.parse_check_imported_requires_auth",
        "method": "POST",
        "path": "/api/parse/check-imported",
        "kwargs": {"json": {"urls": []}},
        "expect_status": 401,
        "require_keys": [],
    },
]


def run_contract(client, headers: Optional[dict[str, str]] = None) -> dict[str, Any]:
    """回放全部用例，返回 ``{ok, total, passed, failures}``。"""
    passed = 0
    failures: list[dict[str, Any]] = []
    for case in CONTRACT_CASES:
        try:
            response = client.request(
                case["method"],
                case["path"],
                headers=headers,
                **case.get("kwargs", {}),
            )
            status = response.status_code
            body = None
            try:
                body = response.json()
            except Exception:
                body = None
            problems: list[str] = []
            if status != case["expect_status"]:
                problems.append(f"status {status} != {case['expect_status']}")
            for key in case.get("require_keys", []):
                if not isinstance(body, dict) or key not in body:
                    problems.append(f"missing key {key}")
            if problems:
                failures.append({"name": case["name"], "problems": problems})
            else:
                passed += 1
        except Exception as exc:  # noqa: BLE001
            failures.append({"name": case["name"], "problems": [f"exception: {exc}"]})
    return {
        "ok": not failures,
        "total": len(CONTRACT_CASES),
        "passed": passed,
        "failures": failures,
    }
