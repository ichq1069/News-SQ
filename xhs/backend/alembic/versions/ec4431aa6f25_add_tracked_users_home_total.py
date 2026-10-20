"""add tracked_users home_total fields

Revision ID: ec4431aa6f25
Revises: aa10b20c3d41
Create Date: 2026-10-15 12:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'ec4431aa6f25'
down_revision: Union[str, None] = 'aa10b20c3d41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns("tracked_users")}
    with op.batch_alter_table('tracked_users', schema=None) as batch_op:
        if "home_total" not in existing:
            batch_op.add_column(sa.Column('home_total', sa.Integer(), nullable=True))
        if "home_total_at" not in existing:
            batch_op.add_column(sa.Column('home_total_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('tracked_users', schema=None) as batch_op:
        batch_op.drop_column('home_total_at')
        batch_op.drop_column('home_total')
