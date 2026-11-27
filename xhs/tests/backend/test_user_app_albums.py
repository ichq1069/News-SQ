from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.core.security import create_access_token, hash_password
from backend.app.models import User, WechatAccount, WechatAlbumBinding
from backend.app.services.wechat import mini as mini_service


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'app_user.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _seed(db):
    user = User(username="viewer1", password_hash=hash_password("secret12"), role="user")
    db.add(user)
    account = WechatAccount(
        user_id=1,
        name="相册号",
        app_id="wx-app-user",
        app_secret_enc="x",
        account_type="service",
        enabled=True,
    )
    db.add(account)
    db.commit()
    db.refresh(user)
    db.refresh(account)
    public_binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="p" * 24,
        album_name="公开相册",
        enabled=True,
        access_mode="any",
        app_only=False,
        ad_enabled=False,
    )
    app_binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="a" * 24,
        album_name="仅App相册",
        enabled=True,
        access_mode="any",
        app_only=True,
        ad_enabled=False,
    )
    db.add_all([public_binding, app_binding])
    db.commit()
    db.refresh(public_binding)
    db.refresh(app_binding)
    return user, account, public_binding, app_binding


def test_app_session_subject_and_list_includes_app_only(db):
    user, _, public_binding, app_binding = _seed(db)
    session = mini_service  # placeholder to keep import used if needed
    from backend.app.api.app_router import app_session

    sess = app_session(user)
    assert sess["sub"] == "app"
    assert sess["sh"]
    assert sess["uid"] == user.id

    items = mini_service.list_albums(db, sess, client="app")
    ids = {item["id"] for item in items}
    assert public_binding.id in ids
    assert app_binding.id in ids
    app_item = next(item for item in items if item["id"] == app_binding.id)
    assert app_item["app_only"] is True
    assert app_item["app_notice"] == "请用 App 打开"


def test_app_binding_allows_app_only_and_blocks_mini(db):
    user, _, _, app_binding = _seed(db)
    from backend.app.api.app_router import app_session

    sess = app_session(user)
    # mini path blocks
    with pytest.raises(Exception) as exc:
        mini_service._binding(db, app_binding.id)
    assert "App" in str(exc.value)

    allowed = mini_service._binding(db, app_binding.id, allow_app_only=True)
    assert allowed.id == app_binding.id

    # list_album_images with client=app and ad disabled should auto-unlock direct
    result = mini_service.list_album_images(
        db,
        sess,
        app_binding.id,
        page=1,
        page_size=5,
        client="app",
    )
    assert result["binding_id"] == app_binding.id


def test_app_unlock_creates_same_day_record(db):
    from backend.app.api.app_router import app_session
    from backend.app.services.wechat.mini import _session_subject, _today_unlock

    user, _, public_binding, _ = _seed(db)
    sess = app_session(user)
    subject = _session_subject(sess)
    # force no direct access
    public_binding.ad_enabled = True
    public_binding.ad_exempt_group_ids = []
    db.commit()

    # without unlock, images should fail
    with pytest.raises(Exception):
        mini_service.list_album_images(db, sess, public_binding.id, client="app")

    # create unlock like API
    from backend.app.services.wechat import album_links as link_service
    from backend.app.models import WechatMiniUnlock

    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            binding_id=public_binding.id,
            day_key=link_service.day_key(),
            ad_unit_id="app",
        )
    )
    db.commit()
    unlock = _today_unlock(db, subject, public_binding.id)
    assert unlock is not None
    assert unlock.ad_unit_id == "app"


def test_apply_photo_api_modes():
    from backend.app.services.wechat.sources import apply_photo_api, rewrite_items_photo_api

    raw = "https://us.zonerama.com/photos/101_2000x2000_0.jpg"
    assert apply_photo_api(raw) == raw
    assert apply_photo_api(raw, photo_api_base="", photo_api_mode="proxy") == raw

    proxied = apply_photo_api(
        raw,
        photo_api_base="https://zomphoto.wo58.cn/?url=",
        photo_api_mode="proxy",
    )
    assert proxied.startswith("https://zomphoto.wo58.cn/?url=")
    assert "us.zonerama.com" in proxied

    album = apply_photo_api(
        raw,
        photo_api_base="https://zomphoto.wo58.cn/album?albumId=",
        photo_api_mode="album",
        album_id="12345",
    )
    assert album == (
        "https://zomphoto.wo58.cn/album?albumId=12345"
        "&img=/photos/101_2000x2000_0.jpg"
    )

    items = rewrite_items_photo_api(
        [{"url": raw, "thumb": raw, "raw_url": raw}],
        photo_api_base="https://zomphoto.wo58.cn/album?albumId=",
        photo_api_mode="album",
        album_id="abc",
    )
    assert items[0]["url"].startswith("https://zomphoto.wo58.cn/album?albumId=abc&img=")
    assert items[0]["raw_url"] == raw
    assert items[0]["photo_api_mode"] == "album"


def test_binding_photo_api_fields_roundtrip(db):
    from backend.app.api.wechat.album_router import BindingPayload, BindingUpdatePayload, create_binding, update_binding

    user, account, public_binding, _ = _seed(db)
    payload = BindingPayload(
        account_id=account.id,
        album_id="b" * 24,
        album_name="接口相册",
        photo_api_base="https://zomphoto.wo58.cn/album?albumId=",
        photo_api_mode="album",
        enabled=True,
    )
    created = create_binding(payload, current_user=user, db=db)
    assert created["photo_api_mode"] == "album"
    assert created["photo_api_base"].endswith("albumId=")

    updated = update_binding(
        created["id"],
        BindingUpdatePayload(photo_api_mode="proxy", photo_api_base="https://zomphoto.wo58.cn/?url="),
        current_user=user,
        db=db,
    )
    assert updated["photo_api_mode"] == "proxy"
    assert updated["photo_api_base"].endswith("?url=")
