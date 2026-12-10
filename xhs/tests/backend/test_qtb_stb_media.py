import datetime as dt

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb import tags as tags_util
from backend.app.qtb.stb.routers import auth as auth_router
from backend.app.qtb.stb.routers import media as media_router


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


class _Res:
    def __init__(self, n):
        self.modified_count = n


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

    def update_many(self, query, update, *a, **k):
        n = 0
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                if "$set" in update:
                    d.update(update["$set"])
                n += 1
        return _Res(n)

    def delete_many(self, query=None, *a, **k):
        if not query:
            self.docs.clear()
            return
        self.docs[:] = [d for d in self.docs if not all(d.get(k) == v for k, v in query.items())]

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
        return iter([])


UID = ObjectId("507f1f77bcf86cd799439011")


def _store():
    return {
        "users": _MemColl([{"_id": UID, "username": "alice", "role": "user", "status": "active", "email": "a@b.c"}]),
        "albums": _MemColl([]),
        "images": _MemColl([]),
        "albumfollows": _MemColl([]),
        "verificationcodes": _MemColl([]),
        "configs": _MemColl([{"smtp": {"enabled": True}}]),
    }


def _client(monkeypatch, store):
    from backend.app.qtb.stb.auth import sign_access_token
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    monkeypatch.setattr(media_router, "get_collection", lambda name: store[name])
    monkeypatch.setattr(auth_router, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.auth as stb_auth
    monkeypatch.setattr(stb_auth, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.cover as cover_mod
    monkeypatch.setattr(cover_mod, "get_collection", lambda name: store["images"])
    app = FastAPI()
    app.include_router(media_router.router, prefix="/api")
    client = TestClient(app)
    token = sign_access_token({"userId": str(UID), "role": "user"})
    return client, {"Authorization": f"Bearer {token}"}


def test_sanitize_tags():
    assert tags_util.sanitize_tags([" a ", "A", "b", ""]) == ["a", "b"]
    assert tags_util.sanitize_tags("x,y,z") == ["x", "y", "z"]


def test_toggle_follow(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "user": ObjectId(), "permission": "public", "followerCount": 0})
    r = client.post(f"/api/auth/albums/{aid}/follow", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["following"] is True
    assert r.json()["followerCount"] == 1
    r2 = client.post(f"/api/auth/albums/{aid}/follow", headers=headers)
    assert r2.json()["following"] is False
    assert r2.json()["followerCount"] == 0


def test_update_remarks(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    iid = ObjectId()
    store["images"].docs.append({"_id": iid, "user": UID, "remarks": ""})
    r = client.patch(f"/api/auth/images/{iid}/remarks", json={"remarks": " hello "}, headers=headers)
    assert r.status_code == 200
    assert store["images"].docs[0]["remarks"] == "hello"


def test_update_tags(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    iid = ObjectId()
    store["images"].docs.append({"_id": iid, "user": UID, "tags": []})
    r = client.patch(f"/api/auth/images/{iid}/tags", json={"tags": ["x", "X", "y"]}, headers=headers)
    assert r.status_code == 200, r.text
    assert store["images"].docs[0]["tags"] == ["x", "y"]


def test_set_public(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    iid = ObjectId()
    store["images"].docs.append({"_id": iid, "user": UID, "isPublic": False})
    r = client.patch(f"/api/auth/images/{iid}/public", json={"isPublic": True}, headers=headers)
    assert r.status_code == 200
    assert store["images"].docs[0]["isPublic"] is True


def test_notes_merge(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "user": UID, "name": "A", "permission": "public"})
    i1, i2 = ObjectId(), ObjectId()
    store["images"].docs.append({"_id": i1, "user": UID, "album": aid, "createdAt": dt.datetime(2024, 1, 1)})
    store["images"].docs.append({"_id": i2, "user": UID, "album": aid, "createdAt": dt.datetime(2024, 2, 1)})
    r = client.post(f"/api/auth/albums/{aid}/notes/merge",
                    json={"imageIds": [str(i1), str(i2)], "text": "trip"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["replicaImageId"] == str(i2)
    assert store["images"].docs[0]["remarks"] == ""
    assert store["images"].docs[1]["remarks"] == "trip"


def test_user_verify_code_changes_email(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    store["verificationcodes"].docs.append({"email": "new@e.c", "type": "changeEmail", "code": "XYZ123",
                                            "expires": dt.datetime.utcnow() + dt.timedelta(minutes=5)})
    r = client.post("/api/auth/user/verify-code", json={"email": "new@e.c", "code": "XYZ123"}, headers=headers)
    assert r.status_code == 200, r.text
    assert store["users"].docs[0]["email"] == "new@e.c"


def test_delete_single_image(monkeypatch):
    store = _store()
    store["uploadlogs"] = _MemColl([])
    client, headers = _client(monkeypatch, store)
    import backend.app.qtb.stb.delete_image as di
    monkeypatch.setattr(di, "get_collection", lambda name: store[name])
    monkeypatch.setattr(di, "resolve_storage_for_image", lambda info: {"type": "cloud"})
    iid = ObjectId()
    store["images"].docs.append({"_id": iid, "user": UID, "type": "cloud"})
    r = client.delete(f"/api/auth/images/{iid}", headers=headers)
    assert r.status_code == 200, r.text
    assert store["images"].docs == []


def test_tourist_upload_approve(monkeypatch):
    store = _store()
    store["touristuploadaudits"] = _MemColl([])
    client, headers = _client(monkeypatch, store)
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "user": UID, "name": "A", "permission": "public"})
    iid = ObjectId()
    store["images"].docs.append({"_id": iid, "album": aid, "status": "pending", "uploaderEmail": "x@y.z"})
    r = client.post(f"/api/auth/albums/{aid}/tourist-uploads/{iid}/approve", headers=headers)
    assert r.status_code == 200, r.text
    assert store["images"].docs[0]["status"] == "approved"
    assert store["images"].docs[0]["capturedAt"]


def test_tourist_upload_list(monkeypatch):
    store = _store()
    client, headers = _client(monkeypatch, store)
    aid = ObjectId()
    store["albums"].docs.append({"_id": aid, "user": UID, "name": "A"})
    store["images"].docs.append({"_id": ObjectId(), "album": aid, "status": "pending"})
    r = client.get(f"/api/auth/albums/{aid}/tourist-uploads", headers=headers)
    assert r.status_code == 200
    assert len(r.json()["images"]) == 1
