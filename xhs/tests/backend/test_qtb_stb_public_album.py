import datetime as dt

import bcrypt
import jwt
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb import album_session as sessions
from backend.app.qtb.stb.routers import public_album as pa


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


class _MemColl:
    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self._c = 0

    def find_one(self, query=None, projection=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                return d
        return None

    def find(self, *a, **k):
        return _Cursor(self.docs)

    def insert_one(self, doc):
        self._c += 1
        doc = dict(doc)
        doc.setdefault("_id", ObjectId())
        self.docs.append(doc)

        class R:
            inserted_id = doc["_id"]
        return R()

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                if "$set" in update:
                    d.update(update["$set"])
                if "$inc" in update:
                    for k2, v2 in update["$inc"].items():
                        d[k2] = d.get(k2, 0) + v2
                return

    def count_documents(self, query=None, *a, **k):
        if not query:
            return len(self.docs)
        return sum(1 for d in self.docs if all(d.get(k) == v for k, v in query.items()))

    def aggregate(self, *a, **k):
        return iter([])


AID = ObjectId("507f1f77bcf86cd799439012")
UID = ObjectId("507f1f77bcf86cd799439011")


def _store():
    return {
        "users": _MemColl([{"_id": UID, "username": "alice", "role": "user"}]),
        "albums": _MemColl([]),
        "images": _MemColl([]),
        "albumaccessrequests": _MemColl([]),
        "album_sessions": _MemColl([]),
        "album_visits": _MemColl([]),
        "configs": _MemColl([{}]),
    }


def _client(monkeypatch, store):
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    monkeypatch.setenv("ALBUM_LINK_SECRET", "y" * 40)
    monkeypatch.setattr(pa, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.album_session as sess_mod
    monkeypatch.setattr(sess_mod, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.cover as cover_mod
    monkeypatch.setattr(cover_mod, "get_collection", lambda name: store["images"])
    app = FastAPI()
    app.include_router(pa.router, prefix="/api")
    return TestClient(app)


def test_view_counting(monkeypatch):
    store = _store()
    store["albums"].docs.append({"_id": AID, "permission": "public", "viewCount": 0})
    client = _client(monkeypatch, store)
    r = client.post(f"/api/public/albums/{AID}/view", json={"fingerprint": "abcdefgh"})
    assert r.status_code == 200
    assert r.json()["counted"] is True
    assert r.json()["viewCount"] >= 1
    r2 = client.post(f"/api/public/albums/{AID}/view", json={"fingerprint": "abcdefgh"})
    assert r2.json()["counted"] is False


def test_unlock_wrong_and_right(monkeypatch):
    store = _store()
    pw = bcrypt.hashpw(b"secret", bcrypt.gensalt()).decode()
    store["albums"].docs.append({"_id": AID, "permission": "restricted", "accessPassword": pw, "name": "P"})
    client = _client(monkeypatch, store)
    r = client.post(f"/api/public/albums/{AID}/unlock", json={"password": "bad"})
    assert r.status_code == 401
    r2 = client.post(f"/api/public/albums/{AID}/unlock", json={"password": "secret"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["token"]


def test_session_exchange(monkeypatch):
    store = _store()
    store["albums"].docs.append({"_id": AID, "permission": "public", "name": "P"})
    client = _client(monkeypatch, store)
    entry = jwt.encode({"sub": "album-entry", "aud": "stb-album", "albumId": str(AID), "sessionTtl": 600},
                       "y" * 40, algorithm="HS256")
    r = client.post(f"/api/public/albums/{AID}/session", json={"token": entry})
    assert r.status_code == 200, r.text
    assert r.json()["token"]
    assert len(store["album_sessions"].docs) == 1


def test_images_public(monkeypatch):
    store = _store()
    store["albums"].docs.append({"_id": AID, "permission": "public", "name": "P", "user": UID})
    client = _client(monkeypatch, store)
    r = client.post(f"/api/public/albums/{AID}/images", json={"page": 1, "limit": 20})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["album"]["name"] == "P"
    assert "accessPassword" not in body["album"]


def test_images_private_needs_login(monkeypatch):
    store = _store()
    store["albums"].docs.append({"_id": AID, "permission": "private", "name": "P", "user": ObjectId()})
    client = _client(monkeypatch, store)
    r = client.post(f"/api/public/albums/{AID}/images", json={})
    assert r.status_code == 404


def test_cutoff_label():
    s = {"dateMode": "same_day_only", "dayStart": dt.datetime(2024, 3, 1, tzinfo=dt.timezone.utc), "dayEnd": None}
    assert "当天内容" in sessions.cutoff_label(s)
    assert sessions.cutoff_label(None) == ""