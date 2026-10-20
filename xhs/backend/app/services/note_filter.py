from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Note

_CHUNK_SIZE = 500


def existing_note_ids(
    db: Session,
    user_id: int,
    platform: str,
    note_ids: Iterable[str],
) -> set[str]:
    wanted = {str(note_id) for note_id in note_ids if str(note_id or "").strip()}
    if not wanted:
        return set()
    ordered = list(wanted)
    found: set[str] = set()
    for start in range(0, len(ordered), _CHUNK_SIZE):
        chunk = ordered[start : start + _CHUNK_SIZE]
        rows = db.scalars(
            select(Note.note_id).where(
                Note.user_id == user_id,
                Note.platform == platform,
                Note.note_id.in_(chunk),
                Note.deleted_at.is_(None),
            )
        ).all()
        found.update(str(row) for row in rows)
    return found


def split_new_pairs(
    db: Session,
    user_id: int,
    platform: str,
    pairs: list[tuple[str, str]],
) -> tuple[list[tuple[str, str]], int]:
    existing = existing_note_ids(db, user_id, platform, (note_id for note_id, _ in pairs))
    if not existing:
        return pairs, 0
    fresh = [pair for pair in pairs if pair[0] not in existing]
    return fresh, len(pairs) - len(fresh)
