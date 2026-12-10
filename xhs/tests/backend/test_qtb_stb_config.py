from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import config as cfg


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=-1):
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
        return _Cursor(self.docs)

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if all(d.get(kk) == vv for kk, vv in query.items()):
                for path, val in (update or {}).get("$set", {}).items():
                    _set_path(d, path, val)
                return None
        return None

    def insert_one(self, doc):
        self.docs.append({**doc, "_id": 1})
        return type("R", (), {"inserted_id": 1})()


def _set_path(doc, path, val):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = val


def _wire(monkeypatch, conf=None, role="admin"):
    if conf is not None:
        conf = {**conf}
        conf.setdefault("_id", 1)
    store = {"configs": _Coll([conf] if conf else []), "users": _Coll()}
    monkeypatch.setattr(cfg, "get_collection", lambda name: store[name])
    monkeypatch.setattr(cfg, "resolve_user_for_request",
                        lambda *a, **k: {"_id": 1, "role": role, "storageGroupId": None})
    return store


def _client():
    app = FastAPI()
    app.include_router(cfg.router, prefix="/api")
    return TestClient(app)


_VALID_STORAGE = {
    "defaultSourceId": "s1",
    "sources": [{"id": "s1", "name": "本地", "type": "local", "enabled": True, "local": {"path": "/"}}],
}


def test_config_requires_admin(monkeypatch):
    _wire(monkeypatch, role="user")
    r = _client().post("/api/admin/config")
    assert r.status_code == 403


def test_read_config_defaults(monkeypatch):
    _wire(monkeypatch, conf={"site": {"title": "x"}, "googlePhotos": {"enabled": True}})
    r = _client().post("/api/admin/config")
    assert r.status_code == 200
    body = r.json()
    assert body["site"]["title"] == "x"
    assert "googlePhotos" not in body
    assert body["parse"]["rules"][0]["id"] == "rule_xhs_builtin"


def test_save_config_valid(monkeypatch):
    store = _wire(monkeypatch, conf={"site": {}})
    r = _client().put("/api/admin/config", json={"storage": _VALID_STORAGE})
    assert r.status_code == 200, r.text
    assert store["configs"].docs[0]["storage"]["type"] == "local"


def test_save_config_storage_invalid(monkeypatch):
    _wire(monkeypatch, conf={"site": {}})
    bad = {"defaultSourceId": "s1", "sources": []}
    r = _client().put("/api/admin/config", json={"storage": bad})
    assert r.status_code == 400


def test_save_config_bad_album_domain(monkeypatch):
    _wire(monkeypatch, conf={"site": {}})
    r = _client().put("/api/admin/config", json={"site": {"albumDomain": "not a domain"}})
    assert r.status_code == 400


def test_save_config_thumbnail_range(monkeypatch):
    _wire(monkeypatch, conf={"site": {}})
    r = _client().put("/api/admin/config", json={"thumbnail": {"quality": 10}})
    assert r.status_code == 400


def test_default_source_switch(monkeypatch):
    store = _wire(monkeypatch, conf={"storage": _VALID_STORAGE})
    r = _client().patch("/api/admin/config/default-source", json={"sourceId": "s1"})
    assert r.status_code == 200, r.text
    assert r.json()["source"]["type"] == "local"
    assert store["configs"].docs[0]["storage"]["defaultSourceId"] == "s1"


def test_default_source_missing(monkeypatch):
    _wire(monkeypatch, conf={"storage": _VALID_STORAGE})
    r = _client().patch("/api/admin/config/default-source", json={"sourceId": "nope"})
    assert r.status_code == 400


def test_notion_config_get_masked(monkeypatch):
    _wire(monkeypatch, conf={"notion": {"token": "secret_abcdefgh12345", "databaseId": "db1"}})
    r = _client().get("/api/admin/notion-config")
    assert r.status_code == 200
    body = r.json()
    assert body["hasToken"] is True
    assert "secret" not in body["tokenMasked"]
    assert body["databaseId"] == "db1"


def test_notion_config_save(monkeypatch):
    store = _wire(monkeypatch, conf={})
    r = _client().put("/api/admin/notion-config", json={"enabled": True, "token": "abc"})
    assert r.status_code == 200
    assert store["configs"].docs[0]["notion"]["token"] == "abc"


def test_notion_config_save_empty(monkeypatch):
    _wire(monkeypatch, conf={})
    r = _client().put("/api/admin/notion-config", json={})
    assert r.status_code == 400


def test_proxy_config_save_bad_url(monkeypatch):
    _wire(monkeypatch, conf={})
    r = _client().put("/api/admin/proxy-config", json={"subscribeUrl": "ftp://x"})
    assert r.status_code == 400


def test_proxy_config_save_ok(monkeypatch):
    store = _wire(monkeypatch, conf={})
    r = _client().put("/api/admin/proxy-config", json={"subscribeUrl": "https://x/sub", "enabled": True})
    assert r.status_code == 200
    assert store["configs"].docs[0]["proxy"]["subscribeUrl"] == "https://x/sub"


def test_storage_test_local(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    _wire(monkeypatch, conf={})
    r = _client().post("/api/admin/storage/test",
                       json={"source": {"type": "local", "local": {"path": "/"}}})
    assert r.status_code == 200, r.text
    assert r.json()["success"] is True


def test_storage_test_cloud_unsupported(monkeypatch):
    _wire(monkeypatch, conf={})
    r = _client().post("/api/admin/storage/test",
                       json={"source": {"type": "s3", "s3": {"accessKeyId": "a", "secretAccessKey": "b", "bucket": "c"}}})
    assert r.status_code == 501


def test_storage_test_missing_required(monkeypatch):
    _wire(monkeypatch, conf={})
    r = _client().post("/api/admin/storage/test",
                       json={"source": {"type": "s3", "s3": {}}})
    assert r.status_code == 400


def test_not_ported_endpoints_501(monkeypatch):
    _wire(monkeypatch, conf={})
    assert _client().post("/api/admin/notion/test", json={}).status_code == 501
    assert _client().get("/api/admin/google-photos-config").status_code == 501
    assert _client().post("/api/admin/proxy/test", json={}).status_code == 501
