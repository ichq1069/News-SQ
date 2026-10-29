"""add access_code_hash to wechat_mini_pages

Revision ID: c9a4e2f17d63
Revises: b3c7e1a9d5f2
Create Date: 2026-10-28 10:40:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c9a4e2f17d63'
down_revision: Union[str, None] = 'b3c7e1a9d5f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("wechat_mini_pages"):
        return
    cols = {c["name"] for c in inspector.get_columns("wechat_mini_pages")}
    if "access_code_hash" not in cols:
        op.add_column(
            "wechat_mini_pages",
            sa.Column("access_code_hash", sa.String(length=128), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("wechat_mini_pages"):
        return
    cols = {c["name"] for c in inspector.get_columns("wechat_mini_pages")}
    if "access_code_hash" in cols:
        with op.batch_alter_table("wechat_mini_pages") as batch:
            batch.drop_column("access_code_hash")
