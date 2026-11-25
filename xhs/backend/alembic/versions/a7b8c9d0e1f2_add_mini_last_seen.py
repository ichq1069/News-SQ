"""Add last_seen_at to wechat_mini_users."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a7b8c9d0e1f2"
down_revision = "e5a1c3f7b9d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "wechat_mini_users" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("wechat_mini_users")}
    if "last_seen_at" not in cols:
        op.add_column(
            "wechat_mini_users",
            sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "wechat_mini_users" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("wechat_mini_users")}
    if "last_seen_at" in cols:
        op.drop_column("wechat_mini_users", "last_seen_at")
