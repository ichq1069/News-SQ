"""add cloud_batches table

Revision ID: c9d1a4f2e8b7
Revises: 60cd5c95fde1
Create Date: 2026-10-13 05:20:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c9d1a4f2e8b7'
down_revision: Union[str, None] = '60cd5c95fde1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'cloud_batches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('batch_id', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('urls', sa.JSON(), nullable=False),
        sa.Column('failed_urls', sa.JSON(), nullable=False),
        sa.Column('poll_failures', sa.Integer(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('last_polled_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('cloud_batches', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cloud_batches_batch_id'), ['batch_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_cloud_batches_status'), ['status'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('cloud_batches', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_cloud_batches_status'))
        batch_op.drop_index(batch_op.f('ix_cloud_batches_batch_id'))
    op.drop_table('cloud_batches')
