import os
from types import SimpleNamespace

import pytest

from backend.app.api.notes import _xhs_asset_original_url


@pytest.fixture(autouse=True)
def _public_base(monkeypatch):
    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://api.example.com")


def _asset(token, sort_order=0):
    return SimpleNamespace(asset_type="image", xhs_token=token, sort_order=sort_order)


def _note(platform="xhs", raw=None):
    return SimpleNamespace(platform=platform, raw_json=raw or {})


def test_uses_xhs_token_directly_ignoring_sort_order():
    note = _note(raw={})
    asset = _asset("1040g2sg31abcdefghijklmn", sort_order=9)
    url = _xhs_asset_original_url(note, asset, image_count=99)
    assert url == "https://api.example.com/api/media/xhs-original?token=1040g2sg31abcdefghijklmn"


def test_falls_back_to_image_list_when_no_token():
    raw = {
        "image_list": [
            {"info_list": [{"url": "https://sns-img-qc.xhscdn.com/1040g2sg31tokentokentok1"}]},
            {"info_list": [{"url": "https://sns-img-qc.xhscdn.com/1040g2sg31tokentokentok2"}]},
        ]
    }
    note = _note(raw=raw)
    asset = _asset("", sort_order=1)
    url = _xhs_asset_original_url(note, asset, image_count=2)
    assert url.endswith("token=1040g2sg31tokentokentok2")


def test_returns_empty_when_no_token_and_count_mismatch():
    raw = {"image_list": [{"info_list": [{"url": "https://sns-img-qc.xhscdn.com/1040g2sg31tokentokentok1"}]}]}
    note = _note(raw=raw)
    asset = _asset("", sort_order=0)
    assert _xhs_asset_original_url(note, asset, image_count=3) == ""


def test_non_xhs_platform_returns_empty():
    note = _note(platform="weibo")
    asset = _asset("1040g2sg31abcdefghijklmn")
    assert _xhs_asset_original_url(note, asset, image_count=1) == ""