from __future__ import annotations

from typing import Iterable

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import NoteExclusion


def record_note_exclusion(
    db: Session,
    *,
    user_id: int,
    platform: str,
    note_id: str,
    reason: str = "deleted",
) -> None:
    """记录一条排除记录，阻止后台抓取重新拉回该笔记（幂等）。"""
    value = (note_id or "").strip()
    if not value:
        return
    exists = db.scalar(
        select(NoteExclusion.id).where(
            NoteExclusion.user_id == user_id,
            NoteExclusion.platform == (platform or ""),
            NoteExclusion.note_id == value,
        )
    )
    if exists is not None:
        return
    try:
        with db.begin_nested():
            db.add(
                NoteExclusion(
                    user_id=user_id,
                    platform=platform or "",
                    note_id=value,
                    reason=reason,
                )
            )
    except IntegrityError:
        pass


def clear_note_exclusion(
    db: Session,
    *,
    user_id: int,
    note_id: str,
    platform: str | None = None,
) -> None:
    """用户恢复或手动重新保存时移除排除记录。"""
    value = (note_id or "").strip()
    if not value:
        return
    conditions = [NoteExclusion.user_id == user_id, NoteExclusion.note_id == value]
    if platform:
        conditions.append(NoteExclusion.platform == platform)
    db.execute(delete(NoteExclusion).where(*conditions))


def is_note_excluded(
    db: Session,
    *,
    user_id: int,
    note_id: str,
    platform: str | None = None,
) -> bool:
    value = (note_id or "").strip()
    if not value:
        return False
    conditions = [NoteExclusion.user_id == user_id, NoteExclusion.note_id == value]
    if platform:
        conditions.append(NoteExclusion.platform == platform)
    return db.scalar(select(NoteExclusion.id).where(*conditions)) is not None


def excluded_note_ids(
    db: Session,
    *,
    user_id: int,
    note_ids: Iterable[str],
    platform: str | None = None,
) -> set[str]:
    values = {str(value).strip() for value in note_ids if str(value).strip()}
    if not values:
        return set()
    conditions = [NoteExclusion.user_id == user_id, NoteExclusion.note_id.in_(values)]
    if platform:
        conditions.append(NoteExclusion.platform == platform)
    rows = db.scalars(select(NoteExclusion.note_id).where(*conditions)).all()
    return set(rows)


def record_note_exclusions(
    db: Session,
    *,
    user_id: int,
    platform: str,
    note_ids: Iterable[str],
    reason: str = "deleted",
) -> None:
    for note_id in note_ids:
        record_note_exclusion(
            db,
            user_id=user_id,
            platform=platform,
            note_id=note_id,
            reason=reason,
        )
