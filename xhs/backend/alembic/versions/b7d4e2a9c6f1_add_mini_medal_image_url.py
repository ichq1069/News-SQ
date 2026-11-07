"""add image url to mini medals

Revision ID: b7d4e2a9c6f1
Revises: f2a7c9d1e3b8
Create Date: 2026-11-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b7d4e2a9c6f1"
down_revision = "f2a7c9d1e3b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "wechat_mini_medals" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("wechat_mini_medals")}
    if "image_url" not in columns:
        op.add_column(
            "wechat_mini_medals",
            sa.Column("image_url", sa.String(length=512), nullable=False, server_default=""),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "wechat_mini_medals" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("wechat_mini_medals")}
    if "image_url" in columns:
        op.drop_column("wechat_mini_medals", "image_url")
