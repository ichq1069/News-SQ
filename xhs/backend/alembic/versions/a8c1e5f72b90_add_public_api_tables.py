"""add public random image config and api keys

Revision ID: a8c1e5f72b90
Revises: b7d4e2a9c6f1
Create Date: 2026-11-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a8c1e5f72b90"
down_revision = "b7d4e2a9c6f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if "public_random_image_config" not in tables:
        op.create_table(
            "public_random_image_config",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("album_id", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("album_name", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("default_format", sa.String(length=16), nullable=False, server_default="json"),
            sa.Column("fields", sa.JSON(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if "public_api_keys" not in tables:
        op.create_table(
            "public_api_keys",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("api_key", sa.String(length=96), nullable=False, server_default=""),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index(
            "ix_public_api_keys_key", "public_api_keys", ["api_key"], unique=True
        )
        op.create_index(
            "ix_public_api_keys_enabled", "public_api_keys", ["enabled"]
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "public_api_keys" in tables:
        op.drop_table("public_api_keys")
    if "public_random_image_config" in tables:
        op.drop_table("public_random_image_config")
