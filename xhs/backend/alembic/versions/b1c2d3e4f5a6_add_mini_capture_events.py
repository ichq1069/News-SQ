"""Add wechat_mini_capture_events."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b1c2d3e4f5a6"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "wechat_mini_capture_events" in inspector.get_table_names():
        return
    op.create_table(
        "wechat_mini_capture_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uid", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("page", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("user_agent", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("ip_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_wechat_mini_capture_events_uid", "wechat_mini_capture_events", ["uid"])
    op.create_index(
        "ix_wechat_mini_capture_uid_time",
        "wechat_mini_capture_events",
        ["uid", "created_at"],
    )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "wechat_mini_capture_events" not in inspector.get_table_names():
        return
    op.drop_index("ix_wechat_mini_capture_uid_time", table_name="wechat_mini_capture_events")
    op.drop_index("ix_wechat_mini_capture_events_uid", table_name="wechat_mini_capture_events")
    op.drop_table("wechat_mini_capture_events")
