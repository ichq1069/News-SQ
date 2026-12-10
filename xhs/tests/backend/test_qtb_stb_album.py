from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import album as album_router
from backend.app.qtb.stb.routers import auth as auth_router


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

    def find_one(self, query=None, *a, **k):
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
                d.update(update.get("$set", {}))
                if "$addToSet" in update:
                    for k2, v2 in update["$addToSet"].items():
                        lst = d.setdefault(k2, [])
                        if v2 not in lst:
                            lst.append(v2)
                if "$inc" in update:
                    for k2, v2 in update["$inc"].items():
                        d[k2] = d.get(k2, 0) + v2
                return
        return None

    def update_many(self, query, update, *a, **k):
        return None

    def delete_many(self, *a, **k):
        return None

    def delete_one(self, query, *a, **k):
        for i, d in enumerate(self.docs):
            if all(d.get(key) == val for key, val in query.items()):
                self.docs.pop(i)
                return

    def count_documents(self, query=None, *a, **k):
        if not query:
            return len(self.docs)
        return sum(1 for d in self.docs if all(d.get(k) == v for k, v in query.items()))

    def aggregate(self, *a, **k):
        return iter(self.docs)


UID = ObjectId("507f1f77bcf86cd799439011")


def _store():
    return {
        "users": _MemColl([{"_id": UID, "username": "alice", "role": "user", "status": "active", "email": "a@b.c"}]),
        "albums": _MemColl([]),
        "images": _MemColl([]),
        "albumfollows": _MemColl([]),
        "albumaccessrequests": _MemColl([]),
    }


def _client(monkeypatch, store):
    from backend.app.qtb.stb.auth import sign_access_token
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    monkeypatch.setattr(album_router, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.auth as stb_auth
    monkeypatch.setattr(stb_auth, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.cover as cover_mod
    monkeypatch.setattr(cover_mod, "get_collection", lambda name: store["images"])
    app = FastAPI()
    app.include_router(album_router.router, prefix="/api")
    client = TestClient(app)
    token = sign_access_token({"userId": str(UID), "role": "user"})
    return client, {"Authorization": f"Bearer {token}"}


def test_info_requires_login(monkeypatch):
    store = _store()
    client, _ = _client(monkeypatch, store)
    r = client.post("/api/auth/info")
    assert r.status_code == 401


def test_info_returns_user(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    r = client.post("/api/auth/info", headers=headers)
    assert r.status_code == 200
    assert r.json()["username"] == "alice"


def test_create_and_get_album(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    r = client.post("/api/auth/albums", json={"name": "Trip", "permission": "public"}, headers=headers)
    assert r.status_code == 200, r.text
    album = r.json()["album"]
    assert album["name"] == "Trip"
    assert "accessPassword" not in album
    gid = album["_id"]
    g = client.get(f"/api/auth/albums/{gid}", headers=headers)
    assert g.status_code == 200
    assert g.json()["album"]["name"] == "Trip"


def test_update_album_permission_downgrade(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "name": "A", "user": UID, "permission": "public", "followerCount": 5, "whitelist": []})
    r = client.patch(f"/api/auth/albums/{aid}", json={"permission": "private"}, headers=headers)
    assert r.status_code == 200, r.text
    assert store["albums"].docs[0]["permission"] == "private"
    assert store["albums"].docs[0]["followerCount"] == 0


def test_delete_album(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "name": "A", "user": UID, "permission": "public"})
    r = client.delete(f"/api/auth/albums/{aid}", headers=headers)
    assert r.status_code == 200
    assert store["albums"].docs == []


def test_whitelist_add_and_remove(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    target = ObjectId()
    store["users"].docs.append({"_id": target, "username": "bob", "role": "user"})
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "name": "A", "user": UID, "permission": "restricted", "whitelist": []})
    r = client.post(f"/api/auth/albums/{aid}/whitelist", json={"username": "bob"}, headers=headers)
    assert r.status_code == 200, r.text
    assert target in store["albums"].docs[0]["whitelist"]
    rr = client.delete(f"/api/auth/albums/{aid}/whitelist/{target}", headers=headers)
    assert rr.status_code == 200
    assert target not in store["albums"].docs[0]["whitelist"]


def test_access_request_approve(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    applicant = ObjectId()
    store["users"].docs.append({"_id": applicant, "username": "carol", "role": "user"})
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "name": "A", "user": UID, "permission": "restricted", "whitelist": [], "followerCount": 0})
    rid = ObjectId()
    store["albumaccessrequests"].docs.append({"_id": rid, "album": aid, "user": applicant, "status": "pending"})
    r = client.patch(f"/api/auth/access-requests/{rid}", json={"action": "approve"}, headers=headers)
    assert r.status_code == 200, r.text
    assert store["albumaccessrequests"].docs[0]["status"] == "approved"
    assert applicant in store["albums"].docs[0]["whitelist"]
    assert store["albums"].docs[0]["followerCount"] == 1
