"""add file_id to telegram_sync_items for source switching (getFile lookup)

Revision ID: f7a2c9e41b05
Revises: e5b8d4f27a91
Create Date: 2026-10-16 14:45:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f7a2c9e41b05'
down_revision: Union[str, None] = 'e5b8d4f27a91'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("telegram_sync_items"):
        return
    cols = {c["name"] for c in inspector.get_columns("telegram_sync_items")}
    if "file_id" not in cols:
        op.add_column(
            "telegram_sync_items",
            sa.Column("file_id", sa.String(length=512), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("telegram_sync_items"):
        return
    cols = {c["name"] for c in inspector.get_columns("telegram_sync_items")}
    if "file_id" in cols:
        op.drop_column("telegram_sync_items", "file_id")
