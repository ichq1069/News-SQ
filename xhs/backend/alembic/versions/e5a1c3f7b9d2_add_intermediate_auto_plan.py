"""Add auto_plan_enabled to stb_intermediate_settings."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e5a1c3f7b9d2"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "stb_intermediate_settings" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("stb_intermediate_settings")}
    if "auto_plan_enabled" not in cols:
        op.add_column(
            "stb_intermediate_settings",
            sa.Column("auto_plan_enabled", sa.Integer(), nullable=False, server_default="1"),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "stb_intermediate_settings" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("stb_intermediate_settings")}
    if "auto_plan_enabled" in cols:
        op.drop_column("stb_intermediate_settings", "auto_plan_enabled")
