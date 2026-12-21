"""add content hash to wechat mini uploads

Revision ID: c1f7a3d8e5b2
Revises: a3f9c1d2b6e4
Create Date: 2026-11-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c1f7a3d8e5b2"
down_revision = "a3f9c1d2b6e4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_uploads" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("wechat_mini_uploads")}
    if "content_hash" not in columns:
        op.add_column(
            "wechat_mini_uploads",
            sa.Column("content_hash", sa.String(length=32), nullable=False, server_default=""),
        )
    indexes = {index["name"] for index in inspector.get_indexes("wechat_mini_uploads")}
    if "ix_wechat_mini_upload_content" not in indexes:
        op.create_index(
            "ix_wechat_mini_upload_content",
            "wechat_mini_uploads",
            ["binding_id", "content_hash"],
        )


def downgrade() -> None:
    if "wechat_mini_uploads" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.drop_index("ix_wechat_mini_upload_content", table_name="wechat_mini_uploads")
    op.drop_column("wechat_mini_uploads", "content_hash")
