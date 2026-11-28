from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.api.app_router import router as app_router
from backend.app.api.wechat import mini_router
from backend.app.core.database import Base, get_db
from backend.app.models import WechatAppLoginChallenge, WechatMiniUser
from backend.app.services.wechat import album_links, app_login, mini_qr


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("WECHAT_MINI_APPID", "wx-mini-test")
    monkeypatch.setenv("WECHAT_MINI_SECRET", "mini-secret")
    engine = create_engine(f"sqlite:///{tmp_path / 'app_login.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def client(db):
    app = FastAPI()
    app.include_router(app_router, prefix="/api")
    app.include_router(mini_router.router, prefix="/api")

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def user_with_unionid(db):
    user = WechatMiniUser(
        uid="GZTEST01",
        mini_openid_hash=album_links.hmac_hex("openid-1", "mini_openid"),
        unionid_hash=album_links.hmac_hex("unionid-1", "unionid"),
        nickname="tester",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def wx(monkeypatch):
    monkeypatch.setattr(mini_qr, "brand_code", lambda scene="", page="", width=430: b"\x89PNG\r\n\x1a\nfake")


def test_qrcode_start_returns_challenge(client, wx):
    resp = client.post("/api/app/login/qrcode/start")
    assert resp.status_code == 200
    body = resp.json()
    assert body["challenge"]
    assert body["public_id"]
    assert body["scene"].startswith("alogin:")
    assert body["qr_png_base64"]


def test_qrcode_confirm_and_complete(client, db, user_with_unionid, wx):
    start = client.post("/api/app/login/qrcode/start").json()
    scene = start["scene"]

    confirm = client.post(
        "/api/wechat/mini/login-qrcode/confirm",
        json={"scene": scene},
        headers={"X-Mini-Token": "ignored"},
    )
    # no real mini session → 401
    assert confirm.status_code == 401

    # direct service confirm
    result = app_login.confirm_qrcode(db, scene=scene, user=user_with_unionid)
    assert result["ok"] is True

    status = client.get("/api/app/login/qrcode/status", params={"challenge": start["challenge"]})
    assert status.status_code == 200
    assert status.json()["status"] == "confirmed"

    done = client.post("/api/app/login/qrcode/complete", json={"challenge": start["challenge"]})
    assert done.status_code == 200
    body = done.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["user"]["id"] == user_with_unionid.id

    again = client.post("/api/app/login/qrcode/complete", json={"challenge": start["challenge"]})
    assert again.status_code == 401


def test_qrcode_complete_before_confirm_fails(client, wx):
    start = client.post("/api/app/login/qrcode/start").json()
    done = client.post("/api/app/login/qrcode/complete", json={"challenge": start["challenge"]})
    assert done.status_code == 400


def test_confirm_requires_unionid(db, wx):
    user = WechatMiniUser(
        uid="GZNOUNI",
        mini_openid_hash=album_links.hmac_hex("openid-nouni", "mini_openid"),
        unionid_hash="",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    start = app_login.start_qrcode(db)
    result = app_login.confirm_qrcode(db, scene=start["scene"], user=user)
    assert result["ok"] is False
    assert result["reason"] == "no_unionid"


def test_oa_six_digit_match_and_auto_complete(client, db, user_with_unionid):
    start = client.post("/api/app/login/oa/start").json()
    code = start["code"]
    assert code and len(code) == 6 and code.isdigit()
    assert start["hint"].find(code) >= 0

    # non-login text / non-matching 6-digit → None (do not hijack album codes)
    assert app_login.handle_oa_keyword(db, content="相册", unionid="u", openid="o") is None
    wrong = "000000" if code != "000000" else "111111"
    assert app_login.handle_oa_keyword(db, content=wrong, unionid="u", openid="o") is None

    reply = app_login.handle_oa_keyword(
        db,
        content=code,
        unionid="unionid-1",
        openid="openid-1",
    )
    assert reply and "确认" in reply

    status = client.get("/api/app/login/oa/status", params={"challenge": start["challenge"]})
    assert status.status_code == 200
    assert status.json()["status"] == "confirmed"

    done = client.post("/api/app/login/oa/complete", json={"challenge": start["challenge"]})
    assert done.status_code == 200
    assert done.json()["user"]["id"] == user_with_unionid.id

    used = client.post("/api/app/login/oa/complete", json={"challenge": start["challenge"]})
    assert used.status_code == 401


def test_oa_without_unionid_guides_mini_login(db):
    start = app_login.start_oa(db)
    reply = app_login.handle_oa_keyword(db, content=start["code"], unionid="", openid="ox")
    assert reply
    assert "小程序" in reply
    status = app_login.oa_status(db, start["challenge"])
    assert status["status"] == "pending"


def test_oa_creates_user_with_unionid_no_qq(db):
    start = app_login.start_oa(db)
    reply = app_login.handle_oa_keyword(
        db,
        content=start["code"],
        unionid="unionid-new-abc",
        openid="openid-new",
    )
    assert reply and "确认" in reply
    user = db.scalar(select(WechatMiniUser).where(WechatMiniUser.unionid_hash == album_links.hmac_hex("unionid-new-abc", "unionid")))
    assert user is not None
    assert not user.qq
    assert user.password_hash in ("", None)


def test_oa_complete_before_confirm_fails(client, wx):
    start = client.post("/api/app/login/oa/start").json()
    done = client.post("/api/app/login/oa/complete", json={"challenge": start["challenge"]})
    assert done.status_code == 400


def test_password_login_still_works_alias(client, db, user_with_unionid):
    # no password set → 401 not 422
    resp = client.post("/api/app/login", json={"qq": "2314429716", "password": "123456"})
    assert resp.status_code in (200, 401)
    assert resp.status_code != 422
