"""mini permissions points rules and qr actions

Revision ID: a3f9c1d2b6e4
Revises: b7c2d4e6f8a1
Create Date: 2026-10-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a3f9c1d2b6e4"
down_revision = "b7c2d4e6f8a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "wechat_subscribe_consents" in tables:
        op.add_column("wechat_subscribe_consents", sa.Column("quota", sa.Integer(), nullable=False, server_default="0"))
    if "wechat_album_bindings" in tables:
        op.add_column("wechat_album_bindings", sa.Column("group_ids", sa.JSON(), nullable=True))
    if "wechat_mini_pages" in tables:
        op.add_column("wechat_mini_pages", sa.Column("access_groups", sa.JSON(), nullable=True))
    if "wechat_qrcodes" in tables:
        op.add_column("wechat_qrcodes", sa.Column("action_type", sa.String(length=24), nullable=False, server_default="album"))
        op.add_column("wechat_qrcodes", sa.Column("action_config", sa.JSON(), nullable=True))
    op.create_table(
        "wechat_mini_growth_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), nullable=False, unique=True),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_wechat_mini_growth_configs_account_id", "wechat_mini_growth_configs", ["account_id"], unique=True)
    op.create_table(
        "wechat_mini_invites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inviter_id", sa.Integer(), nullable=False),
        sa.Column("invitee_id", sa.Integer(), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("invitee_id", name="uq_wechat_mini_invite_invitee"),
    )
    op.create_index("ix_wechat_mini_invites_inviter_id", "wechat_mini_invites", ["inviter_id"])
    op.create_index("ix_wechat_mini_invites_invitee_id", "wechat_mini_invites", ["invitee_id"])


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "wechat_mini_invites" in tables:
        op.drop_index("ix_wechat_mini_invites_invitee_id", table_name="wechat_mini_invites")
        op.drop_index("ix_wechat_mini_invites_inviter_id", table_name="wechat_mini_invites")
        op.drop_table("wechat_mini_invites")
    if "wechat_mini_growth_configs" in tables:
        op.drop_index("ix_wechat_mini_growth_configs_account_id", table_name="wechat_mini_growth_configs")
        op.drop_table("wechat_mini_growth_configs")
    if "wechat_qrcodes" in tables:
        op.drop_column("wechat_qrcodes", "action_config")
        op.drop_column("wechat_qrcodes", "action_type")
    if "wechat_mini_pages" in tables:
        op.drop_column("wechat_mini_pages", "access_groups")
    if "wechat_album_bindings" in tables:
        op.drop_column("wechat_album_bindings", "group_ids")
    if "wechat_subscribe_consents" in tables:
        op.drop_column("wechat_subscribe_consents", "quota")
