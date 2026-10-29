from __future__ import annotations

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import (
    WechatAccount,
    WechatMiniPointAccount,
    WechatMiniPointLog,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatMiniUserGroupMember,
    WechatQrcode,
    WechatUnionidBinding,
)
from backend.app.services.wechat import album_links, album_reply, qrcodes
from backend.app.services.wechat.errors import WechatError


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'qrcodes.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def account(db):
    row = WechatAccount(
        user_id=1,
        name="爱特控",
        app_id="wx-official-test",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _qrcode(db, account, action_type: str, config: dict, channel: str = "ch_test") -> WechatQrcode:
    row = WechatQrcode(
        account_id=account.id,
        user_id=1,
        name=channel,
        channel=channel,
        scene_str=channel,
        ticket="",
        qr_url="",
        action_type=action_type,
        action_config=config,
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _bind_mini_user(db, account, openid: str, unionid_hash: str = "union-1") -> WechatMiniUser:
    user = WechatMiniUser(mini_openid_hash=f"mini-{unionid_hash}", unionid_hash=unionid_hash)
    db.add(user)
    db.flush()
    db.add(
        WechatUnionidBinding(
            unionid_hash=unionid_hash,
            account_id=account.id,
            openid_hash=album_links.hmac_hex(openid, "openid"),
        )
    )
    db.commit()
    db.refresh(user)
    return user


def test_normalize_action_points_defaults_to_once():
    kind, config = qrcodes._normalize_action("points", {"points": 12})
    assert kind == "points"
    assert config == {"points": 12, "once": True}

    _, repeated = qrcodes._normalize_action("points", {"points": 5, "once": False})
    assert repeated["once"] is False

    with pytest.raises(WechatError):
        qrcodes._normalize_action("page", {"page_key": ""})


def test_scan_points_awards_once_per_user(db, account):
    _bind_mini_user(db, account, "openid-1")
    row = _qrcode(db, account, "points", {"points": 5, "once": True}, channel="ch_points")

    _, first = qrcodes.handle_scan_event(
        db, account, event="SCAN", event_key="ch_points", openid="openid-1", message_id=1
    )
    _, second = qrcodes.handle_scan_event(
        db, account, event="SCAN", event_key="ch_points", openid="openid-1", message_id=2
    )

    assert "已获得 5 积分" in first
    assert "该渠道积分已领取" in second
    balance = db.scalar(select(WechatMiniPointAccount.balance).where(WechatMiniPointAccount.user_id == 1))
    logs = db.scalar(select(func.count()).select_from(WechatMiniPointLog))
    assert balance == 5
    assert logs == 1
    assert row.scan_count == 2


def test_scan_points_can_repeat_when_once_disabled(db, account):
    _bind_mini_user(db, account, "openid-1")
    _qrcode(db, account, "points", {"points": 3, "once": False}, channel="ch_repeat")

    qrcodes.handle_scan_event(db, account, event="SCAN", event_key="ch_repeat", openid="openid-1", message_id=1)
    qrcodes.handle_scan_event(db, account, event="SCAN", event_key="ch_repeat", openid="openid-1", message_id=2)

    balance = db.scalar(select(WechatMiniPointAccount.balance).where(WechatMiniPointAccount.user_id == 1))
    assert balance == 6


def test_scan_group_joins_once(db, account):
    user = _bind_mini_user(db, account, "openid-1")
    group = WechatMiniUserGroup(account_id=account.id, name="扫码用户组")
    db.add(group)
    db.commit()
    db.refresh(group)
    _qrcode(db, account, "group", {"group_id": group.id}, channel="ch_group")

    _, first = qrcodes.handle_scan_event(
        db, account, event="SCAN", event_key="ch_group", openid="openid-1", message_id=1
    )
    qrcodes.handle_scan_event(db, account, event="SCAN", event_key="ch_group", openid="openid-1", message_id=2)

    members = db.scalar(select(func.count()).select_from(WechatMiniUserGroupMember))
    assert "已加入用户组" in first
    assert members == 1
    assert db.scalar(select(WechatMiniUserGroupMember.user_id)) == user.id


def test_scan_group_requires_bound_mini_user(db, account):
    _qrcode(db, account, "group", {"group_id": 1}, channel="ch_unbound")

    _, reply = qrcodes.handle_scan_event(
        db, account, event="SCAN", event_key="ch_unbound", openid="openid-unknown", message_id=1
    )

    assert "请先进入小程序登录并绑定微信" in reply


def test_scan_page_schedules_miniapp_card(db, account, monkeypatch):
    row = _qrcode(db, account, "page", {"page_key": "home"}, channel="ch_page")
    calls: list[tuple] = []
    monkeypatch.setattr(qrcodes, "_schedule_page_card", lambda *args, **kwargs: calls.append((args, kwargs)))

    _, reply = qrcodes.handle_scan_event(
        db, account, event="SCAN", event_key="ch_page", openid="openid-1", message_id=1
    )

    assert "已发送小程序卡片" in reply
    assert calls == [((account.id, row.id, "openid-1"), {})]


def test_send_page_card_uses_miniprogrampage(db, account, monkeypatch):
    monkeypatch.setattr(album_reply, "mini_appid", lambda db: "wx-mini-card")
    monkeypatch.setattr(album_reply, "_default_cover_bytes", lambda: (b"cover", "image/jpeg"))
    captured: dict = {}

    class FakeClient:
        def __init__(self, db, account):
            pass

        def upload(self, path, **kwargs):
            captured["upload"] = path
            return {"media_id": "MEDIA-PAGE"}

        def post(self, path, body, **kwargs):
            captured["path"] = path
            captured["body"] = body
            return {"errcode": 0}

    monkeypatch.setattr(album_reply, "WechatClient", FakeClient)

    ok, media_id = album_reply.send_page_card(db, account, "openid-1", "home")

    assert ok is True
    assert media_id == "MEDIA-PAGE"
    assert captured["path"] == "/cgi-bin/message/custom/send"
    card = captured["body"]["miniprogrampage"]
    assert captured["body"]["msgtype"] == "miniprogrampage"
    assert card["appid"] == "wx-mini-card"
    assert card["pagepath"] == "pages/index/index"
    assert card["thumb_media_id"] == "MEDIA-PAGE"


def test_mini_page_path_uses_diy_for_custom_page():
    assert album_reply.mini_page_path("home") == "pages/index/index"
    assert album_reply.mini_page_path("summer") == "pages/diy/diy?pageKey=summer"
