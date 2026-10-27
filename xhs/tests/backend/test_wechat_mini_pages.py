from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import WechatAccount
from backend.app.services.wechat import mini_pages


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'pages.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def account(db):
    row = WechatAccount(
        user_id=1,
        name="爱特控",
        app_id="wx-mini-test",
        app_secret_enc="x",
        account_type="mini",
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_multi_page_save_publish_and_public_config(db, account):
    pages = mini_pages.list_pages(db, account.id)
    assert [item["page_key"] for item in pages] == ["home"]

    saved = mini_pages.save_draft(
        db,
        account.id,
        "about",
        {
            "title": "关于我们",
            "theme": {"background": "#000000"},
            "components": [
                {"id": "t1", "type": "text", "props": {"content": "介绍"}},
                {"id": "s1", "type": "subscribe", "props": {"templateIds": ["tpl-1"]}},
            ],
        },
    )
    assert saved["page_key"] == "about"
    assert len(mini_pages.list_pages(db, account.id)) == 2

    published = mini_pages.publish(db, account.id, "about")
    assert published["published_version"] == 1

    public = mini_pages.public_config(db, app_id="wx-mini-test", page_key="about")
    assert public["title"] == "关于我们"
    assert [item["type"] for item in public["config"]["components"]] == ["text", "subscribe"]


def test_home_is_created_automatically(db, account):
    page = mini_pages.get_page(db, account.id, "home")
    assert page["page_key"] == "home"
    assert page["draft_config"]["components"]


def test_page_access_modes(db, account):
    from backend.app.models import WechatMiniUser

    mini_pages.save_draft(
        db,
        account.id,
        "vip",
        {"title": "会员页", "theme": {}, "components": []},
    )
    mini_pages.publish(db, account.id, "vip")
    assert mini_pages.access_state(db, account.id, "vip")["allowed"] is True

    mini_pages.set_access(db, account.id, "vip", "login")
    assert mini_pages.access_state(db, account.id, "vip")["allowed"] is False
    with pytest.raises(mini_pages.PageAccessDenied):
        mini_pages.public_config(db, app_id="wx-mini-test", page_key="vip")

    user = WechatMiniUser(
        mini_openid_hash="a" * 64,
        unionid_hash="",
        login_count=1,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    session = {"uid": user.id}
    assert mini_pages.access_state(db, account.id, "vip", session)["allowed"] is True
    assert mini_pages.public_config(
        db, app_id="wx-mini-test", page_key="vip", session=session
    )["title"] == "会员页"

    mini_pages.set_access(db, account.id, "vip", "grant", [])
    assert mini_pages.access_state(db, account.id, "vip", session)["allowed"] is False
    mini_pages.set_access(db, account.id, "vip", "grant", [user.id])
    assert mini_pages.access_state(db, account.id, "vip", session)["allowed"] is True
    assert mini_pages.list_access(db, account.id, "vip")["granted_user_ids"] == [user.id]
