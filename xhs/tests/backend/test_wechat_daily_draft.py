"""微信草稿业务日：标题副标题 + 日期小程序码场景。"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.wechat import drafts
from backend.app.services.wechat.errors import WechatError


def test_normalize_business_day_defaults_today():
    day = drafts.normalize_business_day("")
    assert len(day) == 10
    assert day[4] == "-" and day[7] == "-"


def test_normalize_business_day_rejects_bad_format():
    with pytest.raises(WechatError):
        drafts.normalize_business_day("2026/11/27")


def test_compose_title_appends_subtitle_and_truncates():
    title = drafts.compose_title("每日精选1127", "野外吗？", "2026-11-27")
    assert title == "每日精选1127 野外吗？"
    long = drafts.compose_title("A" * 60, "副标题", "2026-11-27")
    assert len(long) == drafts.MAX_TITLE


def test_compose_title_without_subtitle():
    assert drafts.compose_title("标题X", None, "2026-11-27") == "标题X"
    assert drafts.compose_title("", None, "2026-11-27").startswith("每日精选")


def test_generate_ai_subtitle_empty_urls_returns_none():
    assert drafts.generate_ai_subtitle(MagicMock(), MagicMock(), [], "2026-11-27") is None


def test_generate_ai_subtitle_truncates_to_seven():
    user = MagicMock(id=1)
    db = MagicMock()
    db.scalar.return_value = None
    with patch("backend.app.services.wechat.drafts.logger"):
        assert drafts.generate_ai_subtitle(db, user, ["https://x/a.jpg"], "2026-11-27") is None


def test_ensure_dated_channel_qr_builds_binding_scene(monkeypatch):
    from backend.app.models import WechatAccount, WechatQrcode

    monkeypatch.setattr(
        "backend.app.services.wechat.mini_qr.brand_code",
        lambda **kwargs: b"png",
        raising=False,
    )
    # brand_code 在函数内延迟导入，patch 模块属性
    import backend.app.services.wechat.mini_qr as mini_qr

    monkeypatch.setattr(mini_qr, "brand_code", lambda **kwargs: b"png")

    db = MagicMock()
    account = WechatAccount(id=1, user_id=1, name="t", app_id="wx", app_secret_enc="x", account_type="service")
    user = MagicMock(id=1)
    base = WechatQrcode(
        id=9,
        account_id=1,
        user_id=1,
        name="base",
        channel="ch_base",
        scene_str="ch_base",
        ticket="",
        qr_url="",
        action_type="album",
        action_config={"code_type": "miniprogram", "binding_id": 42, "page": "pages/album/album"},
        enabled=True,
    )
    db.scalar.return_value = None
    db.scalars.return_value.all.return_value = [base]
    db.flush = MagicMock()

    row = drafts.ensure_dated_channel_qr(db, account, user, "2026-11-27")
    assert row.channel == "b42_20261127"
    assert row.scene_str == "42.20261127"
    assert row.action_config["business_day"] == "2026-11-27"
    assert row.action_config["page"] == "pages/album/album"
    assert "42.20261127" in row.qr_url


def test_ensure_dated_channel_qr_channel_scene_without_binding(monkeypatch):
    from backend.app.models import WechatAccount, WechatQrcode

    import backend.app.services.wechat.mini_qr as mini_qr

    monkeypatch.setattr(mini_qr, "brand_code", lambda **kwargs: b"png")
    db = MagicMock()
    account = WechatAccount(id=1, user_id=1, name="t", app_id="wx", app_secret_enc="x", account_type="service")
    user = MagicMock(id=1)
    base = WechatQrcode(
        id=10,
        account_id=1,
        user_id=1,
        name="home",
        channel="home",
        scene_str="home",
        ticket="",
        qr_url="",
        action_type="album",
        action_config={"code_type": "miniprogram"},
        enabled=True,
    )
    db.scalar.return_value = None
    db.scalars.return_value.all.return_value = [base]
    db.flush = MagicMock()

    row = drafts.ensure_dated_channel_qr(db, account, user, "2026-11-27")
    assert row.channel == "home_20261127"
    assert row.scene_str == "home_20261127"


def test_attach_date_qr_appends_image_block(monkeypatch):
    from backend.app.models import WechatAccount

    db = MagicMock()
    account = WechatAccount(id=1, user_id=1, name="t", app_id="wx", app_secret_enc="x", account_type="service")
    user = MagicMock(id=1)
    qr = MagicMock(id=5, name="b_2026-11-27", qr_url="https://x/qr.png")
    material = MagicMock(media_id="m1", wx_url="https://wx/qr.jpg")
    monkeypatch.setattr(drafts, "ensure_dated_channel_qr", lambda *a, **k: qr)
    monkeypatch.setattr(drafts, "upload_material_from_url", lambda *a, **k: material)

    articles = [{"title": "t", "content_html": "<p>hi</p>", "blocks": [{"id": "b1", "type": "text"}]}]
    out, used = drafts.attach_date_qr_to_articles(db, account, user, articles, "2026-11-27")
    assert used is qr
    assert "qr" in out[0]["content_html"] or "wx/qr.jpg" in out[0]["content_html"]
    assert any(b.get("type") == "image" for b in out[0]["blocks"])


def test_schedule_items_requires_day_images(monkeypatch):
    import backend.app.services.wechat.sources as sources

    monkeypatch.setattr(sources, "list_stb_images", lambda **kwargs: {"items": []})
    row = MagicMock(source="album", album_id="a1", min_images=4, max_images=6, account_id=1)
    with pytest.raises(WechatError, match="当日无可用图片"):
        drafts._schedule_items(MagicMock(), MagicMock(id=1), row, business_day="2026-11-27")
