"""add style_params to wechat_mini_frames

Revision ID: d8e2f4a6b1c3
Revises: c2d4e6f8a1b3
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "d8e2f4a6b1c3"
down_revision = "c2d4e6f8a1b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_frames" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("wechat_mini_frames")}
    if "style_params" not in columns:
        op.add_column(
            "wechat_mini_frames",
            sa.Column("style_params", sa.JSON(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_frames" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("wechat_mini_frames")}
    if "style_params" in columns:
        op.drop_column("wechat_mini_frames", "style_params")
