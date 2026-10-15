"""add blogger_notes table

Revision ID: aa10b20c3d41
Revises: e716e37aa5c1
Create Date: 2026-10-14
"""
from alembic import op
import sqlalchemy as sa

revision = "aa10b20c3d41"
down_revision = "b8c1e7a2f9d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "blogger_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("platform_account_id", sa.Integer(), nullable=True),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("blogger_note_id", sa.String(length=128), nullable=False),
        sa.Column("author_id", sa.String(length=64), nullable=True),
        sa.Column("author_name", sa.String(length=128), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("cover_url", sa.Text(), nullable=True),
        sa.Column("image_urls", sa.JSON(), nullable=True),
        sa.Column("video_url", sa.Text(), nullable=True),
        sa.Column("note_url", sa.Text(), nullable=True),
        sa.Column("in_content_library", sa.Boolean(), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "blogger_note_id", name="uq_blogger_user_note"),
    )
    op.create_index("ix_blogger_notes_user_id", "blogger_notes", ["user_id"])
    op.create_index("ix_blogger_notes_blogger_note_id", "blogger_notes", ["blogger_note_id"])
    op.create_index("ix_blogger_notes_author_id", "blogger_notes", ["author_id"])


def downgrade() -> None:
    op.drop_table("blogger_notes")
