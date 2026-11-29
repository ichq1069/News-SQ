from __future__ import annotations

from types import SimpleNamespace

from backend.app.services import matrix as matrix_service
from backend.app.services import unified_publish as up_service


class _FakeDb:
    def __init__(self):
        self.rows = []
        self.committed = 0

    def add(self, row):
        self.rows.append(row)

    def commit(self):
        self.committed += 1

    def flush(self):
        if self.rows and getattr(self.rows[-1], "id", None) is None:
            self.rows[-1].id = len(self.rows)

    def refresh(self, row):
        if getattr(row, "id", None) is None:
            row.id = len(self.rows)

    def rollback(self):
        pass

    def execute(self, *_args, **_kwargs):
        return SimpleNamespace(all=lambda: [])

    def scalars(self, *_args, **_kwargs):
        return SimpleNamespace(all=lambda: [])

    def get(self, *_args, **_kwargs):
        return None

    def delete(self, row):
        if row in self.rows:
            self.rows.remove(row)


def test_platform_choices_exclude_kuaishou():
    assert "kuaishou" not in matrix_service.PLATFORM_CHOICES
    assert "wechat" in matrix_service.PLATFORM_CHOICES
    assert "xhs" in matrix_service.PLATFORM_CHOICES
    assert "weibo" in matrix_service.PLATFORM_CHOICES
    assert "douyin" in matrix_service.PLATFORM_CHOICES


def test_unified_adapters_exclude_kuaishou():
    assert "kuaishou" not in up_service.ADAPTERS
    assert set(up_service.ADAPTERS) == {"wechat", "xhs", "weibo", "douyin"}
    caps = {item["platform"] for item in up_service.list_capabilities()}
    assert caps == {"wechat", "xhs", "weibo", "douyin"}


def test_create_account_and_serialize():
    db = _FakeDb()
    row = matrix_service.create_account(
        db,
        {
            "platform": "xhs",
            "name": "测试号",
            "bio": "bio",
            "sort_order": 3,
            "enabled": True,
        },
    )
    assert row.id is not None
    payload = matrix_service.serialize_account(row)
    assert payload["platform"] == "xhs"
    assert payload["name"] == "测试号"
    assert payload["enabled"] is True


def test_record_event_rejects_unknown_type():
    db = _FakeDb()
    matrix_service.record_event(db, event_type="hack")
    assert db.committed == 0
    matrix_service.record_event(db, event_type="page_view", visitor_key="abc")
    assert db.committed == 1


def test_create_job_requires_targets_and_valid_platform():
    user = SimpleNamespace(id=1)
    try:
        up_service.create_job(_FakeDb(), user, {"title": "t", "targets": []})
        raise AssertionError("empty targets should fail")
    except ValueError as exc:
        assert "至少" in str(exc)

    # douyin unavailable unless sau present; wechat always available
    db = _FakeDb()
    job = up_service.create_job(
        db,
        user,
        {
            "title": "hello",
            "targets": [{"platform": "wechat", "account_id": "2"}],
        },
    )
    assert job.status == "running"
    assert any(getattr(r, "platform", None) == "wechat" for r in db.rows)


def test_text_to_markdown_strips_tags():
    html = "<p>Hello <b>World</b></p><br/>Next"
    md = up_service._text_to_markdown(html)
    assert "Hello" in md
    assert "<b>" not in md
    assert "Next" in md
