import json

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.platforms.douyin import adapter
from backend.app.platforms.douyin.loader import DouyinVendorImportError
from backend.app.platforms.douyin.normalize import (
    extract_aweme_from_search_item,
    work_info_to_row,
)

from test_api import _override_database, _register_and_get_access_token

client = TestClient(app)


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _aweme_sample(aweme_id: str = "7252322873258315023") -> dict:
    return {
        "aweme_id": aweme_id,
        "desc": "爆炒腰花的图文作品",
        "aweme_type": 68,
        "create_time": 1728000000,
        "author": {
            "sec_uid": "MS4wLjABAAAA_test_sec",
            "nickname": "爆炒腰花",
            "avatar_thumb": {"url_list": ["https://img.example/avatar.jpg"]},
            "follower_count": 1234,
        },
        "video": {
            "cover": {"url_list": ["https://img.example/cover.jpg"]},
            "play_addr": {"url_list": ["https://v.example/play.mp4"]},
        },
        "images": [
            {"url_list": ["https://img.example/1.jpg"]},
            {"url_list": ["https://img.example/2.jpg"]},
        ],
        "statistics": {"digg_count": 10, "comment_count": 3, "collect_count": 5, "share_count": 2},
        "text_extra": [{"hashtag_name": "健身"}, {"hashtag_name": "体育生"}],
    }


def test_work_info_to_row_normalizes_fields():
    row = work_info_to_row(_aweme_sample())
    assert row["note_id"] == "7252322873258315023"
    assert row["author_name"] == "爆炒腰花"
    assert row["work_type"] == "images"
    assert row["cover_url"] == "https://img.example/cover.jpg"
    assert row["image_urls"] == ["https://img.example/1.jpg", "https://img.example/2.jpg"]
    assert row["digg_count"] == 10
    assert row["topics"] == ["健身", "体育生"]
    assert row["author_id"] == "MS4wLjABAAAA_test_sec"


def test_work_info_to_row_is_defensive_on_missing_keys():
    minimal = {"aweme_id": "1", "desc": "only desc"}
    row = work_info_to_row(minimal)
    assert row["note_id"] == "1"
    assert row["image_urls"] == []
    assert row["digg_count"] == 0


def test_extract_aweme_from_search_item():
    assert extract_aweme_from_search_item({"aweme_info": _aweme_sample()})["aweme_id"] == "7252322873258315023"
    assert extract_aweme_from_search_item({"other": 1}) is None


def test_create_account_rejects_cookie_without_uifid(tmp_path, monkeypatch):
    db_dependency = _override_database(tmp_path)
    try:
        token = _register_and_get_access_token()

        def fake_verify(_cookie):
            raise adapter.DouyinAdapterError("Cookie 缺少 UIFID 字段")

        monkeypatch.setattr(adapter, "verify_cookie", fake_verify)
        response = client.post(
            "/api/douyin/accounts",
            headers=_auth_header(token),
            json={"cookie_string": "sessionid=abc; odin_tt=xyz"},
        )
        assert response.status_code == 400
        assert "UIFID" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_create_account_persists_and_lists(tmp_path, monkeypatch):
    db_dependency = _override_database(tmp_path)
    try:
        token = _register_and_get_access_token()
        monkeypatch.setattr(
            adapter,
            "verify_cookie",
            lambda _c: {
                "external_user_id": "sec_test_1",
                "nickname": "测试号",
                "avatar_url": "https://img.example/a.jpg",
                "auth": object(),
            },
        )
        monkeypatch.setattr(
            adapter,
            "bundle_from_auth",
            lambda _a: {"cookie": "UIFID=1; sessionid=abc"},
        )
        create_response = client.post(
            "/api/douyin/accounts",
            headers=_auth_header(token),
            json={"cookie_string": "UIFID=1; sessionid=abc"},
        )
        assert create_response.status_code == 200
        created = create_response.json()
        assert created["platform"] == "douyin"
        assert created["nickname"] == "测试号"
        assert created["status"] == "active"

        list_response = client.get("/api/douyin/accounts", headers=_auth_header(token))
        assert list_response.status_code == 200
        items = list_response.json()["items"]
        assert len(items) == 1
        assert items[0]["external_user_id"] == "sec_test_1"
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def _create_douyin_account(token: str) -> int:
    response = client.post(
        "/api/douyin/accounts",
        headers=_auth_header(token),
        json={"cookie_string": "UIFID=1; sessionid=abc"},
    )
    assert response.status_code == 200
    return response.json()["id"]


def test_crawl_user_works_idempotent(tmp_path, monkeypatch):
    db_dependency = _override_database(tmp_path)
    try:
        token = _register_and_get_access_token()
        monkeypatch.setattr(
            adapter,
            "verify_cookie",
            lambda _c: {"external_user_id": "sec_crawl", "nickname": "采集号", "avatar_url": "", "auth": object()},
        )
        monkeypatch.setattr(adapter, "bundle_from_auth", lambda _a: {"cookie": "UIFID=1"})
        account_id = _create_douyin_account(token)

        monkeypatch.setattr(adapter, "auth_from_bundle", lambda _b: object())
        monkeypatch.setattr(adapter, "normalize_user_url", lambda u: u)
        page = {"items": [_aweme_sample("111"), _aweme_sample("222")], "max_cursor": "99", "has_more": 1}
        monkeypatch.setattr(adapter, "fetch_user_works", lambda _a, _u, _c: page)
        monkeypatch.setattr(
            "backend.app.platforms.douyin.ingest._download_image",
            lambda _u, _uid: "fake.jpg",
        )

        first = client.post(
            "/api/douyin/crawl/user-works",
            headers=_auth_header(token),
            json={"account_id": account_id, "user_url": "https://www.douyin.com/user/sec_crawl", "save": True},
        )
        assert first.status_code == 200
        first_payload = first.json()
        assert first_payload["created"] == 2
        assert first_payload["skipped"] == 0
        assert first_payload["max_cursor"] == "99"
        assert first_payload["has_more"] == 1

        second = client.post(
            "/api/douyin/crawl/user-works",
            headers=_auth_header(token),
            json={"account_id": account_id, "user_url": "https://www.douyin.com/user/sec_crawl", "save": True},
        )
        assert second.json()["created"] == 0
        assert second.json()["skipped"] == 2

        works = client.get("/api/douyin/works", headers=_auth_header(token))
        assert works.status_code == 200
        assert works.json()["total"] == 2
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_crawl_rejects_foreign_account(tmp_path, monkeypatch):
    db_dependency = _override_database(tmp_path)
    try:
        owner_token = _register_and_get_access_token("owner")
        monkeypatch.setattr(
            adapter,
            "verify_cookie",
            lambda _c: {"external_user_id": "sec_x", "nickname": "n", "avatar_url": "", "auth": object()},
        )
        monkeypatch.setattr(adapter, "bundle_from_auth", lambda _a: {"cookie": "UIFID=1"})
        account_id = _create_douyin_account(owner_token)

        other_token = _register_and_get_access_token("other")
        response = client.post(
            "/api/douyin/crawl/user-works",
            headers=_auth_header(other_token),
            json={"account_id": account_id, "user_url": "https://www.douyin.com/user/sec_x", "save": False},
        )
        assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_search_and_ingest(tmp_path, monkeypatch):
    db_dependency = _override_database(tmp_path)
    try:
        token = _register_and_get_access_token()
        monkeypatch.setattr(
            adapter,
            "verify_cookie",
            lambda _c: {"external_user_id": "sec_s", "nickname": "s", "avatar_url": "", "auth": object()},
        )
        monkeypatch.setattr(adapter, "bundle_from_auth", lambda _a: {"cookie": "UIFID=1"})
        account_id = _create_douyin_account(token)

        monkeypatch.setattr(adapter, "auth_from_bundle", lambda _b: object())
        search_result = {"items": [_aweme_sample("333")], "has_more": 0, "offset": "15"}
        monkeypatch.setattr(adapter, "search_works", lambda _a, _q, _o, **_k: search_result)
        monkeypatch.setattr(
            "backend.app.platforms.douyin.ingest._download_image",
            lambda _u, _uid: "fake.jpg",
        )

        search_response = client.post(
            "/api/douyin/works/search",
            headers=_auth_header(token),
            json={"account_id": account_id, "query": "健身"},
        )
        assert search_response.status_code == 200
        items = search_response.json()["items"]
        assert items[0]["note_id"] == "333"

        ingest_response = client.post(
            "/api/douyin/works/ingest",
            headers=_auth_header(token),
            json={"account_id": account_id, "rows": items},
        )
        assert ingest_response.status_code == 200
        assert ingest_response.json()["created"] == 1
    finally:
        app.dependency_overrides.pop(db_dependency, None)
