"""add wechat_mini_activities

Revision ID: e1a7c3f9b2d4
Revises: d8e2f4a6b1c3
Create Date: 2026-12-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e1a7c3f9b2d4"
down_revision = "d8e2f4a6b1c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_activities" in set(inspector.get_table_names()):
        return
    op.create_table(
        "wechat_mini_activities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("effect", sa.String(length=16), nullable=False, server_default="ad_free"),
        sa.Column("album_ids", sa.JSON(), nullable=True),
        sa.Column("album_names", sa.JSON(), nullable=True),
        sa.Column("banner_text", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("start_at", sa.DateTime(), nullable=False),
        sa.Column("end_at", sa.DateTime(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_wechat_mini_activities_enabled",
        "wechat_mini_activities",
        ["enabled"],
    )
    op.create_index(
        "ix_wechat_mini_activity_enabled_time",
        "wechat_mini_activities",
        ["enabled", "start_at", "end_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_activities" not in set(inspector.get_table_names()):
        return
    op.drop_table("wechat_mini_activities")
