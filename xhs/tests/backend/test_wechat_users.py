from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import WechatAccount, WechatMiniUnlock, WechatMiniUser, WechatSubscriber
from backend.app.services.wechat import users as users_service


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def test_groups_unionid_across_channels(db):
    account = WechatAccount(user_id=1, name="爱特控", app_id="wx-official", app_secret_enc="x", account_type="service")
    db.add(account)
    db.commit()
    db.refresh(account)
    db.add_all(
        [
            WechatSubscriber(
                channel="mini", account_id=0, openid="mini-open", openid_hash="m" * 16,
                unionid_hash="u" * 16, nickname="小明", source="mini_login",
            ),
            WechatSubscriber(
                channel="official", account_id=account.id, openid="off-open", openid_hash="o" * 16,
                unionid_hash="u" * 16, source="oauth",
            ),
        ]
    )
    db.add(WechatMiniUser(mini_openid_hash="m" * 16, unionid_hash="u" * 16, login_count=3))
    db.add(WechatMiniUnlock(subject_hash="u" * 16, binding_id=1, day_key="2026-10-26"))
    db.commit()

    result = users_service.list_users(db)
    assert result["summary"] == {"total": 1, "mini": 1, "official": 1, "shared": 1}
    assert result["items"][0]["shared"] is True
    assert result["items"][0]["login_count"] == 3
    assert result["items"][0]["unlock_count"] == 1
    assert result["items"][0]["display_name"] == "小明"

    only_shared = users_service.list_users(db, binding="shared")
    assert only_shared["total"] == 1
    only_single = users_service.list_users(db, binding="single")
    assert only_single["total"] == 0
