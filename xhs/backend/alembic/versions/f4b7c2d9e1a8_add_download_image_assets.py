"""add image snapshot fields to mini image downloads

Revision ID: f4b7c2d9e1a8
Revises: d1f2a3b4c5e6
Create Date: 2026-12-08 11:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f4b7c2d9e1a8'
down_revision: Union[str, None] = 'd1f2a3b4c5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "wechat_mini_image_downloads" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("wechat_mini_image_downloads")}
    with op.batch_alter_table('wechat_mini_image_downloads', schema=None) as batch_op:
        if "album_name" not in existing:
            batch_op.add_column(sa.Column('album_name', sa.String(length=128), nullable=False, server_default=''))
        if "image_url" not in existing:
            batch_op.add_column(sa.Column('image_url', sa.String(length=1024), nullable=False, server_default=''))
        if "thumb" not in existing:
            batch_op.add_column(sa.Column('thumb', sa.String(length=1024), nullable=False, server_default=''))
        if "filename" not in existing:
            batch_op.add_column(sa.Column('filename', sa.String(length=255), nullable=False, server_default=''))


def downgrade() -> None:
    if "wechat_mini_image_downloads" not in sa.inspect(op.get_bind()).get_table_names():
        return
    with op.batch_alter_table('wechat_mini_image_downloads', schema=None) as batch_op:
        batch_op.drop_column('filename')
        batch_op.drop_column('thumb')
        batch_op.drop_column('image_url')
        batch_op.drop_column('album_name')
