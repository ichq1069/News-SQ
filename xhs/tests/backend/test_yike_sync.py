from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base, get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.api import yike_sync as yike_api
from backend.app.services import yike_sync as ys


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'yike.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def admin_user(db):
    user = User(username="yike_admin", role="admin", password_hash="x")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def client(db, admin_user):
    app = FastAPI()
    app.include_router(yike_api.settings_router, prefix="/api")
    app.include_router(yike_api.router, prefix="/api")

    def override_db():
        yield db

    def override_user():
        return admin_user

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    with TestClient(app) as c:
        yield c


def test_mask_cookie():
    assert ys.mask_cookie("") == ""
    assert ys.mask_cookie("short") == "****"
    masked = ys.mask_cookie("BDUSS=abcdefghijklmnopqrstuvwxyz0123456789")
    assert "..." in masked
    assert "abcdefghijklmnopqrstuvwxyz" not in masked


def test_serialize_and_save_roundtrip(db, admin_user):
    row = ys.get_setting_row(db, user_id=admin_user.id, create=True)
    assert row is not None
    assert row.album_id == ys.DEFAULT_ALBUM_ID
    payload = ys.serialize_setting(row)
    assert payload["has_cookie"] is False
    assert payload["album_id"] == ys.DEFAULT_ALBUM_ID

    updated = ys.save_setting(
        db,
        user_id=admin_user.id,
        enabled=False,
        cookie="BDUSS=secretcookievalue1234567890",
        album_id="99988877766655544433",
    )
    assert updated.cookie_masked
    assert "secretcookievalue" not in updated.cookie_masked
    assert ys.get_cookie(updated) == "BDUSS=secretcookievalue1234567890"
    assert updated.album_id == "99988877766655544433"

    # empty cookie keeps the existing value (frontend "leave blank = no change")
    kept = ys.save_setting(
        db,
        user_id=admin_user.id,
        enabled=False,
        cookie="",
        album_id="99988877766655544433",
    )
    assert kept.cookie_masked
    assert ys.get_cookie(kept) == "BDUSS=secretcookievalue1234567890"

    # enabling with blank cookie still uses the stored cookie
    enabled_row = ys.save_setting(
        db,
        user_id=admin_user.id,
        enabled=True,
        cookie="",
        album_id="99988877766655544433",
    )
    assert enabled_row.enabled is True
    assert ys.get_cookie(enabled_row) == "BDUSS=secretcookievalue1234567890"

    # enabling without any cookie stored still fails
    empty_user = admin_user.__class__(username=f"yike_empty_{admin_user.id}", password_hash="x")
    db.add(empty_user)
    db.commit()
    db.refresh(empty_user)
    with pytest.raises(ValueError):
        ys.save_setting(
            db,
            user_id=empty_user.id,
            enabled=True,
            cookie="",
            album_id="99988877766655544433",
        )


def test_api_settings_mask(client):
    r = client.get("/api/settings/yike")
    assert r.status_code == 200
    body = r.json()
    assert body["has_cookie"] is False
    assert body["album_id"] == ys.DEFAULT_ALBUM_ID

    r2 = client.put(
        "/api/settings/yike",
        json={
            "cookie": "BDUSS=anothersecretvalue9999999",
            "album_id": "11122233344455566677",
            "enabled": False,
            "auto_sync": True,
        },
    )
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["has_cookie"] is True
    assert "anothersecretvalue" not in body2["cookie_masked"]
    assert body2["album_id"] == "11122233344455566677"
    assert body2["auto_sync"] is True


def test_run_sync_requires_enabled(db, admin_user):
    ys.get_setting_row(db, user_id=admin_user.id, create=True)
    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual")
    assert result["ok"] is False
    assert result["error"] == "disabled"


def test_maybe_auto_sync_off(db, admin_user):
    ys.get_setting_row(db, user_id=admin_user.id, create=True)
    assert ys.maybe_auto_sync(admin_user.id, note_ids=[1]) is None


class _FakeResponse:
    def __init__(self, body):
        self._body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self._body


class _FakeClient:
    calls: list = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url, headers=None, params=None):
        _FakeClient.calls.append((url, params))
        return _FakeResponse({"errno": 0})

    def post(self, url, headers=None, params=None):
        _FakeClient.calls.append((url, params))
        return _FakeResponse({"errno": 0, "album_id": "new-album"})


def test_get_album_detail_reads_tid(monkeypatch):
    monkeypatch.setattr(ys.httpx, "Client", _FakeClient)
    _FakeClient.calls = []

    class _DetailClient(_FakeClient):
        def get(self, url, headers=None, params=None):
            _FakeClient.calls.append((url, params))
            return _FakeResponse(
                {"errno": 0, "data": {"album_id": "42", "tid": 987, "title": "t"}}
            )

    monkeypatch.setattr(ys.httpx, "Client", _DetailClient)
    detail = ys.get_album_detail("cookie", "42")
    assert detail == {"album_id": "42", "tid": "987", "title": "t"}


def test_resolve_album_returns_detail(monkeypatch):
    called = {}

    def fake_detail(cookie, album_id):
        called["detail"] = album_id
        return {"album_id": album_id, "tid": "111", "title": ""}

    monkeypatch.setattr(ys, "get_album_detail", fake_detail)
    album = ys.resolve_album("cookie", "123")
    assert album["tid"] == "111"
    assert called["detail"] == "123"


def test_resolve_album_matches_list(monkeypatch):
    def fake_detail(cookie, album_id):
        raise RuntimeError("album detail: errno=2")

    monkeypatch.setattr(ys, "get_album_detail", fake_detail)
    monkeypatch.setattr(
        ys,
        "list_albums",
        lambda cookie: [{"album_id": "999", "tid": "555", "title": "x"}],
    )
    album = ys.resolve_album("cookie", "999")
    assert album == {"album_id": "999", "tid": "555", "title": "x"}


def test_resolve_album_creates_when_missing(monkeypatch):
    def fake_detail(cookie, album_id):
        raise RuntimeError("album detail: errno=2")

    created = {}

    def fake_create(cookie, title):
        created["title"] = title
        return {"album_id": "777", "tid": "888", "title": title}

    monkeypatch.setattr(ys, "get_album_detail", fake_detail)
    monkeypatch.setattr(ys, "list_albums", lambda cookie: [])
    monkeypatch.setattr(ys, "create_album", fake_create)
    album = ys.resolve_album("cookie", "123", create_title="SQ同步")
    assert album == {"album_id": "777", "tid": "888", "title": "SQ同步"}
    assert created["title"] == "SQ同步"


def test_add_to_album_uses_real_tid(monkeypatch):
    monkeypatch.setattr(ys.httpx, "Client", _FakeClient)
    _FakeClient.calls = []
    ys.add_to_album("cookie", "123", 456, tid="999")
    url, params = _FakeClient.calls[-1]
    assert url.endswith("/album/v1/addfile")
    assert params["album_id"] == "123"
    assert params["tid"] == "999"
    assert params["list"] == '[{"fsid": 456}]'


def test_add_to_album_looks_up_tid(monkeypatch):
    monkeypatch.setattr(ys.httpx, "Client", _FakeClient)
    _FakeClient.calls = []
    monkeypatch.setattr(
        ys,
        "get_album_detail",
        lambda cookie, album_id: {"album_id": album_id, "tid": "321", "title": ""},
    )
    ys.add_to_album("cookie", "123", 456)
    _url, params = _FakeClient.calls[-1]
    assert params["tid"] == "321"


def test_run_sync_stops_when_album_unresolved(db, admin_user, monkeypatch):
    row = ys.get_setting_row(db, user_id=admin_user.id, create=True)
    row.enabled = True
    row.album_id = "123"
    row.cookie_encrypted = "stub"
    db.commit()

    monkeypatch.setattr(ys, "get_cookie", lambda row: "cookie")
    monkeypatch.setattr(
        ys,
        "resolve_album",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("album gone")),
    )
    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual")
    assert result["ok"] is False
    assert result["failed"] == 0
    assert "album gone" in result["last_error"]


def _enable_setting(db, user, monkeypatch, *, sync_sq=False, sync_stb=False):
    row = ys.get_setting_row(db, user_id=user.id, create=True)
    row.enabled = True
    row.album_id = "123"
    row.sync_sq = sync_sq
    row.sync_stb = sync_stb
    row.cookie_encrypted = "stub"
    db.commit()
    monkeypatch.setattr(ys, "get_cookie", lambda row: "cookie")
    monkeypatch.setattr(
        ys,
        "resolve_album",
        lambda *a, **k: {"album_id": "123", "tid": "999", "title": ""},
    )
    monkeypatch.setattr(ys, "RETRY_BACKOFF_SECONDS", 0)
    return row


def test_retries_previously_failed_item(db, admin_user, monkeypatch):
    setting = _enable_setting(db, admin_user, monkeypatch)
    item = ys.YikeSyncItem(
        setting_id=setting.id,
        source_type="stb",
        source_key="stb:deadbeef",
        status="failed",
        source_url="https://img.example/1.jpg",
        attempts=1,
        error="boom",
    )
    db.add(item)
    db.commit()

    uploaded = {}

    def fake_upload(cookie, album_id, filename, content, tid=None):
        uploaded["tid"] = tid
        uploaded["filename"] = filename
        return 555

    monkeypatch.setattr(ys, "_download", lambda url, **kw: b"data")
    monkeypatch.setattr(ys, "upload_image_to_album", fake_upload)

    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual", limit=10)
    assert result["synced"] == 1
    assert result["failed"] == 0
    db.refresh(item)
    assert item.status == "synced"
    assert item.fsid == 555
    assert item.attempts == 0
    assert uploaded["tid"] == "999"


def test_in_run_retry_recovers_transient_failure(db, admin_user, monkeypatch):
    setting = _enable_setting(db, admin_user, monkeypatch)
    item = ys.YikeSyncItem(
        setting_id=setting.id,
        source_type="stb",
        source_key="stb:cafebabe",
        status="failed",
        source_url="https://img.example/2.jpg",
        attempts=0,
    )
    db.add(item)
    db.commit()

    calls = {"n": 0}

    def flaky_download(url, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("transient")
        return b"ok"

    monkeypatch.setattr(ys, "_download", flaky_download)
    monkeypatch.setattr(ys, "upload_image_to_album", lambda *a, **k: 77)

    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual", limit=10)
    assert result["synced"] == 1
    assert result["failed"] == 0
    assert calls["n"] == 2
    db.refresh(item)
    assert item.status == "synced"


def test_stops_after_max_attempts(db, admin_user, monkeypatch):
    setting = _enable_setting(db, admin_user, monkeypatch)
    item = ys.YikeSyncItem(
        setting_id=setting.id,
        source_type="stb",
        source_key="stb:badbad",
        status="failed",
        source_url="https://img.example/3.jpg",
        attempts=ys.MAX_ATTEMPTS,
    )
    db.add(item)
    db.commit()

    def must_not_download(url, **kwargs):
        raise AssertionError("capped item should not be retried")

    monkeypatch.setattr(ys, "_download", must_not_download)
    monkeypatch.setattr(ys, "upload_image_to_album", lambda *a, **k: 1)

    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual", limit=10)
    assert result["synced"] == 0
    assert result["failed"] == 0
    db.refresh(item)
    assert item.status == "failed"


def test_retries_legacy_note_without_source_url(db, admin_user, monkeypatch):
    from backend.app.models import Note, NoteAsset

    setting = _enable_setting(db, admin_user, monkeypatch, sync_sq=True, sync_stb=False)
    note = Note(
        user_id=admin_user.id,
        platform_account_id=0,
        platform="xhs",
        note_id="note-1",
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    asset = NoteAsset(note_id=note.id, asset_type="image", url="https://img.example/4.jpg")
    db.add(asset)
    db.commit()
    db.refresh(asset)

    item = ys.YikeSyncItem(
        setting_id=setting.id,
        source_type="note",
        source_key=f"asset:{asset.id}",
        status="failed",
        source_url="",
        attempts=1,
    )
    db.add(item)
    db.commit()

    seen = {}

    def fake_download(url, **kwargs):
        seen["url"] = url
        return b"x"

    monkeypatch.setattr(ys, "_download", fake_download)
    monkeypatch.setattr(ys, "upload_image_to_album", lambda *a, **k: 321)

    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual", limit=10)
    assert result["synced"] == 1
    assert seen["url"] == "https://img.example/4.jpg"
    db.refresh(item)
    assert item.status == "synced"
    assert item.source_url == "https://img.example/4.jpg"


def test_shrink_image_under_limit():
    import os
    from io import BytesIO

    from PIL import Image

    # 随机噪声图，PNG 体积较大，便于触发压缩
    raw = os.urandom(600 * 600 * 3)
    image = Image.frombytes("RGB", (600, 600), raw)
    buf = BytesIO()
    image.save(buf, format="PNG")
    original = buf.getvalue()
    assert len(original) > 40_000

    out = ys._shrink_image(original, max_bytes=40_000)
    assert len(out) <= 40_000
    Image.open(BytesIO(out)).verify()

    assert ys._shrink_image(b"tiny", max_bytes=40_000) == b"tiny"


def test_download_uses_xhs_original_for_category_url(monkeypatch):
    import backend.app.api.media_proxy as media_proxy

    token = "1040g0testcategorytoken123456"
    seen = {}

    def fake_fetch(t):
        seen["token"] = t
        return b"xhs-original-bytes", "image/jpeg"

    def boom(*_a, **_k):
        raise AssertionError("successful xhs original should not touch httpx")

    monkeypatch.setattr(media_proxy, "fetch_xhs_original", fake_fetch)
    monkeypatch.setattr(ys.httpx, "Client", boom)

    url = f"https://ci.xiaohongshu.com/note_pre_post_uhdr/{token}?imageView2/0/q/100!/format/jpg"
    assert ys._download(url) == b"xhs-original-bytes"
    assert seen["token"] == token


def test_download_falls_back_when_xhs_original_fails(monkeypatch):
    import backend.app.api.media_proxy as media_proxy

    token = "1040g0testcategorytoken999999"
    monkeypatch.setattr(
        media_proxy,
        "fetch_xhs_original",
        lambda _t: (_ for _ in ()).throw(RuntimeError("origin gone")),
    )

    class _Resp:
        content = b"cdn-bytes"

        def raise_for_status(self):
            return None

    class _Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, headers=None):
            assert token in url
            return _Resp()

    monkeypatch.setattr(ys.httpx, "Client", _Client)
    url = f"https://ci.xiaohongshu.com/note_pre_post_uhdr/{token}?imageView2/0/q/100!/format/jpg"
    assert ys._download(url) == b"cdn-bytes"


def test_tg_marker_asset_uses_local_bytes(db, admin_user, monkeypatch):
    from backend.app.models import Note, NoteAsset

    setting = _enable_setting(db, admin_user, monkeypatch, sync_sq=True, sync_stb=False)
    assert setting.sync_sq is True
    note = Note(
        user_id=admin_user.id,
        platform_account_id=0,
        platform="telegram",
        note_id="tg:100",
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    asset = NoteAsset(
        note_id=note.id,
        asset_type="image",
        url="tg://file/abc",
        local_path="tg/abc.jpg",
    )
    db.add(asset)
    db.commit()

    monkeypatch.setattr(ys, "_asset_local_bytes", lambda _asset: b"LOCAL-IMAGE")

    def no_download(url, **kwargs):
        raise AssertionError("tg:// marker must not hit the network")

    monkeypatch.setattr(ys, "_download", no_download)
    uploaded = {}

    def fake_upload(cookie, album_id, filename, content, tid=None):
        uploaded["content"] = content
        return 4242

    monkeypatch.setattr(ys, "upload_image_to_album", fake_upload)

    result = ys.run_sync(db, user_id=admin_user.id, trigger="manual", limit=10)
    assert result["synced"] == 1
    assert result["failed"] == 0
    assert uploaded["content"] == b"LOCAL-IMAGE"
