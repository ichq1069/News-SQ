from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatAccountStatsDaily,
    WechatArticleStatsDaily,
    WechatDraft,
    WechatSubscriber,
    WechatTitleExperiment,
    WechatTitleVariant,
)

logger = logging.getLogger(__name__)

METRICS = ("read", "read_rate")
STATUSES = ("running", "finished")


def _iso(value: Any) -> Optional[str]:
    return value.isoformat() if value else None


def _serialize_experiment(row: WechatTitleExperiment, variant_count: int = 0) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name or "",
        "note": row.note or "",
        "metric": row.metric if row.metric in METRICS else "read",
        "status": row.status if row.status in STATUSES else "running",
        "start_at": _iso(row.start_at),
        "end_at": _iso(row.end_at),
        "winner_variant_id": row.winner_variant_id,
        "variant_count": variant_count,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def list_experiments(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WechatTitleExperiment).order_by(WechatTitleExperiment.id.desc())
    ).all()
    counts = {
        int(exp_id): int(count or 0)
        for exp_id, count in db.execute(
            select(WechatTitleVariant.experiment_id, func.count()).group_by(
                WechatTitleVariant.experiment_id
            )
        ).all()
    }
    return [_serialize_experiment(row, counts.get(row.id, 0)) for row in rows]


def create_experiment(
    db: Session, *, name: str = "", note: str = "", metric: str = "read"
) -> dict[str, Any]:
    row = WechatTitleExperiment(
        name=(name or "").strip()[:128] or "标题实验",
        note=(note or "").strip(),
        metric=metric if metric in METRICS else "read",
        status="running",
        start_at=shanghai_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_experiment(row, 0)


def update_experiment(db: Session, exp_id: int, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return None
    if "name" in payload:
        row.name = str(payload.get("name") or "").strip()[:128] or row.name
    if "note" in payload:
        row.note = str(payload.get("note") or "").strip()
    if "metric" in payload:
        metric = str(payload.get("metric") or "").strip()
        if metric in METRICS:
            row.metric = metric
    if "status" in payload:
        status = str(payload.get("status") or "").strip()
        if status in STATUSES:
            row.status = status
            if status == "finished" and row.end_at is None:
                row.end_at = shanghai_now()
            if status == "running":
                row.end_at = None
                row.winner_variant_id = None
    row.updated_at = shanghai_now()
    db.commit()
    return get_experiment(db, exp_id)


def delete_experiment(db: Session, exp_id: int) -> bool:
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return False
    db.query(WechatTitleVariant).filter(WechatTitleVariant.experiment_id == exp_id).delete(
        synchronize_session=False
    )
    db.delete(row)
    db.commit()
    return True


def _load_variants(db: Session, exp_id: int) -> list[WechatTitleVariant]:
    return list(
        db.scalars(
            select(WechatTitleVariant)
            .where(WechatTitleVariant.experiment_id == exp_id)
            .order_by(WechatTitleVariant.id.asc())
        ).all()
    )


def _metric_value(variant: WechatTitleVariant, metric: str) -> float:
    return float(variant.read_rate or 0) if metric == "read_rate" else float(variant.read_count or 0)


def _pick_winner(variants: list[WechatTitleVariant], metric: str) -> Optional[int]:
    if not variants:
        return None
    best = max(variants, key=lambda v: _metric_value(v, metric))
    if _metric_value(best, metric) <= 0:
        return None
    return best.id


def _variant_payload(
    variant: WechatTitleVariant,
    draft: Optional[WechatDraft],
    metric: str,
    control_value: float,
    winner_id: Optional[int],
) -> dict[str, Any]:
    value = _metric_value(variant, metric)
    lift: Optional[float] = round((value - control_value) / control_value, 4) if control_value > 0 else None
    return {
        "id": variant.id,
        "experiment_id": variant.experiment_id,
        "draft_id": variant.draft_id,
        "account_id": variant.account_id,
        "title": variant.title or "",
        "is_control": bool(variant.is_control),
        "read_count": int(variant.read_count or 0),
        "share_count": int(variant.share_count or 0),
        "fav_count": int(variant.fav_count or 0),
        "fans_total": int(variant.fans_total or 0),
        "read_rate": round(float(variant.read_rate or 0), 4),
        "synced_at": _iso(variant.synced_at),
        "draft_title": (draft.title or "") if draft else "",
        "draft_status": (draft.status or "") if draft else "",
        "published_at": _iso(draft.published_at) if draft else None,
        "lift_vs_control": lift,
        "is_winner": bool(winner_id and variant.id == winner_id),
    }


def get_experiment(db: Session, exp_id: int) -> Optional[dict[str, Any]]:
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return None
    metric = row.metric if row.metric in METRICS else "read"
    variants = _load_variants(db, exp_id)
    draft_ids = [v.draft_id for v in variants if v.draft_id]
    drafts: dict[int, WechatDraft] = {}
    if draft_ids:
        drafts = {
            draft.id: draft
            for draft in db.scalars(select(WechatDraft).where(WechatDraft.id.in_(draft_ids))).all()
        }
    control = next((v for v in variants if v.is_control), None)
    control_value = _metric_value(control, metric) if control else 0.0
    winner_id = row.winner_variant_id or _pick_winner(variants, metric)
    items = [
        _variant_payload(
            v,
            drafts.get(v.draft_id) if v.draft_id else None,
            metric,
            control_value,
            winner_id,
        )
        for v in variants
    ]
    winner = next((item for item in items if item["is_winner"]), None)
    out = _serialize_experiment(row, len(variants))
    out["variants"] = items
    out["winner"] = (
        {"variant_id": winner["id"], "title": winner["title"]} if winner else None
    )
    out["computed_winner_variant_id"] = winner_id
    return out


def add_variant(
    db: Session,
    exp_id: int,
    *,
    draft_id: Optional[int] = None,
    title: str = "",
    is_control: bool = False,
) -> tuple[Optional[WechatTitleVariant], str]:
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return None, "实验不存在"
    draft: Optional[WechatDraft] = None
    if draft_id:
        draft = db.get(WechatDraft, int(draft_id))
        if draft is None or draft.deleted_at is not None:
            return None, "草稿不存在"
    text = (title or (draft.title if draft else "") or "").strip()[:255]
    if not text:
        return None, "标题不能为空"
    if is_control:
        db.execute(
            update(WechatTitleVariant)
            .where(WechatTitleVariant.experiment_id == exp_id)
            .values(is_control=False)
        )
    variant = WechatTitleVariant(
        experiment_id=exp_id,
        draft_id=draft.id if draft else None,
        account_id=draft.account_id if draft else 0,
        title=text,
        is_control=bool(is_control),
    )
    db.add(variant)
    db.commit()
    db.refresh(variant)
    return variant, ""


def delete_variant(db: Session, exp_id: int, variant_id: int) -> bool:
    variant = db.get(WechatTitleVariant, variant_id)
    if variant is None or variant.experiment_id != exp_id:
        return False
    db.delete(variant)
    db.commit()
    return True


def refresh_results(db: Session, exp_id: int) -> Optional[dict[str, Any]]:
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return None
    variants = _load_variants(db, exp_id)
    for variant in variants:
        draft = db.get(WechatDraft, variant.draft_id) if variant.draft_id else None
        account_id = int(variant.account_id or (draft.account_id if draft else 0))
        title = (variant.title or (draft.title if draft else "") or "").strip()
        media_id = (draft.media_id if draft else "") or ""
        read = share = fav = 0
        if account_id and (title or media_id):
            matches = []
            if media_id:
                matches.append(WechatArticleStatsDaily.msg_id == media_id)
            if title:
                matches.append(WechatArticleStatsDaily.title == title)
            statement = select(WechatArticleStatsDaily).where(
                WechatArticleStatsDaily.account_id == account_id, or_(*matches)
            )
            if draft is not None and draft.published_at is not None:
                statement = statement.where(
                    WechatArticleStatsDaily.stat_date >= draft.published_at.date().isoformat()
                )
            stats_rows = db.scalars(statement).all()
            read = sum(int(item.read_count or 0) for item in stats_rows)
            share = sum(int(item.share_count or 0) for item in stats_rows)
            fav = sum(int(item.fav_count or 0) for item in stats_rows)
        fans = 0
        if account_id:
            latest = db.scalars(
                select(WechatAccountStatsDaily)
                .where(WechatAccountStatsDaily.account_id == account_id)
                .order_by(WechatAccountStatsDaily.stat_date.desc())
                .limit(1)
            ).first()
            if latest is not None:
                fans = int(latest.fans_total or 0)
            if fans <= 0:
                fans = int(
                    db.scalar(
                        select(func.count())
                        .select_from(WechatSubscriber)
                        .where(
                            WechatSubscriber.channel == "official",
                            WechatSubscriber.account_id == account_id,
                            WechatSubscriber.subscribed.is_(True),
                        )
                    )
                    or 0
                )
        variant.read_count = read
        variant.share_count = share
        variant.fav_count = fav
        variant.fans_total = fans
        variant.read_rate = round(read / fans, 4) if fans > 0 else 0.0
        variant.synced_at = shanghai_now()
    metric = row.metric if row.metric in METRICS else "read"
    if row.status == "finished":
        row.winner_variant_id = _pick_winner(variants, metric)
    db.commit()
    return get_experiment(db, exp_id)


def finish_experiment(db: Session, exp_id: int) -> Optional[dict[str, Any]]:
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return None
    refresh_results(db, exp_id)
    row = db.get(WechatTitleExperiment, exp_id)
    if row is None:
        return None
    row.status = "finished"
    row.end_at = shanghai_now()
    variants = _load_variants(db, exp_id)
    metric = row.metric if row.metric in METRICS else "read"
    row.winner_variant_id = _pick_winner(variants, metric)
    db.commit()
    return get_experiment(db, exp_id)
