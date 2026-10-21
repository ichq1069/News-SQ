"""add details to keyword_collect_runs for skip diagnostics

Revision ID: b3c7e1a9d5f2
Revises: d2b6f9c3e5a1
Create Date: 2026-10-20 16:10:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b3c7e1a9d5f2'
down_revision: Union[str, None] = 'd2b6f9c3e5a1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("keyword_collect_runs"):
        return
    cols = {c["name"] for c in inspector.get_columns("keyword_collect_runs")}
    if "details" not in cols:
        op.add_column(
            "keyword_collect_runs",
            sa.Column("details", sa.JSON(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("keyword_collect_runs"):
        return
    cols = {c["name"] for c in inspector.get_columns("keyword_collect_runs")}
    if "details" in cols:
        op.drop_column("keyword_collect_runs", "details")
