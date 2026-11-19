"""add draft template/qrcode schedule fields and task log draft_id

Revision ID: c9d1e2f3a4b5
Revises: a8c1e5f72b90
Create Date: 2026-11-20 12:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c9d1e2f3a4b5'
down_revision: Union[str, None] = 'a8c1e5f72b90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("wechat_draft_templates"):
        op.create_table(
            "wechat_draft_templates",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("account_id", sa.Integer(), sa.ForeignKey("wechat_accounts.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("layout", sa.String(length=16), nullable=False, server_default="big_multi"),
            sa.Column("columns", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("title_template", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("blocks", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_wechat_draft_templates_account_id", "wechat_draft_templates", ["account_id"])
        op.create_index("ix_wechat_draft_templates_user_id", "wechat_draft_templates", ["user_id"])

    if inspector.has_table("wechat_draft_schedules"):
        cols = {c["name"] for c in inspector.get_columns("wechat_draft_schedules")}
        if "qrcode_id" not in cols:
            op.add_column(
                "wechat_draft_schedules",
                sa.Column("qrcode_id", sa.Integer(), nullable=True),
            )
            op.create_foreign_key(
                "fk_wechat_draft_schedules_qrcode_id",
                "wechat_draft_schedules",
                "wechat_qrcodes",
                ["qrcode_id"],
                ["id"],
            )
            op.create_index(
                "ix_wechat_draft_schedules_qrcode_id",
                "wechat_draft_schedules",
                ["qrcode_id"],
            )
        if "template_id" not in cols:
            op.add_column(
                "wechat_draft_schedules",
                sa.Column("template_id", sa.Integer(), nullable=True),
            )
            op.create_foreign_key(
                "fk_wechat_draft_schedules_template_id",
                "wechat_draft_schedules",
                "wechat_draft_templates",
                ["template_id"],
                ["id"],
            )
            op.create_index(
                "ix_wechat_draft_schedules_template_id",
                "wechat_draft_schedules",
                ["template_id"],
            )

    if inspector.has_table("wechat_draft_task_logs"):
        cols = {c["name"] for c in inspector.get_columns("wechat_draft_task_logs")}
        if "draft_id" not in cols:
            op.add_column(
                "wechat_draft_task_logs",
                sa.Column("draft_id", sa.Integer(), nullable=True),
            )
            op.create_foreign_key(
                "fk_wechat_draft_task_logs_draft_id",
                "wechat_draft_task_logs",
                "wechat_drafts",
                ["draft_id"],
                ["id"],
            )
            op.create_index(
                "ix_wechat_draft_task_logs_draft_id",
                "wechat_draft_task_logs",
                ["draft_id"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("wechat_draft_task_logs"):
        cols = {c["name"] for c in inspector.get_columns("wechat_draft_task_logs")}
        if "draft_id" in cols:
            op.drop_index("ix_wechat_draft_task_logs_draft_id", table_name="wechat_draft_task_logs")
            op.drop_column("wechat_draft_task_logs", "draft_id")

    if inspector.has_table("wechat_draft_schedules"):
        cols = {c["name"] for c in inspector.get_columns("wechat_draft_schedules")}
        if "template_id" in cols:
            op.drop_index("ix_wechat_draft_schedules_template_id", table_name="wechat_draft_schedules")
            op.drop_column("wechat_draft_schedules", "template_id")
        if "qrcode_id" in cols:
            op.drop_index("ix_wechat_draft_schedules_qrcode_id", table_name="wechat_draft_schedules")
            op.drop_column("wechat_draft_schedules", "qrcode_id")

    if inspector.has_table("wechat_draft_templates"):
        op.drop_table("wechat_draft_templates")
