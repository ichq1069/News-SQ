"""小程序未来内容与 PC 中间库排期按天对应。"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class Row:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeDB:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self, stmt):
        rows = self.rows

        class S:
            def all(self):
                return list(rows)

        return S()


class FakeBinding:
    id = 1
    album_id = "album"
    album_name = "公共分享"
    date_mode = "same_day_only"


def test_upcoming_groups_intermediate_by_plan_day(monkeypatch):
    from backend.app.services.wechat import mini as svc

    def row(pk, day, created):
        return Row(
            id=pk,
            note_id=f"n{pk}",
            asset_id=None,
            media_type="image",
            url=f"https://cdn/{pk}.jpg",
            thumb=f"https://cdn/{pk}.jpg",
            cover_url="",
            note_url="",
            title="",
            content="",
            author_name="",
            album_id="album",
            album_name="公共分享",
            status="pending",
            scheduled_day=day,
            attempts=0,
            last_error="",
            published_at=None,
            created_at=created,
            updated_at=None,
            local_path="",
            source_url=f"https://cdn/{pk}.jpg",
        )

    rows = [
        row(1, "2026-11-30", datetime(2026, 11, 20, 10, 0, 0)),
        row(2, "2026-11-30", datetime(2026, 11, 20, 11, 0, 0)),
        row(3, "2026-12-01", datetime(2026, 11, 20, 12, 0, 0)),
        row(4, None, datetime(2026, 11, 20, 13, 0, 0)),
        row(5, "2026-12-20", datetime(2026, 11, 20, 14, 0, 0)),
    ]

    monkeypatch.setattr(svc, "_admin_binding", lambda db, session, binding_id: FakeBinding())
    monkeypatch.setattr(svc, "shanghai_now", lambda: datetime(2026, 11, 30, 0, 5, 0))

    out = svc.admin_album_upcoming(FakeDB(rows), {}, 1, days=3)

    assert [group["day"] for group in out["days"]] == [
        "2026-11-30",
        "2026-12-01",
        "2026-12-02",
    ]
    assert [group["count"] for group in out["days"]] == [2, 1, 0]
    assert out["days"][0]["label"] == "今天"
    assert out["days"][1]["label"] == "明天"
    assert out["total"] == 3
    assert out["later_count"] == 1
    assert out["intermediate"]["count"] == 1
    assert out["days"][0]["items"][0]["id"] == "mid:1"
    assert out["days"][0]["items"][0]["intermediate"] is True
