"""中间库未来 7 天补录规划：service 逻辑 + 路由注册。"""

from __future__ import annotations

import importlib
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeRow:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeDB:
    def __init__(self, rows=None, settings=None):
        self.rows = list(rows or [])
        self.settings = settings or {
            "publish_hour": 3,
            "publish_minute": 0,
            "batch_size": 2,
            "auto_plan_enabled": 1,
            "updated_at": None,
        }
        self.committed = 0
        self.rolled_back = 0

    def scalars(self, stmt):
        if hasattr(stmt, "all"):
            return stmt
        raise NotImplementedError(f"unexpected scalars stmt: {stmt!r}")

    def scalar(self, stmt):
        return 0

    def get(self, model, pk):
        for row in self.rows:
            if getattr(row, "id", None) == pk:
                return row
        return None

    def add(self, row):
        self.rows.append(row)

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def refresh(self, row):
        return row


def test_plan_window_days_has_seven():
    from backend.app.services.stb_intermediate import plan_window_days

    days = plan_window_days(today=date(2026, 11, 24))
    assert len(days) == 7
    assert days[0] == "2026-11-24"
    assert days[-1] == "2026-11-30"


def test_auto_plan_assigns_unscheduled_by_note_group(monkeypatch):
    from backend.app.services import stb_intermediate as svc

    today = date(2026, 11, 24)
    days = svc.plan_window_days(today=today)

    def fake_shanghai_now():
        class DT:
            @classmethod
            def date(cls):
                return today

            def strftime(self, fmt):
                return today.strftime(fmt)

        # shanghai_now() 返回 datetime；兼容 .date()
        from datetime import datetime

        return datetime(today.year, today.month, today.day, 3, 0, 0)

    monkeypatch.setattr(svc, "shanghai_now", fake_shanghai_now)
    monkeypatch.setattr(
        svc,
        "get_settings",
        lambda db: {
            "publish_hour": 3,
            "publish_minute": 0,
            "batch_size": 2,
            "auto_plan_enabled": 1,
            "updated_at": None,
        },
    )

    # 4 条同 note A，2 条同 note B
    rows = []
    for i in range(4):
        rows.append(
            FakeRow(
                id=i + 1,
                status="pending",
                scheduled_day=None,
                album_id="al1",
                note_id="noteA",
                created_at=f"2026-11-0{i+1}",
            )
        )
    for i in range(2):
        rows.append(
            FakeRow(
                id=10 + i,
                status="pending",
                scheduled_day=None,
                album_id="al1",
                note_id="noteB",
                created_at=f"2026-11-1{i+1}",
            )
        )

    db = FakeDB(rows=rows)

    # 模拟 _unscheduled_pool 与 existing counts 的查询
    def fake_scalars_pool(stmt):
        class S:
            def all(self):
                return [r for r in db.rows if r.status == "pending" and r.scheduled_day is None]

            def order_by(self, *a, **k):
                return self

            def limit(self, *a, **k):
                return self

        return S()

    # 更直接：monkeypatch 内部取池与已排期
    monkeypatch.setattr(svc, "_unscheduled_pool", lambda session: [r for r in db.rows if r.scheduled_day is None and r.status == "pending"])

    class ExistingS:
        def __init__(self, items):
            self._items = items

        def all(self):
            return self._items

    def fake_scalars(stmt):
        return ExistingS([])

    monkeypatch.setattr(db, "scalars", fake_scalars)

    result = svc.auto_plan(db, batch_size=2)

    # day0: noteA 前2；day1: noteA 后2；day2: noteB 2
    by_day = {d["day"]: d["count"] for d in result["days"]}
    assert result["assigned"] == 6
    assert by_day[days[0]] == 2
    assert by_day[days[1]] == 2
    assert by_day[days[2]] == 2
    # noteA 不拆到 day0 与 day2 混 B —— day0/day1 都是 A
    day0_ids = [r.id for r in db.rows if r.scheduled_day == days[0]]
    day1_ids = [r.id for r in db.rows if r.scheduled_day == days[1]]
    assert set(day0_ids).issubset({1, 2, 3, 4})
    assert set(day1_ids).issubset({1, 2, 3, 4})
    assert db.committed == 1


def test_swap_requires_unscheduled_replacement(monkeypatch):
    from datetime import datetime

    from backend.app.services import stb_intermediate as svc

    monkeypatch.setattr(svc, "shanghai_now", lambda: datetime(2026, 11, 24, 3, 0, 0))

    item = FakeRow(id=1, status="pending", scheduled_day="2026-11-24")
    repl_ok = FakeRow(id=2, status="pending", scheduled_day=None)
    repl_sched = FakeRow(id=3, status="pending", scheduled_day="2026-11-25")
    repl_pub = FakeRow(id=4, status="published", scheduled_day=None)

    db_map = {1: item, 2: repl_ok, 3: repl_sched, 4: repl_pub}
    db = FakeDB(rows=list(db_map.values()))

    result = svc.swap_item(db, item_id=1, replacement_id=2)
    assert result["ok"] is True
    assert item.scheduled_day is None
    assert repl_ok.scheduled_day == "2026-11-24"

    item.scheduled_day = "2026-11-24"
    repl_ok.scheduled_day = None
    with pytest.raises(svc.PlanError):
        svc.swap_item(db, item_id=1, replacement_id=3)
    with pytest.raises(svc.PlanError):
        svc.swap_item(db, item_id=1, replacement_id=4)
    with pytest.raises(svc.PlanError):
        svc.swap_item(db, item_id=1, replacement_id=1)


def test_reschedule_window_and_unschedule():
    from backend.app.services import stb_intermediate as svc
    from datetime import datetime

    class DT(datetime):
        @classmethod
        def date(cls):
            return date(2026, 11, 24)

    # monkeypatch shanghai_now
    import backend.app.services.stb_intermediate as mod

    original = mod.shanghai_now
    mod.shanghai_now = lambda: datetime(2026, 11, 24, 3, 0, 0)
    try:
        row = FakeRow(id=9, status="pending", scheduled_day=None)
        db = FakeDB(rows=[row])
        with pytest.raises(svc.PlanError):
            svc.reschedule_item(db, item_id=9, day="2026-12-01")  # 超窗 +7
        with pytest.raises(svc.PlanError):
            svc.reschedule_item(db, item_id=9, day="2026-11-23")  # 昨天
        out = svc.reschedule_item(db, item_id=9, day="2026-11-26")
        assert out["day"] == "2026-11-26"
        assert row.scheduled_day == "2026-11-26"
        out2 = svc.unschedule_item(db, item_id=9)
        assert row.scheduled_day is None
        assert out2["affected_days"] == ["2026-11-26"]
        # 非 pending
        row.status = "failed"
        with pytest.raises(svc.PlanError):
            svc.unschedule_item(db, item_id=9)
    finally:
        mod.shanghai_now = original


def test_plan_routes_registered():
    mod = importlib.import_module("backend.app.api.stb_admin")
    paths = set()
    for route in getattr(mod.router, "routes", []):
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", set()) or set()
        for m in methods:
            paths.add(f"{m} {path}")
    assert "GET /stb-admin/intermediate/plan" in paths
    assert "GET /stb-admin/intermediate/plan/pool" in paths
    assert "POST /stb-admin/intermediate/plan/auto" in paths
    assert "POST /stb-admin/intermediate/plan/swap" in paths
    assert "POST /stb-admin/intermediate/plan/reschedule" in paths
    assert "POST /stb-admin/intermediate/plan/unschedule" in paths


def test_due_rows_respects_future_schedule(monkeypatch):
    """未来排期不应进入今日补入；今日/空排期可入选。"""
    from backend.app.services import stb_intermediate as svc

    today = date(2026, 11, 24)
    today_key = today.isoformat()
    future = (today + timedelta(days=2)).isoformat()
    rows = [
        FakeRow(id=1, status="pending", scheduled_day=None, album_id="a", note_id="n1"),
        FakeRow(id=2, status="pending", scheduled_day=today_key, album_id="a", note_id="n2"),
        FakeRow(id=3, status="pending", scheduled_day=future, album_id="a", note_id="n3"),
    ]

    class S:
        def __init__(self, items):
            self._items = items

        def all(self):
            return self._items

        def order_by(self, *a, **k):
            return self

    monkeypatch.setattr(svc, "_pending_query", lambda album_id="": S(rows))
    monkeypatch.setattr(svc, "shanghai_now", lambda: type("X", (), {"date": staticmethod(lambda: today)})())

    selected = svc._due_rows(FakeDB(), limit=10)
    ids = {r.id for r in selected}
    assert 3 not in ids
    assert {1, 2}.issubset(ids)


def test_due_rows_prioritizes_today(monkeypatch):
    from datetime import datetime

    from backend.app.services import stb_intermediate as svc

    rows = [
        FakeRow(id=1, status="pending", scheduled_day="2026-11-29", album_id="a", note_id="old", created_at="x"),
        FakeRow(id=2, status="pending", scheduled_day="2026-11-30", album_id="a", note_id="today", created_at="y"),
    ]

    class S:
        def all(self):
            return list(rows)

    db = FakeDB()
    monkeypatch.setattr(db, "scalars", lambda stmt: S())
    monkeypatch.setattr(svc, "shanghai_now", lambda: datetime(2026, 11, 30, 0, 0, 0))

    selected = svc._due_rows(db, 1)
    assert [row.id for row in selected] == [2]


def test_auto_plan_resets_overdue(monkeypatch):
    from datetime import datetime

    from backend.app.services import stb_intermediate as svc

    overdue = FakeRow(id=1, status="pending", scheduled_day="2026-11-24", album_id="a", note_id="n", created_at="x")

    class S:
        def __init__(self, items):
            self.items = items

        def all(self):
            return list(self.items)

    seq = iter([S([overdue]), S([])])
    db = FakeDB(rows=[overdue])
    monkeypatch.setattr(db, "scalars", lambda stmt: next(seq))
    monkeypatch.setattr(svc, "_unscheduled_pool", lambda session: [])
    monkeypatch.setattr(svc, "shanghai_now", lambda: datetime(2026, 11, 30, 0, 0, 0))
    monkeypatch.setattr(
        svc,
        "get_settings",
        lambda db: {"publish_hour": 0, "publish_minute": 0, "batch_size": 2, "auto_plan_enabled": 1},
    )

    result = svc.auto_plan(db)
    assert overdue.scheduled_day is None
    assert result["reset_overdue"] == 1
    assert db.committed == 1


def _publish_row(row_id, album_id="alb", note_id="note"):
    return FakeRow(
        id=row_id,
        album_id=album_id,
        note_id=note_id,
        status="pending",
        attempts=0,
        last_error="",
        published_at=None,
        stb_image_id="",
    )


def test_publish_marks_all_skipped_as_duplicate(monkeypatch):
    from datetime import datetime

    from backend.app.services import stb_intermediate as svc

    row = _publish_row(1)
    db = FakeDB(rows=[row])
    seq = iter([[row], []])
    monkeypatch.setattr(svc, "_due_rows", lambda session, limit: next(seq))
    monkeypatch.setattr(svc, "get_settings", lambda session: {"batch_size": 2})
    monkeypatch.setattr(svc, "_stb_base", lambda: "http://stb.test")
    monkeypatch.setattr(svc, "_stb_push_secret", lambda: "secret")
    monkeypatch.setattr(svc, "shanghai_now", lambda: datetime(2026, 12, 1, 0, 0, 0))
    monkeypatch.setattr(
        svc,
        "_publish_group",
        lambda session, group, base, secret: {"failed": 0, "created": 0, "skipped": len(group)},
    )

    result = svc.publish_due(db)

    assert row.status == "duplicate"
    assert result["published"] == 0
    assert result["duplicate"] == 1


def test_publish_backfills_after_duplicate(monkeypatch):
    from datetime import datetime

    from backend.app.services import stb_intermediate as svc

    dup = _publish_row(1, note_id="dup")
    fresh = _publish_row(2, note_id="fresh")
    db = FakeDB(rows=[dup, fresh])
    seq = iter([[dup], [fresh], []])
    monkeypatch.setattr(svc, "_due_rows", lambda session, limit: next(seq))
    monkeypatch.setattr(svc, "get_settings", lambda session: {"batch_size": 2})
    monkeypatch.setattr(svc, "_stb_base", lambda: "http://stb.test")
    monkeypatch.setattr(svc, "_stb_push_secret", lambda: "secret")
    monkeypatch.setattr(svc, "shanghai_now", lambda: datetime(2026, 12, 1, 0, 0, 0))

    def fake_push(session, group, base, secret):
        if group[0].note_id == "dup":
            return {"failed": 0, "created": 0, "skipped": len(group)}
        return {"failed": 0, "created": len(group), "skipped": 0}

    monkeypatch.setattr(svc, "_publish_group", fake_push)

    result = svc.publish_due(db)

    assert dup.status == "duplicate"
    assert fresh.status == "published"
    assert result["published"] == 1
    assert result["duplicate"] == 1
