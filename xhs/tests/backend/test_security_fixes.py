from __future__ import annotations

import os
import time

import pytest

from backend.app.api import notes
from backend.app.platforms.douyin.adapter import DouyinAdapterError, normalize_work_url


def test_fetch_remote_media_rejects_unlisted_redirect_target(monkeypatch):
    class FakeResponse:
        status_code = 302
        headers = {"location": "http://127.0.0.1:8000/admin"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeSession:
        def get(self, *args, **kwargs):
            assert kwargs.get("allow_redirects") is False
            return FakeResponse()

    monkeypatch.setattr(notes, "_media_session", lambda: FakeSession())
    monkeypatch.setattr("backend.app.api.media_proxy._proxy_for", lambda platform: None)
    with pytest.raises(ValueError, match="redirect host not allowed"):
        notes._fetch_remote_media("https://sns-img-qc.xhscdn.com/abc", "xhs")


def test_fetch_remote_media_rejects_unlisted_host():
    with pytest.raises(ValueError, match="unsupported thumb host"):
        notes._fetch_remote_media("https://example.com/a.jpg", "xhs")


def test_resolve_thumb_redirect_blocks_https_downgrade():
    with pytest.raises(ValueError, match="redirect downgrade"):
        notes._resolve_thumb_redirect("https://sns-img-qc.xhscdn.com/a", "http://sns-img-qc.xhscdn.com/b")


def test_prune_thumb_cache_removes_expired_and_keeps_recent(tmp_path, monkeypatch):
    monkeypatch.setenv("THUMB_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(notes, "_THUMB_CACHE_MAX_BYTES", 10)
    monkeypatch.setattr(notes, "_THUMB_CACHE_TTL_SECONDS", 100.0)
    now = time.time()
    old = tmp_path / "old.jpg"
    old.write_bytes(b"x" * 20)
    recent = tmp_path / "recent.jpg"
    recent.write_bytes(b"y" * 20)
    os.utime(old, (now - 10_000, now - 10_000))
    os.utime(recent, (now - 10, now - 10))
    removed = notes._prune_thumb_cache(force=True, now=now)
    assert removed == 1
    assert not old.exists()
    assert recent.exists()


def test_prune_thumb_cache_enforces_size_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("THUMB_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(notes, "_THUMB_CACHE_MAX_BYTES", 10)
    monkeypatch.setattr(notes, "_THUMB_CACHE_TTL_SECONDS", 100_000.0)
    now = time.time()
    first = tmp_path / "first.jpg"
    first.write_bytes(b"a" * 8)
    second = tmp_path / "second.jpg"
    second.write_bytes(b"b" * 8)
    os.utime(first, (now - 5000, now - 5000))
    os.utime(second, (now - 4000, now - 4000))
    removed = notes._prune_thumb_cache(force=True, now=now)
    assert removed == 1
    assert not first.exists()
    assert second.exists()


def test_normalize_work_url_rejects_spoofed_short_link():
    with pytest.raises(DouyinAdapterError):
        normalize_work_url("https://evil.example.com/v.douyin.com/abc")


def test_asset_thumb_rejects_unlisted_host():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        notes.asset_thumb(url="https://example.com/a.jpg", w=None, platform="")
    assert exc.value.status_code == 400
