from __future__ import annotations

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniUser,
    WechatMiniUnlock,
)
from backend.app.services.wechat import mini
from backend.app.services.wechat.errors import WechatError


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("WECHAT_MINI_APPID", "wx-mini-test")
    monkeypatch.setenv("WECHAT_MINI_SECRET", "mini-secret")
    monkeypatch.setenv("WECHAT_MINI_ENABLED", "1")
    engine = create_engine(f"sqlite:///{tmp_path / 'mini.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def account(db):
    row = WechatAccount(
        user_id=1,
        name="爱特控",
        app_id="wx-service",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def binding(db, account):
    row = WechatAlbumBinding(
        account_id=account.id,
        album_id="670f0b6f0f0f0f0f0f0f0f0f",
        album_name="测试相册",
        keyword="相册",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def wx(monkeypatch):
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-openid-1", "unionid": "union-1", "session_key": ""},
    )


def _login(db):
    return mini.login(db, "code-1", ip="1.2.3.4", user_agent="MicroMessenger")


def _unlock(db, session, binding_id):
    nonce = mini.create_nonce(db, session, binding_id)["nonce"]
    mini.mark_ad_click(db, session, binding_id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    return mini.unlock(db, session, binding_id, nonce)


def test_login_creates_one_user_and_lists_albums(db, binding, wx):
    first = _login(db)
    assert first["token"]
    assert first["unionid_bound"] is False
    assert [item["id"] for item in first["albums"]] == [binding.id]
    assert first["albums"][0]["unlocked"] is False

    second = _login(db)
    assert second["token"]
    total = db.scalar(select(func.count()).select_from(WechatMiniUser))
    assert total == 1
    assert first["account_ids"] == []


def test_access_requires_unlock(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    with pytest.raises(WechatError):
        mini.access(db, session, binding.id)


def test_unlock_requires_ad_click(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    with pytest.raises(WechatError):
        mini.unlock(db, session, binding.id, nonce)
    clicked = mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    assert clicked["ok"] is True
    result = mini.unlock(db, session, binding.id, nonce)
    assert result["already"] is False


def test_unlock_flow_and_nonce_single_use(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    result = mini.unlock(db, session, binding.id, nonce)
    assert result["already"] is False
    assert "/a/" in result["url"]
    assert "t=" in result["url"]
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 1

    with pytest.raises(WechatError):
        mini.unlock(db, session, binding.id, nonce)

    again = _unlock(db, session, binding.id)
    assert again["already"] is True
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 1


def test_unlock_daily_limit(db, account, binding, wx, monkeypatch):
    monkeypatch.setenv("WECHAT_MINI_DAILY_LIMIT", "1")
    other = WechatAlbumBinding(
        account_id=account.id,
        album_id="671111111111111111111111",
        album_name="第二个相册",
        keyword="相册2",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
    )
    db.add(other)
    db.commit()
    db.refresh(other)

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    with pytest.raises(WechatError) as exc:
        _unlock(db, session, other.id)
    assert exc.value.code == 45009


def test_unionid_binding_filters_albums(db, account, binding, wx):
    other_account = WechatAccount(
        user_id=1,
        name="特控",
        app_id="wx-sub",
        app_secret_enc="x",
        account_type="subscription",
    )
    db.add(other_account)
    db.commit()
    db.refresh(other_account)
    db.add(
        WechatAlbumBinding(
            account_id=other_account.id,
            album_id="672222222222222222222222",
            album_name="订阅号相册",
            keyword="相册",
            link_mode="per_user_daily",
            date_mode="before_today_keep",
        )
    )
    db.commit()

    mini.record_unionid(db, account.id, "union-1", "oa-openid-1")
    logged = _login(db)
    assert logged["unionid_bound"] is True
    assert logged["account_ids"] == [account.id]
    assert [item["id"] for item in logged["albums"]] == [binding.id]


def test_read_session_rejects_tampered_token(wx):
    assert mini.read_session("abc.def") is None
    assert mini.read_session("") is None


def test_album_images_require_unlock(db, binding, wx, monkeypatch):
    from backend.app.services.wechat import sources

    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {
            "total": 1,
            "page": 1,
            "page_size": 40,
            "items": [{"id": "img-1", "url": "https://example.com/a.jpg", "thumb": ""}],
        },
    )
    session = mini.read_session(_login(db)["token"])
    with pytest.raises(WechatError):
        mini.list_album_images(db, session, binding.id)
    _unlock(db, session, binding.id)
    data = mini.list_album_images(db, session, binding.id)
    assert data["album_name"] == "测试相册"
    assert data["items"][0]["id"] == "img-1"


@pytest.mark.parametrize("mode", ["miniapp", "browser"])
def test_access_returns_configured_open_mode(db, binding, wx, mode):
    binding.unlock_open_mode = mode
    db.commit()
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    result = mini.access(db, session, binding.id)

    assert result["open_mode"] == mode
    assert "t=" in result["url"]


def test_home_url_cached_and_failure_backoff(db, monkeypatch):
    mini._HOME_URL_CACHE.clear()
    mini._HOME_URL_FAIL_UNTIL.clear()
    calls: list[dict] = []

    def fake_request(method, path, json_body=None, account=None):
        calls.append(json_body or {})
        return {"url_link": "https://wxaurl.cn/home"}

    monkeypatch.setattr(mini.mini_client, "request", fake_request)
    assert mini.home_url(db) == "https://wxaurl.cn/home"
    assert mini.home_url(db) == "https://wxaurl.cn/home"
    assert len(calls) == 1
    assert calls[0]["path"] == "pages/index/index"

    mini._HOME_URL_CACHE.clear()

    def boom(*args, **kwargs):
        raise RuntimeError("wechat down")

    monkeypatch.setattr(mini.mini_client, "request", boom)
    assert mini.home_url(db) == ""
    assert mini.home_url(db) == ""
    mini._HOME_URL_CACHE.clear()
    mini._HOME_URL_FAIL_UNTIL.clear()
