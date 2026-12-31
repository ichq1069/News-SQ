from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.app.models import WechatAlbumBinding, WechatMiniActivity
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat import mini_activities


def _binding(album_id="6ac3319b47a09b12a08a0ed4", album_name="公共分享"):
    return WechatAlbumBinding(id=3, account_id=3, album_id=album_id, album_name=album_name, ad_enabled=True)


def _activity(**overrides):
    now = datetime(2027, 1, 2, 12, 0, 0)
    data = dict(
        id=1,
        name="元旦3天公共相册免广告",
        description="活动期间公共相册免广告",
        effect="ad_free",
        album_ids=["6ac3319b47a09b12a08a0ed4"],
        album_names=["公共分享"],
        banner_text="元旦活动：1月1日-1月3日 公共相册免广告",
        start_at=datetime(2027, 1, 1, 0, 0, 0),
        end_at=datetime(2027, 1, 3, 23, 59, 59),
        enabled=True,
    )
    data.update(overrides)
    return WechatMiniActivity(**data)


def test_activity_status_transitions():
    row = _activity()
    assert mini_activities.activity_status(row, datetime(2026, 12, 31, 23, 59, 0)) == "pending"
    assert mini_activities.activity_status(row, datetime(2027, 1, 2, 0, 0, 0)) == "active"
    assert mini_activities.activity_status(row, datetime(2027, 1, 4, 0, 0, 0)) == "ended"
    assert mini_activities.activity_status(_activity(enabled=False), datetime(2027, 1, 2)) == "disabled"


def test_activity_covers_binding_by_album_or_default_public():
    row = _activity()
    assert mini_activities._covers_binding(row, _binding()) is True
    assert mini_activities._covers_binding(row, _binding(album_id="other", album_name="想喝水-")) is False
    default_public = _activity(album_ids=[], album_names=[])
    assert mini_activities._covers_binding(default_public, _binding(album_name="公共分享")) is True
    assert mini_activities._covers_binding(default_public, _binding(album_name="想喝水-")) is False


def test_direct_access_true_when_activity_active(monkeypatch):
    binding = _binding()
    monkeypatch.setattr(mini_activities, "active_for_binding", lambda db, b, now=None: _activity())
    assert mini_service._direct_access(MagicMock(), binding, {"uid": 0}) is True


def test_direct_access_false_without_activity(monkeypatch):
    binding = _binding()
    monkeypatch.setattr(mini_activities, "active_for_binding", lambda db, b, now=None: None)
    assert mini_service._direct_access(MagicMock(), binding, {"uid": 0}) is False


def test_create_activity_validates_and_normalizes():
    class _DB:
        def __init__(self):
            self.added = []

        def add(self, row):
            self.added.append(row)

        def commit(self):
            pass

        def refresh(self, row):
            row.id = 9
            row.created_at = datetime(2026, 12, 31, 20, 0, 0)
            row.updated_at = row.created_at

    db = _DB()
    out = mini_activities.create_activity(
        db,
        {
            "name": " 元旦3天公共相册免广告 ",
            "description": "活动期间公共相册免广告",
            "album_ids": ["6ac3319b47a09b12a08a0ed4", "6ac3319b47a09b12a08a0ed4"],
            "album_names": ["公共分享"],
            "banner_text": "元旦活动：1月1日-1月3日 公共相册免广告",
            "start_at": "2027-01-01 00:00:00",
            "end_at": "2027-01-03 23:59:59",
            "enabled": True,
        },
        user_id=3,
    )
    row = db.added[0]
    assert row.name == "元旦3天公共相册免广告"
    assert row.album_ids == ["6ac3319b47a09b12a08a0ed4"]
    assert row.start_at == datetime(2027, 1, 1, 0, 0, 0)
    assert out["status"] == "pending"
    assert out["effect_label"] == "免广告查看"


def test_create_activity_rejects_bad_time_range():
    import pytest

    db = MagicMock()
    with pytest.raises(ValueError):
        mini_activities.create_activity(
            db,
            {"name": "x", "start_at": "2027-01-03 00:00:00", "end_at": "2027-01-01 00:00:00"},
        )
