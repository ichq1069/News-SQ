from datetime import datetime, timezone

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import parse as parse_router


class _Res:
    def __init__(self, iid):
        self.inserted_id = iid


def _match(doc, query):
    for k, v in query.items():
        if isinstance(v, dict):
            if "$ne" in v and doc.get(k) == v["$ne"]:
                return False
            if "$in" in v and doc.get(k) not in v["$in"]:
                return False
            continue
        if doc.get(k) != v:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, *a, **k):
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
        self._seq = 700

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
                for path, val in (update or {}).get("$set", {}).items():
                    d[path] = val
                return None
        return None

    def delete_one(self, query):
        for i, d in enumerate(self.docs):
            if _match(d, query):
                del self.docs[i]
                return None
        return None

    def delete_many(self, query):
        for d in list(self.docs):
            if _match(d, query):
                self.docs.remove(d)
        return None


def _wire(monkeypatch, role="admin", store=None):
    store = store or {}
    defaults = {"configs": [], "images": [], "albums": [], "users": [],
                "xhsimportrecords": [], "xhsreceiverecords": []}
    defaults.update(store)
    colls = {k: _Coll(v) for k, v in defaults.items()}
    monkeypatch.setattr(parse_router, "get_collection", lambda name: colls.get(name) or _Coll())
    monkeypatch.setattr(parse_router, "resolve_user_for_request",
                        lambda *a, **k: {"_id": ObjectId("64b000000000000000000001"), "role": role})
    return colls


def _client():
    app = FastAPI()
    app.include_router(parse_router.router, prefix="/api")
    return TestClient(app)


def test_parse_config_disabled(monkeypatch):
    monkeypatch.delenv("XHS_PARSE_API", raising=False)
    _wire(monkeypatch)
    r = _client().get("/api/parse/config")
    assert r.status_code == 200
    assert r.json()["enabled"] is False
    assert r.json()["maxVideoSizeMb"] == 500


def test_parse_config_enabled_via_rules(monkeypatch):
    monkeypatch.delenv("XHS_PARSE_API", raising=False)
    _wire(monkeypatch, store={"configs": [{"parse": {"rules": [{"enabled": True}]}}]})
    r = _client().get("/api/parse/config")
    assert r.json()["enabled"] is True


def test_check_imported(monkeypatch):
    _wire(monkeypatch, store={"images": [
        {"_id": ObjectId("64b0000000000000000000a1"), "originUrl": "https://cdn.x/a.jpg"},
    ]})
    r = _client().post("/api/parse/check-imported",
                       json={"urls": ["https://cdn.x/a.jpg", "https://cdn.x/b.jpg"]})
    assert r.status_code == 200
    assert r.json()["existing"] == ["https://cdn.x/a.jpg"]


def test_check_imported_requires_admin(monkeypatch):
    _wire(monkeypatch, role="user")
    r = _client().post("/api/parse/check-imported", json={"urls": []})
    assert r.status_code == 403


def test_xhs_import_config_not_configured(monkeypatch):
    for k in ("XHS_API_BASE", "XHS_SERVICE_TOKEN", "XHS_SERVICE_USERNAME", "XHS_SERVICE_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    _wire(monkeypatch)
    r = _client().get("/api/parse/xhs-import/config")
    assert r.status_code == 200
    assert r.json()["configured"] is False


def test_xhs_import_config_configured_with_sources(monkeypatch):
    monkeypatch.setenv("XHS_API_BASE", "http://xhs.local")
    monkeypatch.setenv("XHS_SERVICE_TOKEN", "tok")
    _wire(monkeypatch, store={"configs": [{"storage": {"sources": [
        {"id": "s1", "name": "R2", "type": "r2", "enabled": True},
        {"id": "s2", "name": "本地", "type": "local", "enabled": True},
    ]}}]})
    r = _client().get("/api/parse/xhs-import/config")
    body = r.json()
    assert body["configured"] is True
    assert body["storageSources"] == [{"id": "s1", "name": "R2", "type": "r2"}]


def test_xhs_commit_link_mode(monkeypatch):
    uid = ObjectId("64b000000000000000000001")
    aid = ObjectId("64b0000000000000000000b1")
    colls = _wire(monkeypatch, store={"albums": [{"_id": aid, "name": "A", "user": uid}],
                                      "images": []})
    r = _client().post("/api/parse/xhs-import/commit", json={
        "kind": "note", "url": "https://www.xiaohongshu.com/explore/abc",
        "albumId": str(aid), "storageMode": "link",
        "notes": [{"note_id": "n1", "title": "t", "image_urls":
                   ["https://sns-img.xhscdn.com/a.jpg?sign=x"]}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 1
    assert len(colls["images"].docs) == 1
    img = colls["images"].docs[0]
    assert img["type"] == "cloud"
    assert "sign=" not in img["url"]


def test_xhs_commit_dedupe(monkeypatch):
    uid = ObjectId("64b000000000000000000001")
    aid = ObjectId("64b0000000000000000000b2")
    import hashlib
    md5 = hashlib.md5("https://sns-img.xhscdn.com/a.jpg".encode()).hexdigest()
    _wire(monkeypatch, store={"albums": [{"_id": aid, "name": "A", "user": uid}],
                              "images": [{"_id": 1, "md5": md5}]})
    r = _client().post("/api/parse/xhs-import/commit", json={
        "albumId": str(aid), "storageMode": "link",
        "notes": [{"note_id": "n1", "image_urls": ["https://sns-img.xhscdn.com/a.jpg"]}],
    })
    assert r.status_code == 200
    assert r.json()["skipped"] == 1
    assert r.json()["created"] == 0


def test_xhs_commit_creates_album(monkeypatch):
    uid = ObjectId("64b000000000000000000001")
    colls = _wire(monkeypatch, store={"albums": [], "images": []})
    r = _client().post("/api/parse/xhs-import/commit", json={
        "albumName": "我的导入", "storageMode": "link",
        "notes": [{"note_id": "n1", "image_urls": ["https://sns-img.xhscdn.com/z.jpg"]}],
    })
    assert r.status_code == 200, r.text
    assert len(colls["albums"].docs) == 1
    assert colls["albums"].docs[0]["name"] == "我的导入"


def test_receive_records_list(monkeypatch):
    _wire(monkeypatch, store={"xhsreceiverecords": [
        {"_id": ObjectId("64b0000000000000000000c1"), "created": 2,
         "createdAt": datetime.now(timezone.utc)},
    ]})
    r = _client().get("/api/parse/xhs-import/receive-records")
    assert r.status_code == 200
    assert len(r.json()["records"]) == 1


def test_receive_missing_secret_config(monkeypatch):
    monkeypatch.delenv("XHS_PUSH_SECRET", raising=False)
    _wire(monkeypatch)
    r = _client().post("/api/parse/xhs-import/receive", json={"secret": "x", "notes": []})
    assert r.status_code == 503


def test_receive_bad_secret(monkeypatch):
    monkeypatch.setenv("XHS_PUSH_SECRET", "right")
    _wire(monkeypatch)
    r = _client().post("/api/parse/xhs-import/receive", json={"secret": "wrong", "notes": []})
    assert r.status_code == 401


def test_receive_link_self_hosted(monkeypatch):
    monkeypatch.setenv("XHS_PUSH_SECRET", "right")
    admin = ObjectId("64b0000000000000000000d1")
    aid = ObjectId("64b0000000000000000000d2")
    colls = _wire(monkeypatch, store={
        "users": [{"_id": admin, "role": "admin", "status": "active"}],
        "albums": [{"_id": aid, "name": "A", "user": admin}],
        "configs": [{"site": {"url": "https://img.site.example"}}],
    })
    r = _client().post("/api/parse/xhs-import/receive", json={
        "secret": "right", "album_id": str(aid),
        "notes": [{"note_id": "n1", "image_urls": ["https://img.site.example/u/1.jpg"]}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 1
    assert colls["images"].docs[0]["type"] == "cloud"
    assert len(colls["xhsreceiverecords"].docs) == 1


def test_receive_video_saved_to_album(monkeypatch, tmp_path):
    from backend.app.qtb.stb.routers import parse as parse_mod

    monkeypatch.setenv("XHS_PUSH_SECRET", "right")
    admin = ObjectId("64b0000000000000000000f1")
    aid = ObjectId("64b0000000000000000000f2")
    colls = _wire(monkeypatch, store={
        "users": [{"_id": admin, "role": "admin", "status": "active"}],
        "albums": [{"_id": aid, "name": "A", "user": admin}],
    })
    monkeypatch.setattr(parse_mod, "_uploads_root", lambda: tmp_path)

    def fake_download(url, dest, **kwargs):
        dest.write_bytes(b"fake-video-bytes")
        return len(b"fake-video-bytes")

    monkeypatch.setattr(parse_mod, "_download_video_file", fake_download)
    payload = {
        "secret": "right", "album_id": str(aid),
        "notes": [{"note_id": "v1", "title": "测试视频", "video_urls": ["https://example.test/v.mp4"]}],
    }
    r = _client().post("/api/parse/xhs-import/receive", json=payload)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 1
    assert body["failed"] == 0
    doc = colls["images"].docs[0]
    assert doc["mediaType"] == "video"
    assert doc["type"] == "local"
    assert doc["url"].startswith("/uploads/videos/")
    assert doc["originUrl"] == "https://example.test/v.mp4"

    repeat = _client().post("/api/parse/xhs-import/receive", json=payload)
    assert repeat.status_code == 200
    assert repeat.json()["skipped"] == 1
    assert len(colls["images"].docs) == 1


def test_albums_secret_guard(monkeypatch):
    monkeypatch.setenv("XHS_PUSH_SECRET", "right")
    _wire(monkeypatch)
    assert _client().get("/api/parse/xhs-import/albums").status_code == 401
    assert _client().get("/api/parse/xhs-import/albums?secret=wrong").status_code == 401


def test_albums_lists_admin_albums(monkeypatch):
    monkeypatch.setenv("XHS_PUSH_SECRET", "right")
    admin = ObjectId("64b0000000000000000000e1")
    _wire(monkeypatch, store={
        "users": [{"_id": admin, "role": "admin", "status": "active"}],
        "albums": [{"_id": ObjectId("64b0000000000000000000e2"), "name": "B", "user": admin},
                   {"_id": ObjectId("64b0000000000000000000e3"), "name": "A", "user": admin}],
    })
    r = _client().get("/api/parse/xhs-import/albums?secret=right")
    assert r.status_code == 200
    assert [a["name"] for a in r.json()["albums"]] == ["A", "B"]


def test_parse_stubs_501(monkeypatch):
    _wire(monkeypatch)
    c = _client()
    assert c.post("/api/parse/", json={}).status_code == 501
    assert c.post("/api/parse/store", json={}).status_code == 501
    assert c.post("/api/parse/web-import", json={}).status_code == 501
    assert c.post("/api/parse/cloud-import", json={}).status_code == 501
    assert c.post("/api/parse/browser", json={}).status_code == 501
    assert c.post("/api/parse/xhs-import/resolve", json={}).status_code == 501
