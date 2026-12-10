from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.qtb.models import FusionShadowLog, QtbModeConfig


def _client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'qtb-gate.db'}",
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
    return TestClient(app), TestingSessionLocal


def _admin_headers(SessionLocal):
    from backend.app.core.security import create_access_token
    from backend.app.models import User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "qtb_gate_admin").first()
        if user is None:
            user = User(username="qtb_gate_admin", password_hash="x", role="admin")
            db.add(user)
            db.commit()
            db.refresh(user)
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}
    finally:
        db.close()


def _add_shadow(SessionLocal, *, ok: int, kind: str = "stats"):
    db = SessionLocal()
    try:
        db.add(FusionShadowLog(kind=kind, object_key="k", expected={"a": 1}, actual={"a": 1 if ok else 2}, ok=ok))
        db.commit()
    finally:
        db.close()


def test_cutover_blocked_by_shadow_mismatch(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)
    _add_shadow(SessionLocal, ok=0)

    r = client.post("/api/qtb/cutover", headers=headers)
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["reason"] == "shadow_mismatch"
    assert detail["mismatch"] == 1

    r = client.get("/api/qtb/mode", headers=headers)
    assert r.json()["mode"] == "legacy"


def test_cutover_force_overrides_mismatch(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)
    _add_shadow(SessionLocal, ok=0)

    r = client.post("/api/qtb/cutover", headers=headers, params={"force": "true"})
    assert r.status_code == 200
    assert r.json()["mode"] == "primary"


def test_cutover_allowed_when_shadow_clean(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)
    _add_shadow(SessionLocal, ok=1)

    r = client.post("/api/qtb/cutover", headers=headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "primary"


def test_shadow_stats_reports_by_kind_and_diff_rate(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)
    _add_shadow(SessionLocal, ok=1, kind="stats")
    _add_shadow(SessionLocal, ok=0, kind="stats")
    _add_shadow(SessionLocal, ok=1, kind="albums")

    r = client.get("/api/qtb/shadow/stats", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3
    assert body["mismatch"] == 1
    assert body["pass_gate"] is False
    assert abs(body["diff_rate"] - 1 / 3) < 1e-6
    assert body["by_kind"]["stats"] == {"total": 2, "ok": 1, "mismatch": 1}
    assert body["by_kind"]["albums"] == {"total": 1, "ok": 1, "mismatch": 0}
