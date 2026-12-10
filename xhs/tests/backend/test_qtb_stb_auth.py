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


class _MemColl:
    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self._counter = 0

    def find_one(self, query=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                return d
        return None

    def insert_one(self, doc):
        self._counter += 1
        doc = dict(doc)
        doc.setdefault("_id", f"oid{self._counter}")
        self.docs.append(doc)

        class R:
            inserted_id = doc["_id"]
        return R()

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                d.update(update.get("$set", {}))
                return
        return None

    def delete_one(self, query, *a, **k):
        for i, d in enumerate(self.docs):
            if all(d.get(key) == val for key, val in query.items()):
                self.docs.pop(i)
                return
        return None

    def count_documents(self, *a, **k):
        return len(self.docs)

    def update_many(self, *a, **k):
        return None


def _store():
    return {
        "configs": _MemColl([{"registration": {"enabled": True, "mode": "direct"}, "smtp": {"enabled": True}}]),
        "users": _MemColl([]),
        "verificationcodes": _MemColl([]),
        "invitecodes": _MemColl([]),
        "images": _MemColl([]),
    }


def test_register_direct_first_user_is_admin(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    store = _store()
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    client = _client()
    r = client.post("/api/auth/register", json={"username": "root", "password": "secret1", "email": "r@e.c"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["role"] == "admin"
    assert body["user"]["founder"] is True
    assert body["token"]


def test_register_duplicate_username(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    store = _store()
    store["users"].docs.append({"username": "dup", "email": "x@y.z", "password": "h"})
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    client = _client()
    r = client.post("/api/auth/register", json={"username": "dup", "password": "secret1", "email": "n@e.w"})
    assert r.status_code == 400
    assert "用户名已存在" in r.json()["detail"]


def test_register_closed(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    store = _store()
    store["configs"].docs[0]["registration"] = {"enabled": False, "mode": "direct"}
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    client = _client()
    r = client.post("/api/auth/register", json={"username": "u", "password": "secret1", "email": "e@e.e"})
    assert r.status_code == 403


def test_reset_password_flow(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    store = _store()
    pw = _hash("oldpw12")
    from bson import ObjectId
    store["users"].docs.append({"_id": ObjectId("507f1f77bcf86cd799439011"), "username": "u", "email": "u@e.c", "password": pw})
    import datetime as dt
    store["verificationcodes"].docs.append({"email": "u@e.c", "type": "reset", "code": "ABC123", "expires": dt.datetime.utcnow() + dt.timedelta(minutes=5)})
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    client = _client()
    vr = client.post("/api/auth/verify-code", json={"email": "u@e.c", "code": "ABC123"})
    assert vr.status_code == 200, vr.text
    token = vr.json()["token"]
    rr = client.post("/api/auth/reset-password", json={"token": token, "password": "newpw12"})
    assert rr.status_code == 200, rr.text
    assert bcrypt.checkpw(b"newpw12", store["users"].docs[0]["password"].encode())


def test_send_code_requires_user(monkeypatch):
    store = _store()
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.mailer as mailer_mod
    monkeypatch.setattr(mailer_mod, "send_verification_code", lambda *a, **k: True)
    client = _client()
    r = client.post("/api/auth/send-code", json={"email": "nobody@x.y", "type": "reset"})
    assert r.status_code == 404
