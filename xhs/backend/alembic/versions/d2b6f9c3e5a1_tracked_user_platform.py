"""tracked users scoped by platform

Revision ID: d2b6f9c3e5a1
Revises: c4e8b1f7a2d6
Create Date: 2026-10-19 23:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd2b6f9c3e5a1'
down_revision: Union[str, None] = 'c4e8b1f7a2d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(col["name"] == column for col in inspector.get_columns(table))


def upgrade() -> None:
    if not _has_column("tracked_users", "platform"):
        op.add_column(
            "tracked_users",
            sa.Column("platform", sa.String(length=16), nullable=False, server_default="xhs"),
        )
        op.create_index("ix_tracked_users_platform", "tracked_users", ["platform"])


def downgrade() -> None:
    if _has_column("tracked_users", "platform"):
        op.drop_index("ix_tracked_users_platform", table_name="tracked_users")
        op.drop_column("tracked_users", "platform")
