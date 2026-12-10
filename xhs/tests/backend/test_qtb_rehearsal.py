from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.qtb.fusion import rehearsal
from backend.app.qtb.fusion import __main__ as cli
from backend.app.qtb.fusion import validate
from backend.app.qtb.models import FusionShadowLog


def _client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'qtb-reh.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def _override():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    return TestClient(app), SessionLocal


def _admin_headers(SessionLocal):
    from backend.app.core.security import create_access_token
    from backend.app.models import User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "rehearsal_admin").first()
        if user is None:
            user = User(username="rehearsal_admin", password_hash="x", role="admin")
            db.add(user)
            db.commit()
            db.refresh(user)
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}
    finally:
        db.close()


def test_rehearsal_full_cycle_passes(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)
    result = rehearsal.run_rehearsal(client, headers)
    assert result["ok"] is True
    names = [s["step"] for s in result["steps"]]
    assert names == [
        "enter_shadow",
        "read_shadow_stats",
        "cutover_primary",
        "rollback_legacy",
        "cutover_primary_again",
    ]
    assert all(s["ok"] for s in result["steps"])
    # 最终停留在 primary，且可回滚留开关
    r = client.get("/api/qtb/mode", headers=headers)
    assert r.json()["mode"] == "primary"
    r = client.post("/api/qtb/rollback", headers=headers)
    assert r.json()["mode"] == "legacy"


def test_rehearsal_cutover_step_observed_when_mismatch(tmp_path):
    client, SessionLocal = _client(tmp_path)
    headers = _admin_headers(SessionLocal)
    db = SessionLocal()
    db.add(FusionShadowLog(kind="stats", object_key="k", expected={"a": 1}, actual={"a": 2}, ok=0))
    db.commit()
    db.close()

    result = rehearsal.run_rehearsal(client, headers)
    step = next(s for s in result["steps"] if s["step"] == "cutover_primary")
    # 有 mismatch 时 cutover 返回 409，但演练把 409 视为可观测的预期步骤
    assert step["ok"] is True
    assert step["detail"]["status"] == 409
    # 最终带 force 的 cutover 仍能进入 primary
    assert result["ok"] is True


def test_cli_validate_and_compare(tmp_path, monkeypatch):
    class _Coll:
        def __init__(self, n):
            self.n = n

        def count_documents(self, q):
            return self.n

        def find(self, q=None, *a, **k):
            return iter([{"_id": "a"}, {"_id": "b"}])

    monkeypatch.setattr(validate, "get_collection", lambda name: _Coll(2))
    before = tmp_path / "before.json"
    rc = cli.main(["validate", "--collections", "images", "--sample", "5", "--save", str(before)])
    assert rc == 0
    snap = json.loads(before.read_text(encoding="utf-8"))
    assert snap["images"]["count"] == 2

    after = tmp_path / "after.json"
    after.write_text(json.dumps(snap), encoding="utf-8")
    rc = cli.main(["compare", str(before), str(after)])
    assert rc == 0

    drifted = {"images": {"count": 1, "keys": ["a"]}}
    drifted_path = tmp_path / "drifted.json"
    drifted_path.write_text(json.dumps(drifted), encoding="utf-8")
    rc = cli.main(["compare", str(before), str(drifted_path)])
    assert rc == 1