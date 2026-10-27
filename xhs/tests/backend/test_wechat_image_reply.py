from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import User, WechatAccount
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


def test_handle_inbound_returns_image_and_sends_text(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "https://example.com/qrcode?ticket=8")
    monkeypatch.setattr(image_reply, "qrcode_media_id", lambda db, account, url, deadline=2.5: "MEDIA-XML")

    sent: list[dict] = []

    def fake_send(db, account, **kwargs):
        sent.append(kwargs)
        return None

    monkeypatch.setattr(messages, "send_text_reply", fake_send)

    data = {
        "MsgType": "text",
        "FromUserName": "sub-openid",
        "ToUserName": "gh_subscription",
        "Content": "绑定",
        "MsgId": "msg-image-1",
    }
    _message, _keyword, xml = messages.handle_inbound(db, subscription, data)

    assert "<MsgType><![CDATA[image]]></MsgType>" in xml
    assert "MEDIA-XML" in xml
    assert len(sent) == 1
    assert "绑定码" in sent[0]["content"]
    assert "10 分钟" in sent[0]["content"]
    assert "扫码后会自动完成绑定" in sent[0]["content"]
    assert sent[0]["timeout"] == 1.0


def test_handle_inbound_keeps_image_when_text_push_fails(db, accounts, monkeypatch):
    subscription, _service = accounts
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: "https://example.com/qrcode?ticket=8b")
    monkeypatch.setattr(image_reply, "qrcode_media_id", lambda db, account, url, deadline=2.5: "MEDIA-XML")

    def boom(*args, **kwargs):
        raise RuntimeError("custom send down")

    monkeypatch.setattr(messages, "send_text_reply", boom)

    data = {
        "MsgType": "text",
        "FromUserName": "sub-openid",
        "ToUserName": "gh_subscription",
        "Content": "绑定",
        "MsgId": "msg-image-1b",
    }
    _message, _keyword, xml = messages.handle_inbound(db, subscription, data)

    assert "<MsgType><![CDATA[image]]></MsgType>" in xml
    assert "MEDIA-XML" in xml


def test_handle_inbound_falls_back_to_text_with_link(db, accounts, monkeypatch):
    subscription, _service = accounts
    qr_url = "https://example.com/qrcode?ticket=9"
    monkeypatch.setattr(bridge, "bind_qr_url", lambda db, account, code: qr_url)
    monkeypatch.setattr(image_reply, "qrcode_media_id", lambda db, account, url, deadline=2.5: "")

    sent: list[dict] = []
    monkeypatch.setattr(messages, "send_text_reply", lambda db, account, **kwargs: sent.append(kwargs))

    data = {
        "MsgType": "text",
        "FromUserName": "sub-openid",
        "ToUserName": "gh_subscription",
        "Content": "绑定",
        "MsgId": "msg-image-2",
    }
    _message, _keyword, xml = messages.handle_inbound(db, subscription, data)

    assert "<MsgType><![CDATA[text]]></MsgType>" in xml
    assert "绑定码" in xml
    assert "10 分钟" in xml
    assert "扫码后会自动完成绑定" in xml
    assert qr_url in xml
    assert sent == []
