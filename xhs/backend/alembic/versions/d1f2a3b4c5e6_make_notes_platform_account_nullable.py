"""make notes platform_account_id nullable

Revision ID: d1f2a3b4c5e6
Revises: c3e5a7b9d1f2
Create Date: 2026-12-07 20:10:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd1f2a3b4c5e6'
down_revision: Union[str, None] = 'c3e5a7b9d1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.alter_column('platform_account_id',
               existing_type=sa.INTEGER(),
               nullable=True)


def downgrade() -> None:
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.alter_column('platform_account_id',
               existing_type=sa.INTEGER(),
               nullable=False)
