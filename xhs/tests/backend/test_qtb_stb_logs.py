import re
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import logs as logs_router


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=-1):
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


def _match(doc, query):
    for k, v in query.items():
        if isinstance(v, dict):
            continue
        if doc.get(k) != v:
            return False
    return True


class _Coll:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find_one(self, query=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if _match(d, query):
                return d
        return None

    def find(self, query=None, *a, **k):
        if not query:
            return _Cursor(self.docs)
        return _Cursor([d for d in self.docs if _match(d, query)])

    def delete_one(self, query):
        for i, d in enumerate(self.docs):
            if _match(d, query):
                del self.docs[i]
                return None
        return None

    def delete_many(self, query):
        if not query:
            self.docs = []
        return None


def _wire(monkeypatch, store=None, role="admin"):
    store = store or {}
    defaults = {"uploadlogs": [], "users": [], "images": []}
    defaults.update(store)
    colls = {k: _Coll(v) for k, v in defaults.items()}
    monkeypatch.setattr(logs_router, "get_collection", lambda name: colls[name])
    monkeypatch.setattr(logs_router, "resolve_user_for_request",
                        lambda *a, **k: {"_id": 1, "role": role})
    return colls


def _client():
    app = FastAPI()
    app.include_router(logs_router.router, prefix="/api")
    return TestClient(app)


_OID = str(ObjectId("64b0000000000000000000aa"))
_UID = ObjectId("64b0000000000000000000bb")


def test_logs_requires_admin(monkeypatch):
    _wire(monkeypatch, role="user")
    r = _client().post("/api/admin/logs", json={"page": 1, "limit": 10})
    assert r.status_code == 403


def test_logs_list_and_filter(monkeypatch):
    now = datetime.now(timezone.utc)
    _wire(monkeypatch, store={
        "users": [{"_id": _UID, "username": "alice"}],
        "images": [{"_id": ObjectId("64b0000000000000000000cc"), "url": "/x"}],
        "uploadlogs": [
            {"_id": ObjectId(_OID), "createdAt": now, "ip": "1.1.1.1",
             "user": _UID, "image": ObjectId("64b0000000000000000000cc"), "size": 10},
            {"_id": ObjectId("64b0000000000000000000dd"), "createdAt": now - timedelta(days=1),
             "ip": "2.2.2.2", "user": None, "image": None, "size": 20},
        ],
    })
    r = _client().post("/api/admin/logs", json={"page": 1, "limit": 10, "ip": "1.1"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1
    assert body["logs"][0]["user"]["username"] == "alice"


def test_logs_stats(monkeypatch):
    now = datetime.now(timezone.utc)
    _wire(monkeypatch, store={
        "users": [{"_id": _UID, "username": "alice"}],
        "uploadlogs": [
            {"_id": ObjectId(_OID), "createdAt": now, "ip": "1.1.1.1", "user": _UID, "size": 5},
            {"_id": ObjectId("64b0000000000000000000dd"), "createdAt": now, "ip": "1.1.1.1", "user": _UID, "size": 7},
        ],
    })
    r = _client().post("/api/admin/logs/stats", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["dailyStats"][0]["count"] == 2
    assert body["dailyStats"][0]["totalSize"] == 12
    assert body["ipStats"][0]["_id"] == "1.1.1.1"
    assert body["userStats"][0]["count"] == 2


def test_delete_log(monkeypatch):
    store = _wire(monkeypatch, store={"uploadlogs": [{"_id": ObjectId(_OID), "ip": "1"}]})
    r = _client().delete(f"/api/admin/logs/{_OID}")
    assert r.status_code == 200
    assert store["uploadlogs"].docs == []


def test_delete_missing_log(monkeypatch):
    _wire(monkeypatch)
    r = _client().delete("/api/admin/logs/64b0000000000000000000ff")
    assert r.status_code == 404


def test_clear_logs(monkeypatch):
    store = _wire(monkeypatch, store={"uploadlogs": [{"_id": ObjectId(_OID)}, {"_id": "x"}]})
    r = _client().delete("/api/admin/logs")
    assert r.status_code == 200
    assert store["uploadlogs"].docs == []
