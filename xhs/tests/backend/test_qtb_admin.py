from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.main import app
from backend.app.core.database import Base, get_db


def _client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'qtb-test.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def _override():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    client = TestClient(app)
    return client, TestingSessionLocal


def _admin_headers(SessionLocal):
    from backend.app.core.security import create_access_token
    from backend.app.models import User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "qtb_admin").first()
        if user is None:
            user = User(username="qtb_admin", password_hash="x", role="admin")
            db.add(user)
            db.commit()
            db.refresh(user)
        token = create_access_token(user.id)
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def test_health_reports_legacy_by_default(tmp_path):
    client, _ = _client(tmp_path)
    r = client.get("/api/qtb/health")
    assert r.status_code == 200
    assert r.json()["mode"] == "legacy"


def test_mode_requires_admin(tmp_path):
    client, _ = _client(tmp_path)
    r = client.get("/api/qtb/mode")
    assert r.status_code in (401, 403)


def test_admin_mode_roundtrip_and_invalid(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)

    r = client.get("/api/qtb/mode", headers=headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "legacy"

    r = client.post("/api/qtb/mode", json={"mode": "shadow"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "shadow"

    r = client.post("/api/qtb/mode", json={"mode": "nope"}, headers=headers)
    assert r.status_code == 422


def test_cutover_and_rollback(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)

    r = client.post("/api/qtb/cutover", headers=headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "primary"

    r = client.post("/api/qtb/rollback", headers=headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "legacy"

    r = client.get("/api/qtb/cutover/logs", headers=headers)
    assert r.status_code == 200
    actions = [item["action"] for item in r.json()]
    assert "cutover:primary" in actions
    assert "rollback:legacy" in actions


def test_shadow_stats_and_diffs_empty(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)

    r = client.get("/api/qtb/shadow/stats", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 0
    assert body["mismatch"] == 0

    r = client.get("/api/qtb/shadow/diffs", headers=headers)
    assert r.status_code == 200
    assert r.json()["items"] == []
