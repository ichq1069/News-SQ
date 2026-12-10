from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.fusion import contract, validate
from backend.app.qtb.stb.routers import display as display_router
from backend.app.qtb.stb.routers import parse as parse_router
from backend.app.qtb.stb.routers import public as public_router
from backend.app.qtb.stb.routers import unified as unified_router


# ---------- validate ----------

class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def __iter__(self):
        return iter(self._docs)

    def sort(self, *a, **k):
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        return self


class _FakeColl:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def count_documents(self, query=None):
        return len(self.docs)

    def find(self, query=None, *a, **k):
        return _Cursor(self.docs)


def test_snapshot_and_compare_ok(monkeypatch):
    docs = [{"_id": "a"}, {"_id": "b"}, {"_id": "c"}]
    fake = _FakeColl(docs)
    monkeypatch.setattr(validate, "get_collection", lambda name: fake)

    snap = validate.snapshot(["images"], sample=10)
    assert snap["images"]["count"] == 3
    assert sorted(snap["images"]["keys"]) == ["a", "b", "c"]

    result = validate.compare(snap, snap)
    assert result["ok"] is True
    assert result["diffs"] == []


def test_compare_detects_count_and_key_drift():
    before = {"images": {"count": 3, "keys": ["a", "b", "c"]}}
    after = {"images": {"count": 2, "keys": ["a", "b", "d"]}}
    result = validate.compare(before, after)
    assert result["ok"] is False
    diff = result["diffs"][0]
    assert diff["collection"] == "images"
    assert diff["count_before"] == 3
    assert diff["count_after"] == 2
    assert diff["missing_keys"] == ["c"]
    assert diff["added_keys"] == ["d"]


def test_collection_counts_marks_unavailable(monkeypatch):
    class _Boom:
        def count_documents(self, *a, **k):
            raise RuntimeError("db down")

    monkeypatch.setattr(validate, "get_collection", lambda name: _Boom())
    counts = validate.collection_counts(["images", "albums"])
    assert counts == {"images": -1, "albums": -1}


# ---------- contract ----------

class _ContractColl:
    """同时支持 public 列表的 aggregate 与用户相册的 find/count_documents。"""

    def __init__(self):
        self.docs = [{"_id": "507f1f77bcf86cd799439011", "name": "Pub"}]

    def find_one(self, *a, **k):
        return None

    def find(self, *a, **k):
        return _Cursor(self.docs)

    def count_documents(self, *a, **k):
        return len(self.docs)

    def aggregate(self, *a, **k):
        return iter([
            {"list": [{"_id": "x", "name": "A", "permission": "public", "coverImage": None}],
             "total": [{"count": len(self.docs)}]},
        ])


def _contract_client(monkeypatch):
    fake = _ContractColl()
    dispatcher = lambda name: fake
    for module in (public_router, parse_router, unified_router):
        monkeypatch.setattr(module, "get_collection", dispatcher)
    monkeypatch.setattr(public_router, "attach_cover_fallback", lambda albums: albums)

    app = FastAPI()
    app.include_router(public_router.router, prefix="/api")
    app.include_router(display_router.router, prefix="/api")
    app.include_router(parse_router.router, prefix="/api")
    app.include_router(unified_router.router, prefix="/api")
    return TestClient(app)


def test_contract_suite_passes(monkeypatch):
    client = _contract_client(monkeypatch)
    result = contract.run_contract(client)
    assert result["ok"] is True
    assert result["passed"] == result["total"]
    assert result["failures"] == []
