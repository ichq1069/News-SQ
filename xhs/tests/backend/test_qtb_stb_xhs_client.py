from __future__ import annotations

import httpx
import pytest

from backend.app.qtb.stb import xhs_client


class _Resp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.is_success = 200 <= status_code < 300

    def json(self):
        return self._payload


def test_notify_mini_review_posts_with_service_token(monkeypatch):
    monkeypatch.setenv("XHS_API_BASE", "https://xhs.example/")
    monkeypatch.setenv("STB_SERVICE_TOKEN", "service-token")
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return _Resp(200, {"ok": True, "sent": True})

    monkeypatch.setattr(xhs_client.httpx, "post", fake_post)

    result = xhs_client.notify_mini_review(
        album_id="album-1",
        image_id="image-1",
        image_name="photo.jpg",
        status="approved",
        reason="",
        uploader_email="mini-3-12@wechat.local",
    )

    assert result["sent"] is True
    assert len(calls) == 1
    assert calls[0]["url"] == "https://xhs.example/api/wechat/mini/review-callback"
    assert calls[0]["headers"]["X-STB-Service-Token"] == "service-token"
    assert calls[0]["json"] == {
        "album_id": "album-1",
        "image_id": "image-1",
        "image_name": "photo.jpg",
        "status": "approved",
        "reason": "",
        "uploader_email": "mini-3-12@wechat.local",
    }


def test_notify_mini_review_requires_config(monkeypatch):
    monkeypatch.delenv("XHS_API_BASE", raising=False)
    monkeypatch.delenv("STB_SERVICE_TOKEN", raising=False)

    called = {"flag": False}

    def fake_post(*args, **kwargs):
        called["flag"] = True
        return _Resp(200, {})

    monkeypatch.setattr(xhs_client.httpx, "post", fake_post)

    with pytest.raises(RuntimeError, match="XHS 服务地址"):
        xhs_client.notify_mini_review(
            album_id="a", image_id="i", image_name="n", status="approved"
        )
    assert called["flag"] is False


def test_notify_mini_review_propagates_error_detail(monkeypatch):
    monkeypatch.setenv("XHS_API_BASE", "https://xhs.example")
    monkeypatch.setenv("STB_SERVICE_TOKEN", "service-token")

    def fake_post(*args, **kwargs):
        return _Resp(403, {"detail": "无效的服务令牌"})

    monkeypatch.setattr(xhs_client.httpx, "post", fake_post)

    with pytest.raises(RuntimeError, match="无效的服务令牌"):
        xhs_client.notify_mini_review(
            album_id="a", image_id="i", image_name="n", status="approved"
        )


def test_notify_mini_review_maps_timeout(monkeypatch):
    monkeypatch.setenv("XHS_API_BASE", "https://xhs.example")
    monkeypatch.setenv("STB_SERVICE_TOKEN", "service-token")

    def fake_post(*args, **kwargs):
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(xhs_client.httpx, "post", fake_post)

    with pytest.raises(RuntimeError, match="超时"):
        xhs_client.notify_mini_review(
            album_id="a", image_id="i", image_name="n", status="approved"
        )