"""add cloud mark and stb push fields

Revision ID: a4e8f2c91b3d
Revises: c9d1a4f2e8b7
Create Date: 2026-10-14 04:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a4e8f2c91b3d'
down_revision: Union[str, None] = 'c9d1a4f2e8b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cloud_marked_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('stb_pushed_at', sa.DateTime(), nullable=True))
    with op.batch_alter_table('note_assets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cloud_marked_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('note_assets', schema=None) as batch_op:
        batch_op.drop_column('cloud_marked_at')
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.drop_column('stb_pushed_at')
        batch_op.drop_column('cloud_marked_at')
