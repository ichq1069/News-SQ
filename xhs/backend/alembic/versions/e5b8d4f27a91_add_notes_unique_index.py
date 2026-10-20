"""add unique index on notes(user_id, platform, note_id) to prevent duplicate ingests

Revision ID: e5b8d4f27a91
Revises: d4e9f1a27b38
Create Date: 2026-10-16 13:05:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e5b8d4f27a91'
down_revision: Union[str, None] = 'd4e9f1a27b38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = "uq_notes_user_platform_note"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {ix["name"] for ix in inspector.get_indexes("notes")}
    if INDEX_NAME not in existing:
        op.create_index(
            INDEX_NAME,
            "notes",
            ["user_id", "platform", "note_id"],
            unique=True,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {ix["name"] for ix in inspector.get_indexes("notes")}
    if INDEX_NAME in existing:
        op.drop_index(INDEX_NAME, table_name="notes")
