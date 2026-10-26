from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import NoteAsset


def _display_url(asset: NoteAsset) -> str:
    from backend.app.api.notes import _asset_display_url

    try:
        return _asset_display_url(asset)
    except Exception:
        return asset.url or asset.local_path or ""


def attach_note_media(db: Session, payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """给任务列表补首图与图片数量，供任务中心展示图文卡片。"""
    note_ids = {
        int(payload["note_db_id"])
        for payload in payloads
        if isinstance(payload, dict) and payload.get("note_db_id")
    }
    if not note_ids:
        return payloads

    counts = dict(
        db.execute(
            select(NoteAsset.note_id, func.count(NoteAsset.id))
            .where(
                NoteAsset.note_id.in_(note_ids),
                NoteAsset.asset_type == "image",
                NoteAsset.deleted_at.is_(None),
            )
            .group_by(NoteAsset.note_id)
        ).all()
    )
    first_assets: dict[int, NoteAsset] = {}
    for asset in db.scalars(
        select(NoteAsset)
        .where(
            NoteAsset.note_id.in_(note_ids),
            NoteAsset.asset_type == "image",
            NoteAsset.deleted_at.is_(None),
        )
        .order_by(NoteAsset.note_id.asc(), NoteAsset.sort_order.asc(), NoteAsset.id.asc())
    ).all():
        first_assets.setdefault(asset.note_id, asset)

    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        note_id = payload.get("note_db_id")
        if not note_id:
            continue
        note_id = int(note_id)
        asset = first_assets.get(note_id)
        if not payload.get("cover_url"):
            payload["cover_url"] = _display_url(asset) if asset is not None else ""
        payload["image_count"] = int(counts.get(note_id, 0) or 0)
    return payloads
