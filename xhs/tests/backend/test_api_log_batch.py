from __future__ import annotations

import queue
from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app import api_log_middleware
from backend.app.core.database import Base
from backend.app.core.time import shanghai_now
from backend.app.models import ApiLog


def _session(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'apilog.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_prune_api_logs_removes_expired_and_overflow(tmp_path, monkeypatch):
    db = _session(tmp_path)
    try:
        now = shanghai_now()
        db.add_all(
            [
                ApiLog(endpoint="GET /old", created_at=now - timedelta(days=2)),
                ApiLog(endpoint="GET /keep-1", created_at=now),
                ApiLog(endpoint="GET /keep-2", created_at=now),
            ]
        )
        db.commit()
        monkeypatch.setattr(api_log_middleware, "_MAX_ROWS", 1)
        deleted = api_log_middleware.prune_api_logs(db)
        assert deleted == 2
        assert [row.endpoint for row in db.query(ApiLog).all()] == ["GET /keep-2"]
    finally:
        db.close()


def test_write_api_log_batch_inserts_rows(tmp_path, monkeypatch):
    TestingSession = sessionmaker(bind=create_engine(
        f"sqlite:///{tmp_path / 'apilog-batch.db'}", connect_args={"check_same_thread": False}
    ))
    Base.metadata.create_all(TestingSession.kw["bind"])
    monkeypatch.setattr(api_log_middleware, "SessionLocal", TestingSession)

    now = shanghai_now()
    api_log_middleware._write_api_log_batch(
        [
            {
                "user_id": None,
                "platform": None,
                "endpoint": "GET /api/notes",
                "status": "success",
                "meta": {"status_code": 200, "duration_ms": 12},
                "created_at": now,
            },
            {
                "user_id": None,
                "platform": None,
                "endpoint": "POST /api/notes",
                "status": "error",
                "meta": {"status_code": 500},
                "created_at": now,
            },
        ]
    )
    db = TestingSession()
    try:
        rows = db.query(ApiLog).order_by(ApiLog.id.asc()).all()
        assert [row.endpoint for row in rows] == ["GET /api/notes", "POST /api/notes"]
        assert rows[1].status == "error"
    finally:
        db.close()


def test_enqueue_api_log_drops_when_queue_full(monkeypatch):
    full_queue: "queue.Queue[dict]" = queue.Queue(maxsize=1)
    full_queue.put({"endpoint": "prefill"})
    monkeypatch.setattr(api_log_middleware, "_API_LOG_QUEUE", full_queue)
    monkeypatch.setattr(api_log_middleware, "_ensure_api_log_writer", lambda: None)
    assert api_log_middleware.enqueue_api_log({"endpoint": "dropped"}) is False
