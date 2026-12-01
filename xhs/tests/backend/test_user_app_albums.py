from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.core.security import create_access_token, hash_password
from backend.app.models import User, WechatAccount, WechatAlbumBinding, WechatMiniUser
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


def _seed_mini(db, qq="10001", password="secret12"):
    mini = WechatMiniUser(
        uid="GZ00001",
        mini_openid_hash="oh" + "x" * 30,
        unionid_hash="uh" + "y" * 30,
        nickname="测试用户",
        qq=qq or None,
        password_hash=hash_password(password) if password else "",
    )
    db.add(mini)
    db.commit()
    db.refresh(mini)
    return mini


def test_app_session_subject_and_list_includes_app_only(db):
    _, _, public_binding, app_binding = _seed(db)
    mini = _seed_mini(db)
    from backend.app.api.app_router import gallery_session

    sess = gallery_session(mini)
    assert sess["sub"] == "app"
    assert sess["sh"] == mini.unionid_hash
    assert sess["uid"] == mini.id

    items = mini_service.list_albums(db, sess, client="app")
    ids = {item["id"] for item in items}
    assert public_binding.id in ids
    assert app_binding.id in ids
    app_item = next(item for item in items if item["id"] == app_binding.id)
    assert app_item["app_only"] is True
    assert app_item["app_notice"] == "请用 App 打开"


def test_app_binding_allows_app_only_and_blocks_mini(db, monkeypatch):
    from backend.app.services.wechat import sources

    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {
            "total": 0,
            "page": 1,
            "page_size": 5,
            "items": [],
            "stats": None,
        },
    )
    _, _, _, app_binding = _seed(db)
    mini = _seed_mini(db)
    from backend.app.api.app_router import gallery_session

    sess = gallery_session(mini)
    with pytest.raises(Exception) as exc:
        mini_service._binding(db, app_binding.id)
    assert "App" in str(exc.value)

    allowed = mini_service._binding(db, app_binding.id, allow_app_only=True)
    assert allowed.id == app_binding.id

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
    from backend.app.api.app_router import gallery_session
    from backend.app.services.wechat.mini import _session_subject, _today_unlock

    _, _, public_binding, _ = _seed(db)
    mini = _seed_mini(db)
    sess = gallery_session(mini)
    subject = _session_subject(sess)
    public_binding.ad_enabled = True
    public_binding.ad_exempt_group_ids = []
    db.commit()

    with pytest.raises(Exception):
        mini_service.list_album_images(db, sess, public_binding.id, client="app")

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


def test_gallery_login_qq_password(db):
    from backend.app.api.app_router import login, gallery_session
    from backend.app.api.app_router import AppLoginPayload

    _seed_mini(db, qq="20002", password="pass123")
    with pytest.raises(Exception):
        login(AppLoginPayload(qq="20002", password="bad-pass"), db=db)

    resp = login(AppLoginPayload(qq="20002", password="pass123"), db=db)
    assert resp["user"]["username"] == "20002"
    assert resp["user"]["qq"] == "20002"
    assert resp["access_token"]
    assert resp["refresh_token"]

    from backend.app.core.deps import get_current_gallery_user
    from backend.app.core.security import decode_token

    payload = decode_token(resp["access_token"])
    assert payload["kind"] == "gallery"
    assert payload["token_type"] == "access"


def test_update_profile_sets_qq_and_password(db):
    mini = _seed_mini(db, qq="", password="")
    session = {
        "uid": mini.id,
        "moh": mini.mini_openid_hash,
        "uh": mini.unionid_hash,
        "sh": mini.unionid_hash,
    }
    result = mini_service.update_profile(
        db,
        session,
        qq="30003",
        password="secret99",
    )
    assert result["qq"] == "30003"
    assert result["has_password"] is True

    from backend.app.api.app_router import AppLoginPayload, login

    resp = login(AppLoginPayload(qq="30003", password="secret99"), db=db)
    assert resp["user"]["id"] == mini.id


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


def test_app_unlock_qr_requires_mini_ad(db):
    from fastapi import HTTPException

    from backend.app.api import app_router
    from backend.app.api.app_router import gallery_session
    from backend.app.models import WechatMiniUnlock
    from backend.app.services.wechat import album_links as link_service
    from backend.app.services.wechat.mini import _session_subject

    _, _, public_binding, _ = _seed(db)
    mini = _seed_mini(db)
    public_binding.ad_enabled = True
    public_binding.ad_exempt_group_ids = []
    db.commit()

    resp = app_router.unlock_qr(public_binding.id, current_user=mini, db=db)
    assert resp["direct"] is False
    assert resp["qr_path"].startswith("/api/wechat/mini/brandcode?")
    assert resp["scene"].startswith(f"{public_binding.id}.")
    assert resp["scene"].endswith(link_service.day_key().replace("-", ""))

    with pytest.raises(HTTPException) as exc:
        app_router.unlock_album(public_binding.id, current_user=mini, db=db)
    assert exc.value.status_code == 409

    subject = _session_subject(gallery_session(mini))
    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            binding_id=public_binding.id,
            day_key=link_service.day_key(),
            ad_unit_id="wx-test",
        )
    )
    db.commit()

    resp2 = app_router.unlock_qr(public_binding.id, current_user=mini, db=db)
    assert resp2["unlocked"] is True
    assert resp2["qr_path"] == ""
    assert app_router.unlock_album(public_binding.id, current_user=mini, db=db)["already"] is True


def test_app_unlock_qr_direct_when_ad_disabled(db):
    from backend.app.api import app_router

    _, _, public_binding, _ = _seed(db)
    mini = _seed_mini(db)
    public_binding.ad_enabled = False
    db.commit()

    resp = app_router.unlock_qr(public_binding.id, current_user=mini, db=db)
    assert resp["direct"] is True
    assert resp["qr_path"] == ""
    assert app_router.unlock_album(public_binding.id, current_user=mini, db=db)["already"] is True
