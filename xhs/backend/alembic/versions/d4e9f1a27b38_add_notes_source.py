"""add notes.source column for ingest origin tracking

Revision ID: d4e9f1a27b38
Revises: c3d8f2a91b04
Create Date: 2026-10-16 12:10:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4e9f1a27b38'
down_revision: Union[str, None] = 'c3d8f2a91b04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {col["name"] for col in inspector.get_columns("notes")}
    if "source" not in cols:
        with op.batch_alter_table("notes", schema=None) as batch_op:
            batch_op.add_column(sa.Column("source", sa.String(length=32), nullable=False, server_default=""))
        op.create_index("ix_notes_source", "notes", ["source"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("notes", schema=None) as batch_op:
        batch_op.drop_index("ix_notes_source")
        batch_op.drop_column("source")
