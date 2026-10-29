"""add mini user groups, group codes, points and checkins

Revision ID: d6b8f03a4c12
Revises: c9a4e2f17d63
Create Date: 2026-10-28 11:05:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd6b8f03a4c12'
down_revision: Union[str, None] = 'c9a4e2f17d63'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "wechat_mini_user_groups" not in tables:
        op.create_table(
            "wechat_mini_user_groups",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("account_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("remark", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("account_id", "name", name="uq_wechat_mini_group_name"),
        )
        op.create_index("ix_wechat_mini_user_groups_account_id", "wechat_mini_user_groups", ["account_id"])

    if "wechat_mini_user_group_members" not in tables:
        op.create_table(
            "wechat_mini_user_group_members",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("group_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("group_id", "user_id", name="uq_wechat_mini_group_member"),
        )
        op.create_index("ix_wechat_mini_user_group_members_group_id", "wechat_mini_user_group_members", ["group_id"])
        op.create_index("ix_wechat_mini_user_group_members_user_id", "wechat_mini_user_group_members", ["user_id"])

    if "wechat_mini_group_codes" not in tables:
        op.create_table(
            "wechat_mini_group_codes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("group_id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("max_uses", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_wechat_mini_group_codes_group_id", "wechat_mini_group_codes", ["group_id"])
        op.create_index("ix_wechat_mini_group_codes_code", "wechat_mini_group_codes", ["code"], unique=True)

    if "wechat_mini_point_accounts" not in tables:
        op.create_table(
            "wechat_mini_point_accounts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("balance", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_earned", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_wechat_mini_point_accounts_user_id", "wechat_mini_point_accounts", ["user_id"], unique=True)

    if "wechat_mini_point_logs" not in tables:
        op.create_table(
            "wechat_mini_point_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("delta", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("balance_after", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("reason", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_wechat_mini_point_logs_user_id", "wechat_mini_point_logs", ["user_id"])

    if "wechat_mini_checkins" not in tables:
        op.create_table(
            "wechat_mini_checkins",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("checkin_date", sa.String(length=10), nullable=False),
            sa.Column("points", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("user_id", "checkin_date", name="uq_wechat_mini_checkin"),
        )
        op.create_index("ix_wechat_mini_checkins_user_id", "wechat_mini_checkins", ["user_id"])
        op.create_index("ix_wechat_mini_checkins_checkin_date", "wechat_mini_checkins", ["checkin_date"])


def downgrade() -> None:
    for table in (
        "wechat_mini_checkins",
        "wechat_mini_point_logs",
        "wechat_mini_point_accounts",
        "wechat_mini_group_codes",
        "wechat_mini_user_group_members",
        "wechat_mini_user_groups",
    ):
        op.drop_table(table)
