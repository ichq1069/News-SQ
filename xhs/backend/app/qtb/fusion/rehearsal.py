"""切换演练（P4.1）。

把「Shadow → Primary → Rollback → Primary」全流程做成可重复执行的脚本化操作，
每一步都走 admin 层同一套模式切换与门禁逻辑，并记录每一步的状态与门禁结果。
既可在 staging 由人工逐步触发，也可在测试中一键回放验证流程闭环。

不直接改 Mongo 数据：整条链路只切换 ``qtb_mode_config`` 与写 ``qtb_cutover_log``，
失败任何一步都保留回滚开关（rollback 永远可执行）。
"""

from __future__ import annotations

from typing import Any, Callable, Optional

Step = Callable[..., Any]


def _result(step: str, ok: bool, detail: Any) -> dict[str, Any]:
    return {"step": step, "ok": ok, "detail": detail}


def _mode_of(response: Any) -> Optional[str]:
    try:
        return response.json().get("mode")
    except Exception:
        return None


def _status_of(response: Any) -> Optional[int]:
    return getattr(response, "status_code", None)


def run_rehearsal(
    client,
    headers: dict[str, str],
    *,
    log: Optional[Callable[[str], None]] = None,
) -> dict[str, Any]:
    """执行一次完整演练，返回每步结果与总体是否通过。

    Steps:
      1. 进入 shadow（POST /api/qtb/mode）
      2. 查看 shadow 指标确认可达（GET /api/qtb/shadow/stats）
      3. cutover → primary（门禁未过则本步为 409，视为预期可观测）
      4. rollback → legacy
      5. 再次 cutover → primary（确认可重复切换）
    """
    steps: list[dict[str, Any]] = []
    emit = log or (lambda _msg: None)

    r = client.post("/api/qtb/mode", json={"mode": "shadow", "note": "rehearsal:shadow"}, headers=headers)
    ok1 = _status_of(r) == 200 and _mode_of(r) == "shadow"
    steps.append(_result("enter_shadow", ok1, r.json() if _status_of(r) == 200 else _status_of(r)))
    emit(f"enter_shadow ok={ok1}")

    r = client.get("/api/qtb/shadow/stats", headers=headers)
    ok2 = _status_of(r) == 200 and "pass_gate" in (r.json() if _status_of(r) == 200 else {})
    steps.append(_result("read_shadow_stats", ok2, r.json() if _status_of(r) == 200 else _status_of(r)))
    emit(f"read_shadow_stats ok={ok2}")

    r = client.post("/api/qtb/cutover", headers=headers)
    cut1_status = _status_of(r)
    ok3 = cut1_status in (200, 409)
    steps.append(_result("cutover_primary", ok3, {"status": cut1_status,
                                                   "body": r.json() if cut1_status in (200, 409) else None}))
    emit(f"cutover_primary status={cut1_status}")

    r = client.post("/api/qtb/rollback", headers=headers)
    ok4 = _status_of(r) == 200 and _mode_of(r) == "legacy"
    steps.append(_result("rollback_legacy", ok4, r.json() if _status_of(r) == 200 else _status_of(r)))
    emit(f"rollback_legacy ok={ok4}")

    r = client.post("/api/qtb/cutover", headers=headers, params={"force": "true"})
    ok5 = _status_of(r) == 200 and _mode_of(r) == "primary"
    steps.append(_result("cutover_primary_again", ok5, r.json() if _status_of(r) == 200 else _status_of(r)))
    emit(f"cutover_primary_again ok={ok5}")

    return {"ok": all(s["ok"] for s in steps), "steps": steps}
