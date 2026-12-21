from __future__ import annotations

import hashlib

import pytest
from fastapi import HTTPException, Response

from backend.app.api import media_proxy, notes


def test_thumb_platform_accepts_fallback_only_without_host():
    xhs_url = "https://ci.xiaohongshu.com/abc?imageView2/2/w/480/format/jpg"
    assert notes._thumb_platform(xhs_url, "x") == ""
    assert notes._thumb_platform("https://pbs.twimg.com/media/x.jpg", "ins") == "x"
    assert notes._thumb_platform("https://scontent.cdninstagram.com/x.jpg", "x") == "ins"
    assert notes._thumb_platform("/api/media/proxy?platform=ins&url=x", "") == "ins"


def test_thumb_failure_cache_and_clear():
    key = "pytest-thumb-failure"
    notes._clear_thumb_failed(key)
    notes._mark_thumb_failed(key)
    try:
        assert notes._thumb_failed_recently(key) is True
        notes._clear_thumb_failed(key)
        assert notes._thumb_failed_recently(key) is False
    finally:
        notes._clear_thumb_failed(key)


def test_media_size_negative_cache_returns_fast(monkeypatch):
    calls = {"count": 0}

    def fake_probe(url):
        calls["count"] += 1
        return 0

    monkeypatch.setattr(media_proxy, "_probe_content_length", fake_probe)
    url = "https://stbfile.wo58.cn/xhs/__pytest_missing_size__.jpg"
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    media_proxy._size_fail_cache.pop(key, None)
    try:
        with pytest.raises(HTTPException) as first:
            media_proxy.media_size(Response(), url=url)
        assert first.value.status_code == 404
        with pytest.raises(HTTPException) as second:
            media_proxy.media_size(Response(), url=url)
        assert second.value.status_code == 404
        assert calls["count"] == 1
    finally:
        media_proxy._size_fail_cache.pop(key, None)


def test_fetch_xhs_original_caches_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(media_proxy, "_cache_dir", lambda: tmp_path)
    calls = {"count": 0}

    def fake_ranked(token):
        calls["count"] += 1
        return []

    monkeypatch.setattr(media_proxy, "_ranked_xhs_candidates", fake_ranked)
    token = "1040g2sgpytesttoken1234567890"
    media_proxy._xhs_fail_cache.pop(token, None)
    try:
        with pytest.raises(LookupError):
            media_proxy.fetch_xhs_original(token)
        with pytest.raises(LookupError):
            media_proxy.fetch_xhs_original(token)
        assert calls["count"] == 1
    finally:
        media_proxy._xhs_fail_cache.pop(token, None)


def test_ranked_xhs_candidates_prefers_compatible_format(monkeypatch):
    raw = [{"url": "https://ci.example/raw", "kind": "raw"}]
    jpg = [{"url": "https://ci.example/jpg", "kind": "jpg"}]
    monkeypatch.setattr(media_proxy, "_xhs_candidates", lambda token: (raw, jpg))

    def fake_probe(url):
        if url.endswith("raw"):
            return {"url": url, "size": 5000, "content_type": "image/webp"}
        if url.endswith("jpg"):
            return {"url": url, "size": 4000, "content_type": "image/jpeg"}
        return None

    monkeypatch.setattr(media_proxy, "_probe_xhs", fake_probe)
    hits = media_proxy._ranked_xhs_candidates("token")
    assert [hit["url"] for hit in hits] == ["https://ci.example/jpg", "https://ci.example/raw"]
