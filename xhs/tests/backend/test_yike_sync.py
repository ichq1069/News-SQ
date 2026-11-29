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
