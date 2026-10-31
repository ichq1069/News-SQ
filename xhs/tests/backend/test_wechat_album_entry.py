from __future__ import annotations

import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api.wechat import album_router
from backend.app.core.database import Base, get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User, WechatAccount, WechatAlbumBinding
from backend.app.services.wechat import album_links as links


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://sq.example.com")
    monkeypatch.setenv("STB_PUBLIC_URL", "https://album.example.com")
    engine = create_engine(f"sqlite:///{tmp_path / 'entry.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    app = FastAPI()
    app.include_router(album_router.router, prefix="/api")

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    yield TestClient(app, follow_redirects=False), session
    session.close()


@pytest.fixture()
def admin_client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://sq.example.com")
    monkeypatch.setenv("STB_PUBLIC_URL", "https://album.example.com")
    engine = create_engine(f"sqlite:///{tmp_path / 'binding-api.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    user = User(id=1, username="admin", password_hash="x", role="admin")
    app = FastAPI()
    app.include_router(album_router.router, prefix="/api")

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    yield TestClient(app, follow_redirects=False), session
    session.close()


def _account(session, account_type="service"):
    account = WechatAccount(user_id=1, name="号", app_id=f"wx-{account_type}", app_secret_enc="x", account_type=account_type)
    session.add(account)
    session.commit()
    session.refresh(account)
    return account


def test_daily_public_entry_redirects_to_album(client):
    http, session = client
    account = _account(session)
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f0f", album_name="公开",
        keyword="公开", link_mode="daily_public", date_mode="before_today_keep",
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    _link, token, code = links.issue_link(session, binding)
    assert code == ""
    response = http.get(f"/api/wechat/album-entry/{token}")
    assert response.status_code == 302
    assert "album.example.com/a/" in response.headers["location"]
    assert "t=" in response.headers["location"]
    assert "wx_album_viewer" in response.headers.get("set-cookie", "")


def test_subscription_code_page_and_submit(client):
    http, session = client
    account = _account(session, "subscription")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f01", album_name="订阅",
        keyword="订阅", link_mode="per_user_daily", date_mode="before_today_keep",
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    link, token, code = links.issue_link(session, binding, openid="openid-sub")
    page = http.get(f"/api/wechat/album-entry/{token}")
    assert page.status_code == 200
    assert "输入验证码" in page.text
    wrong = "000000" if code != "000000" else "111111"
    bad = http.post(f"/api/wechat/album-entry/{token}/code", json={"code": wrong})
    assert bad.status_code == 400
    ok = http.post(f"/api/wechat/album-entry/{token}/code", json={"code": code})
    assert ok.status_code == 200
    assert "album.example.com" in ok.json()["redirect"]
    session.refresh(link)
    assert link.status == "consumed"
    reused = http.post(f"/api/wechat/album-entry/{token}/code", json={"code": code})
    assert reused.status_code in (400, 410)


def test_unknown_short_token_returns_404(client):
    http, _session = client
    response = http.get("/api/wechat/album-entry/not-a-real-token")
    assert response.status_code == 404
    assert "链接不可用" in response.text


def test_code_session_skips_second_prompt(client):
    http, session = client
    account = _account(session, "subscription")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f02", album_name="会话",
        keyword="会话", link_mode="per_user_daily", date_mode="before_today_keep",
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    _link, token, code = links.issue_link(session, binding, openid="openid-session")
    first = http.post(f"/api/wechat/album-entry/{token}/code", json={"code": code})
    assert first.status_code == 200
    assert "wx_album_access" in first.headers.get("set-cookie", "")
    second = http.get(f"/api/wechat/album-entry/{token}")
    assert second.status_code == 302
    assert "album.example.com/a/" in second.headers["location"]


def test_browser_ticket_enters_even_with_guide_flag(client):
    http, session = client
    account = _account(session, "service")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f03", album_name="引导",
        keyword="引导", link_mode="per_user_daily", date_mode="before_today_keep",
        in_wechat_browsing=False,
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    link, token, _code = links.issue_link(session, binding, openid="openid-guide")
    ticket = links.create_browser_ticket(session, link, "openid-guide", "openid-guide")
    response = http.get(
        f"/api/wechat/album-entry/{token}",
        params={"bt": ticket, "guide": "1"},
        headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    assert response.status_code == 302
    assert "album.example.com/a/" in response.headers["location"]
    assert "wx_album_access" in response.headers.get("set-cookie", "")
    again = http.get(
        f"/api/wechat/album-entry/{token}",
        params={"bt": ticket, "guide": "1"},
        headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    assert again.status_code == 302


def test_guide_flag_without_ticket_shows_guide(client):
    http, session = client
    account = _account(session, "service")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f04", album_name="引导2",
        keyword="引导2", link_mode="per_user_daily", date_mode="before_today_keep",
        in_wechat_browsing=False,
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    _link, token, _code = links.issue_link(session, binding, openid="openid-guide2")
    response = http.get(
        f"/api/wechat/album-entry/{token}",
        params={"guide": "1"},
        headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    assert response.status_code == 200
    assert "请在浏览器中打开" in response.text


def test_daily_public_blocked_in_wechat_when_disabled(client):
    http, session = client
    account = _account(session, "service")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f05", album_name="公开禁微",
        keyword="公开禁微", link_mode="daily_public", date_mode="before_today_keep",
        in_wechat_browsing=False,
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    _link, token, _code = links.issue_link(session, binding)
    response = http.get(
        f"/api/wechat/album-entry/{token}",
        headers={"user-agent": "Mozilla/5.0 (iPhone) MicroMessenger/8.0"},
    )
    assert response.status_code == 302
    assert "open.weixin.qq.com" in response.headers["location"]
    assert "album.example.com" not in response.headers["location"]


def test_daily_public_blocked_in_wechat_for_subscription(client):
    http, session = client
    account = _account(session, "subscription")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f06", album_name="订阅公开禁微",
        keyword="订阅公开禁微", link_mode="daily_public", date_mode="before_today_keep",
        in_wechat_browsing=False,
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    _link, token, _code = links.issue_link(session, binding)
    response = http.get(
        f"/api/wechat/album-entry/{token}",
        headers={"user-agent": "Mozilla/5.0 (iPhone) MicroMessenger/8.0"},
    )
    assert response.status_code == 200
    assert "请在浏览器中打开" in response.text
    assert "set-cookie" not in response.headers


def test_wechat_guide_includes_mini_unlock_button(client, monkeypatch):
    http, session = client
    account = _account(session, "subscription")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f07", album_name="微信引导",
        keyword="微信引导", link_mode="per_user_daily", date_mode="before_today_keep",
        in_wechat_browsing=False,
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    _link, token, _code = links.issue_link(session, binding, openid="openid-guide3")
    monkeypatch.setattr(album_router, "_mini_unlock_url", lambda *args, **kwargs: "https://mini.example.com/unlock")

    response = http.get(
        f"/api/wechat/album-entry/{token}",
        headers={"user-agent": "Mozilla/5.0 (iPhone) MicroMessenger/8.0"},
    )

    assert response.status_code == 200
    assert "打开小程序解锁" in response.text
    assert "https://mini.example.com/unlock" in response.text
    assert "在浏览器打开" in response.text
    assert "输入验证码" not in response.text


def test_binding_api_defaults_and_open_modes(admin_client):
    http, session = admin_client
    account = _account(session, "service")
    payload = {"account_id": account.id, "album_id": "670f0b6f0f0f0f0f0f0f0f08"}

    created = http.post("/api/wechat/album-bindings", json=payload)
    assert created.status_code == 200
    body = created.json()
    assert body["in_wechat_browsing"] is True
    assert body["unlock_open_mode"] == "miniapp"
    assert body["access_mode"] == "any"

    updated = http.put(
        f"/api/wechat/album-bindings/{body['id']}",
        json={"in_wechat_browsing": False, "unlock_open_mode": "browser", "access_mode": "qr_only"},
    )
    assert updated.status_code == 200
    assert updated.json()["in_wechat_browsing"] is False
    assert updated.json()["unlock_open_mode"] == "browser"
    assert updated.json()["access_mode"] == "qr_only"

    invalid = http.put(
        f"/api/wechat/album-bindings/{body['id']}",
        json={"unlock_open_mode": "popup"},
    )
    assert invalid.status_code == 422


def test_browser_ticket_is_single_use(client):
    http, session = client
    account = _account(session, "service")
    binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f09", album_name="票据",
        keyword="票据", link_mode="per_user_daily", date_mode="before_today_keep",
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    link, token, _code = links.issue_link(session, binding, openid="openid-ticket")
    ticket = links.create_browser_ticket(session, link, "openid-ticket", "openid-ticket")
    headers = {"user-agent": "Mozilla/5.0 (Linux; Android 13)"}

    first = http.get(f"/api/wechat/album-entry/{token}", params={"bt": ticket}, headers=headers)
    assert first.status_code == 302
    http.cookies.clear()
    reused = http.get(f"/api/wechat/album-entry/{token}", params={"bt": ticket}, headers=headers)
    assert reused.status_code == 410
    assert "浏览器凭证已过期或已使用" in reused.text


def test_browser_ticket_rejects_other_link(client):
    http, session = client
    account = _account(session, "service")
    first_binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f0a", album_name="票据A",
        keyword="票据A", link_mode="per_user_daily", date_mode="before_today_keep",
    )
    second_binding = WechatAlbumBinding(
        account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f0b", album_name="票据B",
        keyword="票据B", link_mode="per_user_daily", date_mode="before_today_keep",
    )
    session.add_all([first_binding, second_binding])
    session.commit()
    session.refresh(first_binding)
    session.refresh(second_binding)
    link, _token, _code = links.issue_link(session, first_binding, openid="openid-ticket-2")
    _other_link, other_token, _other_code = links.issue_link(session, second_binding, openid="openid-ticket-2")
    ticket = links.create_browser_ticket(session, link, "openid-ticket-2", "openid-ticket-2")

    response = http.get(
        f"/api/wechat/album-entry/{other_token}",
        params={"bt": ticket},
        headers={"user-agent": "Mozilla/5.0 (Linux; Android 13)"},
    )

    assert response.status_code == 410
    assert "浏览器凭证已过期或已使用" in response.text


def test_public_guide_meta_uses_miniprogram_version(client):
    http, _session = client
    response = http.get("/api/wechat/public/guide")

    assert response.status_code == 200
    data = response.json()
    assert re.match(r"^\d+\.\d+\.\d+$", data["mini_version"])
    assert data["updated_at"].endswith("+08:00")
    assert data["mini_link"] == ""
    lowered = response.text.lower()
    assert "openid" not in lowered
    assert "appsecret" not in lowered


def test_public_guide_hides_or_exposes_mini_button(client, monkeypatch):
    http, _session = client
    monkeypatch.setattr(album_router.mini_service, "home_url", lambda db: "https://wxaurl.cn/demo")

    response = http.get("/api/wechat/public/guide")

    assert response.status_code == 200
    assert response.json()["mini_link"] == "https://wxaurl.cn/demo"


def test_binding_stats_by_album_route(admin_client, monkeypatch):
    http, session = admin_client
    account = _account(session)
    binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="670f0b6f0f0f0f0f0f0f0f0b",
        album_name="统计相册",
        keyword="统计",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    links.issue_link(session, binding, openid="viewer-a")
    links.issue_link(session, binding, openid="viewer-b")
    monkeypatch.setattr(album_router.stb_client, "albums", lambda ids: {})

    response = http.get("/api/wechat/album-bindings/stats/by-album")

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["binding_id"] == binding.id
    assert items[0]["album_name"] == "统计相册"
    assert items[0]["issued"] == 2
    assert items[0]["album_view_count"] is None
