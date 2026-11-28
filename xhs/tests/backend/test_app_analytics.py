from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api import app_analytics
from backend.app.core.database import Base, get_db
from backend.app.core.deps import get_current_admin
from backend.app.core.security import create_access_token, hash_password
from backend.app.models import AppEvent, User


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def client(db):
    admin = User(username="admin_stat", password_hash=hash_password("secret12"), role="admin")
    db.add(admin)
    db.commit()

    app = FastAPI()
    app.include_router(app_analytics.router)

    def _override_db():
        yield db

    def _override_admin():
        return admin

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_admin] = _override_admin
    return TestClient(app)


def _ingest(client, events, app_id="com.shequn.gallery", **extra):
    payload = {
        "app_id": app_id,
        "app_name": extra.get("app_name", "Gallery"),
        "device_id": extra.get("device_id", "device-1"),
        "person_key": extra.get("person_key", "mini:1001"),
        "app_version": extra.get("app_version", "1.0.1"),
        "events": events,
    }
    return client.post("/app-analytics/events", json=payload)


def test_ingest_rejects_invalid_app_and_empty(client):
    resp = client.post(
        "/app-analytics/events",
        json={"app_id": "evil.app", "events": [{"event_name": "app_launch"}]},
    )
    assert resp.status_code == 400

    resp = client.post(
        "/app-analytics/events",
        json={"app_id": "com.shequn.gallery", "events": []},
    )
    assert resp.status_code == 400

    resp = client.post(
        "/app-analytics/events",
        json={"app_id": "com.shequn.gallery", "events": [{"event_name": "  "}]},
    )
    assert resp.status_code == 400


def test_ingest_and_overview_trend_events(client, db):
    day = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
    resp = _ingest(
        client,
        [
            {"event_name": "app_launch", "occurred_at": day.isoformat()},
            {"event_name": "screen_view", "occurred_at": day.isoformat(), "props": {"screen": "albums"}},
            {"event_name": "login", "occurred_at": day.isoformat()},
            {"event_name": "album_open", "occurred_at": day.isoformat(), "props": {"binding_id": 3}},
            {"event_name": "unlock", "occurred_at": day.isoformat()},
            {"event_name": "custom_unknown", "occurred_at": day.isoformat()},
        ],
        person_key="mini:42",
        device_id="dev-abc",
    )
    assert resp.status_code == 200
    assert resp.json()["uploaded"] == 6

    assert db.query(AppEvent).count() == 6
    unknown = db.query(AppEvent).filter_by(event_name="custom_unknown").one()
    assert unknown.is_registered == 0
    known = db.query(AppEvent).filter_by(event_name="login").one()
    assert known.is_registered == 1
    assert known.category == "album"

    overview = client.get("/admin/app-analytics/overview").json()
    gallery = next(item for item in overview["apps"] if item["app_id"] == "com.shequn.gallery")
    assert gallery["launches"] == 1
    assert gallery["screen_views"] == 1
    assert gallery["dau"] == 1
    assert gallery["key_events"]["login"] == 1
    assert gallery["key_events"]["unlock"] == 1

    trend = client.get("/admin/app-analytics/trend", params={"app_id": "com.shequn.gallery"}).json()
    assert trend["items"]
    assert any(item["launches"] == 1 for item in trend["items"])
    assert any(item["dau"] == 1 for item in trend["items"])

    events = client.get(
        "/admin/app-analytics/events",
        params={"event_name": "login", "app_id": "com.shequn.gallery"},
    ).json()
    assert events["total"] == 1
    assert events["items"][0]["event_label"] == "登录"
    assert events["items"][0]["is_registered"] is True

    unregistered = client.get(
        "/admin/app-analytics/events",
        params={"event_name": "custom_unknown"},
    ).json()
    assert unregistered["items"][0]["is_registered"] is False

    dictionary = client.get("/admin/app-analytics/dictionary").json()
    names = {item["event_name"] for item in dictionary["items"]}
    assert "album_open" in names
    assert "binding_create" in names


def test_admin_event_and_dau_distinct(client):
    now = datetime.now()
    earlier = now - timedelta(hours=2)
    _ingest(
        client,
        [
            {"event_name": "app_launch", "occurred_at": earlier.isoformat()},
            {"event_name": "app_launch", "occurred_at": now.isoformat()},
        ],
        app_id="com.shequn.quicksave",
        person_key="admin:3",
        device_id="admin-device",
        app_name="SQ",
    )
    overview = client.get("/admin/app-analytics/overview").json()
    admin_app = next(item for item in overview["apps"] if item["app_id"] == "com.shequn.quicksave")
    assert admin_app["launches"] == 2
    assert admin_app["dau"] == 1


def test_ingest_requires_admin_for_stats(client, db, monkeypatch):
    app = client.app

    def _deny():
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="需要管理员权限")

    app.dependency_overrides[get_current_admin] = _deny
    resp = client.get("/admin/app-analytics/overview")
    assert resp.status_code == 403
