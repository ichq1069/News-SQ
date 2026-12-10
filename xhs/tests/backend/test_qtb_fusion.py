from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base
from backend.app.qtb.fusion import media_base, shadow, state
from backend.app.qtb.fusion import client


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture()
def session(session_factory):
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


# ---------- state ----------

def test_current_mode_defaults_legacy(session):
    assert state.current_mode(session) == "legacy"
    assert state.is_shadow(session) is False
    assert state.is_primary(session) is False


def test_current_mode_reads_row(session):
    from backend.app.qtb.models import QtbModeConfig

    cfg = QtbModeConfig(id=1, mode="shadow")
    session.add(cfg)
    session.commit()
    assert state.current_mode(session) == "shadow"
    assert state.is_shadow(session) is True


# ---------- shadow ----------

def test_diff_equal_ignores_dict_order():
    assert shadow.diff_equal({"a": 1, "b": 2}, {"b": 2, "a": 1}) is True
    assert shadow.diff_equal([1, 2], [2, 1]) is False
    assert shadow.diff_equal({"a": 1}, {"a": 2}) is False


def test_record_persists_and_stats(session):
    ok = shadow.record(kind="push", object_key="n1", expected={"created": 1}, actual={"created": 1}, db=session)
    session.commit()
    assert ok is True
    bad = shadow.record(kind="push", object_key="n2", expected={"created": 1}, actual={"created": 0}, db=session)
    session.commit()
    assert bad is False

    s = shadow.stats(session)
    assert s == {"total": 2, "ok": 1, "mismatch": 1}
    assert shadow.zero_mismatch(session) is False


def test_zero_mismatch_true_when_empty(session):
    assert shadow.zero_mismatch(session) is True


def test_observe_if_shadow_noop_in_legacy(monkeypatch, session, session_factory):
    from backend.app.qtb.fusion import shadow as shadow_mod

    monkeypatch.setattr(shadow_mod, "SessionLocal", session_factory)
    assert shadow_mod.observe_if_shadow("stats", "days:7", {"a": 1}, {"a": 1}) is None
    session.commit()
    assert shadow_mod.stats(session)["total"] == 0


def test_observe_if_shadow_records_in_shadow_mode(monkeypatch, session, session_factory):
    from backend.app.qtb.fusion import shadow as shadow_mod
    from backend.app.qtb.models import QtbModeConfig

    session.add(QtbModeConfig(id=1, mode="shadow"))
    session.commit()
    monkeypatch.setattr(shadow_mod, "SessionLocal", session_factory)

    assert shadow_mod.observe_if_shadow("stats", "days:7", {"a": 1}, {"a": 1}) is True
    assert shadow_mod.observe_if_shadow("stats", "days:30", {"a": 1}, {"a": 2}) is False
    session.commit()
    s = shadow_mod.stats(session)
    assert s["total"] == 2
    assert s["mismatch"] == 1


def test_record_serializes_non_json_values(session):
    from datetime import datetime, timezone

    ok = shadow.record(
        kind="push",
        object_key="n3",
        expected={"at": datetime(2026, 1, 1, tzinfo=timezone.utc)},
        actual={"at": datetime(2026, 1, 1, tzinfo=timezone.utc)},
        db=session,
    )
    session.commit()
    assert ok is True


# ---------- media_base ----------

def test_url_key_normalizes_scheme_and_ports(monkeypatch):
    a = media_base.url_key("https://cdn.example.com:443/a/b.jpg?x=1")
    b = media_base.url_key("http://cdn.example.com/a/b.jpg#frag")
    assert a == b == "cdn.example.com/a/b.jpg"


def test_absolute_url_joins_base(monkeypatch):
    monkeypatch.setenv("XHS_MEDIA_BASE", "https://media.example.com/")
    assert media_base.absolute_url("/uploads/a.jpg") == "https://media.example.com/uploads/a.jpg"
    assert media_base.absolute_url("uploads/a.jpg") == "https://media.example.com/uploads/a.jpg"
    assert media_base.absolute_url("https://x/y.jpg") == "https://x/y.jpg"
    assert media_base.absolute_url("") == ""


def test_dedupe_key_prefers_asset_then_source_then_local():
    assert media_base.dedupe_key({"album_id": "a", "asset_id": 5}) == ("a", "asset:5")
    key1 = media_base.dedupe_key(
        {"album_id": "a", "note_id": "n", "source_url": "https://h/x.jpg?t=1"}
    )
    key2 = media_base.dedupe_key(
        {"album_id": "a", "note_id": "n", "source_url": "http://h/x.jpg"}
    )
    assert key1 == key2 == ("a", "note:n:h/x.jpg")
    assert media_base.dedupe_key({"album_id": "a", "note_id": "n", "local_path": "f.jpg"}) == (
        "a",
        "note:n:local:f.jpg",
    )


# ---------- client (in-process vs fake mongo) ----------

class _Obj:
    def __init__(self, oid):
        self.oid = oid


class _FakeColl:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find(self, query=None, *a, **k):
        query = query or {}
        out = []
        for d in self.docs:
            if all(d.get(k2) == v for k2, v in query.items()):
                out.append(d)
        return out

    def find_one(self, query=None, *a, **k):
        query = query or {}
        return next((d for d in self.docs if all(d.get(k2) == v for k2, v in query.items())), None)

    def count_documents(self, query):
        return len(self.find(query))


def _patch_collections(monkeypatch, mapping):
    def fake_get(name):
        return mapping.setdefault(name, _FakeColl())

    monkeypatch.setattr(client, "get_collection", fake_get)


def test_unified_stats_in_process(monkeypatch):
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    _patch_collections(
        monkeypatch,
        {
            "images": _FakeColl([
                {"size": 100, "date": now},
                {"size": 200, "date": now},
            ]),
            "albums": _FakeColl([{}, {}]),
        },
    )
    stats = client.unified_stats(7)
    assert stats["albums"] == 2
    assert stats["images"] == 2
    assert stats["storageBytes"] == 300
    assert stats["uploads"] == 2
    assert len(stats["daily"]) == 7


def test_album_stats_in_process(monkeypatch):
    from bson import ObjectId

    oid = ObjectId()
    _patch_collections(
        monkeypatch,
        {
            "albums": _FakeColl([{"_id": oid, "viewCount": 3, "followerCount": 1}]),
            "images": _FakeColl([{"album": oid}, {"album": oid}, {"album": ObjectId()}]),
        },
    )
    result = client.album_stats([str(oid)])
    assert result[str(oid)] == {"view_count": 3, "follower_count": 1, "image_count": 2}


def test_push_notes_in_process_delegates(monkeypatch):
    captured = {}

    def fake_receive(body, *, ip=""):
        captured["body"] = body
        captured["ip"] = ip
        return {"created": 2, "skipped": 0, "failed": 0}

    monkeypatch.setattr(client.parse_router, "receive_xhs_notes", fake_receive)
    result = client.push_notes(
        [{"note_id": "x", "image_urls": ["https://a/b.jpg"]}],
        album_name="公共分享",
        album_id="alb",
        user_id="u1",
        ip="1.2.3.4",
    )
    assert result["created"] == 2
    assert captured["ip"] == "1.2.3.4"
    assert captured["body"]["album_id"] == "alb"
    assert captured["body"]["notes"][0]["note_id"] == "x"


def test_list_albums_in_process_delegates(monkeypatch):
    monkeypatch.setattr(client.parse_router, "list_xhs_albums", lambda: {"albums": [{"id": "a", "name": "A"}]})
    assert client.album_options() == [{"id": "a", "name": "A"}]