from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import User, WechatAccount, WechatMessage
from backend.app.services.wechat import bridge, image_reply, messages

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 16


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'image-reply.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture(autouse=True)
def clean_cache():
    image_reply.clear_qr_cache()
    yield
    image_reply.clear_qr_cache()


@pytest.fixture()
def accounts(db):
    user = User(username="tester", password_hash="x", role="admin")
    db.add(user)
    db.commit()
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


class _FakeStream:
    def __init__(self, content_type: str, chunks: list[bytes]):
        self.headers = {"content-type": content_type}
        self._chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        return None

    def iter_bytes(self):
        yield from self._chunks


def test_build_image_reply_contains_media_id():
    xml = messages.build_image_reply("openid-user", "gh_account", "MEDIA-123")
    assert "<ToUserName><![CDATA[openid-user]]></ToUserName>" in xml
    assert "<FromUserName><![CDATA[gh_account]]></FromUserName>" in xml
    assert "<MsgType><![CDATA[image]]></MsgType>" in xml
    assert "<Image><MediaId><![CDATA[MEDIA-123]]></MediaId></Image>" in xml
    assert "<CreateTime>" in xml


def test_media_id_cached_per_account(db, accounts, monkeypatch):
    subscription, _service = accounts
    calls: list[dict] = []

    monkeypatch.setattr(image_reply, "download_qrcode", lambda url, timeout=1.2: (PNG_BYTES, "image/png"))

    def fake_upload(self, path, **kwargs):
        calls.append({"path": path, **kwargs})
        return {"media_id": "MEDIA-CACHED"}

    monkeypatch.setattr(image_reply.WechatClient, "upload", fake_upload)

    first = image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=1")
    second = image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=1")

    assert first == second == "MEDIA-CACHED"
    assert len(calls) == 1
    assert calls[0]["path"] == "/cgi-bin/media/upload"
    assert calls[0]["params"] == {"type": "image"}
    assert calls[0]["timeout"] > 0


def test_download_error_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts

    def boom(url, timeout=1.2):
        raise RuntimeError("network down")

    monkeypatch.setattr(image_reply, "download_qrcode", boom)
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=2") == ""


def test_download_timeout_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts

    def timeout(url, timeout=1.2):
        raise TimeoutError("qrcode download timeout")

    monkeypatch.setattr(image_reply, "download_qrcode", timeout)
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=2b") == ""


def test_http_error_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts

    class _ErrorStream(_FakeStream):
        def raise_for_status(self):
            raise RuntimeError("404")

    monkeypatch.setattr(
        image_reply.httpx,
        "stream",
        lambda *args, **kwargs: _ErrorStream("image/png", [PNG_BYTES]),
    )
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=2c") == ""


def test_oversize_download_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(
        image_reply.httpx,
        "stream",
        lambda *args, **kwargs: _FakeStream("image/png", [b"x" * (image_reply.QR_MAX_BYTES + 1)]),
    )
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=3") == ""


def test_unsupported_content_type_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(
        image_reply.httpx,
        "stream",
        lambda *args, **kwargs: _FakeStream("text/html", [PNG_BYTES]),
    )
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=4") == ""


def test_download_accepts_png_and_jpeg(monkeypatch):
    monkeypatch.setattr(
        image_reply.httpx,
        "stream",
        lambda *args, **kwargs: _FakeStream("image/png", [PNG_BYTES]),
    )
    content, content_type = image_reply.download_qrcode("https://example.com/qrcode?ticket=5")
    assert content == PNG_BYTES
    assert content_type == "image/png"

    monkeypatch.setattr(
        image_reply.httpx,
        "stream",
        lambda *args, **kwargs: _FakeStream("image/jpeg", [JPEG_BYTES]),
    )
    content, content_type = image_reply.download_qrcode("https://example.com/qrcode?ticket=6")
    assert content == JPEG_BYTES
    assert content_type == "image/jpeg"

    monkeypatch.setattr(
        image_reply.httpx,
        "stream",
        lambda *args, **kwargs: _FakeStream("image/jpg", [JPEG_BYTES]),
    )
    content, content_type = image_reply.download_qrcode("https://example.com/qrcode?ticket=6b")
    assert content == JPEG_BYTES
    assert content_type == "image/jpg"


def test_upload_without_media_id_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(image_reply, "download_qrcode", lambda url, timeout=1.2: (PNG_BYTES, "image/png"))
    monkeypatch.setattr(image_reply.WechatClient, "upload", lambda self, path, **kwargs: {})
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=7") == ""


def test_upload_error_falls_back_to_empty(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(image_reply, "download_qrcode", lambda url, timeout=1.2: (PNG_BYTES, "image/png"))

    def boom(self, path, **kwargs):
        raise RuntimeError("wechat upload down")

    monkeypatch.setattr(image_reply.WechatClient, "upload", boom)
    assert image_reply.qrcode_media_id(db, subscription, "https://example.com/qrcode?ticket=7b") == ""


def test_same_ticket_cached_per_account(db, accounts, monkeypatch):
    subscription, service = accounts
    calls: list[int] = []
    monkeypatch.setattr(image_reply, "download_qrcode", lambda url, timeout=1.2: (PNG_BYTES, "image/png"))

    def fake_upload(self, path, **kwargs):
        calls.append(self.account.id)
        return {"media_id": f"MEDIA-{self.account.id}"}

    monkeypatch.setattr(image_reply.WechatClient, "upload", fake_upload)
    qr_url = "https://example.com/qrcode?ticket=same"

    assert image_reply.qrcode_media_id(db, subscription, qr_url) == f"MEDIA-{subscription.id}"
    assert image_reply.qrcode_media_id(db, service, qr_url) == f"MEDIA-{service.id}"
    assert calls == [subscription.id, service.id]


class _FakeClock:
    def __init__(self) -> None:
        self.value = 1000.0

    def monotonic(self) -> float:
        return self.value


def test_expired_cache_reuploads(db, accounts, monkeypatch):
    subscription, _service = accounts
    calls: list[str] = []
    clock = _FakeClock()
    clock.value = 1000.0
    monkeypatch.setattr(image_reply, "time", clock)
    monkeypatch.setattr(image_reply, "download_qrcode", lambda url, timeout=1.2: (PNG_BYTES, "image/png"))

    def fake_upload(self, path, **kwargs):
        calls.append("upload")
        return {"media_id": f"MEDIA-{len(calls)}"}

    monkeypatch.setattr(image_reply.WechatClient, "upload", fake_upload)
    qr_url = "https://example.com/qrcode?ticket=expire"

    assert image_reply.qrcode_media_id(db, subscription, qr_url) == "MEDIA-1"
    assert image_reply.qrcode_media_id(db, subscription, qr_url) == "MEDIA-1"
    clock.value += image_reply.QR_CACHE_TTL_SECONDS + 1
    assert image_reply.qrcode_media_id(db, subscription, qr_url) == "MEDIA-2"
    assert calls == ["upload", "upload"]


def _bind_data(msg_id: str) -> dict:
    return {
        "MsgType": "text",
        "FromUserName": "sub-openid",
        "ToUserName": "gh_subscription",
        "Content": "绑定",
        "MsgId": msg_id,
    }


def test_handle_inbound_returns_text_and_schedules_qr(db, accounts, monkeypatch):
    subscription, _service = accounts
    scheduled: list[tuple] = []
    monkeypatch.setattr(
        image_reply,
        "send_qrcode_message",
        lambda account_id, openid, code: scheduled.append((account_id, openid, code)),
    )

    _message, _keyword, xml = messages.handle_inbound(db, subscription, _bind_data("msg-image-1"))

    assert "<MsgType><![CDATA[text]]></MsgType>" in xml
    assert "绑定码" in xml
    assert "10 分钟" in xml
    assert "二维码稍后发送" in xml
    assert len(scheduled) == 1
    assert scheduled[0][:2] == (subscription.id, "sub-openid")
    code = next(token for token in xml.replace("，", " ").split() if token.isdigit() and len(token) == 6)
    assert scheduled[0][2] == code


def test_handle_inbound_keeps_text_when_schedule_fails(db, accounts, monkeypatch):
    subscription, _service = accounts

    def boom(*args, **kwargs):
        raise RuntimeError("background start failed")

    monkeypatch.setattr(image_reply, "send_qrcode_message", boom)

    _message, _keyword, xml = messages.handle_inbound(db, subscription, _bind_data("msg-image-1b"))

    assert "<MsgType><![CDATA[text]]></MsgType>" in xml
    assert "绑定码" in xml
    assert "二维码稍后发送" in xml


def test_deliver_qrcode_image_sends_custom_message(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "https://example.com/qrcode?ticket=8")
    monkeypatch.setattr(image_reply, "qrcode_media_id", lambda db, account, url, deadline=15.0: "MEDIA-1")
    posted: list[tuple] = []

    def fake_post(self, path, payload, timeout=60):
        posted.append((path, payload, timeout))
        return {}

    monkeypatch.setattr(image_reply.WechatClient, "post", fake_post)

    assert image_reply.deliver_qrcode_image(db, subscription, "sub-openid", "123456") is True
    assert posted == [
        (
            "/cgi-bin/message/custom/send",
            {"touser": "sub-openid", "msgtype": "image", "image": {"media_id": "MEDIA-1"}},
            10,
        )
    ]
    row = db.query(WechatMessage).filter_by(direction="out", msg_type="image").one()
    assert row.status == "sent"
    assert row.raw_json["bind_code"] == "123456"


def test_deliver_qrcode_image_marks_failure(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "https://example.com/qrcode?ticket=9")
    monkeypatch.setattr(image_reply, "qrcode_media_id", lambda db, account, url, deadline=15.0: "MEDIA-2")

    def boom(self, path, payload, timeout=60):
        raise RuntimeError("custom send down")

    monkeypatch.setattr(image_reply.WechatClient, "post", boom)

    assert image_reply.deliver_qrcode_image(db, subscription, "sub-openid", "654321") is False
    row = db.query(WechatMessage).filter_by(direction="out", msg_type="image").one()
    assert row.status == "failed"
