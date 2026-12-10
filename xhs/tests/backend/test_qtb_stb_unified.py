from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import unified as u_router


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


class _Coll:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find_one(self, query=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if all(d.get(kk) == vv for kk, vv in query.items()):
                return d
        return None

    def find(self, query=None, *a, **k):
        if not query:
            return _Cursor(self.docs)
        return _Cursor([d for d in self.docs if all(d.get(kk) == vv for kk, vv in query.items())])

    def count_documents(self, query=None):
        if not query:
            return len(self.docs)
        return sum(1 for d in self.docs if all(d.get(kk) == vv for kk, vv in query.items()))


def _wire(monkeypatch, role="admin", store=None):
    store = store or {}
    defaults = {"images": [], "albums": [], "albumlinkviews": []}
    defaults.update(store)
    colls = {k: _Coll(v) for k, v in defaults.items()}
    monkeypatch.setattr(u_router, "get_collection", lambda name: colls[name])
    monkeypatch.setattr(u_router, "resolve_user_for_request",
                        lambda *a, **k: {"_id": 1, "role": role})
    return colls


def _client():
    app = FastAPI()
    app.include_router(u_router.router, prefix="/api")
    return TestClient(app)


def test_stats_requires_admin(monkeypatch):
    _wire(monkeypatch, role="user")
    r = _client().get("/api/admin/unified/stats")
    assert r.status_code == 403


def test_stats_basic(monkeypatch):
    now = datetime.now(timezone.utc)
    _wire(monkeypatch, store={
        "albums": [{"_id": 1}, {"_id": 2}],
        "images": [
            {"_id": 1, "size": 100, "date": now - timedelta(hours=1)},
            {"_id": 2, "size": 200, "date": now - timedelta(hours=2)},
        ],
    })
    r = _client().get("/api/admin/unified/stats?days=7")
    assert r.status_code == 200
    body = r.json()
    assert body["albums"] == 2
    assert body["images"] == 2
    assert body["storageBytes"] == 300
    assert body["uploads"] == 2
    assert len(body["daily"]) == 7
    assert body["timezone"] == "Asia/Shanghai"


def test_stats_bad_days(monkeypatch):
    _wire(monkeypatch)
    r = _client().get("/api/admin/unified/stats?days=10")
    assert r.status_code == 400


def test_album_views_aggregate(monkeypatch):
    _wire(monkeypatch, store={"albumlinkviews": [
        {"linkId": 5, "dateKey": "2026-12-01", "count": 2,
         "firstAt": datetime(2026, 12, 1, 1), "lastAt": datetime(2026, 12, 1, 5)},
        {"linkId": 5, "dateKey": "2026-12-02", "count": 3,
         "firstAt": datetime(2026, 12, 2, 1), "lastAt": datetime(2026, 12, 2, 9)},
        {"linkId": 6, "dateKey": "2026-12-01", "count": 1,
         "firstAt": datetime(2026, 12, 1, 2), "lastAt": datetime(2026, 12, 1, 3)},
    ]})
    r = _client().post("/api/admin/unified/album-views", json={"linkIds": [5, 6, 99]})
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 2
    assert items[0]["linkId"] == 5 and items[0]["count"] == 5 and items[0]["days"] == 2


def test_album_views_invalid(monkeypatch):
    _wire(monkeypatch)
    r = _client().post("/api/admin/unified/album-views", json={"linkIds": [0]})
    assert r.status_code == 400


def test_unified_albums(monkeypatch):
    a1 = ObjectId("64b000000000000000000011")
    a2 = ObjectId("64b000000000000000000022")
    _wire(monkeypatch, store={
        "albums": [{"_id": a1, "viewCount": 10, "followerCount": 2},
                   {"_id": a2, "viewCount": 0, "followerCount": 0}],
        "images": [{"_id": 1, "album": a1}, {"_id": 2, "album": a1}],
    })
    r = _client().post("/api/admin/unified/albums",
                       json={"albumIds": [str(a1), str(a2), "bad"]})
    assert r.status_code == 200
    items = {it["albumId"]: it for it in r.json()["items"]}
    assert items[str(a1)]["imageCount"] == 2
    assert items[str(a1)]["viewCount"] == 10
    assert items[str(a2)]["imageCount"] == 0
