"""Add Telegram ingest columns for group-message quick-save polling."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "c9d1e2f3a4b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "telegram_settings" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("telegram_settings")}
    if "ingest_enabled" not in cols:
        op.add_column(
            "telegram_settings",
            sa.Column("ingest_enabled", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        )
    if "ingest_chat_ids" not in cols:
        # MySQL TEXT 不能带 DEFAULT，允许 NULL，读侧按空串处理
        op.add_column(
            "telegram_settings",
            sa.Column("ingest_chat_ids", sa.Text(), nullable=True),
        )
    if "ingest_offset" not in cols:
        op.add_column(
            "telegram_settings",
            sa.Column("ingest_offset", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "telegram_settings" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("telegram_settings")}
    for name in ("ingest_offset", "ingest_chat_ids", "ingest_enabled"):
        if name in cols:
            op.drop_column("telegram_settings", name)
