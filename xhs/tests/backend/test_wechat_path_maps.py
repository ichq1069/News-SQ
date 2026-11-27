from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import (
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatPathMap,
    WechatQrcode,
)
from backend.app.services.wechat import path_maps as path_map_service
from backend.app.services.wechat.errors import WechatError


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    user = User(username="tester", password_hash="x", role="user")
    session.add(user)
    session.commit()
    account = WechatAccount(
        user_id=user.id,
        name="测试号",
        app_id="wx_test",
        app_secret_enc="x",
        account_type="mini",
        enabled=True,
    )
    session.add(account)
    session.commit()
    binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="alb1",
        album_name="公共分享",
        enabled=True,
        account_scope="all",
    )
    session.add(binding)
    session.commit()
    yield session, user, account, binding
    session.close()


def test_upsert_path_map_reuses_scene_key(db):
    session, user, account, binding = db
    first = path_map_service.upsert_path_map(
        session, account, user, path="/pages/album/album?bindingId=2", kind="album", binding_id=binding.id
    )
    second = path_map_service.upsert_path_map(
        session, account, user, path="/pages/album/album?bindingId=2", kind="album", binding_id=binding.id
    )
    assert first.id == second.id
    assert first.scene_key == second.scene_key
    assert first.scene_key.startswith("pm")
    assert path_map_service.is_path_map_scene(first.scene_key)


def test_upsert_rejects_album_without_binding(db):
    session, user, account, _ = db
    with pytest.raises(WechatError):
        path_map_service.upsert_path_map(session, account, user, path="/pages/album/album", kind="album")


def test_upsert_clears_binding_for_non_album(db):
    session, user, account, binding = db
    row = path_map_service.upsert_path_map(
        session, account, user, path="/pages/index/index", kind="index", binding_id=binding.id
    )
    assert row.binding_id is None


def test_resolve_scene(db):
    session, user, account, _ = db
    row = path_map_service.upsert_path_map(session, account, user, path="/pages/mine/mine", kind="custom")
    resolved = path_map_service.resolve_scene(session, row.scene_key)
    assert resolved is not None
    assert resolved.path == "/pages/mine/mine"
    assert path_map_service.resolve_scene(session, "pm_not_exists") is None
    assert path_map_service.is_path_map_scene(f"qrscene_{row.scene_key}")


def test_save_path_map_as_qrcode_writes_scene(db, monkeypatch):
    session, user, account, binding = db
    row = path_map_service.upsert_path_map(
        session, account, user, path="/pages/album/album?bindingId=1", kind="album", binding_id=binding.id
    )
    monkeypatch.setattr(path_map_service, "brand_code", lambda **kwargs: b"\x89PNG\r\n\x1a\nfake")
    qr = path_map_service.save_path_map_as_qrcode(session, account, user, row, name="路径码测试")
    session.refresh(row)
    assert row.qrcode_id == qr.id
    assert qr.scene_str == row.scene_key
    assert qr.binding_id == binding.id
    assert qr.action_type == "album"
    assert "brandcode" in (qr.qr_url or "")
    assert qr.ticket == ""

    again = path_map_service.save_path_map_as_qrcode(session, account, user, row, name="路径码测试2")
    session.refresh(row)
    assert again.id == qr.id
    assert row.qrcode_id == qr.id


def test_save_non_album_uses_page_action(db, monkeypatch):
    session, user, account, _ = db
    row = path_map_service.upsert_path_map(session, account, user, path="/pages/diy/diy?pageKey=home", kind="diy")
    monkeypatch.setattr(path_map_service, "brand_code", lambda **kwargs: b"png")
    qr = path_map_service.save_path_map_as_qrcode(session, account, user, row)
    assert qr.action_type == "page"
    assert qr.binding_id is None
    cfg = qr.action_config or {}
    assert cfg.get("code_type") == "miniprogram"
    assert cfg.get("path_map_id") == row.id


def test_create_path_map_with_qr_returns_base64(db, monkeypatch):
    session, user, account, _ = db
    monkeypatch.setattr(path_map_service, "brand_code", lambda **kwargs: b"png-bytes")
    data = path_map_service.create_path_map_with_qr(
        session, account, user, path="/pages/index/index", kind="index"
    )
    assert data["scene_key"].startswith("pm")
    assert data["image_base64"].startswith("data:image/png;base64,")
    assert data["path"] == "/pages/index/index"


def test_list_path_maps(db, monkeypatch):
    session, user, account, _ = db
    monkeypatch.setattr(path_map_service, "brand_code", lambda **kwargs: b"png")
    path_map_service.create_path_map_with_qr(session, account, user, path="/pages/index/index", kind="index")
    items = path_map_service.list_path_maps(session, account)
    assert len(items) == 1
    assert items[0]["path"] == "/pages/index/index"
