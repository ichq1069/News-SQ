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


def test_mini_users_exposes_profile_and_remark(db):
    from backend.app.models import UnifiedUser, UnifiedUserAction, UnifiedUserLink
    from backend.app.services.unified import links
    from backend.app.services.wechat import notifications

    mini_hash = "h" * 64
    db.add(
        WechatMiniUser(
            mini_openid_hash=mini_hash,
            nickname="小程序昵称",
            avatar_url="https://cdn.example/avatar.png",
        )
    )
    profile = UnifiedUser(uid="u-mini-1", display_name="备注名")
    db.add(profile)
    db.commit()
    db.refresh(profile)
    db.add(
        UnifiedUserLink(
            unified_id=profile.id,
            source=links.SOURCE_MINI,
            external_id=links.channel_external(links.SOURCE_MINI, 0, mini_hash),
        )
    )
    db.add(UnifiedUserAction(action="rename", source_uid="u-mini-1"))
    db.commit()

    result = notifications.mini_users(db)

    assert result["total"] == 1
    item = result["items"][0]
    assert item["nickname"] == "小程序昵称"
    assert item["avatar"] == "https://cdn.example/avatar.png"
    assert item["openid_masked"]
    assert item["remark"] == "备注名"
    assert item["uid"] == "u-mini-1"


def test_mini_users_remark_empty_without_rename_action(db):
    from backend.app.models import UnifiedUser, UnifiedUserLink
    from backend.app.services.unified import links
    from backend.app.services.wechat import notifications

    mini_hash = "g" * 64
    db.add(WechatMiniUser(mini_openid_hash=mini_hash))
    profile = UnifiedUser(uid="u-mini-2", display_name="统一昵称")
    db.add(profile)
    db.commit()
    db.refresh(profile)
    db.add(
        UnifiedUserLink(
            unified_id=profile.id,
            source=links.SOURCE_MINI,
            external_id=links.channel_external(links.SOURCE_MINI, 0, mini_hash),
        )
    )
    db.commit()

    item = notifications.mini_users(db)["items"][0]

    assert item["remark"] == ""
    assert item["uid"] == "u-mini-2"


def test_mini_only_user_exposes_profile_nickname_and_avatar(db):
    db.add(
        WechatMiniUser(
            mini_openid_hash="p" * 64,
            nickname="资料昵称",
            avatar_url="https://cdn.example/mini-avatar.png",
        )
    )
    db.commit()

    result = users_service.list_users(db)

    assert result["total"] == 1
    item = result["items"][0]
    assert item["display_name"] == "资料昵称"
    source = item["sources"][0]
    assert source["source"] == "mini_login"
    assert source["nickname"] == "资料昵称"
    assert source["avatar"] == "https://cdn.example/mini-avatar.png"
