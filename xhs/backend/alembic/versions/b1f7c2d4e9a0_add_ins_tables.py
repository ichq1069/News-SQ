"""add instagram settings, crawl jobs and items

Revision ID: b1f7c2d4e9a0
Revises: a3e8d1c57f26
Create Date: 2026-10-18 18:10:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b1f7c2d4e9a0'
down_revision: Union[str, None] = 'a3e8d1c57f26'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _ensure_index(name: str, table: str, columns: list[str]) -> None:
    existing = {ix["name"] for ix in sa.inspect(op.get_bind()).get_indexes(table)}
    if name not in existing:
        op.create_index(name, table, columns)


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(col["name"] == column for col in inspector.get_columns(table))


def upgrade() -> None:
    if _has_table("telegram_settings") and not _has_column("telegram_settings", "ins_auto_sync"):
        op.add_column(
            "telegram_settings",
            sa.Column("ins_auto_sync", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    if not _has_table("ins_settings"):
        op.create_table(
            "ins_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("proxy", sa.String(length=512), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not _has_table("ins_crawl_jobs"):
        op.create_table(
            "ins_crawl_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("account_id", sa.Integer(), sa.ForeignKey("platform_accounts.id"), nullable=False),
            sa.Column("username", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("succeeded", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )
        _ensure_index("ix_ins_crawl_jobs_user_id", "ins_crawl_jobs", ["user_id"])
        _ensure_index("ix_ins_crawl_jobs_account_id", "ins_crawl_jobs", ["account_id"])
        _ensure_index("ix_ins_crawl_jobs_username", "ins_crawl_jobs", ["username"])
        _ensure_index("ix_ins_crawl_jobs_status", "ins_crawl_jobs", ["status"])
        _ensure_index("ix_ins_crawl_jobs_created_at", "ins_crawl_jobs", ["created_at"])

    if not _has_table("ins_crawl_items"):
        op.create_table(
            "ins_crawl_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("ins_crawl_jobs.id"), nullable=False),
            sa.Column("shortcode", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("url", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("note_id", sa.Integer(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        _ensure_index("ix_ins_crawl_items_job_id", "ins_crawl_items", ["job_id"])
        _ensure_index("ix_ins_crawl_items_shortcode", "ins_crawl_items", ["shortcode"])
        _ensure_index("ix_ins_crawl_items_status", "ins_crawl_items", ["status"])


def downgrade() -> None:
    if _has_table("telegram_settings") and _has_column("telegram_settings", "ins_auto_sync"):
        op.drop_column("telegram_settings", "ins_auto_sync")
    if _has_table("ins_crawl_items"):
        op.drop_table("ins_crawl_items")
    if _has_table("ins_crawl_jobs"):
        op.drop_table("ins_crawl_jobs")
    if _has_table("ins_settings"):
        op.drop_table("ins_settings")
