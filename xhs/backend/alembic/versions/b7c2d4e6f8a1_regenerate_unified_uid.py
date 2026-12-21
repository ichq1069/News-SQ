"""regenerate unified uids with channel prefixes

Revision ID: b7c2d4e6f8a1
Revises: e1f7b8c2d4a9
Create Date: 2026-10-28
"""

from __future__ import annotations

import secrets

import sqlalchemy as sa
from alembic import op

revision = "b7c2d4e6f8a1"
down_revision = "e1f7b8c2d4a9"
branch_labels = None
depends_on = None

_PREFIX = {"wechat_mini": "XM", "wechat_official": "GZ"}


def _generate(prefix: str, used: set[str]) -> str:
    for _ in range(60):
        candidate = prefix + "".join(secrets.choice("0123456789") for _ in range(5))
        if candidate not in used:
            return candidate
    raise RuntimeError("无法生成唯一的观众 UID")


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "unified_users" not in tables:
        return
    users = bind.execute(sa.text("SELECT id, uid FROM unified_users")).fetchall()
    if not users:
        return
    source_rows = (
        bind.execute(
            sa.text(
                "SELECT unified_id, source FROM unified_user_links ORDER BY id"
            )
        ).fetchall()
        if "unified_user_links" in tables
        else []
    )
    first_source: dict[int, str] = {}
    for unified_id, source in source_rows:
        first_source.setdefault(int(unified_id), source or "")

    used: set[str] = {str(uid) for _user_id, uid in users if uid}
    mapping: list[tuple[int, str, str]] = []
    for user_id, old_uid in users:
        prefix = _PREFIX.get(first_source.get(int(user_id), ""), "XM")
        new_uid = _generate(prefix, used)
        used.add(new_uid)
        mapping.append((int(user_id), old_uid, new_uid))

    for user_id, old_uid, new_uid in mapping:
        bind.execute(
            sa.text("UPDATE unified_users SET uid = :new WHERE id = :id"),
            {"new": new_uid, "id": user_id},
        )
    if "unified_user_actions" not in tables:
        return
    for _user_id, old_uid, new_uid in mapping:
        if not old_uid or old_uid == new_uid:
            continue
        bind.execute(
            sa.text("UPDATE unified_user_actions SET source_uid = :new WHERE source_uid = :old"),
            {"new": new_uid, "old": old_uid},
        )
        bind.execute(
            sa.text("UPDATE unified_user_actions SET target_uid = :new WHERE target_uid = :old"),
            {"new": new_uid, "old": old_uid},
        )


def downgrade() -> None:
    pass
