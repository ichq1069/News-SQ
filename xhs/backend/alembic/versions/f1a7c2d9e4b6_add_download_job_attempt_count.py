"""add download job attempt counter

Revision ID: f1a7c2d9e4b6
Revises: c6e1a4f8d2b7
Create Date: 2026-10-19 10:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f1a7c2d9e4b6'
down_revision: Union[str, None] = 'c6e1a4f8d2b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(col["name"] == column for col in inspector.get_columns(table))


def upgrade() -> None:
    if not _has_column("download_jobs", "attempt_count"):
        op.add_column(
            "download_jobs",
            sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    if _has_column("download_jobs", "attempt_count"):
        op.drop_column("download_jobs", "attempt_count")
