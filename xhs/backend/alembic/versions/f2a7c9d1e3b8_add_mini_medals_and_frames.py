"""add mini medals, avatar frames and user avatar frame

Revision ID: f2a7c9d1e3b8
Revises: c1f7a3d8e5b2
Create Date: 2026-11-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f2a7c9d1e3b8"
down_revision = "c1f7a3d8e5b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "wechat_mini_medals" not in tables:
        op.create_table(
            "wechat_mini_medals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("account_id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("name", sa.String(length=32), nullable=False),
            sa.Column("description", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("icon", sa.String(length=32), nullable=False, server_default="medalfill"),
            sa.Column("color", sa.String(length=16), nullable=False, server_default="#1878f3"),
            sa.Column("rule_type", sa.String(length=24), nullable=False, server_default="manual"),
            sa.Column("rule_value", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("account_id", "code", name="uq_wechat_mini_medal_code"),
        )
        op.create_index("ix_wechat_mini_medals_account_id", "wechat_mini_medals", ["account_id"])

    if "wechat_mini_user_medals" not in tables:
        op.create_table(
            "wechat_mini_user_medals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("medal_id", sa.Integer(), nullable=False),
            sa.Column("source", sa.String(length=16), nullable=False, server_default="manual"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("user_id", "medal_id", name="uq_wechat_mini_user_medal"),
        )
        op.create_index("ix_wechat_mini_user_medals_user_id", "wechat_mini_user_medals", ["user_id"])
        op.create_index("ix_wechat_mini_user_medals_medal_id", "wechat_mini_user_medals", ["medal_id"])

    if "wechat_mini_frames" not in tables:
        op.create_table(
            "wechat_mini_frames",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("account_id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("name", sa.String(length=32), nullable=False),
            sa.Column("kind", sa.String(length=8), nullable=False, server_default="css"),
            sa.Column("css_class", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("image_url", sa.String(length=512), nullable=False, server_default=""),
            sa.Column("price_points", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unlock_type", sa.String(length=8), nullable=False, server_default="free"),
            sa.Column("unlock_medal_id", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("account_id", "code", name="uq_wechat_mini_frame_code"),
        )
        op.create_index("ix_wechat_mini_frames_account_id", "wechat_mini_frames", ["account_id"])

    if "wechat_mini_user_frames" not in tables:
        op.create_table(
            "wechat_mini_user_frames",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("frame_id", sa.Integer(), nullable=False),
            sa.Column("source", sa.String(length=16), nullable=False, server_default="points"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("user_id", "frame_id", name="uq_wechat_mini_user_frame"),
        )
        op.create_index("ix_wechat_mini_user_frames_user_id", "wechat_mini_user_frames", ["user_id"])
        op.create_index("ix_wechat_mini_user_frames_frame_id", "wechat_mini_user_frames", ["frame_id"])

    if "wechat_mini_users" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_users")}
        if "avatar_frame_id" not in columns:
            op.add_column(
                "wechat_mini_users",
                sa.Column("avatar_frame_id", sa.Integer(), nullable=False, server_default="0"),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_users" in set(inspector.get_table_names()):
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_users")}
        if "avatar_frame_id" in columns:
            op.drop_column("wechat_mini_users", "avatar_frame_id")
    for table in (
        "wechat_mini_user_frames",
        "wechat_mini_frames",
        "wechat_mini_user_medals",
        "wechat_mini_medals",
    ):
        if table in set(inspector.get_table_names()):
            op.drop_table(table)
