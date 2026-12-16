from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now
from backend.app.models import WechatAccount, WechatAlbumBinding
from backend.app.services.wechat import album_scenes, mini
from backend.app.services.wechat import sources


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("WECHAT_MINI_APPID", "wx-mini-test")
    monkeypatch.setenv("WECHAT_MINI_SECRET", "mini-secret")
    monkeypatch.setenv("WECHAT_MINI_ENABLED", "1")
    engine = create_engine(f"sqlite:///{tmp_path / 'scene.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def binding(db):
    account = WechatAccount(
        user_id=1,
        name="爱特控",
        app_id="wx-service",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    row = WechatAlbumBinding(
        account_id=account.id,
        album_id="670f0b6f0f0f0f0f0f0f0f0f",
        album_name="测试相册",
        keyword="相册",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
        scene_cutoff_mode="issue_day",
        stale_notice="",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def wx(monkeypatch):
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-openid-1", "unionid": "union-1", "session_key": ""},
    )


def _login(db):
    return mini.login(db, "code-1", ip="1.2.3.4", user_agent="MicroMessenger")


def _unlock(db, session, binding_id):
    nonce = mini.create_nonce(db, session, binding_id)["nonce"]
    mini.mark_ad_click(db, session, binding_id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    return mini.unlock(db, session, binding_id, nonce)


def test_parse_scene_day_variants():
    assert album_scenes.parse_scene_day("12.20251225").isoformat() == "2025-12-25"
    assert album_scenes.parse_scene_day("home_20251225").isoformat() == "2025-12-25"
    assert album_scenes.parse_scene_day("20251225").isoformat() == "2025-12-25"
    assert album_scenes.parse_scene_day("12.20251325") is None
    assert album_scenes.parse_scene_day("12.2025") is None
    assert album_scenes.parse_scene_day("link") is None
    assert album_scenes.parse_scene_day("") is None


def test_issue_day_cutoff_end_of_day_and_clamp():
    cutoff, day_start, day_end = album_scenes.issue_day_cutoff(
        album_scenes.parse_scene_day("12.20251225"), now=datetime(2026, 12, 27, 10, 0)
    )
    assert cutoff == datetime(2025, 12, 26, 0, 0)
    assert day_start is None and day_end is None

    same_day = album_scenes.issue_day_cutoff(
        album_scenes.parse_scene_day("12.20251225"), now=datetime(2025, 12, 25, 8, 30)
    )
    assert same_day[0] == datetime(2025, 12, 26, 0, 0)

    future = album_scenes.issue_day_cutoff(
        album_scenes.parse_scene_day("12.20251225"), now=datetime(2025, 12, 24, 8, 30)
    )
    assert future[0] == datetime(2025, 12, 24, 8, 30)


def test_resolve_visibility_issue_day_and_notice(binding):
    past = mini.resolve_visibility(
        binding, "12.20251225", now=datetime(2026, 12, 27, 9, 0)
    )
    assert past.date_mode == "before_issue_keep"
    assert past.cutoff == datetime(2025, 12, 26, 0, 0)
    assert past.stale_notice == mini.DEFAULT_STALE_NOTICE

    same_day = mini.resolve_visibility(
        binding, "12.20251225", now=datetime(2025, 12, 25, 9, 0)
    )
    assert same_day.cutoff == datetime(2025, 12, 26, 0, 0)
    assert same_day.stale_notice == ""


def test_resolve_visibility_issue_day_without_scene_uses_today_end(binding):
    binding.date_mode = "before_issue_keep"
    result = mini.resolve_visibility(binding, "", now=datetime(2025, 12, 25, 14, 22))
    assert result.date_mode == "before_issue_keep"
    assert result.scene_day is None
    assert result.cutoff == datetime(2025, 12, 26, 0, 0)
    assert result.stale_notice == ""


def test_resolve_visibility_falls_back_when_off(binding):
    binding.scene_cutoff_mode = "off"
    result = mini.resolve_visibility(
        binding, "12.20251225", now=datetime(2026, 12, 27, 9, 0)
    )
    assert result.date_mode == "before_today_keep"
    assert result.stale_notice == ""

    no_day = mini.resolve_visibility(binding, "", now=datetime(2026, 12, 27, 9, 0))
    assert no_day.stale_notice == ""


def test_list_images_uses_scene_day_cutoff(db, binding, wx, monkeypatch):
    captured: list[dict] = []
    monkeypatch.setattr(
        mini.link_service,
        "sign_entry_token",
        lambda payload: captured.append(dict(payload)) or "entry-token",
    )
    monkeypatch.setattr(
        sources, "stb_album_session", lambda album_id, entry_token: {"token": "stb-token"}
    )
    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {"total": 0, "page": 1, "page_size": 40, "items": []},
    )
    monkeypatch.setattr(sources, "stb_album_stats", lambda **kwargs: {"photos": 0, "videos": 0})

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    past_day = (shanghai_now().date() - timedelta(days=2)).strftime("%Y%m%d")
    data = mini.list_album_images(db, session, binding.id, scene=f"{binding.id}.{past_day}")

    assert data["stale_article"] is True
    assert data["stale_notice"] == mini.DEFAULT_STALE_NOTICE
    assert data["scene_day"] == f"{past_day[:4]}-{past_day[4:6]}-{past_day[6:]}"
    assert captured
    payload = captured[-1]
    assert payload["dateMode"] == "before_issue_keep"
    next_day = shanghai_now().date() - timedelta(days=1)
    assert payload["cutoff"].startswith(f"{next_day.isoformat()}T00:00:00")
    assert payload["dayStart"] is None and payload["dayEnd"] is None


def test_list_images_same_day_has_no_notice(db, binding, wx, monkeypatch):
    captured: list[dict] = []
    monkeypatch.setattr(
        mini.link_service,
        "sign_entry_token",
        lambda payload: captured.append(dict(payload)) or "entry-token",
    )
    monkeypatch.setattr(
        sources, "stb_album_session", lambda album_id, entry_token: {"token": "stb-token"}
    )
    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {"total": 0, "page": 1, "page_size": 40, "items": []},
    )
    monkeypatch.setattr(sources, "stb_album_stats", lambda **kwargs: {"photos": 0, "videos": 0})

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    today = shanghai_now().strftime("%Y%m%d")
    data = mini.list_album_images(db, session, binding.id, scene=f"{binding.id}.{today}")

    assert data["stale_article"] is False
    assert data["stale_notice"] == ""
    assert captured[-1]["cutoff"] is not None


def test_session_cache_key_separates_scene_days(db, binding, wx, monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(
        mini.link_service,
        "sign_entry_token",
        lambda payload: calls.append(dict(payload)) or "entry-token",
    )
    monkeypatch.setattr(
        sources,
        "stb_album_session",
        lambda album_id, entry_token: {"token": f"stb-token-{len(calls)}"},
    )
    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {"total": 0, "page": 1, "page_size": 40, "items": []},
    )
    monkeypatch.setattr(sources, "stb_album_stats", lambda **kwargs: {"photos": 0, "videos": 0})

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    day_a = (shanghai_now().date() - timedelta(days=1)).strftime("%Y%m%d")
    day_b = (shanghai_now().date() - timedelta(days=3)).strftime("%Y%m%d")
    mini._ALBUM_SESSION_CACHE.clear()
    calls.clear()
    mini.list_album_images(db, session, binding.id, scene=f"{binding.id}.{day_a}")
    mini.list_album_images(db, session, binding.id, scene=f"{binding.id}.{day_b}")

    assert len(calls) == 2
    cutoffs = {item["cutoff"] for item in calls}
    assert len(cutoffs) == 2

def test_list_images_issue_day_without_scene_label_is_midnight(db, binding, wx, monkeypatch):
    binding.date_mode = "before_issue_keep"
    db.commit()
    monkeypatch.setattr(
        sources, "stb_album_session", lambda album_id, entry_token: {"token": "stb-token"}
    )
    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {"total": 0, "page": 1, "page_size": 40, "items": []},
    )
    monkeypatch.setattr(sources, "stb_album_stats", lambda **kwargs: {"photos": 0, "videos": 0})

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    data = mini.list_album_images(db, session, binding.id)

    assert data["scene_day"] == ""
    assert data["cutoff"].endswith("T00:00:00+08:00")
    assert data["cutoff_label"].startswith("当前可见：截至 ")
    assert data["cutoff_label"].endswith(" 00:00")
