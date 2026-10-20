"""add user role for super admin

Revision ID: a9f2c1d4b7e8
Revises: f1a7c2d9e4b6
Create Date: 2026-10-19 22:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a9f2c1d4b7e8'
down_revision: Union[str, None] = 'f1a7c2d9e4b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(col["name"] == column for col in inspector.get_columns(table))


def upgrade() -> None:
    if not _has_column("users", "role"):
        op.add_column(
            "users",
            sa.Column("role", sa.String(length=16), nullable=False, server_default="user"),
        )


def downgrade() -> None:
    if _has_column("users", "role"):
        op.drop_column("users", "role")
