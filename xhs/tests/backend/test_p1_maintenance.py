from __future__ import annotations

import gzip
import json
import os
from datetime import timedelta
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from backend.app.core.time import shanghai_now
from backend.app.scripts import prune_telegram_sync_items as prune


def _alembic_config(db_url: str):
    from alembic.config import Config

    cfg = Config(
        os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "..", "backend", "alembic.ini")
        )
    )
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_p1_index_migration_creates_expected_indexes(tmp_path):
    from alembic import command

    db_url = f"sqlite:///{tmp_path / 'p1-indexes.db'}"
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "b8c1d2e3f4a5")

    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE telegram_sync_items ("
                "id INTEGER PRIMARY KEY, batch_id INTEGER NOT NULL, asset_id INTEGER NOT NULL, "
                "note_id INTEGER, status VARCHAR(16) NOT NULL, error TEXT, "
                "message_id VARCHAR(64), file_id VARCHAR(512), created_at DATETIME NOT NULL)"
            )
        )
    command.upgrade(cfg, "head")
    inspector = inspect(engine)

    def index_names(table: str) -> set[str]:
        return {idx["name"] for idx in inspector.get_indexes(table)}

    assert "ix_api_logs_created_at" in index_names("api_logs")
    assert "ix_notes_user_deleted_created" in index_names("notes")
    assert "ix_telegram_sync_items_status_created_at" in index_names("telegram_sync_items")
    assert "ix_telegram_sync_items_asset_status" in index_names("telegram_sync_items")
    engine.dispose()


def _sync_table_engine(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE telegram_sync_items ("
                "id INTEGER PRIMARY KEY, batch_id INTEGER NOT NULL, asset_id INTEGER NOT NULL, "
                "note_id INTEGER, status VARCHAR(16) NOT NULL, error TEXT, "
                "message_id VARCHAR(64), file_id VARCHAR(512), created_at DATETIME NOT NULL)"
            )
        )
    return engine


def test_prune_telegram_sync_items_dry_run_and_execute(tmp_path):
    engine = _sync_table_engine(tmp_path / "sync.db")
    now = shanghai_now()
    old = now - timedelta(days=20)
    recent = now - timedelta(days=1)
    rows = [
        (1, 10, 100, 1000, "failed", "Bad Request: PHOTO_INVALID_DIMENSIONS", None, None, old),
        (2, 10, 101, 1001, "failed", "Bad Request: can't parse entities", "11", None, old),
        (3, 11, 102, 1002, "failed", "Not Found", None, "file-3", old),
        (4, 12, 103, 1003, "failed", "Bad Gateway", None, None, recent),
        (5, 10, 104, 1004, "success", None, "12", "file-4", old),
        (6, 10, 105, 1005, "skipped", None, None, None, old),
    ]
    with engine.begin() as conn:
        for row in rows:
            conn.execute(
                text(
                    "INSERT INTO telegram_sync_items "
                    "(id, batch_id, asset_id, note_id, status, error, message_id, file_id, created_at) "
                    "VALUES (:id, :batch_id, :asset_id, :note_id, :status, :error, :message_id, :file_id, :created_at)"
                ),
                {
                    "id": row[0],
                    "batch_id": row[1],
                    "asset_id": row[2],
                    "note_id": row[3],
                    "status": row[4],
                    "error": row[5],
                    "message_id": row[6],
                    "file_id": row[7],
                    "created_at": row[8],
                },
            )

    dry = prune.run_prune(engine, days=14, now=now, execute=False)
    assert dry["candidates"] == 3
    assert dry["deleted"] == 0

    archive = tmp_path / "archive" / "failed-items.jsonl.gz"
    summary = prune.run_prune(
        engine,
        days=14,
        batch_size=2,
        sleep_seconds=0,
        archive_path=archive,
        execute=True,
        now=now,
    )
    assert summary["candidates"] == 3
    assert summary["deleted"] == 3
    assert summary["remaining_old_failed"] == 0
    assert archive.exists()
    meta_path = Path(str(archive) + ".meta.json")
    assert meta_path.exists()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["rows"] == 3
    with gzip.open(archive, "rt", encoding="utf-8") as fh:
        archived = [json.loads(line) for line in fh if line.strip()]
    assert [item["id"] for item in archived] == [1, 2, 3]
    assert all(item["status"] == "failed" for item in archived)
    assert archived[0]["batch_id"] == 10 and archived[2]["file_id"] == "file-3"

    with engine.connect() as conn:
        remaining_ids = [
            int(row[0])
            for row in conn.execute(text("SELECT id FROM telegram_sync_items ORDER BY id")).fetchall()
        ]
    assert remaining_ids == [4, 5, 6]

    again = prune.run_prune(
        engine,
        days=14,
        archive_path=tmp_path / "archive" / "again.jsonl.gz",
        execute=True,
        now=now,
    )
    assert again["candidates"] == 0
    assert again["deleted"] == 0
    engine.dispose()
