import pytest
from fastapi.testclient import TestClient
from backend.app.core.config import get_settings
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def _allow_public_registration(monkeypatch):
    monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _override_database(tmp_path):
    from backend.app.core.database import Base, get_db

    engine = create_engine(
        f"sqlite:///{tmp_path / 'sq-auth-scope-test.db'}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return get_db, TestingSessionLocal


def _cleanup(db_dependency):
    app.dependency_overrides.pop(db_dependency, None)


def _register(username: str) -> dict:
    response = client.post(
        "/api/auth/register",
        json={"username": username, "password": "secret123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _make_admin(db, user_id: int) -> None:
    from backend.app.models import User

    user = db.get(User, user_id)
    assert user is not None
    user.role = "admin"
    db.commit()


def _seed_api_logs(db, user_id: int, endpoint: str) -> None:
    from backend.app.models import ApiLog

    db.add(ApiLog(user_id=user_id, endpoint=endpoint, status="success", meta={}))
    db.commit()


def _seed_note(db, user_id: int, title: str) -> None:
    from backend.app.models import Note, PlatformAccount

    account = PlatformAccount(
        user_id=user_id,
        platform="xhs",
        sub_type="pc",
        external_user_id=f"ext-{user_id}",
        nickname=f"user-{user_id}",
        status="active",
    )
    db.add(account)
    db.flush()
    db.add(
        Note(
            user_id=user_id,
            platform_account_id=account.id,
            platform="xhs",
            note_id=f"note-{user_id}-{title}",
            title=title,
            author_name="author",
        )
    )
    db.commit()


def test_api_logs_scoped_to_current_user(tmp_path):
    db_dependency, SessionLocal = _override_database(tmp_path)
    try:
        alice = _register("alice-scope")
        bob = _register("bob-scope")
        admin = _register("admin-scope")

        db = SessionLocal()
        try:
            _make_admin(db, admin["user"]["id"])
            _seed_api_logs(db, alice["user"]["id"], "/api/notes")
            _seed_api_logs(db, bob["user"]["id"], "/api/accounts")
            _seed_api_logs(db, admin["user"]["id"], "/api/admin/overview")
        finally:
            db.close()

        alice_resp = client.get("/api/logs", headers=_auth_header(alice["access_token"]))
        assert alice_resp.status_code == 200
        alice_items = alice_resp.json()["items"]
        assert alice_items
        assert all(item["user_id"] == alice["user"]["id"] for item in alice_items)
        assert all(item["endpoint"] == "/api/notes" for item in alice_items)

        bob_resp = client.get("/api/logs", headers=_auth_header(bob["access_token"]))
        assert bob_resp.status_code == 200
        bob_items = bob_resp.json()["items"]
        assert bob_items
        assert all(item["user_id"] == bob["user"]["id"] for item in bob_items)

        admin_resp = client.get("/api/logs", headers=_auth_header(admin["access_token"]))
        assert admin_resp.status_code == 200
        admin_items = admin_resp.json()["items"]
        assert {item["endpoint"] for item in admin_items} >= {
            "/api/notes",
            "/api/accounts",
            "/api/admin/overview",
        }
    finally:
        _cleanup(db_dependency)


def test_impersonate_admin_success_and_user_403(tmp_path):
    db_dependency, SessionLocal = _override_database(tmp_path)
    try:
        admin = _register("admin-imp")
        target = _register("target-imp")
        stranger = _register("stranger-imp")

        db = SessionLocal()
        try:
            _make_admin(db, admin["user"]["id"])
        finally:
            db.close()

        forbidden = client.post(
            "/api/auth/impersonate",
            json={"user_id": target["user"]["id"]},
            headers=_auth_header(stranger["access_token"]),
        )
        assert forbidden.status_code == 403

        missing = client.post(
            "/api/auth/impersonate",
            json={"user_id": 999999},
            headers=_auth_header(admin["access_token"]),
        )
        assert missing.status_code == 404

        ok = client.post(
            "/api/auth/impersonate",
            json={"user_id": target["user"]["id"]},
            headers=_auth_header(admin["access_token"]),
        )
        assert ok.status_code == 200, ok.text
        payload = ok.json()
        assert payload["user"]["id"] == target["user"]["id"]
        assert payload["user"]["username"] == "target-imp"
        assert payload["actor"]["id"] == admin["user"]["id"]

        me = client.get("/api/auth/me", headers=_auth_header(payload["access_token"]))
        assert me.status_code == 200
        assert me.json()["id"] == target["user"]["id"]

        admin_me = client.get("/api/auth/me", headers=_auth_header(admin["access_token"]))
        assert admin_me.status_code == 200
        assert admin_me.json()["id"] == admin["user"]["id"]

        refreshed = client.post(
            "/api/auth/impersonate/refresh",
            json={"refresh_token": payload["refresh_token"]},
        )
        assert refreshed.status_code == 200
        assert refreshed.json()["access_token"]

        target_refresh_still_works = client.post(
            "/api/auth/refresh",
            json={"refresh_token": target["refresh_token"]},
        )
        assert target_refresh_still_works.status_code == 200
        assert target_refresh_still_works.json()["access_token"]

        admin_refresh_still_works = client.post(
            "/api/auth/refresh",
            json={"refresh_token": admin["refresh_token"]},
        )
        assert admin_refresh_still_works.status_code == 200

        exit_resp = client.post(
            "/api/auth/impersonate/exit",
            headers=_auth_header(payload["access_token"]),
        )
        assert exit_resp.status_code == 200
    finally:
        _cleanup(db_dependency)


def test_impersonated_admin_cannot_use_admin_endpoints_as_user(tmp_path):
    db_dependency, SessionLocal = _override_database(tmp_path)
    try:
        admin = _register("admin-imp2")
        target = _register("target-imp2")

        db = SessionLocal()
        try:
            _make_admin(db, admin["user"]["id"])
        finally:
            db.close()

        ok = client.post(
            "/api/auth/impersonate",
            json={"user_id": target["user"]["id"]},
            headers=_auth_header(admin["access_token"]),
        )
        assert ok.status_code == 200
        imp_token = ok.json()["access_token"]

        logs = client.get("/api/logs", headers=_auth_header(imp_token))
        assert logs.status_code == 200
        assert logs.json()["items"] == []

        library = client.get("/api/admin/library/users", headers=_auth_header(imp_token))
        assert library.status_code == 403
    finally:
        _cleanup(db_dependency)


def test_r2_prefix_acl_helpers():
    from fastapi import HTTPException

    from backend.app.api.r2_browser import assert_r2_prefix_allowed, user_r2_prefixes
    from backend.app.models import User

    user = User(id=7, username="u7", password_hash="x", role="user")
    admin = User(id=8, username="u8", password_hash="x", role="admin")

    assert user_r2_prefixes(7) == (
        "xhs-notes-u7-",
        "xhs-asset-u7-",
        "xhs-upload-u7-",
        "xhs-report-u7-",
        "xhs-image-u7-",
    )

    assert_r2_prefix_allowed("xhs-notes-u7-images", user)
    assert_r2_prefix_allowed("xhs-notes-u7-", user)
    assert_r2_prefix_allowed("", admin)
    assert_r2_prefix_allowed("any/prefix/", admin)

    for bad in ("", "xhs-notes-u8-", "xhs-notes-", "public/", "xhs-upload-u9-"):
        try:
            assert_r2_prefix_allowed(bad, user)
        except HTTPException as exc:
            assert exc.status_code == 403
        else:
            raise AssertionError(f"expected 403 for {bad!r}")


def test_admin_library_users_aggregation(tmp_path):
    db_dependency, SessionLocal = _override_database(tmp_path)
    try:
        admin = _register("admin-lib")
        alice = _register("alice-lib")
        bob = _register("bob-lib")

        db = SessionLocal()
        try:
            _make_admin(db, admin["user"]["id"])
            _seed_note(db, alice["user"]["id"], "alice-note")
            _seed_note(db, bob["user"]["id"], "bob-note")
            _seed_note(db, bob["user"]["id"], "bob-note-2")
        finally:
            db.close()

        forbidden = client.get(
            "/api/admin/library/users",
            headers=_auth_header(alice["access_token"]),
        )
        assert forbidden.status_code == 403

        ok = client.get(
            "/api/admin/library/users",
            headers=_auth_header(admin["access_token"]),
        )
        assert ok.status_code == 200, ok.text
        items = {item["id"]: item for item in ok.json()["items"]}
        assert alice["user"]["id"] in items
        assert bob["user"]["id"] in items
        assert items[alice["user"]["id"]]["note_count"] == 1
        assert items[bob["user"]["id"]]["note_count"] == 2
        assert items[alice["user"]["id"]]["last_note_at"]
        assert items[bob["user"]["id"]]["last_note_at"]
    finally:
        _cleanup(db_dependency)


def test_notes_user_id_filter_admin_vs_user(tmp_path):
    db_dependency, SessionLocal = _override_database(tmp_path)
    try:
        admin = _register("admin-notes")
        alice = _register("alice-notes")
        bob = _register("bob-notes")

        db = SessionLocal()
        try:
            _make_admin(db, admin["user"]["id"])
            _seed_note(db, alice["user"]["id"], "alice-only")
            _seed_note(db, bob["user"]["id"], "bob-only")
        finally:
            db.close()

        alice_resp = client.get(
            "/api/notes",
            params={"user_id": bob["user"]["id"]},
            headers=_auth_header(alice["access_token"]),
        )
        assert alice_resp.status_code == 200
        alice_titles = [item["title"] for item in alice_resp.json()["items"]]
        assert alice_titles == ["alice-only"]

        admin_resp = client.get(
            "/api/notes",
            params={"user_id": bob["user"]["id"]},
            headers=_auth_header(admin["access_token"]),
        )
        assert admin_resp.status_code == 200
        admin_titles = [item["title"] for item in admin_resp.json()["items"]]
        assert admin_titles == ["bob-only"]

        admin_all = client.get(
            "/api/notes",
            headers=_auth_header(admin["access_token"]),
        )
        assert admin_all.status_code == 200
        assert admin_all.json()["items"] == []

        for uid, expected in (
            (alice["user"]["id"], {"alice-only"}),
            (bob["user"]["id"], {"bob-only"}),
        ):
            resp = client.get(
                "/api/notes",
                params={"user_id": uid},
                headers=_auth_header(admin["access_token"]),
            )
            assert resp.status_code == 200
            assert {item["title"] for item in resp.json()["items"]} == expected
    finally:
        _cleanup(db_dependency)


def test_frontend_contains_impersonation_and_library_user_entry():
    api_src = open("frontend/src/lib/api.ts", encoding="utf-8").read()
    auth_src = open("frontend/src/hooks/use-auth.ts", encoding="utf-8").read()
    admin_src = open("frontend/src/pages/admin/admin-page.tsx", encoding="utf-8").read()
    library_src = open(
        "frontend/src/pages/platforms/xhs/library-page.tsx", encoding="utf-8"
    ).read()

    assert "spider_xhs_impersonation_token" in api_src
    assert "enterImpersonation" in api_src
    assert "exitImpersonation" in api_src
    assert "enterImpersonation" in auth_src
    assert "isImpersonating" in auth_src
    assert "切换进入" in admin_src
    assert "分用户信息" in library_src
    assert "fetchAdminLibraryUsers" in library_src
