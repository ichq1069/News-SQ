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
