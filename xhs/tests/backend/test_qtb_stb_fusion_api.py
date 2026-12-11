from __future__ import annotations

import re
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb import fusion_api
from backend.app.qtb.stb.routers import auth as auth_router  # noqa: F401  (确保包可导入)


def _match(doc: dict, query: dict) -> bool:
    if not query:
        return True
    for key, cond in query.items():
        if key == "$or":
            if not any(_match(doc, sub) for sub in cond):
                return False
            continue
        val = doc.get(key)
        if isinstance(cond, re.Pattern):
            if not cond.search(str(val or "")):
                return False
            continue
        if isinstance(cond, dict):
            if "$in" in cond:
                if val not in cond["$in"]:
                    return False
                continue
            if "$ne" in cond:
                if val == cond["$ne"]:
                    return False
                continue
            if "$regex" in cond:
                pat = cond["$regex"]
                if isinstance(pat, str):
                    flags = re.IGNORECASE if "i" in str(cond.get("$options", "")) else 0
                    pat = re.compile(pat, flags)
                if not pat.search(str(val or "")):
                    return False
                continue
            if val != cond:
                return False
            continue
        if val != cond:
            return False
    return True


class _Result:
    def __init__(self, matched_count, modified_count):
        self.matched_count = matched_count
        self.modified_count = modified_count
        self.deleted_count = modified_count


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=-1):
        def sort_key(doc):
            value = doc.get(key)
            return value if value is not None else 0
        self._docs.sort(key=sort_key, reverse=direction < 0)
        return self

    def skip(self, count):
        self._docs = self._docs[count:]
        return self

    def limit(self, count):
        self._docs = self._docs[:count]
        return self

    def __iter__(self):
        return iter(self._docs)


class _MemColl:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find_one(self, query=None, projection=None, *a, **k):
        for doc in self.docs:
            if _match(doc, query or {}):
                return dict(doc)
        return None

    def find(self, query=None, *a, **k):
        return _Cursor([d for d in self.docs if _match(d, query or {})])

    def count_documents(self, query=None, *a, **k):
        return sum(1 for d in self.docs if _match(d, query or {}))

    def update_one(self, query=None, update=None, *a, **k):
        for idx, doc in enumerate(self.docs):
            if _match(doc, query or {}):
                merged = dict(doc)
                merged.update((update or {}).get("$set", {}))
                self.docs[idx] = merged
                return _Result(1, 1)
        return _Result(0, 0)

    def update_many(self, query=None, update=None, *a, **k):
        matched = 0
        for idx, doc in enumerate(self.docs):
            if _match(doc, query or {}):
                merged = dict(doc)
                merged.update((update or {}).get("$set", {}))
                self.docs[idx] = merged
                matched += 1
        return _Result(matched, matched)

    def delete_one(self, query=None, *a, **k):
        for idx, doc in enumerate(self.docs):
            if _match(doc, query or {}):
                del self.docs[idx]
                return _Result(1, 1)
        return _Result(0, 0)

    def delete_many(self, query=None, *a, **k):
        kept = [d for d in self.docs if not _match(d, query or {})]
        deleted = len(self.docs) - len(kept)
        self.docs = kept
        return _Result(deleted, deleted)

    def aggregate(self, pipeline, *a, **k):
        total = 0
        for doc in self.docs:
            try:
                total += int(doc.get("size") or 0)
            except (TypeError, ValueError):
                pass
        return iter([{"_id": None, "size": total}])


UID = ObjectId("507f1f77bcf86cd799439011")
AID = ObjectId("507f1f77bcf86cd799439022")
IMGID = ObjectId("507f1f77bcf86cd799439033")
NOW = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)


def _store():
    return {
        "users": _MemColl([
            {
                "_id": UID,
                "username": "alice",
                "email": "alice@example.com",
                "password": "hashed-secret",
                "role": "admin",
                "status": "active",
                "founder": True,
                "storageGroupId": "sg-1",
                "createdAt": NOW,
                "lastLogin": NOW,
            }
        ]),
        "albums": _MemColl([
            {
                "_id": AID,
                "name": "Trip",
                "permission": "public",
                "user": UID,
                "domainSlug": "trip",
                "viewCount": 3,
                "followerCount": 1,
                "createdAt": NOW,
                "updatedAt": NOW,
            }
        ]),
        "images": _MemColl([
            {
                "_id": IMGID,
                "album": AID,
                "url": "/uploads/a.jpg",
                "thumb": "/uploads/thumb_a.jpg",
                "size": 100,
                "width": 10,
                "height": 10,
                "isPublic": True,
                "tags": ["x"],
                "date": NOW,
            }
        ]),
        "configs": _MemColl([
            {
                "_id": ObjectId("507f1f77bcf86cd799439044"),
                "site": {"url": "https://stb.wo58.cn", "albumDomain": "alb.vip"},
                "storage": {
                    "bucket": "stb-bucket",
                    "accessKey": "AK-visible",
                    "secretKey": "SK-secret",
                    "password": "pw-secret",
                },
            }
        ]),
        "storagegroups": _MemColl([
            {
                "_id": ObjectId("507f1f77bcf86cd799439055"),
                "name": "Default",
                "enabled": True,
                "storageSourceId": "src-1",
                "createdAt": NOW,
                "updatedAt": NOW,
            }
        ]),
        "albumfollows": _MemColl([]),
        "albumaccessrequests": _MemColl([]),
        "uploadlogs": _MemColl([
            {
                "_id": ObjectId("507f1f77bcf86cd799439066"),
                "image": IMGID,
                "user": UID,
                "originalName": "photo.jpg",
                "format": "jpg",
                "size": 100,
                "width": 10,
                "height": 10,
                "ip": "1.2.3.4",
                "createdAt": NOW,
            }
        ]),
    }


class _Mode:
    mode = "legacy"
    updated_at = NOW


class _DummySession:
    pass


def _client(monkeypatch, store, authed=True):
    monkeypatch.setattr(fusion_api, "get_collection", lambda name: store[name])
    monkeypatch.setattr(fusion_api, "ping", lambda: True)
    monkeypatch.setattr(fusion_api, "get_qtb_mode", lambda db: _Mode())
    app = FastAPI()
    app.include_router(fusion_api.router, prefix="/api")
    app.dependency_overrides[fusion_api.get_db] = lambda: _DummySession()
    if authed:
        app.dependency_overrides[fusion_api.get_current_admin] = lambda: object()
    return TestClient(app)


def test_overview_requires_admin(monkeypatch):
    client = _client(monkeypatch, _store(), authed=False)
    r = client.get("/api/qtb/stb/overview")
    assert r.status_code == 401


def test_overview_counts_and_site(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/overview")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["mode"] == "legacy"
    assert data["mongoReachable"] is True
    assert data["counts"] == {"albums": 1, "publicAlbums": 1, "images": 1, "users": 1}
    assert data["storageBytes"] == 100
    assert data["site"]["albumDomain"] == "alb.vip"


def test_albums_list_shape(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/albums")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["name"] == "Trip"
    assert item["owner"] == "alice"
    assert item["imageCount"] == 1
    assert item["cover"] == "/uploads/thumb_a.jpg"


def test_albums_keyword_matches_owner(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/albums", params={"keyword": "ali"})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1


def test_albums_keyword_no_match(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/albums", params={"keyword": "zzz"})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 0


def test_album_images(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get(f"/api/qtb/stb/albums/{AID}/images")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["album"]["name"] == "Trip"
    assert data["total"] == 1
    assert data["items"][0]["thumb"] == "/uploads/thumb_a.jpg"


def test_album_images_unknown_album(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get(f"/api/qtb/stb/albums/{ObjectId()}/images")
    assert r.status_code == 404


def test_users_list_hides_password_and_masks_email(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/users")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert "password" not in item
    assert item["username"] == "alice"
    assert item["email"] == "a***@example.com"
    assert item["founder"] is True
    assert item["role"] == "admin"


def test_users_keyword_no_match(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/users", params={"keyword": "zzz"})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 0


def test_storage_groups_shape(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/storage-groups")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["name"] == "Default"
    assert item["enabled"] is True


def test_config_redacts_secrets(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/config")
    assert r.status_code == 200, r.text
    config = r.json()["config"]
    assert config["site"]["url"] == "https://stb.wo58.cn"
    assert config["storage"]["bucket"] == "stb-bucket"
    assert config["storage"]["accessKey"] == "***"
    assert config["storage"]["secretKey"] == "***"
    assert config["storage"]["password"] == "***"


def test_upload_logs_shape(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.get("/api/qtb/stb/upload-logs")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["originalName"] == "photo.jpg"
    assert item["owner"] == "alice"
    assert item["imageUrl"] == "/uploads/thumb_a.jpg"


def test_update_album_edits_fields(monkeypatch):
    store = _store()
    client = _client(monkeypatch, store)
    r = client.patch(
        f"/api/qtb/stb/albums/{AID}",
        json={
            "name": "Trip 2026",
            "permission": "restricted",
            "domainSlug": "trip-2026",
            "allowTouristUpload": True,
        },
    )
    assert r.status_code == 200, r.text
    album = r.json()["album"]
    assert album["name"] == "Trip 2026"
    assert album["permission"] == "restricted"
    assert album["domainSlug"] == "trip-2026"
    assert album["allowTouristUpload"] is True
    stored = store["albums"].find_one({"_id": AID})
    assert stored["name"] == "Trip 2026"
    assert stored["domainSlug"] == "trip-2026"


def test_update_album_rejects_invalid_permission(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.patch(f"/api/qtb/stb/albums/{AID}", json={"permission": "wat"})
    assert r.status_code == 400


def test_update_album_rejects_foreign_cover(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.patch(
        f"/api/qtb/stb/albums/{AID}",
        json={"coverImage": "507f1f77bcf86cd799439999"},
    )
    assert r.status_code == 400


def test_update_album_sets_cover(monkeypatch):
    store = _store()
    client = _client(monkeypatch, store)
    r = client.patch(f"/api/qtb/stb/albums/{AID}", json={"coverImage": str(IMGID)})
    assert r.status_code == 200, r.text
    assert r.json()["album"]["cover"] == "/uploads/thumb_a.jpg"


def test_update_album_private_resets_followers(monkeypatch):
    store = _store()
    store["albums"].docs[0]["permission"] = "public"
    store["albums"].docs[0]["followerCount"] = 5
    store["albumfollows"].docs.append({"_id": ObjectId(), "album": AID, "user": UID})
    client = _client(monkeypatch, store)
    r = client.patch(f"/api/qtb/stb/albums/{AID}", json={"permission": "private"})
    assert r.status_code == 200, r.text
    assert r.json()["album"]["followerCount"] == 0
    assert store["albumfollows"].count_documents({"album": AID}) == 0


def test_update_album_unknown(monkeypatch):
    client = _client(monkeypatch, _store())
    r = client.patch("/api/qtb/stb/albums/507f1f77bcf86cd799439999", json={"name": "x"})
    assert r.status_code == 404


def test_delete_album_unfiles_images(monkeypatch):
    store = _store()
    client = _client(monkeypatch, store)
    r = client.delete(f"/api/qtb/stb/albums/{AID}")
    assert r.status_code == 200, r.text
    assert store["albums"].find_one({"_id": AID}) is None
    img = store["images"].find_one({"_id": IMGID})
    assert img["album"] is None
