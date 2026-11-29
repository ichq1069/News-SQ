from __future__ import annotations

import hashlib
from typing import Any, Optional

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import MatrixAccount, MatrixBinding, MatrixEvent, User

PLATFORM_CHOICES = (
    "wechat",
    "mini",
    "xhs",
    "douyin",
    "weibo",
    "ins",
    "x",
    "bilibili",
    "zhihu",
    "toutiao",
    "other",
)


def _visitor_key(request: Any, explicit: str = "") -> str:
    if explicit:
        return explicit[:64]
    try:
        ip = request.client.host if request is not None and request.client else ""
    except Exception:
        ip = ""
    ua = ""
    try:
        ua = str(request.headers.get("user-agent") or "") if request is not None else ""
    except Exception:
        ua = ""
    raw = f"{ip}|{ua}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def serialize_account(row: MatrixAccount, *, public: bool = False) -> dict[str, Any]:
    payload = {
        "id": row.id,
        "platform": row.platform,
        "name": row.name,
        "bio": row.bio,
        "avatar_url": row.avatar_url,
        "home_url": row.home_url,
        "qr_url": row.qr_url,
        "sort_order": row.sort_order,
        "enabled": row.enabled,
        "external_id": row.external_id if not public else (row.external_id or ""),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    return payload


def list_admin_accounts(db: Session, platform: str = "") -> list[MatrixAccount]:
    stmt = select(MatrixAccount)
    if platform:
        stmt = stmt.where(MatrixAccount.platform == platform)
    return list(db.scalars(stmt.order_by(MatrixAccount.sort_order.asc(), MatrixAccount.id.asc())).all())


def list_public_accounts(db: Session) -> list[MatrixAccount]:
    stmt = select(MatrixAccount).where(MatrixAccount.enabled.is_(True))
    return list(db.scalars(stmt.order_by(MatrixAccount.sort_order.asc(), MatrixAccount.id.asc())).all())


def create_account(db: Session, payload: dict[str, Any]) -> MatrixAccount:
    row = MatrixAccount(
        platform=str(payload.get("platform") or "other"),
        name=str(payload.get("name") or ""),
        bio=str(payload.get("bio") or ""),
        avatar_url=str(payload.get("avatar_url") or ""),
        home_url=str(payload.get("home_url") or ""),
        qr_url=str(payload.get("qr_url") or ""),
        sort_order=int(payload.get("sort_order") or 0),
        enabled=bool(payload.get("enabled", True)),
        external_id=str(payload.get("external_id") or ""),
        meta=payload.get("meta") or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_account(db: Session, row: MatrixAccount, payload: dict[str, Any]) -> MatrixAccount:
    for key in ("platform", "name", "bio", "avatar_url", "home_url", "qr_url", "external_id"):
        if key in payload and payload[key] is not None:
            setattr(row, key, str(payload[key]))
    if "sort_order" in payload and payload["sort_order"] is not None:
        row.sort_order = int(payload["sort_order"])
    if "enabled" in payload and payload["enabled"] is not None:
        row.enabled = bool(payload["enabled"])
    if "meta" in payload:
        row.meta = payload.get("meta") or None
    db.commit()
    db.refresh(row)
    return row


def delete_account(db: Session, row: MatrixAccount) -> None:
    db.execute(MatrixEvent.__table__.delete().where(MatrixEvent.account_id == row.id))
    # bindings that reference this matrix account
    db.execute(
        MatrixBinding.__table__.delete().where(
            (MatrixBinding.a_platform == "matrix") & (MatrixBinding.a_ref_id == str(row.id))
            | ((MatrixBinding.b_platform == "matrix") & (MatrixBinding.b_ref_id == str(row.id)))
        )
    )
    db.delete(row)
    db.commit()


def record_event(
    db: Session,
    *,
    event_type: str,
    account_id: Optional[int] = None,
    visitor_key: str = "",
    qrcode_id: Optional[int] = None,
) -> None:
    if event_type not in ("page_view", "card_click", "qr_expose", "scan"):
        return
    try:
        db.add(
            MatrixEvent(
                account_id=account_id,
                event_type=event_type,
                visitor_key=visitor_key[:64],
                qrcode_id=qrcode_id,
            )
        )
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning(f"matrix event write failed: {type(exc).__name__}: {exc}")


def stats_overview(db: Session, days: int = 30) -> dict[str, Any]:
    from datetime import timedelta

    from backend.app.core.time import shanghai_now

    since = shanghai_now() - timedelta(days=max(1, min(days, 365)))
    rows = db.execute(
        select(
            MatrixEvent.account_id,
            MatrixEvent.event_type,
            func.count(MatrixEvent.id),
        )
        .where(MatrixEvent.created_at >= since)
        .group_by(MatrixEvent.account_id, MatrixEvent.event_type)
    ).all()
    by_account: dict[int, dict[str, int]] = {}
    totals = {"page_view": 0, "card_click": 0, "qr_expose": 0, "scan": 0}
    for account_id, event_type, count in rows:
        key = int(account_id or 0)
        by_account.setdefault(key, {"page_view": 0, "card_click": 0, "qr_expose": 0, "scan": 0})
        if event_type in by_account[key]:
            by_account[key][event_type] = int(count)
            totals[event_type] = totals.get(event_type, 0) + int(count)
    accounts = list_admin_accounts(db)
    items = []
    for row in accounts:
        metrics = by_account.get(row.id, {"page_view": 0, "card_click": 0, "qr_expose": 0, "scan": 0})
        items.append(
            {
                "id": row.id,
                "platform": row.platform,
                "name": row.name,
                "enabled": row.enabled,
                **metrics,
            }
        )
    # orphan events (account deleted)
    orphan = by_account.get(0)
    return {"range_days": days, "totals": totals, "items": items, "orphan": orphan}


def related_for_public(db: Session, row: MatrixAccount) -> list[dict[str, Any]]:
    bindings = db.scalars(
        select(MatrixBinding).where(
            MatrixBinding.enabled.is_(True),
            (
                ((MatrixBinding.a_platform == "matrix") & (MatrixBinding.a_ref_id == str(row.id)))
                | ((MatrixBinding.b_platform == "matrix") & (MatrixBinding.b_ref_id == str(row.id)))
            ),
        )
    ).all()
    out: list[dict[str, Any]] = []
    for bind in bindings:
        other_platform = bind.b_platform if bind.a_platform == "matrix" and bind.a_ref_id == str(row.id) else bind.a_platform
        other_ref = bind.b_ref_id if bind.a_platform == "matrix" and bind.a_ref_id == str(row.id) else bind.a_ref_id
        other_label = bind.b_label if bind.a_platform == "matrix" and bind.a_ref_id == str(row.id) else bind.a_label
        if other_platform == "matrix":
            target = db.get(MatrixAccount, int(other_ref or 0))
            if target is None or not target.enabled:
                continue
            out.append(
                {
                    "platform": target.platform,
                    "name": target.name,
                    "home_url": target.home_url,
                    "qr_url": target.qr_url,
                    "label": other_label or target.name,
                    "binding_id": bind.id,
                }
            )
        else:
            out.append(
                {
                    "platform": other_platform,
                    "name": other_label,
                    "home_url": "",
                    "qr_url": "",
                    "label": other_label,
                    "binding_id": bind.id,
                }
            )
    return out


def create_binding(db: Session, payload: dict[str, Any]) -> MatrixBinding:
    row = MatrixBinding(
        a_platform=str(payload.get("a_platform") or ""),
        a_ref_id=str(payload.get("a_ref_id") or ""),
        a_label=str(payload.get("a_label") or ""),
        b_platform=str(payload.get("b_platform") or ""),
        b_ref_id=str(payload.get("b_ref_id") or ""),
        b_label=str(payload.get("b_label") or ""),
        enabled=bool(payload.get("enabled", True)),
    )
    if not row.a_platform or not row.a_ref_id or not row.b_platform or not row.b_ref_id:
        raise ValueError("绑定双方 platform 与 ref 必填")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def delete_binding(db: Session, row: MatrixBinding) -> None:
    db.delete(row)
    db.commit()


def list_bindings(db: Session) -> list[MatrixBinding]:
    return list(db.scalars(select(MatrixBinding).order_by(MatrixBinding.id.desc())).all())


def serialize_binding(row: MatrixBinding) -> dict[str, Any]:
    return {
        "id": row.id,
        "a_platform": row.a_platform,
        "a_ref_id": row.a_ref_id,
        "a_label": row.a_label,
        "b_platform": row.b_platform,
        "b_ref_id": row.b_ref_id,
        "b_label": row.b_label,
        "enabled": row.enabled,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
