"""add xhs_token to note_assets for direct xhs original lookup

Revision ID: b8c1d2e3f4a5
Revises: f4b7c2d9e1a8
Create Date: 2026-12-10 10:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b8c1d2e3f4a5'
down_revision: Union[str, None] = 'f4b7c2d9e1a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("note_assets"):
        return
    cols = {c["name"] for c in inspector.get_columns("note_assets")}
    if "xhs_token" not in cols:
        op.add_column(
            "note_assets",
            sa.Column("xhs_token", sa.String(length=80), nullable=True),
        )
        op.create_index(
            "ix_note_assets_xhs_token", "note_assets", ["xhs_token"], unique=False
        )
    _backfill_tokens(bind)


def _backfill_tokens(bind) -> None:
    """为历史 xhs 图片资产从 url 中抽取并回填 xhs_token。"""
    try:
        from backend.app.services.url_clean import extract_xhs_token
    except Exception:
        return
    rows = bind.execute(
        sa.text(
            "SELECT a.id, a.url FROM note_assets a "
            "JOIN notes n ON n.id = a.note_id "
            "WHERE a.asset_type = 'image' "
            "AND n.platform IN ('xhs', 'xiaohongshu') "
            "AND (a.xhs_token IS NULL OR a.xhs_token = '') "
            "AND a.url LIKE '%xhscdn.com/%'"
        )
    ).fetchall()
    updates = []
    for row in rows:
        token = extract_xhs_token(row.url or "")
        if token:
            updates.append({"i": row.id, "t": token})
    for item in updates:
        bind.execute(
            sa.text("UPDATE note_assets SET xhs_token = :t WHERE id = :i"),
            item,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("note_assets"):
        return
    cols = {c["name"] for c in inspector.get_columns("note_assets")}
    if "xhs_token" in cols:
        op.drop_index("ix_note_assets_xhs_token", table_name="note_assets")
        op.drop_column("note_assets", "xhs_token")
