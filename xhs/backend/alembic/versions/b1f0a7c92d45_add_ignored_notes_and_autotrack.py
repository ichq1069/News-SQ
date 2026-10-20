"""add ignored_notes and tracked_users autotrack fields

Revision ID: b1f0a7c92d45
Revises: ec4431aa6f25
Create Date: 2026-10-15 18:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b1f0a7c92d45'
down_revision: Union[str, None] = 'ec4431aa6f25'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("ignored_notes"):
        op.create_table(
            "ignored_notes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("note_id", sa.String(length=128), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("user_id", "note_id", name="uq_ignored_user_note"),
        )
        op.create_index("ix_ignored_notes_user_id", "ignored_notes", ["user_id"])
        op.create_index("ix_ignored_notes_note_id", "ignored_notes", ["note_id"])

    tracked_cols = {col["name"] for col in inspector.get_columns("tracked_users")}
    with op.batch_alter_table("tracked_users", schema=None) as batch_op:
        if "auto_track" not in tracked_cols:
            batch_op.add_column(sa.Column("auto_track", sa.Integer(), nullable=False, server_default="0"))
        if "auto_track_account_id" not in tracked_cols:
            batch_op.add_column(sa.Column("auto_track_account_id", sa.Integer(), nullable=True))
        if "last_auto_pickup_at" not in tracked_cols:
            batch_op.add_column(sa.Column("last_auto_pickup_at", sa.DateTime(), nullable=True))
        if "last_auto_error" not in tracked_cols:
            batch_op.add_column(sa.Column("last_auto_error", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tracked_users", schema=None) as batch_op:
        batch_op.drop_column("last_auto_error")
        batch_op.drop_column("last_auto_pickup_at")
        batch_op.drop_column("auto_track_account_id")
        batch_op.drop_column("auto_track")
    op.drop_index("ix_ignored_notes_note_id", table_name="ignored_notes")
    op.drop_index("ix_ignored_notes_user_id", table_name="ignored_notes")
    op.drop_table("ignored_notes")
