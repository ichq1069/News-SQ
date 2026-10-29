from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import (
    User,
    WechatAccount,
    WechatBindCode,
    WechatMessage,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.wechat import album_links, bridge


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'bridge.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def accounts(db):
    user = User(username="tester", password_hash="x", role="admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    subscription = WechatAccount(
        user_id=user.id,
        name="特控",
        app_id="wx-sub",
        app_secret_enc="x",
        account_type="subscription",
    )
    service = WechatAccount(
        user_id=user.id,
        name="爱特控",
        app_id="wx-svc",
        app_secret_enc="x",
        account_type="service",
    )
    db.add_all([subscription, service])
    db.commit()
    db.refresh(subscription)
    db.refresh(service)
    return subscription, service


def _hash(value: str, purpose: str) -> str:
    return album_links.hmac_hex(value, purpose)


def test_bind_code_links_subscription_openid_to_unionid(db, accounts):
    subscription, service = accounts
    code = bridge.create_bind_code(db, subscription, "sub-openid")
    assert code and len(code) == 6
    sub = WechatSubscriber(
        channel="official",
        account_id=subscription.id,
        openid="sub-openid",
        openid_hash=_hash("sub-openid", "openid"),
    )
    db.add(sub)
    db.commit()

    unionid_hash = _hash("unionid-1", "unionid")
    reply = bridge.redeem_bind_code(
        db,
        code=code,
        service_account=service,
        unionid_hash=unionid_hash,
    )
    assert "绑定成功" in reply

    binding = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.account_id == subscription.id,
            WechatUnionidBinding.openid_hash == _hash("sub-openid", "openid"),
        )
    )
    assert binding is not None
    assert binding.unionid_hash == unionid_hash
    db.refresh(sub)
    assert sub.unionid_hash == unionid_hash

    again = bridge.redeem_bind_code(
        db,
        code=code,
        service_account=service,
        unionid_hash=unionid_hash,
    )
    assert "已使用" in again


def test_handle_message_creates_and_redeems_code(db, accounts, monkeypatch):
    subscription, service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "")
    inbound = WechatMessage(
        account_id=subscription.id,
        openid="sub-openid",
        direction="in",
        msg_type="text",
        content="绑定",
        status="received",
    )
    db.add(inbound)
    db.commit()
    db.refresh(inbound)

    reply = bridge.handle_bridge_message(db, subscription, inbound)
    assert reply is not None
    assert "绑定码" in reply.text
    code = next(token for token in reply.text.replace("，", " ").split() if token.isdigit() and len(token) == 6)
    assert db.scalar(select(WechatBindCode).where(WechatBindCode.account_id == subscription.id)) is not None

    unionid_hash = _hash("unionid-2", "unionid")

    def fake_capture(db_session, account, openid, timeout=10.0):
        db_session.add(
            WechatUnionidBinding(
                unionid_hash=unionid_hash,
                account_id=account.id,
                openid_hash=_hash(openid, "openid"),
            )
        )
        db_session.commit()

    monkeypatch.setattr(bridge.mini_service, "capture_unionid", fake_capture)
    service_inbound = WechatMessage(
        account_id=service.id,
        openid="svc-openid",
        direction="in",
        msg_type="text",
        content=code,
        status="received",
    )
    db.add(service_inbound)
    db.commit()
    db.refresh(service_inbound)

    service_reply = bridge.handle_bridge_message(db, service, service_inbound)
    assert service_reply is not None
    assert "绑定成功" in service_reply.text
    binding = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.account_id == subscription.id,
            WechatUnionidBinding.openid_hash == _hash("sub-openid", "openid"),
        )
    )
    assert binding is not None
    assert binding.unionid_hash == unionid_hash


def _bind(subscription, service, db, *, openid="sub-openid", unionid="unionid-9"):
    code = bridge.create_bind_code(db, subscription, openid)
    assert code
    db.add(
        WechatSubscriber(
            channel="official",
            account_id=subscription.id,
            openid=openid,
            openid_hash=_hash(openid, "openid"),
        )
    )
    db.commit()
    reply = bridge.redeem_bind_code(
        db,
        code=code,
        service_account=service,
        unionid_hash=_hash(unionid, "unionid"),
    )
    assert "绑定成功" in reply
    return _hash(unionid, "unionid")


def _message(db, account, content, openid):
    row = WechatMessage(
        account_id=account.id,
        openid=openid,
        direction="in",
        msg_type="text",
        content=content,
        status="received",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_bound_user_cannot_bind_again(db, accounts, monkeypatch):
    subscription, service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "")
    _bind(subscription, service, db)

    reply = bridge.handle_bridge_message(
        db, subscription, _message(db, subscription, "绑定", "sub-openid")
    )
    assert reply is not None
    assert "已绑定" in reply.text and "解绑" in reply.text
    unused = db.scalars(
        select(WechatBindCode).where(
            WechatBindCode.account_id == subscription.id,
            WechatBindCode.used_at.is_(None),
        )
    ).all()
    assert unused == []


def test_redeem_rejected_when_already_bound(db, accounts):
    subscription, service = accounts
    unionid_hash = _bind(subscription, service, db)
    db.add(
        WechatSubscriber(
            channel="official",
            account_id=subscription.id,
            openid="other-openid",
            openid_hash=_hash("other-openid", "openid"),
        )
    )
    code = bridge.create_bind_code(db, subscription, "sub-openid")
    assert code
    reply = bridge.redeem_bind_code(
        db,
        code=code,
        service_account=service,
        unionid_hash=unionid_hash,
    )
    assert "已绑定" in reply and "解绑" in reply


def test_unbind_then_bind_again(db, accounts, monkeypatch):
    subscription, service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "")
    unionid_hash = _bind(subscription, service, db)

    reply = bridge.handle_bridge_message(
        db, subscription, _message(db, subscription, "解绑", "sub-openid")
    )
    assert reply is not None
    assert "已解绑" in reply.text
    assert (
        db.scalar(
            select(WechatUnionidBinding).where(
                WechatUnionidBinding.unionid_hash == unionid_hash
            )
        )
        is None
    )
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.account_id == subscription.id,
            WechatSubscriber.openid_hash == _hash("sub-openid", "openid"),
        )
    )
    assert subscriber is not None and subscriber.unionid_hash == ""

    again = bridge.handle_bridge_message(
        db, subscription, _message(db, subscription, "绑定", "sub-openid")
    )
    assert again is not None
    assert "绑定码" in again.text


def test_unbind_without_binding_is_noop(db, accounts):
    subscription, _service = accounts
    reply = bridge.handle_bridge_message(
        db, subscription, _message(db, subscription, "解绑", "unknown-openid")
    )
    assert reply is not None
    assert "尚未绑定" in reply.text
