from __future__ import annotations

from backend.app.models import User, WechatAccount, WechatKeyword, WechatMessage
from backend.app.services.wechat.drafts import _mockup_cache_key
from backend.app.services.wechat import messages as messages_mod
from backend.app.services.wechat.messages import _build_reply, handle_inbound, schedule_auto_image


def test_mockup_cache_key_separates_modes():
    assert _mockup_cache_key("123", {"mockup_enabled": False}) == "123"
    assert _mockup_cache_key("123", {"mockup_enabled": True, "mockup_mode": "lock"}).endswith("#shell:lock")
    assert _mockup_cache_key("https://x/a.jpg", {"mockup_enabled": True, "mockup_mode": "chat"}).endswith("#shell:chat")
    assert _mockup_cache_key("123", {"mockup_enabled": True, "mockup_mode": "lock"}) != _mockup_cache_key(
        "123", {"mockup_enabled": True, "mockup_mode": "home"}
    )


def _account(**kwargs) -> WechatAccount:
    data = {
        "user_id": 1,
        "name": "svc",
        "app_id": "wx_test_account",
        "app_secret_enc": "x",
        "account_type": "service",
        "original_id": "gh_test",
        **kwargs,
    }
    return WechatAccount(**data)


def test_build_reply_schedules_image(monkeypatch):
    scheduled: list[tuple[int, str, str]] = []

    def fake_schedule(account_id: int, openid: str, image_url: str, *, source_message_id=None):
        scheduled.append((account_id, openid, image_url))

    monkeypatch.setattr(messages_mod, "schedule_auto_image", fake_schedule)
    account = _account()
    message = WechatMessage(
        account_id=1,
        openid="o123",
        direction="in",
        msg_type="event",
        content="",
        event="subscribe",
        status="received",
    )
    xml = _build_reply(
        None,
        account,
        message,
        {"ToUserName": "gh_test"},
        "欢迎关注",
        image_url="https://cdn.example.com/welcome.png",
    )
    assert "<![CDATA[欢迎关注]]>" in xml
    assert scheduled == [(None, "o123", "https://cdn.example.com/welcome.png")]


class _FakeDb:
    def commit(self) -> None:
        return None

    def refresh(self, obj) -> None:
        return None

    def rollback(self) -> None:
        return None


def test_handle_inbound_subscribe_falls_back_to_account_reply(monkeypatch):
    def fake_record(db, account, data):
        return WechatMessage(
            account_id=account.id,
            openid=str(data.get("FromUserName") or ""),
            direction="in",
            msg_type=str(data.get("MsgType") or "event"),
            content="",
            event=str(data.get("Event") or ""),
            status="received",
            raw_json=data,
        )

    def fake_album(*a, **k):
        return ""

    def fake_bridge(*a, **k):
        return None

    def fake_scan(*a, **k):
        return None, ""

    def fake_schedule(*a, **k):
        return None

    monkeypatch.setattr(messages_mod, "record_inbound", fake_record)
    monkeypatch.setattr(messages_mod, "schedule_auto_image", fake_schedule)
    monkeypatch.setattr("backend.app.services.wechat.album_menu.handle_album_message", fake_album)
    monkeypatch.setattr("backend.app.services.wechat.bridge.handle_bridge_message", fake_bridge)
    monkeypatch.setattr("backend.app.services.wechat.qrcodes.handle_scan_event", fake_scan)

    account = _account(subscribe_reply="账号默认欢迎", subscribe_image_url="")
    out_msg, rule, xml = handle_inbound(
        None,
        account,
        {"MsgType": "event", "Event": "subscribe", "ToUserName": "gh_test", "FromUserName": "o_sub"},
    )
    assert rule is None
    assert "账号默认欢迎" in xml


def test_handle_inbound_keyword_image(monkeypatch):
    scheduled: list[str] = []

    def fake_record(db, account, data):
        return WechatMessage(
            account_id=account.id,
            openid=str(data.get("FromUserName") or ""),
            direction="in",
            msg_type="text",
            content=str(data.get("Content") or ""),
            status="received",
            raw_json=data,
        )

    account = _account()
    rule = WechatKeyword(
        account_id=account.id,
        user_id=1,
        keyword="目录",
        match_type="exact",
        reply_content="这是目录",
        reply_image_url="https://cdn.example.com/menu.png",
        priority=0,
        enabled=True,
        hit_count=0,
    )

    def fake_album(*a, **k):
        return ""

    def fake_bridge(*a, **k):
        return None

    def fake_oa(*a, **k):
        return ""

    def fake_schedule(account_id, openid, image_url, *, source_message_id=None):
        scheduled.append(image_url)

    monkeypatch.setattr(messages_mod, "record_inbound", fake_record)
    monkeypatch.setattr(messages_mod, "match_keyword", lambda *a, **k: rule)
    monkeypatch.setattr(messages_mod, "schedule_auto_image", fake_schedule)
    monkeypatch.setattr("backend.app.services.wechat.album_menu.handle_album_message", fake_album)
    monkeypatch.setattr("backend.app.services.wechat.bridge.handle_bridge_message", fake_bridge)
    monkeypatch.setattr("backend.app.services.wechat.app_login.handle_oa_keyword", fake_oa)

    out_msg, matched, xml = handle_inbound(
        _FakeDb(),
        account,
        {"MsgType": "text", "Content": "目录", "ToUserName": "gh_test", "FromUserName": "o_kw"},
    )
    assert matched is not None
    assert "这是目录" in xml
    assert scheduled == ["https://cdn.example.com/menu.png"]


def test_schedule_auto_image_skips_empty():
    schedule_auto_image(0, "", "https://x/a.png")
    schedule_auto_image(1, "", "https://x/a.png")
    schedule_auto_image(1, "o1", "")
