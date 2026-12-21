from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api import ops_status
from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.models import User


@pytest.fixture()
def client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'ops-status.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    admin = User(username="ops-admin", password_hash="x", role="admin")
    user = User(username="ops-user", password_hash="x", role="user")
    session.add_all([admin, user])
    session.commit()
    session.refresh(admin)
    session.refresh(user)

    app = FastAPI()
    app.include_router(ops_status.router, prefix="/api")

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    try:
        yield TestClient(app), admin, user
    finally:
        session.close()


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def test_ops_status_requires_authentication(client):
    test_client, _admin, _user = client
    assert test_client.get("/api/ops/status").status_code == 401


def test_ops_status_requires_admin(client):
    test_client, _admin, user = client
    assert test_client.get("/api/ops/status", headers=_headers(user)).status_code == 403


def test_ops_status_returns_runtime_overview(client):
    test_client, admin, _user = client
    response = test_client.get("/api/ops/status", headers=_headers(admin))
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "sq-hub"
    assert payload["database"]["ok"] is True
    assert payload["database"]["dialect"] == "sqlite"
    assert payload["features"]["public_registration_enabled"] is False
    assert "running" in payload["tasks"]
    assert "broken_image_scan" in payload
    assert "web_vitals" in payload
    assert "total_samples" in payload["web_vitals"]
    body = response.text.lower()
    for forbidden in ("password", "secret", "api_key", "token"):
        assert forbidden not in body
