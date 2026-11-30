"""小程序实时状态与相册浏览口径。"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.time import shanghai_now
from backend.app.services.wechat import mini


def _db_with_counts(values):
    """values: 依 live_status 内 scalar 调用顺序返回的列表。"""
    db = MagicMock()
    state = {"n": 0}

    def scalar(stmt, *args, **kwargs):
        idx = state["n"]
        state["n"] += 1
        if idx < len(values):
            return values[idx]
        return 0

    db.scalar.side_effect = scalar
    return db


def test_live_status_zero_values():
    db = _db_with_counts([0, 0, 0, 0, 0, 0, 0, 0, 0])
    data = mini.live_status(db)
    assert data["online_users"] == 0
    assert data["today_album_view_users"] == 0
    assert data["today_ad_play_users"] == 0
    assert data["today_ad_play_count"] == 0
    assert data["total_ad_play_count"] == 0
    assert data["total_ad_play_users"] == 0
    assert data["today_completion_rate"] == 0.0
    assert data["today_ad_ctr"] == 0.0
    assert data["refreshed_at"]


def test_live_status_rates():
    # online, album_view, ad_play_users, ad_play_today, ad_play_total,
    # ad_users_total, nonce_created, used, clicked
    db = _db_with_counts([3, 10, 8, 14, 120, 60, 20, 15, 5])
    data = mini.live_status(db)
    assert data["online_users"] == 3
    assert data["today_album_view_users"] == 10
    assert data["today_ad_play_users"] == 8
    assert data["today_ad_play_count"] == 14
    assert data["total_ad_play_count"] == 120
    assert data["total_ad_play_users"] == 60
    assert data["today_completion_rate"] == 75.0
    assert data["today_ad_ctr"] == 25.0


def test_heartbeat_updates_last_seen():
    db = MagicMock()
    session = {"uid": 42}
    result = mini.heartbeat(db, session)
    assert result["ok"] is True
    assert result["online"] is True
    db.execute.assert_called_once()
    db.commit.assert_called_once()


def test_heartbeat_without_uid():
    db = MagicMock()
    result = mini.heartbeat(db, {"uid": 0})
    assert result["online"] is False
    db.execute.assert_not_called()


def test_touch_album_view_creates_and_increments():
    from backend.app.models import WechatMiniAlbumStay

    db = MagicMock()
    session = {"uid": 7}
    # 首次：无行
    db.scalar.return_value = None
    with patch.object(mini, "link_service") as ls:
        ls.day_key.return_value = "2026-11-24"
        mini._touch_album_view(db, session, 99)
    db.add.assert_called_once()
    db.commit.assert_called_once()
    row = db.add.call_args[0][0]
    assert isinstance(row, WechatMiniAlbumStay)
    assert row.visits == 1
    assert row.channel == "miniapp"
    assert row.binding_id == 99

    # 已有行：visits +1
    db.reset_mock()
    existing = WechatMiniAlbumStay(
        user_id=7, binding_id=99, channel="miniapp", day_key="2026-11-24", seconds=0, visits=2
    )
    db.scalar.return_value = existing
    with patch.object(mini, "link_service") as ls:
        ls.day_key.return_value = "2026-11-24"
        mini._touch_album_view(db, session, 99)
    assert existing.visits == 3
    db.add.assert_not_called()
    db.commit.assert_called_once()


def test_mini_view_count_sums_visits():
    db = MagicMock()
    db.scalar.return_value = 12
    assert mini._mini_view_count(db, 5) == 12
    db.scalar.return_value = None
    assert mini._mini_view_count(db, 5) == 0
