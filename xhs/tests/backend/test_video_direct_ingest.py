"""视频绕过每日 30 张：XHS 直推 STB + Telegram 群媒体入库。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_push_videos_direct_groups_by_note_and_skips_images(monkeypatch):
    from backend.app.services import stb_intermediate as svc

    monkeypatch.setattr(svc, "_stb_base", lambda: "http://stb.local")
    monkeypatch.setattr(svc, "_stb_push_secret", lambda: "secret")
    monkeypatch.setattr(svc, "resolve_public_target", lambda **kwargs: {"id": "alb1", "name": "公共分享"})
    monkeypatch.setattr(svc, "mark_notes_pushed", lambda *args, **kwargs: 0)

    calls: list[dict] = []

    def fake_push(base, secret, notes, album_name="", album_id=""):
        calls.append({"base": base, "secret": secret, "notes": notes, "album_id": album_id})
        return {"created": len(notes[0]["video_urls"]), "skipped": 0, "failed": 0}

    import backend.app.api.platforms.xhs.crawl as crawl

    monkeypatch.setattr(crawl, "_push_notes_to_stb", fake_push)

    class FakeDB:
        def commit(self):
            return None

    items = [
        {"note_id": "n1", "media_type": "video", "source_url": "https://cdn/v1.mp4", "title": "t1"},
        {"note_id": "n1", "media_type": "video", "source_url": "https://cdn/v2.mp4", "title": "t1"},
        {"note_id": "n2", "media_type": "image", "source_url": "https://cdn/i1.jpg"},
    ]
    result = svc.push_videos_direct(
        FakeDB(), user_id=1, items=items, album_id="alb1", album_name="公共分享"
    )

    assert result["created"] == 2
    assert result["notes"] == 1
    assert len(calls) == 1
    note = calls[0]["notes"][0]
    assert note["video_urls"] == ["https://cdn/v1.mp4", "https://cdn/v2.mp4"]
    assert note["image_urls"] == []
    assert calls[0]["album_id"] == "alb1"


def test_push_videos_direct_missing_config_returns_error(monkeypatch):
    from backend.app.services import stb_intermediate as svc

    monkeypatch.setattr(svc, "_stb_base", lambda: "")
    monkeypatch.setattr(svc, "_stb_push_secret", lambda: "")

    class FakeDB:
        def commit(self):
            return None

    result = svc.push_videos_direct(
        FakeDB(),
        user_id=1,
        items=[{"note_id": "n1", "media_type": "video", "source_url": "https://cdn/v.mp4"}],
        album_id="alb1",
        album_name="公共分享",
    )
    assert result["ok"] is False
    assert result["created"] == 0


def test_media_descriptor_picks_video_photo_and_video_document():
    from backend.app.services.telegram_ingest import _media_descriptor

    video = _media_descriptor({"video": {"file_id": "v1", "file_unique_id": "u1", "file_size": 123}})
    assert video and video["kind"] == "video" and video["file_id"] == "v1"

    photo = _media_descriptor({"photo": [{"file_id": "p1"}, {"file_id": "p2", "file_unique_id": "u2"}]})
    assert photo and photo["kind"] == "image" and photo["file_id"] == "p2"

    doc = _media_descriptor({"document": {"file_id": "d1", "mime_type": "video/mp4"}})
    assert doc and doc["kind"] == "video"

    assert _media_descriptor({"document": {"file_id": "d2", "mime_type": "application/pdf"}}) is None
    assert _media_descriptor({"text": "no media"}) is None


def test_webhook_token_is_deterministic_hex():
    from backend.app.services import telegram_ingest as ti

    first = ti.webhook_token()
    second = ti.webhook_token()
    assert first == second
    assert len(first) == 40
    assert all(ch in "0123456789abcdef" for ch in first)
    assert ti.webhook_url().endswith(first)


def test_handle_update_processes_media_without_text(monkeypatch):
    import types

    from backend.app.services import telegram_ingest as ti

    calls: list[tuple[int, str]] = []

    def fake_ingest(db, user, row, msg, media):
        calls.append((user.id, media["kind"]))
        return {"ok": True}

    monkeypatch.setattr(ti, "ingest_media_for_user", fake_ingest)

    class FakeDB:
        def get(self, model, pk):
            return types.SimpleNamespace(id=pk)

        def rollback(self):
            return None

    class FakeRow:
        user_id = 7

    update = {
        "update_id": 990001,
        "message": {
            "message_id": 1,
            "chat": {"id": -1001},
            "from": {"first_name": "A"},
            "video": {"file_id": "v1", "file_unique_id": "uniq-v1"},
        },
    }
    result = ti._handle_update(FakeDB(), update, {"-1001": [FakeRow()]})
    assert result == {"matched": 1, "queued": 1, "skipped": 0}
    assert calls == [(7, "video")]


def test_forward_url_defaults_and_skips_self(monkeypatch):
    from backend.app.services import telegram_ingest as ti

    monkeypatch.delenv("TELEGRAM_WEBHOOK_FORWARD_URL", raising=False)
    monkeypatch.setattr(ti, "_load_forward_map", lambda: {})
    assert ti.forward_url_for("token") == ti._DEFAULT_FORWARD_WEBHOOK


def _sqlite_session(tmp_path):
    from backend.app.core.database import Base

    engine = create_engine(
        f"sqlite:///{tmp_path / 'tg-media.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_ingest_media_for_user_creates_note_and_asset_and_dedupes(tmp_path, monkeypatch):
    from backend.app.models import Note, NoteAsset, TelegramSetting, User
    from backend.app.services import telegram_ingest as ingest
    from backend.app.services import telegram_sync as tg
    from backend.app.services import asset_downloader, library_storage, stb_intermediate

    db = _sqlite_session(tmp_path)
    user = User(username="tg-media-user", password_hash="x")
    db.add(user)
    db.commit()
    db.refresh(user)
    row = TelegramSetting(user_id=user.id, enabled=True, ingest_enabled=True)
    db.add(row)
    db.commit()
    db.refresh(row)

    monkeypatch.setattr(tg, "_download_bytes", lambda *args, **kwargs: b"x" * 200)
    monkeypatch.setattr(ingest, "_telegram_file_url", lambda row, file_id: ("http://tg/file", ""))
    monkeypatch.setattr(asset_downloader, "save_asset_bytes", lambda *args, **kwargs: "telegram-video.mp4")
    monkeypatch.setattr(library_storage, "enqueue_notes_storage", lambda *args, **kwargs: 1)
    monkeypatch.setattr(stb_intermediate, "resolve_public_target", lambda **kwargs: {"id": "alb", "name": "公共分享"})

    pushed: list[dict] = []
    monkeypatch.setattr(
        stb_intermediate,
        "push_videos_direct",
        lambda *args, **kwargs: pushed.append(kwargs) or {"created": 1, "skipped": 0, "failed": 0},
    )

    msg = {
        "message_id": 11,
        "media_group_id": "g1",
        "caption": "群视频标题\n第二行",
        "chat": {"id": -100123, "title": "素材群"},
        "from": {"first_name": "张三", "last_name": "李四"},
        "video": {"file_id": "v1", "file_unique_id": "uniq1", "file_size": 200},
    }
    media = ingest._media_descriptor(msg)

    first = ingest.ingest_media_for_user(db, user, row, msg, media)
    assert first["ok"] is True
    note = db.scalars(select(Note).where(Note.user_id == user.id, Note.platform == "telegram")).one()
    assert note.note_id == "tg:-100123:g1"
    assert note.title == "群视频标题"
    assert note.author_name == "张三 李四"
    assert note.platform_account_id is None
    asset = db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id)).one()
    assert asset.asset_type == "video"
    assert asset.local_path == "telegram-video.mp4"
    assert pushed and pushed[0]["items"][0]["media_type"] == "video"

    second = ingest.ingest_media_for_user(db, user, row, msg, media)
    assert second == {"skipped": 1, "reason": "duplicate"}
    assert len(db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id)).all()) == 1
    db.close()
