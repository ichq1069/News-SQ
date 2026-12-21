from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api_log_middleware import redact_query_string
from backend.app.core.config import get_settings
from backend.app.core.login_throttle import reset_login_throttle
from backend.app.core.security import create_access_token, hash_password
from backend.app.main import app
from backend.app.models import User, WechatAccount


@pytest.fixture()
def app_env(tmp_path):
    from backend.app.core.database import Base, get_db

    engine = create_engine(
        f"sqlite:///{tmp_path / 'security-hardening.db'}",
        connect_args={"check_same_thread": False},
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    reset_login_throttle()
    get_settings.cache_clear()
    try:
        yield TestClient(app), SessionLocal
    finally:
        app.dependency_overrides.pop(get_db, None)
        reset_login_throttle()
        get_settings.cache_clear()


def _create_user(SessionLocal, username: str, role: str = "user", password: str = "secret123"):
    db = SessionLocal()
    try:
        user = User(username=username, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id
    finally:
        db.close()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_public_registration_disabled_by_default_and_reserved_admin_name(app_env, monkeypatch):
    client, _ = app_env
    monkeypatch.delenv("PUBLIC_REGISTRATION_ENABLED", raising=False)
    get_settings.cache_clear()

    closed = client.post(
        "/api/auth/register",
        json={"username": "new-operator", "password": "secret123"},
    )
    assert closed.status_code == 403, closed.text

    monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", "true")
    get_settings.cache_clear()
    reserved_name = (get_settings().admin_username or "").strip()
    assert reserved_name
    reserved = client.post(
        "/api/auth/register",
        json={"username": reserved_name, "password": "secret123"},
    )
    assert reserved.status_code == 400, reserved.text

    allowed = client.post(
        "/api/auth/register",
        json={"username": "allowed-operator", "password": "secret123"},
    )
    assert allowed.status_code == 200, allowed.text


def test_admin_and_app_login_are_throttled_after_repeated_failures(app_env):
    client, _ = app_env
    reset_login_throttle()
    for _ in range(8):
        response = client.post(
            "/api/auth/login",
            json={"username": "throttle-admin", "password": "wrong-password"},
        )
        assert response.status_code == 401, response.text
    blocked_admin = client.post(
        "/api/auth/login",
        json={"username": "throttle-admin", "password": "wrong-password"},
    )
    assert blocked_admin.status_code == 429
    assert int(blocked_admin.headers.get("Retry-After", "0")) >= 1

    reset_login_throttle()
    for _ in range(8):
        response = client.post(
            "/api/app/login",
            json={"qq": "999999999", "password": "wrong-password"},
        )
        assert response.status_code == 401, response.text
    blocked_app = client.post(
        "/api/app/login",
        json={"qq": "999999999", "password": "wrong-password"},
    )
    assert blocked_app.status_code == 429
    assert int(blocked_app.headers.get("Retry-After", "0")) >= 1


def test_global_operations_endpoints_require_admin(app_env):
    client, SessionLocal = app_env
    normal_id = _create_user(SessionLocal, "normal-ops-user", role="user")
    normal_token = create_access_token(normal_id)

    protected_gets = [
        "/api/wechat/users",
        "/api/wechat/mini-admin/overview",
        "/api/wechat/mini-admin/ops/rules",
        "/api/wechat/stats/overview",
        "/api/wechat/mini-admin/leaderboard",
    ]
    for path in protected_gets:
        response = client.get(path, headers=_auth(normal_token))
        assert response.status_code == 403, f"{path}: {response.status_code} {response.text[:200]}"

    admin_id = _create_user(SessionLocal, "real-admin-user", role="admin")
    admin_token = create_access_token(admin_id)
    allowed = client.get("/api/wechat/users", headers=_auth(admin_token))
    assert allowed.status_code == 200, allowed.text[:300]


def test_profile_field_routes_verify_mini_account_ownership(app_env):
    client, SessionLocal = app_env
    owner_id = _create_user(SessionLocal, "mini-owner", role="user")
    other_id = _create_user(SessionLocal, "mini-other", role="user")

    db = SessionLocal()
    try:
        mini = WechatAccount(
            user_id=owner_id,
            name="测试小程序",
            app_id="wx-test-mini-account",
            app_secret_enc="x",
            account_type="mini",
        )
        service = WechatAccount(
            user_id=owner_id,
            name="测试服务号",
            app_id="wx-test-service-account",
            app_secret_enc="x",
            account_type="service",
        )
        db.add_all([mini, service])
        db.commit()
        db.refresh(mini)
        db.refresh(service)
        mini_id, service_id = mini.id, service.id
    finally:
        db.close()

    forbidden = client.get(
        f"/api/wechat/mini/accounts/{mini_id}/profile-fields",
        headers=_auth(create_access_token(other_id)),
    )
    assert forbidden.status_code == 403

    owner_headers = _auth(create_access_token(owner_id))
    owned = client.get(f"/api/wechat/mini/accounts/{mini_id}/profile-fields", headers=owner_headers)
    assert owned.status_code == 200, owned.text[:300]

    wrong_type = client.get(
        f"/api/wechat/mini/accounts/{service_id}/profile-fields",
        headers=owner_headers,
    )
    assert wrong_type.status_code == 400


def test_api_log_query_redaction_keeps_normal_params():
    raw = "token=plain-token&sig=plain-sig&challenge=plain-challenge&keyword=wallpaper&xsec_token=secret-xsec&exp=123"
    redacted = redact_query_string(raw)
    for secret_value in ("plain-token", "plain-sig", "plain-challenge", "secret-xsec"):
        assert secret_value not in redacted
    assert "keyword=wallpaper" in redacted
    assert "exp=123" in redacted
    assert redacted.count("redacted") >= 4


def test_upload_streams_and_removes_partial_file_when_over_limit(app_env, tmp_path, monkeypatch):
    client, SessionLocal = app_env
    from backend.app.api import files

    user_id = _create_user(SessionLocal, "upload-user", role="user")
    headers = _auth(create_access_token(user_id))
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    monkeypatch.setattr(files, "MAX_UPLOAD_SIZE", 16)
    monkeypatch.setattr(files, "_media_dir", lambda: media_dir)

    too_large = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("large.png", b"x" * 32, "image/png")},
    )
    assert too_large.status_code == 413, too_large.text
    assert list(media_dir.iterdir()) == []

    ok = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("small.png", b"x" * 10, "image/png")},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["size"] == 10
    assert len(list(media_dir.iterdir())) == 1
