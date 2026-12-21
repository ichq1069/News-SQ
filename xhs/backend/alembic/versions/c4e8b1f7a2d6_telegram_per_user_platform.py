"""telegram settings per user and per platform chats

Revision ID: c4e8b1f7a2d6
Revises: a9f2c1d4b7e8
Create Date: 2026-10-19 22:45:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4e8b1f7a2d6'
down_revision: Union[str, None] = 'a9f2c1d4b7e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CHAT_COLUMNS = ("chat_id_xhs", "chat_id_douyin", "chat_id_ins", "chat_id_x", "chat_id_weibo")


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return False
    return any(col["name"] == column for col in inspector.get_columns(table))


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "telegram_settings" not in inspector.get_table_names():
        return
    if not _has_column("telegram_settings", "user_id"):
        op.add_column("telegram_settings", sa.Column("user_id", sa.Integer(), nullable=True))
        op.create_index(
            "ix_telegram_settings_user_id",
            "telegram_settings",
            ["user_id"],
            unique=True,
        )
    for name in CHAT_COLUMNS:
        if not _has_column("telegram_settings", name):
            op.add_column(
                "telegram_settings",
                sa.Column(name, sa.String(length=64), nullable=False, server_default=""),
            )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "telegram_settings" not in inspector.get_table_names():
        return
    for name in CHAT_COLUMNS:
        if _has_column("telegram_settings", name):
            op.drop_column("telegram_settings", name)
    if _has_column("telegram_settings", "user_id"):
        op.drop_index("ix_telegram_settings_user_id", table_name="telegram_settings")
        op.drop_column("telegram_settings", "user_id")
