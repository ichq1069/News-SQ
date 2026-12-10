from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User
from backend.app.qtb.models import QTB_MODES, FusionShadowLog, QtbCutoverLog, QtbModeConfig
from backend.app.qtb.schemas import (
    CutoverLogOut,
    HealthOut,
    ModeOut,
    ModeUpdate,
    ShadowDiffsOut,
    ShadowStatsOut,
)

router = APIRouter(prefix="/qtb", tags=["qtb"])


def get_qtb_mode(db: Session) -> QtbModeConfig:
    row = db.get(QtbModeConfig, 1)
    if row is None:
        row = QtbModeConfig(id=1, mode="legacy")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)) -> HealthOut:
    row = get_qtb_mode(db)
    return HealthOut(status="ok", mode=row.mode)


@router.get("/mode", response_model=ModeOut)
def read_mode(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> ModeOut:
    row = get_qtb_mode(db)
    return ModeOut(
        mode=row.mode,
        updated_by=row.updated_by or "",
        updated_at=row.updated_at,
        note=row.note or "",
    )


@router.post("/mode", response_model=ModeOut)
def update_mode(
    payload: ModeUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> ModeOut:
    if payload.mode not in QTB_MODES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid mode")
    row = get_qtb_mode(db)
    row.mode = payload.mode
    row.updated_by = getattr(admin, "username", "") or str(getattr(admin, "id", ""))
    row.note = payload.note
    db.commit()
    db.refresh(row)
    db.add(
        QtbCutoverLog(
            action=f"mode:{payload.mode}",
            actor=row.updated_by,
            detail=payload.note,
        )
    )
    db.commit()
    return ModeOut(
        mode=row.mode,
        updated_by=row.updated_by or "",
        updated_at=row.updated_at,
        note=row.note or "",
    )


@router.post("/cutover", response_model=ModeOut)
def cutover(
    force: bool = Query(False),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> ModeOut:
    """确认切换到 primary。影子差异未清零时返回 409，需管理员显式 force 覆盖。"""
    from backend.app.qtb.fusion import shadow as fusion_shadow

    total = db.scalar(select(func.count()).select_from(FusionShadowLog)) or 0
    mismatch = fusion_shadow.stats(db)["mismatch"]
    gate_pass = int(mismatch) == 0
    if int(total) > 0 and not gate_pass and not force:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "reason": "shadow_mismatch",
                "total": int(total),
                "mismatch": int(mismatch),
                "hint": "影子差异未清零，确认无风险后携带 force=true 覆盖",
            },
        )
    row = get_qtb_mode(db)
    actor = getattr(admin, "username", "") or str(getattr(admin, "id", ""))
    row.mode = "primary"
    row.updated_by = actor
    row.note = "cutover confirmed" + (" (force)" if force and not gate_pass else "")
    db.commit()
    db.add(
        QtbCutoverLog(
            action="cutover:primary",
            actor=actor,
            detail=f"shadow total={int(total)} mismatch={int(mismatch)} gate_pass={gate_pass} force={force}",
        )
    )
    db.commit()
    db.refresh(row)
    return ModeOut(mode=row.mode, updated_by=row.updated_by or "", updated_at=row.updated_at, note=row.note or "")


@router.post("/rollback", response_model=ModeOut)
def rollback(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
) -> ModeOut:
    row = get_qtb_mode(db)
    actor = getattr(admin, "username", "") or str(getattr(admin, "id", ""))
    row.mode = "legacy"
    row.updated_by = actor
    row.note = "rollback"
    db.commit()
    db.add(QtbCutoverLog(action="rollback:legacy", actor=actor, detail=""))
    db.commit()
    db.refresh(row)
    return ModeOut(mode=row.mode, updated_by=row.updated_by or "", updated_at=row.updated_at, note=row.note or "")


@router.get("/cutover/logs", response_model=list[CutoverLogOut])
def cutover_logs(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> list[CutoverLogOut]:
    rows = db.scalars(
        select(QtbCutoverLog).order_by(QtbCutoverLog.id.desc()).limit(limit)
    ).all()
    return [
        CutoverLogOut(
            id=r.id,
            action=r.action,
            actor=r.actor or "",
            detail=r.detail or "",
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/shadow/stats", response_model=ShadowStatsOut)
def shadow_stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> ShadowStatsOut:
    total = db.scalar(select(func.count()).select_from(FusionShadowLog)) or 0
    ok = db.scalar(
        select(func.count()).select_from(FusionShadowLog).where(FusionShadowLog.ok == 1)
    ) or 0
    total = int(total)
    ok = int(ok)
    mismatch = max(total - ok, 0)
    by_kind: dict[str, dict[str, int]] = {}
    for kind, kind_total, kind_ok in db.execute(
        select(
            FusionShadowLog.kind,
            func.count(),
            func.sum(FusionShadowLog.ok),
        ).group_by(FusionShadowLog.kind)
    ).all():
        kind_total = int(kind_total or 0)
        kind_ok = int(kind_ok or 0)
        by_kind[kind] = {"total": kind_total, "ok": kind_ok, "mismatch": kind_total - kind_ok}
    return ShadowStatsOut(
        total=total,
        ok=ok,
        mismatch=mismatch,
        diff_rate=(mismatch / total) if total else 0.0,
        pass_gate=mismatch == 0,
        by_kind=by_kind,
    )


@router.get("/shadow/diffs", response_model=ShadowDiffsOut)
def shadow_diffs(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
) -> ShadowDiffsOut:
    rows = db.scalars(
        select(FusionShadowLog)
        .where(FusionShadowLog.ok == 0)
        .order_by(FusionShadowLog.id.desc())
        .limit(limit)
    ).all()
    items = [
        {
            "id": r.id,
            "kind": r.kind,
            "object_key": r.object_key,
            "expected": r.expected,
            "actual": r.actual,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return ShadowDiffsOut(total=len(items), items=items)
