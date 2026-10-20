"""add trash soft-delete columns and telegram video_auto_sync switch

Revision ID: a3e8d1c57f26
Revises: f7a2c9e41b05
Create Date: 2026-10-16 16:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3e8d1c57f26'
down_revision: Union[str, None] = 'f7a2c9e41b05'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE_COLUMNS = {
    "notes": [("deleted_at", sa.DateTime(), True)],
    "note_assets": [("deleted_at", sa.DateTime(), True)],
    "telegram_settings": [("video_auto_sync", sa.Boolean(), False)],
}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table, columns in _TABLE_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {c["name"] for c in inspector.get_columns(table)}
        for name, type_, nullable in columns:
            if name in existing:
                continue
            if table == "telegram_settings" and name == "video_auto_sync":
                op.add_column(
                    table,
                    sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("1")),
                )
            else:
                op.add_column(table, sa.Column(name, type_, nullable=nullable))
        if table in ("notes", "note_assets"):
            idx_name = f"ix_{table}_deleted_at"
            indexes = {ix["name"] for ix in inspector.get_indexes(table)}
            if idx_name not in indexes:
                op.create_index(idx_name, table, ["deleted_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table, columns in _TABLE_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {c["name"] for c in inspector.get_columns(table)}
        for name, _, _ in columns:
            if name in existing:
                op.drop_column(table, name)
