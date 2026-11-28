"""Add wechat_app_login_challenges."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c3e5a7b9d1f2"
down_revision = "b1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "wechat_app_login_challenges" in inspector.get_table_names():
        return
    op.create_table(
        "wechat_app_login_challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("method", sa.String(length=16), nullable=False, server_default="qrcode"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("token_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("public_id", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("bound_uid", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("subject_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("code_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("code_prev_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("code_expires_at", sa.DateTime(), nullable=True),
        sa.Column("code_prev_expires_at", sa.DateTime(), nullable=True),
        sa.Column("code_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_ip", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("ua_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_wechat_app_login_challenges_token_hash", "wechat_app_login_challenges", ["token_hash"])
    op.create_index("ix_wechat_app_login_challenges_public_id", "wechat_app_login_challenges", ["public_id"])
    op.create_index(
        "ix_wechat_app_login_challenges_status",
        "wechat_app_login_challenges",
        ["status", "expires_at"],
    )
    op.create_index("ix_wechat_app_login_challenges_bound_uid", "wechat_app_login_challenges", ["bound_uid"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "wechat_app_login_challenges" not in inspector.get_table_names():
        return
    op.drop_index("ix_wechat_app_login_challenges_bound_uid", table_name="wechat_app_login_challenges")
    op.drop_index("ix_wechat_app_login_challenges_status", table_name="wechat_app_login_challenges")
    op.drop_index("ix_wechat_app_login_challenges_public_id", table_name="wechat_app_login_challenges")
    op.drop_index("ix_wechat_app_login_challenges_token_hash", table_name="wechat_app_login_challenges")
    op.drop_table("wechat_app_login_challenges")
