import io

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.qtb.stb.routers import upload as upload_router


class _Res:
    def __init__(self, iid):
        self.inserted_id = iid


class _NamedColl:
    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self._seq = 100

    def find_one(self, query=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if all(d.get(key) == val for key, val in query.items()):
                return d
        return None

    def insert_one(self, doc):
        self._seq += 1
        self.docs.append({**doc, "_id": self._seq})
        return _Res(self._seq)

    def count_documents(self, query=None):
        query = query or {}
        n = 0
        for d in self.docs:
            ok = True
            for key, val in query.items():
                if isinstance(val, dict) and "$gte" in val:
                    if not (d.get(key) is not None and d.get(key) >= val["$gte"]):
                        ok = False
                        break
                elif d.get(key) != val:
                    ok = False
                    break
            if ok:
                n += 1
        return n


def _img_bytes(fmt="PNG", size=(100, 80), color=(200, 10, 10)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


def _wire(monkeypatch, conf, collections=None):
    store = {
        "configs": _NamedColl([conf]),
        "images": _NamedColl(),
        "uploadlogs": _NamedColl(),
        "albums": _NamedColl(),
        "users": _NamedColl(),
        "storagegroups": _NamedColl(),
    }
    for name, docs in (collections or {}).items():
        store[name].docs = list(docs)
    monkeypatch.setattr(upload_router, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.storage as storage_mod
    monkeypatch.setattr(storage_mod, "get_collection", lambda name: store[name])
    return store


def _client():
    app = FastAPI()
    app.include_router(upload_router.router, prefix="/api")
    return TestClient(app)


def _conf(**upload):
    base = {
        "site": {"url": "https://example.com", "anonymousUpload": True},
        "upload": {"maxSize": 5, "convertFormat": "webp", "namingRule": "{Ymd}/{uniqid}.{ext}",
                   "quality": 80, "keepOriginal": False, "dailyLimit": 100},
        "ip": {"enabled": False, "blacklist": []},
        "storage": {"type": "local", "local": {"path": "/"}},
    }
    base["upload"].update(upload)
    return base


def test_tourist_upload_local(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    store = _wire(monkeypatch, _conf())
    client = _client()
    r = client.post("/api/tourist/upload",
                    files={"image": ("a.png", _img_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    doc = r.json()
    assert doc["url"].endswith(".webp")
    assert doc["width"] == 100 and doc["height"] == 80
    assert doc["type"] == "local"
    saved = tmp_path / doc["filename"]
    assert saved.exists()
    saved_thumb = tmp_path / "thumbnails" / doc["thumb"].split("/")[-1]
    assert saved_thumb.exists()
    assert len(store["images"].docs) == 1
    assert len(store["uploadlogs"].docs) == 1


def test_dedup_md5(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    _wire(monkeypatch, _conf())
    client = _client()
    data = _img_bytes()
    r1 = client.post("/api/tourist/upload", files={"image": ("a.png", data, "image/png")})
    r2 = client.post("/api/tourist/upload", files={"image": ("b.png", data, "image/png")})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["md5"] == r2.json()["md5"]


def test_reject_unsupported_format(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    _wire(monkeypatch, _conf())
    client = _client()
    r = client.post("/api/tourist/upload",
                    files={"image": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_reject_oversize(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    _wire(monkeypatch, _conf(maxSize=0))
    client = _client()
    r = client.post("/api/tourist/upload",
                    files={"image": ("a.png", _img_bytes(), "image/png")})
    assert r.status_code == 400


def test_daily_limit(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    from datetime import datetime, timezone
    _wire(monkeypatch, _conf(dailyLimit=1), {"uploadlogs": [{"user": None, "createdAt": datetime.now(timezone.utc)}]})
    client = _client()
    r = client.post("/api/tourist/upload",
                    files={"image": ("a.png", _img_bytes(fmt="PNG", color=(1, 2, 3)), "image/png")})
    assert r.status_code == 403


def test_ip_blacklist(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    conf = _conf()
    conf["ip"] = {"enabled": True, "blacklist": ["testclient"]}
    _wire(monkeypatch, conf)
    client = _client()
    r = client.post("/api/tourist/upload",
                    files={"image": ("a.png", _img_bytes(), "image/png")})
    assert r.status_code == 403


def test_cloud_backend_unsupported(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    conf = _conf()
    conf["storage"] = {"type": "s3", "s3": {"bucket": "b"}}
    _wire(monkeypatch, conf)
    client = _client()
    r = client.post("/api/tourist/upload",
                    files={"image": ("a.png", _img_bytes(), "image/png")})
    assert r.status_code == 501


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, key, direction=-1):
        self._docs.sort(key=lambda d: d.get(key) or 0, reverse=(direction == -1))
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


_NamedCursorOriginal = _NamedColl


class _NamedCollFull(_NamedCursorOriginal):
    def find(self, query=None, *a, **k):
        docs = self.docs
        if query:
            docs = [d for d in docs if _match(d, query)]
        return _Cursor(list(docs))

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if _match(d, query):
                d.update((update or {}).get("$set") or {})
                return None
        return None

    def count_documents(self, query=None):
        if not query:
            return len(self.docs)
        return sum(1 for d in self.docs if _match(d, query))


def _match(doc, query):
    if "$and" in query:
        return all(_match(doc, q) for q in query["$and"])
    for key, cond in query.items():
        val = doc.get(key)
        if isinstance(cond, dict):
            if "$nin" in cond and val in cond["$nin"]:
                return False
            if "$in" in cond and val not in cond["$in"]:
                return False
            if "$gte" in cond and not (val is not None and val >= cond["$gte"]):
                return False
        elif val != cond:
            return False
    return True


def _wire_full(monkeypatch, conf, collections=None):
    store = {
        "configs": _NamedCollFull([conf]),
        "images": _NamedCollFull(),
        "uploadlogs": _NamedCollFull(),
        "albums": _NamedCollFull(),
        "users": _NamedCollFull(),
        "storagegroups": _NamedCollFull(),
    }
    for name, docs in (collections or {}).items():
        store[name].docs = list(docs)
    monkeypatch.setattr(upload_router, "get_collection", lambda name: store[name])
    import backend.app.qtb.stb.storage as storage_mod
    monkeypatch.setattr(storage_mod, "get_collection", lambda name: store[name])
    return store


def test_gallery_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    _wire_full(monkeypatch, _conf())
    client = _client()
    r = client.post("/api/images", json={"page": 1, "limit": 10})
    assert r.status_code == 403


def test_gallery_public_only(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    conf = _conf()
    conf["site"]["gallery"] = True
    store = _wire_full(monkeypatch, conf, {
        "images": [
            {"_id": 1, "url": "/a", "isPublic": True, "status": "approved", "album": None},
            {"_id": 2, "url": "/b", "isPublic": False, "status": "approved", "album": None},
            {"_id": 3, "url": "/c", "isPublic": True, "status": "pending", "album": None},
        ],
    })
    client = _client()
    r = client.post("/api/images", json={"page": 1, "limit": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["images"][0]["url"] == "/a"


def test_upload_avatar(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    user = {"_id": 7, "username": "u"}
    _wire_full(monkeypatch, _conf(), {"users": [user]})
    import backend.app.qtb.stb.routers.upload as up
    monkeypatch.setattr(up, "resolve_user_for_request", lambda *a, **k: user)
    client = _client()
    r = client.post("/api/upload-avatar",
                    files={"image": ("a.png", _img_bytes(size=(300, 200)), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["avatar"].endswith(".webp")
    saved = tmp_path / "avatars" / r.json()["avatar"].split("/")[-1]
    assert saved.exists()
    with Image.open(saved) as im:
        assert im.size == (100, 100)


def test_zip_stubs_501():
    app = FastAPI()
    app.include_router(upload_router.router, prefix="/api")
    c = TestClient(app)
    assert c.post("/api/upload/zip").status_code == 501
    assert c.post("/api/tourist/upload/zip").status_code == 501
    assert c.get("/api/upload/zip/tok").status_code == 501
