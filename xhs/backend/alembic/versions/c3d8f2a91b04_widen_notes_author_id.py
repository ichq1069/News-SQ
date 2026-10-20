"""widen notes.author_id for long douyin sec_uids

Revision ID: c3d8f2a91b04
Revises: b1f0a7c92d45
Create Date: 2026-10-16 11:20:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d8f2a91b04'
down_revision: Union[str, None] = 'b1f0a7c92d45'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # SQLite ignores VARCHAR length and cannot rebuild a table whose legacy
        # author_id default is a non-constant expression; widening is a no-op here.
        return
    inspector = sa.inspect(bind)
    cols = {col["name"]: col for col in inspector.get_columns("notes")}
    author_col = cols.get("author_id")
    # Douyin sec_uids exceed the historical String(64); widen to 255 (idempotent).
    if author_col is not None and (author_col["type"].length or 0) < 255:
        with op.batch_alter_table("notes", schema=None) as batch_op:
            batch_op.alter_column(
                "author_id",
                existing_type=sa.String(length=64),
                type_=sa.String(length=255),
                existing_nullable=False,
                existing_server_default=None,
            )


def downgrade() -> None:
    with op.batch_alter_table("notes", schema=None) as batch_op:
        batch_op.alter_column(
            "author_id",
            existing_type=sa.String(length=255),
            type_=sa.String(length=64),
            existing_nullable=False,
            existing_server_default=None,
        )
