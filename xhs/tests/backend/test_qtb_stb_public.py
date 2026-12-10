from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb import domain
from backend.app.qtb.stb.routers import public as public_router


def test_normalize_host():
    assert domain.normalize_host("https://WWW.Example.com:8080/path") == "example.com"
    assert domain.normalize_host("wo58.cn") == "wo58.cn"
    assert domain.normalize_host("not_a_host") is None
    assert domain.normalize_host("") == ""


def test_normalize_slug():
    assert domain.normalize_slug("/foo-bar/") == "foo-bar"
    assert domain.normalize_slug("admin") is None
    assert domain.normalize_slug("a") is None


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, *a, **k):
        return self

    def skip(self, *a):
        return self

    def limit(self, *a):
        return self

    def __iter__(self):
        return iter(self._docs)


class _FakeColl:
    def __init__(self, docs=None, count=0, agg=None):
        self.docs = docs or []
        self._count = count
        self._agg = agg or []

    def find_one(self, *a, **k):
        return self.docs[0] if self.docs else None

    def find(self, *a, **k):
        return _Cursor(self.docs)

    def count_documents(self, *a, **k):
        return self._count

    def aggregate(self, *a, **k):
        return iter(self._agg)


def _client():
    app = FastAPI()
    app.include_router(public_router.router, prefix="/api")
    return TestClient(app)


def test_public_albums_list(monkeypatch):
    fake = _FakeColl(agg=[{"list": [{"_id": "x", "name": "A", "permission": "public", "coverImage": None}],
                           "total": [{"count": 5}]}])
    monkeypatch.setattr(public_router, "get_collection", lambda name: fake)
    monkeypatch.setattr(public_router, "attach_cover_fallback", lambda albums: albums)
    client = _client()
    r = client.post("/api/public/albums", json={"page": 1, "limit": 12})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 5
    assert body["albums"][0]["name"] == "A"


def test_user_albums(monkeypatch):
    coll = _FakeColl(docs=[{"_id": "a1", "name": "Pub"}], count=1)
    monkeypatch.setattr(public_router, "get_collection", lambda name: coll)
    monkeypatch.setattr(public_router, "attach_cover_fallback", lambda albums: albums)
    client = _client()
    r = client.post("/api/public/users/507f1f77bcf86cd799439011/albums", json={"page": 1, "limit": 10})
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["albums"][0]["name"] == "Pub"


def test_by_domain_no_config(monkeypatch):
    monkeypatch.setattr(public_router, "get_collection", lambda name: _FakeColl())
    client = _client()
    r = client.get("/api/public/albums/by-domain", params={"slug": "foo-bar"})
    assert r.status_code == 404
    assert "主域名" in r.json()["detail"]
