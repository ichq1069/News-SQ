"""add mini user uid

Revision ID: e1f7b8c2d4a9
Revises: d6b8f03a4c12
Create Date: 2026-10-28
"""

from __future__ import annotations

import secrets

import sqlalchemy as sa
from alembic import op

revision = "e1f7b8c2d4a9"
down_revision = "d6b8f03a4c12"
branch_labels = None
depends_on = None


def _uid(has_unionid: bool) -> str:
    prefix = "GZ" if has_unionid else "XM"
    return prefix + "".join(secrets.choice("0123456789") for _ in range(5))


def upgrade() -> None:
    if "wechat_mini_users" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.add_column("wechat_mini_users", sa.Column("uid", sa.String(length=16), nullable=False, server_default=""))
    op.create_index("ix_wechat_mini_users_uid", "wechat_mini_users", ["uid"], unique=False)

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, unionid_hash FROM wechat_mini_users WHERE uid = '' OR uid IS NULL")
    ).fetchall()
    used = {
        row[0]
        for row in bind.execute(sa.text("SELECT uid FROM wechat_mini_users WHERE uid <> ''")).fetchall()
        if row[0]
    }
    for user_id, unionid_hash in rows:
        for _ in range(40):
            candidate = _uid(bool(unionid_hash))
            if candidate not in used:
                used.add(candidate)
                bind.execute(
                    sa.text("UPDATE wechat_mini_users SET uid = :uid WHERE id = :id"),
                    {"uid": candidate, "id": user_id},
                )
                break


def downgrade() -> None:
    if "wechat_mini_users" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.drop_index("ix_wechat_mini_users_uid", table_name="wechat_mini_users")
    op.drop_column("wechat_mini_users", "uid")
