"""Repair job must always leave running (progress 100% cannot stick)."""

from backend.app.api import notes as notes_api


def _seed_job(task_id: str, user_id: int = 1, total: int = 2) -> None:
    with notes_api._expired_scan_lock:
        notes_api._REPAIR_JOBS[task_id] = {
            "status": "running",
            "task_id": task_id,
            "user_id": user_id,
            "started_at": 0.0,
            "total": total,
            "processed": 0,
            "notes": 0,
            "updated": 0,
            "failed_notes": [],
            "remaining": total,
            "progress": 0,
            "error": "",
        }


def test_repair_job_terminal_status_written_even_if_close_fails(monkeypatch):
    task_id = "repair-terminal-1"
    _seed_job(task_id, user_id=7, total=3)

    class _FakeDb:
        def close(self):
            raise RuntimeError("close boom")

        def get(self, *args, **kwargs):
            return None

        def rollback(self):
            return None

    monkeypatch.setattr(
        "backend.app.core.database.SessionLocal",
        lambda: _FakeDb(),
    )

    notes_api._run_repair_job(task_id, user_id=7, note_ids=[11, 12, 13])

    with notes_api._expired_scan_lock:
        job = notes_api._REPAIR_JOBS[task_id]

    assert job["status"] == "done"
    assert job["processed"] == 3
    assert job["progress"] == 100
    assert job.get("finished_at")


def test_repair_job_last_item_marks_done_with_progress(monkeypatch):
    task_id = "repair-terminal-2"
    _seed_job(task_id, user_id=3, total=1)

    class _FakeDb:
        def close(self):
            return None

        def get(self, *args, **kwargs):
            return None

        def rollback(self):
            return None

    monkeypatch.setattr(
        "backend.app.core.database.SessionLocal",
        lambda: _FakeDb(),
    )

    notes_api._run_repair_job(task_id, user_id=3, note_ids=[99])

    with notes_api._expired_scan_lock:
        job = notes_api._REPAIR_JOBS[task_id]

    assert job["status"] == "done"
    assert job["processed"] == 1
    assert job["progress"] == 100
