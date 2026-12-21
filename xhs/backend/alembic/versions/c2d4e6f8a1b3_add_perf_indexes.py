"""add P1 performance indexes for api_logs, notes, telegram_sync_items

Revision ID: c2d4e6f8a1b3
Revises: b8c1d2e3f4a5
Create Date: 2026-12-21 18:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2d4e6f8a1b3"
down_revision: Union[str, None] = "b8c1d2e3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEXES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("api_logs", "ix_api_logs_created_at", ("created_at",)),
    ("notes", "ix_notes_user_deleted_created", ("user_id", "deleted_at", "created_at")),
    ("telegram_sync_items", "ix_telegram_sync_items_status_created_at", ("status", "created_at")),
    ("telegram_sync_items", "ix_telegram_sync_items_asset_status", ("asset_id", "status")),
)


def _index_names(inspector, table: str) -> set[str]:
    try:
        return {idx["name"] for idx in inspector.get_indexes(table) if idx.get("name")}
    except Exception:
        return set()


def _add_index(bind, table: str, name: str, columns: tuple[str, ...]) -> None:
    inspector = sa.inspect(bind)
    if not inspector.has_table(table) or name in _index_names(inspector, table):
        return
    if bind.dialect.name == "mysql":
        # 在线 DDL：不锁表读写；元数据锁最多等待 5 秒，拿不到就失败重试，避免阻塞线上请求。
        bind.execute(sa.text("SET SESSION lock_wait_timeout = 5"))
        cols = ", ".join(f"`{column}`" for column in columns)
        bind.execute(
            sa.text(
                f"ALTER TABLE `{table}` ADD INDEX `{name}` ({cols}), "
                "ALGORITHM=INPLACE, LOCK=NONE"
            )
        )
    else:
        op.create_index(name, table, list(columns), unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    for table, name, columns in _INDEXES:
        _add_index(bind, table, name, columns)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table, name, _columns in reversed(_INDEXES):
        if not inspector.has_table(table) or name not in _index_names(inspector, table):
            continue
        if bind.dialect.name == "mysql":
            bind.execute(sa.text("SET SESSION lock_wait_timeout = 5"))
            bind.execute(
                sa.text(
                    f"ALTER TABLE `{table}` DROP INDEX `{name}`, "
                    "ALGORITHM=INPLACE, LOCK=NONE"
                )
            )
        else:
            op.drop_index(name, table_name=table)
