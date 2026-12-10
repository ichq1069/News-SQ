"""运行模式读取与推送状态权威（P2.2）。

推送状态以 ``stb_intermediate_images``（SQL）为单一权威；旧的 ``notes.stb_pushed_at``
标记仅作只读兼容，不再新增写入点。模式读取复用 P0 的 ``qtb_mode_config``。
"""

from __future__ import annotations

from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.qtb.admin import get_qtb_mode
from backend.app.qtb.models import QTB_MODES


def current_mode(db: Session) -> str:
    """返回当前 QTB 运行模式，缺省 legacy。"""
    mode = get_qtb_mode(db).mode
    return mode if mode in QTB_MODES else "legacy"


def is_shadow(db: Session) -> bool:
    return current_mode(db) == "shadow"


def is_primary(db: Session) -> bool:
    return current_mode(db) == "primary"


def mark_notes_pushed(db: Session, *, user_id: Optional[int], note_ids: Iterable[str]) -> int:
    """委托中间库写入权威的「已推」标记（唯一写入口）。"""
    from backend.app.services import stb_intermediate

    return stb_intermediate.mark_notes_pushed(db, user_id=user_id, note_ids=note_ids)


def legacy_pushed_note_ids(db: Session, *, user_id: Optional[int], note_ids: Iterable[str]) -> set[str]:
    """只读旧标记 ``notes.stb_pushed_at``，用于影子比对，绝不写回。"""
    if user_id is None:
        return set()
    ids = sorted({str(n or "").strip() for n in note_ids if str(n or "").strip()})
    if not ids:
        return set()
    from backend.app.models import Note

    rows = db.scalars(
        select(Note).where(
            Note.user_id == user_id,
            Note.note_id.in_(ids),
            Note.stb_pushed_at.is_not(None),
            Note.deleted_at.is_(None),
        )
    ).all()
    return {str(row.note_id) for row in rows}
