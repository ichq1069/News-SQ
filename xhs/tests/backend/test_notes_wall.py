import pytest
from fastapi.testclient import TestClient
from backend.app.core.config import get_settings
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker

from backend.app.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def _allow_public_registration(monkeypatch):
    monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _override_database(tmp_path):
    from backend.app.core.database import Base, get_db

    engine = create_engine(
        f"sqlite:///{tmp_path / 'notes-wall-test.db'}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return get_db


def _seed_wall_notes(tmp_path):
    from backend.app.core.database import get_db
    from backend.app.models import Note, NoteAsset, PlatformAccount

    db_dependency = _override_database(tmp_path)
    register_response = client.post(
        "/api/auth/register",
        json={"username": "wall-operator", "password": "secret123"},
    )
    assert register_response.status_code == 200
    register_payload = register_response.json()
    token = register_payload["access_token"]
    user_id = register_payload["user"]["id"]

    db = next(app.dependency_overrides[get_db]())
    try:
        account = PlatformAccount(
            user_id=user_id,
            platform="xhs",
            sub_type="creator",
            external_user_id="wall-creator",
            nickname="Wall creator",
            status="active",
        )
        db.add(account)
        db.flush()

        image_note = Note(
            user_id=user_id,
            platform_account_id=account.id,
            platform="xhs",
            note_id="wall-image",
            title="纯图文",
            author_name="image-author",
        )
        video_note = Note(
            user_id=user_id,
            platform_account_id=account.id,
            platform="xhs",
            note_id="wall-video",
            title="视频笔记",
            author_name="video-author",
        )
        single_note = Note(
            user_id=user_id,
            platform_account_id=account.id,
            platform="xhs",
            note_id="wall-single",
            title="另一篇图文",
            author_name="single-author",
        )
        db.add_all([image_note, video_note, single_note])
        db.flush()

        db.add_all(
            [
                NoteAsset(note_id=image_note.id, asset_type="image", url="https://example.test/image-1.webp"),
                NoteAsset(note_id=image_note.id, asset_type="image", url="https://example.test/image-2.webp"),
                NoteAsset(note_id=video_note.id, asset_type="image", url="https://example.test/video-cover.webp"),
                NoteAsset(note_id=video_note.id, asset_type="video", url="https://example.test/video.mp4"),
                NoteAsset(note_id=single_note.id, asset_type="image", url="https://example.test/single.webp"),
            ]
        )
        db.commit()
        note_ids = {
            "image": image_note.id,
            "video": video_note.id,
            "single": single_note.id,
        }
    finally:
        db.close()

    return db_dependency, token, note_ids


def test_asset_wall_without_media_returns_all_image_assets(tmp_path):
    db_dependency, token, _ = _seed_wall_notes(tmp_path)
    try:
        response = client.get(
            "/api/notes/assets/wall",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 4
        assert len(payload["items"]) == 4
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_asset_wall_media_image_excludes_video_notes(tmp_path):
    db_dependency, token, note_ids = _seed_wall_notes(tmp_path)
    try:
        response = client.get(
            "/api/notes/assets/wall?media=image",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 3
        assert len(payload["items"]) == 3
        assert all(item["note_db_id"] != note_ids["video"] for item in payload["items"])
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_asset_wall_media_video_returns_only_video_note_covers(tmp_path):
    db_dependency, token, note_ids = _seed_wall_notes(tmp_path)
    try:
        response = client.get(
            "/api/notes/assets/wall?media=video",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert len(payload["items"]) == 1
        assert payload["items"][0]["note_db_id"] == note_ids["video"]
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_asset_wall_media_image_paginates_with_consistent_total(tmp_path):
    db_dependency, token, _ = _seed_wall_notes(tmp_path)
    try:
        first = client.get(
            "/api/notes/assets/wall?media=image&page=1&page_size=2",
            headers={"Authorization": f"Bearer {token}"},
        )
        second = client.get(
            "/api/notes/assets/wall?media=image&page=2&page_size=2",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert first.status_code == 200
        assert second.status_code == 200
        first_payload = first.json()
        second_payload = second.json()
        assert first_payload["total"] == 3
        assert second_payload["total"] == 3
        first_ids = [item["id"] for item in first_payload["items"]]
        second_ids = [item["id"] for item in second_payload["items"]]
        assert len(first_ids) == 2
        assert len(second_ids) == 1
        assert set(first_ids).isdisjoint(second_ids)
        assert len(set(first_ids) | set(second_ids)) == first_payload["total"]
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_asset_wall_media_video_includes_work_type_video_notes(tmp_path):
    from backend.app.core.database import get_db
    from backend.app.models import Note, NoteAsset, PlatformAccount

    db_dependency, token, note_ids = _seed_wall_notes(tmp_path)
    try:
        db = next(app.dependency_overrides[db_dependency]())
        try:
            user_id = db.get(Note, note_ids["single"]).user_id
            account = db.query(PlatformAccount).filter(PlatformAccount.user_id == user_id).first()
            note = Note(
                user_id=user_id,
                platform_account_id=account.id,
                platform="douyin",
                note_id="wall-douyin-video",
                title="抖音纯视频（仅封面）",
                raw_json={"work_type": "video", "video_url": "https://example.test/dy.mp4"},
            )
            db.add(note)
            db.flush()
            db.add(NoteAsset(note_id=note.id, asset_type="image", url="https://example.test/dy-cover.webp"))
            db.commit()
            douyin_note_id = note.id
        finally:
            db.close()

        video_response = client.get(
            "/api/notes/assets/wall?media=video",
            headers={"Authorization": f"Bearer {token}"},
        )
        image_response = client.get(
            "/api/notes/assets/wall?media=image",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert video_response.status_code == 200
        video_items = video_response.json()["items"]
        assert douyin_note_id in {item["note_db_id"] for item in video_items}
        assert note_ids["video"] in {item["note_db_id"] for item in video_items}
        assert image_response.status_code == 200
        assert douyin_note_id not in {item["note_db_id"] for item in image_response.json()["items"]}
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_asset_wall_media_ignores_deleted_video_assets(tmp_path):
    from backend.app.core.time import shanghai_now
    from backend.app.models import NoteAsset

    db_dependency, token, _ = _seed_wall_notes(tmp_path)
    try:
        db = next(app.dependency_overrides[db_dependency]())
        try:
            db.execute(
                update(NoteAsset)
                .where(NoteAsset.url == "https://example.test/video.mp4")
                .values(deleted_at=shanghai_now())
            )
            db.commit()
        finally:
            db.close()

        video_response = client.get(
            "/api/notes/assets/wall?media=video",
            headers={"Authorization": f"Bearer {token}"},
        )
        image_response = client.get(
            "/api/notes/assets/wall?media=image",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert video_response.status_code == 200
        assert video_response.json()["total"] == 0
        assert video_response.json()["items"] == []
        assert image_response.status_code == 200
        assert image_response.json()["total"] == 4
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_asset_wall_media_rejects_unknown_value(tmp_path):
    db_dependency, token, _ = _seed_wall_notes(tmp_path)
    try:
        response = client.get(
            "/api/notes/assets/wall?media=bogus",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(db_dependency, None)


def test_batch_private_moves_assets_out_of_wall(tmp_path):
    db_dependency, token, _ = _seed_wall_notes(tmp_path)
    try:
        wall = client.get(
            "/api/notes/assets/wall?media=image",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert wall.status_code == 200
        asset_ids = [item["id"] for item in wall.json()["items"][:2]]

        response = client.post(
            "/api/notes/assets/batch-private",
            headers={"Authorization": f"Bearer {token}"},
            json={"asset_ids": asset_ids, "private": True},
        )
        assert response.status_code == 200
        assert response.json()["updated"] == 2

        remaining = client.get(
            "/api/notes/assets/wall?media=image",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert remaining.status_code == 200
        assert remaining.json()["total"] == 1

        private = client.get(
            "/api/notes/private-assets",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert private.status_code == 200
        assert private.json()["total"] == 2
    finally:
        app.dependency_overrides.pop(db_dependency, None)
