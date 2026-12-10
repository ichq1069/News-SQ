"""影子记录写入与差异聚合（P2.3）。

影子模式：业务照常走 legacy 或等价进程内实现，同时把「期望结果 vs 实际结果」
写入 ``fusion_shadow_logs``。无论记录过程是否出错，都不阻断 legacy 业务。
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.qtb.models import FusionShadowLog

logger = logging.getLogger(__name__)


def _normalize(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): _normalize(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    if isinstance(value, set):
        return sorted(_normalize(v) for v in value)
    return str(value)


def diff_equal(expected: Any, actual: Any) -> bool:
    """结构化比较：把结果归一化后逐字段比较（dict 忽略键顺序）。"""
    return _normalize(expected) == _normalize(actual)


def record(
    *,
    kind: str,
    object_key: str,
    expected: Any,
    actual: Any,
    db: Optional[Session] = None,
    raise_on_error: bool = False,
) -> bool:
    """写入一条影子记录并返回是否一致。

    默认吞掉写入异常（切换前影子异常不得影响主流程）；测试或显式需要时
    传 ``raise_on_error=True`` 让错误冒泡。
    """
    ok = diff_equal(expected, actual)
    own = False
    session = db
    try:
        if session is None:
            session = SessionLocal()
            own = True
        session.add(
            FusionShadowLog(
                kind=str(kind)[:64],
                object_key=str(object_key)[:256],
                expected=_jsonable(expected),
                actual=_jsonable(actual),
                ok=1 if ok else 0,
                created_at=shanghai_now(),
            )
        )
        if own:
            session.commit()
    except Exception as exc:  # noqa: BLE001
        if own and session is not None:
            session.rollback()
        logger.warning("shadow record failed (%s/%s): %s", kind, object_key, exc)
        if raise_on_error:
            raise
    finally:
        if own and session is not None:
            session.close()
    return ok


def _jsonable(value: Any) -> Any:
    """仅保留可 JSON 序列化的结构，其余降级为字符串，避免落库报错。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    return str(value)


def stats(db: Session) -> dict[str, int]:
    total = db.scalar(select(func.count()).select_from(FusionShadowLog)) or 0
    ok = db.scalar(
        select(func.count()).select_from(FusionShadowLog).where(FusionShadowLog.ok == 1)
    ) or 0
    return {"total": int(total), "ok": int(ok), "mismatch": int(total - ok)}


def zero_mismatch(db: Session) -> bool:
    """差异率为 0（空表或无 mismatch）才允许 cutover。"""
    return stats(db)["mismatch"] == 0


def observe_if_shadow(kind: str, object_key: str, expected: Any, actual: Any) -> Optional[bool]:
    """仅当运行模式为 shadow 时记录一条差异；任何异常都吞掉，不阻断 legacy。

    返回是否一致；未处于 shadow 模式返回 ``None``。
    """
    session = None
    try:
        from backend.app.qtb.fusion import state

        session = SessionLocal()
        if not state.is_shadow(session):
            return None
        ok = record(kind=kind, object_key=object_key, expected=expected, actual=actual, db=session)
        session.commit()
        return ok
    except Exception as exc:  # noqa: BLE001
        if session is not None:
            session.rollback()
        logger.warning("shadow observe failed (%s/%s): %s", kind, object_key, exc)
        return None
    finally:
        if session is not None:
            session.close()
