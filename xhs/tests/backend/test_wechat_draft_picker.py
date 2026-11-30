"""草稿选图只取当天图片。"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_stb_picker_defaults_to_today(monkeypatch):
    wx_router = importlib.import_module("backend.app.api.wechat.router")
    from backend.app.services.wechat.album_links import day_key

    calls: dict = {}

    def fake_list(**kwargs):
        calls.update(kwargs)
        return {"total": 0, "items": []}

    monkeypatch.setattr(wx_router.source_service, "list_stb_images", fake_list)

    wx_router.list_stb_images(
        album_id="album",
        page=1,
        page_size=40,
        day="",
        sort_field="capturedAt",
        current_user=None,
    )

    assert calls["day"] == day_key()
    assert calls["sort_field"] == "capturedAt"
    assert calls["album_id"] == "album"


def test_stb_picker_accepts_explicit_day(monkeypatch):
    wx_router = importlib.import_module("backend.app.api.wechat.router")

    calls: dict = {}

    def fake_list(**kwargs):
        calls.update(kwargs)
        return {"total": 0, "items": []}

    monkeypatch.setattr(wx_router.source_service, "list_stb_images", fake_list)

    wx_router.list_stb_images(
        album_id="album",
        page=1,
        page_size=40,
        day="2026-11-29",
        sort_field="unknown",
        current_user=None,
    )

    assert calls["day"] == "2026-11-29"
    assert calls["sort_field"] == "createdAt"
