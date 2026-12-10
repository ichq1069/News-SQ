import bcrypt
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import auth as auth_router


def _client():
    app = FastAPI()
    app.include_router(auth_router.router, prefix="/api")
    return TestClient(app)


class _FakeColl:
    def __init__(self, docs=None):
        self.docs = docs or []

    def find_one(self, query=None, *a, **k):
        if query is None:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                return d
        return None

    def update_one(self, *a, **k):
        return None


def test_auth_config_public(monkeypatch):
    fake = _FakeColl([
        {
            "site": {"title": "Stb 图床"},
            "upload": {},
            "ai": {"enabled": True},
            "smtp": {"enabled": False},
            "oauth": {"enabled": True, "github": {"enabled": True}},
            "registration": {"enabled": True, "mode": "direct"},
            "thumbnail": {"listWidth": 480},
            "storage": {"sources": []},
        }
    ])
    monkeypatch.setattr(auth_router, "get_collection", lambda name: fake)
    client = _client()
    r = client.post("/api/auth/config")
    assert r.status_code == 200
    body = r.json()
    assert body["site"]["title"] == "Stb 图床"
    assert body["registration"]["mode"] == "direct"
    assert body["storage"]["type"] == "local"


def _hash(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def test_login_success_and_fail(monkeypatch):
    coll = _FakeColl([
        {
            "_id": "507f1f77bcf86cd799439011",
            "username": "alice",
            "password": _hash("secret123"),
            "role": "user",
            "status": "active",
            "email": "a@b.c",
        }
    ])
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setattr(auth_router, "get_collection", lambda name: coll)
    client = _client()

    r = client.post("/api/auth/login", json={"username": "alice", "password": "bad"})
    assert r.status_code == 400

    r = client.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
    assert r.status_code == 200
    body = r.json()
    assert body["token"]
    assert body["user"]["username"] == "alice"
    assert body["user"]["_id"] == "507f1f77bcf86cd799439011"


def test_login_disabled(monkeypatch):
    coll = _FakeColl([
        {
            "_id": "507f1f77bcf86cd799439011",
            "username": "bob",
            "password": _hash("pw"),
            "role": "user",
            "status": "disabled",
        }
    ])
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setattr(auth_router, "get_collection", lambda name: coll)
    client = _client()
    r = client.post("/api/auth/login", json={"username": "bob", "password": "pw"})
    assert r.status_code == 400
    assert "禁用" in r.json()["detail"]
