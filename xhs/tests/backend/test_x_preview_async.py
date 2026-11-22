"""X preview/crawl resolve must return immediately (CDN 524) and media missing local falls back."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.app.api import notes as notes_api
from backend.app.api import media_proxy
from backend.app.services import x_crawl_service


def test_preview_task_lifecycle(monkeypatch):
    started = {}

    def fake_preview(db, user, account_id, username):
        started["account_id"] = account_id
        started["username"] = username
        return {"username": username, "user_id": "1", "total": 0, "urls": [], "items": []}

    monkeypatch.setattr(x_crawl_service, "preview_profile", fake_preview)
    monkeypatch.setattr(
        x_crawl_service,
        "SessionLocal",
        lambda: SimpleNamespace(get=lambda *a, **k: SimpleNamespace(id=1), close=lambda: None),
    )

    task_id = x_crawl_service.start_preview_task(1, 9, "natgeo")
    # wait briefly for thread
    import time

    for _ in range(50):
        snap = x_crawl_service.get_preview_task(task_id, 1)
        if snap["status"] != "running":
            break
        time.sleep(0.02)
    snap = x_crawl_service.get_preview_task(task_id, 1)
    assert snap["status"] == "done"
    assert snap["result"]["username"] == "natgeo"
    assert started["account_id"] == 9
    with pytest.raises(HTTPException):
        x_crawl_service.get_preview_task(task_id, 2)


def test_preview_task_failure_maps_error(monkeypatch):
    def boom(db, user, account_id, username):
        raise HTTPException(status_code=400, detail="账号尚未导入 Cookie")

    monkeypatch.setattr(x_crawl_service, "preview_profile", boom)
    monkeypatch.setattr(
        x_crawl_service,
        "SessionLocal",
        lambda: SimpleNamespace(get=lambda *a, **k: SimpleNamespace(id=1), close=lambda: None),
    )
    task_id = x_crawl_service.start_preview_task(1, 1, "x")
    import time

    for _ in range(50):
        snap = x_crawl_service.get_preview_task(task_id, 1)
        if snap["status"] != "running":
            break
        time.sleep(0.02)
    snap = x_crawl_service.get_preview_task(task_id, 1)
    assert snap["status"] == "failed"
    assert "Cookie" in snap["error"]


def test_asset_display_url_missing_local_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(
        notes_api,
        "get_settings",
        lambda: SimpleNamespace(storage_dir=str(tmp_path), secret_key="test"),
    )
    asset = SimpleNamespace(
        local_path="x-asset-u3-deadbeef.jpg",
        url="https://pbs.twimg.com/media/ABC.jpg?format=jpg&name=orig",
        asset_type="image",
    )
    display = notes_api._asset_display_url(asset)
    assert display.startswith("/api/media/proxy?")
    assert "pbs.twimg.com" in display
    assert "platform=x" in display


def test_asset_display_url_existing_local_signed(tmp_path, monkeypatch):
    media = tmp_path / "media"
    media.mkdir()
    (media / "x-asset-u3-alive.jpg").write_bytes(b"x")
    monkeypatch.setattr(
        notes_api,
        "get_settings",
        lambda: SimpleNamespace(storage_dir=str(tmp_path), secret_key="test"),
    )
    asset = SimpleNamespace(
        local_path="x-asset-u3-alive.jpg",
        url="https://pbs.twimg.com/media/ABC.jpg",
        asset_type="image",
    )
    display = notes_api._asset_display_url(asset)
    assert display.startswith("/api/files/media/x-asset-u3-alive.jpg?")


def test_media_proxy_maps_upstream_404(monkeypatch):
    class FakeResp:
        status_code = 404
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_content(self, chunk_size=1):
            return iter(())

    monkeypatch.setattr(
        "requests.get",
        lambda *a, **k: FakeResp(),
    )
    with pytest.raises(HTTPException) as exc:
        media_proxy.proxy_media(
            url="https://pbs.twimg.com/media/dead.jpg",
            platform="x",
        )
    assert exc.value.status_code == 404
