from fastapi import FastAPI
from bson import ObjectId
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import storage_groups as sg_router

_OID = str(ObjectId("64b000000000000000000009"))
_OID2 = str(ObjectId("64b000000000000000000001"))


class _Res:
    def __init__(self, iid):
        self.inserted_id = iid


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=-1):
        self._docs.sort(key=lambda d: d.get(key) or "", reverse=(direction == -1))
        return self

    def __iter__(self):
        return iter(list(self._docs))


class _Coll:
    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self._seq = 200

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

    def insert_one(self, doc):
        self._seq += 1
        self.docs.append({**doc, "_id": self._seq})
        return _Res(self._seq)

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if _match(d, query):
                d.update((update or {}).get("$set") or {})
                return None
        return None

    def update_many(self, query, update, *a, **k):
        for d in self.docs:
            if _match(d, query):
                d.update((update or {}).get("$set") or {})
        return None

    def delete_one(self, query):
        for i, d in enumerate(self.docs):
            if _match(d, query):
                del self.docs[i]
                return None
        return None


def _match(doc, query):
    for key, cond in query.items():
        val = doc.get(key)
        if isinstance(cond, dict):
            if "$ne" in cond and val == cond["$ne"]:
                return False
        elif val != cond:
            return False
    return True


def _wire(monkeypatch, admin=True, collections=None):
    store = {
        "configs": _Coll([{"storage": {"sources": [
            {"id": "src1", "name": "本地", "type": "local", "enabled": True},
            {"id": "src2", "name": "停用", "type": "s3", "enabled": False},
        ], "defaultSourceId": "src1"}}]),
        "storagegroups": _Coll(),
        "users": _Coll(),
    }
    for name, docs in (collections or {}).items():
        store[name].docs = list(docs)
    monkeypatch.setattr(sg_router, "get_collection", lambda name: store[name])
    role = "admin" if admin else "user"
    monkeypatch.setattr(sg_router, "resolve_user_for_request",
                        lambda *a, **k: {"_id": 1, "role": role})
    return store


def _client():
    app = FastAPI()
    app.include_router(sg_router.router, prefix="/api")
    return TestClient(app)


def test_list_groups(monkeypatch):
    store = _wire(monkeypatch, collections={
        "storagegroups": [{"_id": 5, "name": "g", "storageSourceId": "src1", "enabled": True}]})
    r = _client().get("/api/admin/storage-groups/")
    assert r.status_code == 200
    items = r.json()
    assert items[0]["storageSourceName"] == "本地"
    assert items[0]["isDefault"] is True


def test_create_requires_admin(monkeypatch):
    _wire(monkeypatch, admin=False)
    r = _client().post("/api/admin/storage-groups/", json={"name": "g", "storageSourceId": "src1"})
    assert r.status_code == 403


def test_create_group(monkeypatch):
    store = _wire(monkeypatch)
    r = _client().post("/api/admin/storage-groups/", json={"name": "g1", "storageSourceId": "src1"})
    assert r.status_code == 200, r.text
    assert r.json()["group"]["name"] == "g1"
    assert len(store["storagegroups"].docs) == 1


def test_create_missing_source(monkeypatch):
    _wire(monkeypatch)
    r = _client().post("/api/admin/storage-groups/", json={"name": "g", "storageSourceId": "src2"})
    assert r.status_code == 400


def test_create_duplicate_name(monkeypatch):
    _wire(monkeypatch, collections={"storagegroups": [{"_id": 1, "name": "g"}]})
    r = _client().post("/api/admin/storage-groups/", json={"name": "g", "storageSourceId": "src1"})
    assert r.status_code == 400


def test_update_group(monkeypatch):
    store = _wire(monkeypatch, collections={
        "storagegroups": [{"_id": ObjectId(_OID), "name": "old", "storageSourceId": "src1", "enabled": True}]})
    r = _client().patch(f"/api/admin/storage-groups/{_OID}", json={"name": "new", "enabled": False})
    assert r.status_code == 200, r.text
    assert store["storagegroups"].docs[0]["name"] == "new"
    assert store["storagegroups"].docs[0]["enabled"] is False


def test_delete_group_resets_users(monkeypatch):
    store = _wire(monkeypatch, collections={
        "storagegroups": [{"_id": ObjectId(_OID), "name": "g"}],
        "users": [{"_id": ObjectId(_OID2), "storageGroupId": ObjectId(_OID)}]})
    r = _client().delete(f"/api/admin/storage-groups/{_OID}")
    assert r.status_code == 200
    assert store["storagegroups"].docs == []
    assert store["users"].docs[0]["storageGroupId"] is None


def test_delete_missing(monkeypatch):
    _wire(monkeypatch)
    r = _client().delete("/api/admin/storage-groups/123")
    assert r.status_code == 404
