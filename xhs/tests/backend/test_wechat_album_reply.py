from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import WechatAccount, WechatAlbumBinding
from backend.app.services.wechat import album_menu
from backend.app.services.wechat import album_reply


@pytest.fixture()
def session(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://sq.example.com")
    monkeypatch.setenv("STB_PUBLIC_URL", "https://album.example.com")
    engine = create_engine(f"sqlite:///{tmp_path / 'album-reply.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    yield db
    db.close()


def _binding(db, **kwargs):
    account = WechatAccount(
        user_id=1,
        name="号",
        app_id="wx-test",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="6ac3319b47a09b12a08a0ed4",
        album_name="公共分享",
        keyword="相册",
        match_type="contains",
        link_mode="daily_public",
        date_mode="before_today_keep",
        enabled=True,
    )
    for key, value in kwargs.items():
        setattr(binding, key, value)
    db.add(binding)
    db.commit()
    db.refresh(binding)
    return account, binding


def test_browser_mode_replies_with_link_text(session, monkeypatch):
    account, binding = _binding(session, unlock_open_mode="browser")
    calls = []
    monkeypatch.setattr(album_reply, "send_miniapp_card", lambda *a, **k: calls.append(k) or False)
    text = album_menu._reply_for_binding(session, account, binding, "openid-1", "https://sq.example.com")
    assert text and "http" in text
    assert calls and calls[0]["force"] is False


def test_miniapp_mode_forces_card(session, monkeypatch):
    account, binding = _binding(session, unlock_open_mode="miniapp")
    calls = []
    monkeypatch.setattr(album_reply, "send_miniapp_card", lambda *a, **k: calls.append(k) or True)
    text = album_menu._reply_for_binding(session, account, binding, "openid-1", "https://sq.example.com")
    assert text == album_reply.CARD_HINT
    assert calls and calls[0]["force"] is True


def test_first_card_reply_sends_async_and_falls_back_to_text(session, monkeypatch):
    account, binding = _binding(session, unlock_open_mode="miniapp", miniapp_reply=True)
    monkeypatch.setattr(album_reply, "mini_appid", lambda db: "wx-mini")
    calls = []
    monkeypatch.setattr(
        album_reply,
        "_send_miniapp_card_async",
        lambda aid, bid, oid: calls.append((aid, bid, oid)),
    )
    # 首次没有缩略图缓存：不阻塞同步流程，先回落文字链接，卡片后台补发
    assert album_reply.send_miniapp_card(session, account, binding, "openid-1", force=True) is False
    assert calls and calls[0][1] == binding.id and calls[0][2] == "openid-1"


def test_qr_only_binding_replies_with_qrcode_image(session, monkeypatch):
    account, binding = _binding(session, access_mode="qr_only")
    monkeypatch.setattr(album_reply, "send_qrcode_image", lambda *a, **k: True)
    text = album_menu._reply_for_binding(session, account, binding, "openid-1", "https://sq.example.com")
    assert text == album_reply.QRCODE_HINT


def test_qr_only_without_qrcode_falls_back_to_hint(session, monkeypatch):
    account, binding = _binding(session, access_mode="qr_only")
    monkeypatch.setattr(album_reply, "send_qrcode_image", lambda *a, **k: False)
    text = album_menu._reply_for_binding(session, account, binding, "openid-1", "https://sq.example.com")
    assert text == album_menu._qr_only_reply(binding)
