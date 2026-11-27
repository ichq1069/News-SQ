from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import (
    WechatAccount,
    WechatMiniUser,
    WechatQrcode,
    WechatQrcodeEvent,
)
from backend.app.services.wechat import qrcodes


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'scene-scan.db'}")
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


def _channel(db, account, channel: str = "ch_scan") -> WechatQrcode:
    row = WechatQrcode(
        account_id=account.id,
        user_id=1,
        name=channel,
        channel=channel,
        scene_str=channel,
        ticket="",
        qr_url="",
        action_type="page",
        action_config={"path": "pages/index/index"},
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_scene_scan_anonymous_leaves_identity_empty(db, account):
    row = _channel(db, account, "ch_anon")
    assert qrcodes.record_mini_scene_scan(db, "ch_anon") is True
    db.refresh(row)
    event = db.scalar(select(WechatQrcodeEvent).where(WechatQrcodeEvent.qrcode_id == row.id))
    assert row.scan_count == 1
    assert event is not None
    assert event.uid == ""
    assert event.subject_hash == ""
    assert event.openid_hash == ""


def test_scene_scan_with_identity_writes_uid_and_subject(db, account):
    row = _channel(db, account, "ch_id")
    assert qrcodes.record_mini_scene_scan(
        db, "qrscene_ch_id", uid="GZ40285", subject_hash="sub-abc"
    ) is True
    db.refresh(row)
    event = db.scalar(select(WechatQrcodeEvent).where(WechatQrcodeEvent.qrcode_id == row.id))
    assert row.scan_count == 1
    assert event.uid == "GZ40285"
    assert event.subject_hash == "sub-abc"


def test_scene_scan_unmatched_scene_no_event(db, account):
    _channel(db, account, "ch_other")
    assert qrcodes.record_mini_scene_scan(db, "nope", uid="U1", subject_hash="s") is False
    events = db.scalars(select(WechatQrcodeEvent)).all()
    assert events == []


def test_scene_scan_channel_fallback_match(db, account):
    row = WechatQrcode(
        account_id=account.id,
        user_id=1,
        name="fb",
        channel="ch_fb",
        scene_str="",
        ticket="",
        qr_url="",
        action_type="page",
        action_config={},
        enabled=True,
    )
    db.add(row)
    db.commit()
    assert qrcodes.record_mini_scene_scan(db, "ch_fb", uid="U9", subject_hash="sh9") is True
    db.refresh(row)
    event = db.scalar(select(WechatQrcodeEvent).where(WechatQrcodeEvent.qrcode_id == row.id))
    assert row.scan_count == 1
    assert event.uid == "U9"
    assert event.subject_hash == "sh9"


def test_stats_events_prefer_event_uid(db, account):
    from backend.app.models.user import User

    row = _channel(db, account, "ch_stats")
    qrcodes.record_mini_scene_scan(db, "ch_stats", uid="GZ1", subject_hash="s1")
    user = User(username="tester", password_hash="x", role="admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    stats = qrcodes.qrcode_stats(db, user, row)
    items = stats["events"]["items"]
    assert items
    assert items[0]["uid"] == "GZ1"
