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


def test_ad_component_can_be_saved_and_published(db, account):
    saved = mini_pages.save_draft(
        db,
        account.id,
        "ads",
        {
            "title": "广告页",
            "theme": {},
            "components": [
                {
                    "id": "ad-1",
                    "type": "ad",
                    "props": {
                        "adUnitId": "adunit-123",
                        "adType": "grid",
                        "adTheme": "light",
                        "adIntervals": 30,
                    },
                }
            ],
        },
    )
    component = saved["draft_config"]["components"][0]
    assert component["type"] == "ad"
    assert component["props"]["adUnitId"] == "adunit-123"
    assert component["props"]["adType"] == "grid"

    mini_pages.publish(db, account.id, "ads")
    public = mini_pages.public_config(db, app_id="wx-mini-test", page_key="ads")
    assert public["config"]["components"][0]["type"] == "ad"


def test_extended_components_can_be_saved(db, account):
    components = [
        {"id": "c1", "type": "services", "props": {"title": "服务", "items": ["search"]}},
        {"id": "c2", "type": "card", "props": {"url": "https://example.com/a.jpg", "title": "卡片"}},
        {"id": "c3", "type": "nav", "props": {"navItems": [{"icon": "🔍", "label": "搜索", "link": "pages/search/search"}]}},
        {"id": "c4", "type": "search", "props": {"placeholder": "搜索相册"}},
        {"id": "c5", "type": "profile", "props": {"showUid": True}},
    ]
    saved = mini_pages.save_draft(
        db,
        account.id,
        "ext",
        {"title": "扩展组件", "theme": {}, "components": components},
    )
    assert [item["type"] for item in saved["draft_config"]["components"]] == [
        "services",
        "card",
        "nav",
        "search",
        "profile",
    ]
    mini_pages.publish(db, account.id, "ext")
    public = mini_pages.public_config(db, app_id="wx-mini-test", page_key="ext")
    assert len(public["config"]["components"]) == 5


def test_unknown_component_is_rejected(db, account):
    with pytest.raises(ValueError):
        mini_pages.save_draft(
            db,
            account.id,
            "bad",
            {"title": "bad", "theme": {}, "components": [{"type": "unknown"}]},
        )


def test_published_version_tracks_publish(db, account):
    assert mini_pages.published_version(db, app_id="wx-mini-test", page_key="home")["version"] == 0
    mini_pages.save_draft(
        db,
        account.id,
        "home",
        {"title": "首页", "theme": {}, "components": [{"id": "t1", "type": "text", "props": {"content": "更新"}}]},
    )
    assert mini_pages.published_version(db, app_id="wx-mini-test", page_key="home")["version"] == 0
    mini_pages.publish(db, account.id, "home")
    assert mini_pages.published_version(db, app_id="wx-mini-test", page_key="home")["version"] == 1


def test_mine_page_ignores_access_mode(db, account):
    page = mini_pages.ensure_page(db, account.id, "mine")
    page.access_mode = "key"
    db.commit()
    assert mini_pages.access_state(db, account.id, "mine") == {
        "allowed": True,
        "mode": "public",
        "reason": "",
    }
