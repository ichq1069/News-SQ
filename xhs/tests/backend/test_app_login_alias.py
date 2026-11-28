"""User APP login payload aliases and validation."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api.app_router import AppLoginPayload, router
from backend.app.core.database import get_db


class _FakeDb:
    def scalar(self, *_args, **_kwargs):
        return None


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: _FakeDb()
    return TestClient(app)


def test_login_payload_accepts_username_alias() -> None:
    payload = AppLoginPayload.model_validate(
        {"username": "2314429716", "password": "123456"}
    )
    assert payload.qq == "2314429716"
    assert payload.password == "123456"


def test_login_payload_accepts_qq_field() -> None:
    payload = AppLoginPayload.model_validate(
        {"qq": "2314429716", "password": "abcdef"}
    )
    assert payload.qq == "2314429716"


def test_login_endpoint_not_422_for_username_body() -> None:
    client = _client()
    resp = client.post(
        "/api/app/login",
        json={"username": "2314429716", "password": "123456"},
    )
    assert resp.status_code != 422
    assert resp.status_code in (200, 401)


def test_login_endpoint_not_422_for_qq_body() -> None:
    client = _client()
    resp = client.post(
        "/api/app/login",
        json={"qq": "2314429716", "password": "123456"},
    )
    assert resp.status_code != 422
    assert resp.status_code in (200, 401)
