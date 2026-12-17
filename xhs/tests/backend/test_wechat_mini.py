from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.api.wechat import mini_router
from backend.app.core.database import Base, get_db
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniAdFailCode,
    WechatMiniUnlock,
    WechatMiniUpload,
    WechatMiniUser,
)
from backend.app.services.wechat import album_links, mini
from backend.app.services.wechat.errors import WechatError


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("WECHAT_MINI_APPID", "wx-mini-test")
    monkeypatch.setenv("WECHAT_MINI_SECRET", "mini-secret")
    monkeypatch.setenv("WECHAT_MINI_ENABLED", "1")
    engine = create_engine(f"sqlite:///{tmp_path / 'mini.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def client(db):
    app = FastAPI()
    app.include_router(mini_router.router, prefix="/api")

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def account(db):
    row = WechatAccount(
        user_id=1,
        name="爱特控",
        app_id="wx-service",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def binding(db, account):
    row = WechatAlbumBinding(
        account_id=account.id,
        album_id="670f0b6f0f0f0f0f0f0f0f0f",
        album_name="测试相册",
        keyword="相册",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def wx(monkeypatch):
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-openid-1", "unionid": "union-1", "session_key": ""},
    )


def _login(db):
    return mini.login(db, "code-1", ip="1.2.3.4", user_agent="MicroMessenger")


def _unlock(db, session, binding_id):
    nonce = mini.create_nonce(db, session, binding_id)["nonce"]
    mini.mark_ad_click(db, session, binding_id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    return mini.unlock(db, session, binding_id, nonce)


def test_login_creates_one_user_and_lists_albums(db, binding, wx):
    first = _login(db)
    assert first["token"]
    assert first["unionid_bound"] is False
    assert [item["id"] for item in first["albums"]] == [binding.id]
    assert first["albums"][0]["unlocked"] is False

    second = _login(db)
    assert second["token"]
    total = db.scalar(select(func.count()).select_from(WechatMiniUser))
    assert total == 1
    assert first["account_ids"] == []


def test_access_requires_unlock(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    with pytest.raises(WechatError):
        mini.access(db, session, binding.id)


def test_unlock_requires_ad_click(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    with pytest.raises(WechatError):
        mini.unlock(db, session, binding.id, nonce)
    clicked = mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    assert clicked["ok"] is True
    result = mini.unlock(db, session, binding.id, nonce)
    assert result["already"] is False


def test_unlock_flow_and_nonce_idempotent(db, binding, wx):
    from backend.app.services.wechat import mini_ads

    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    result = mini.unlock(db, session, binding.id, nonce)
    assert result["already"] is False
    assert "/a/" in result["url"]
    assert "t=" in result["url"]
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 1

    # 响应丢失后客户端用同一 nonce 重试：返回已解锁结果，且不重复消耗广告额度
    replay = mini.unlock(db, session, binding.id, nonce)
    assert replay["already"] is True
    assert "/a/" in replay["url"]
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 1
    uid = int(session.get("uid") or 0)
    assert mini_ads.ad_view_state(db, uid)["ad_views_used"] == 1

    again = _unlock(db, session, binding.id)
    assert again["already"] is True
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 1


def test_ad_fail_code_after_watched_ad_request_failure(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")

    # 模拟看完广告后 /unlock 请求因 502/超时未到达后端，客户端改申请解锁码
    issued = mini.issue_ad_fail_code(
        db, session, binding.id, nonce, error="服务暂时不可用，请稍后重试"
    )
    assert issued["already"] is False
    assert issued["code"].startswith("U") and len(issued["code"]) == 7
    assert issued["expires_in"] >= 60
    row = db.scalar(select(WechatMiniAdFailCode))
    assert row is not None and row.status == "issued"
    assert row.binding_id == binding.id

    # nonce 已被失败码占用，原 /unlock 不能用它白拿一次解锁
    with pytest.raises(WechatError):
        mini.unlock(db, session, binding.id, nonce)
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 0


def test_ad_fail_code_after_unlock_success_returns_already(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    mini.unlock(db, session, binding.id, nonce)

    # /unlock 已成功但响应丢失：再申请失败码时应返回 already，而不是重复发码
    result = mini.issue_ad_fail_code(db, session, binding.id, nonce, error="request:fail timeout")
    assert result["already"] is True
    assert db.scalar(select(func.count()).select_from(WechatMiniAdFailCode)) == 0


def test_unlock_daily_limit(db, account, binding, wx, monkeypatch):
    monkeypatch.setenv("WECHAT_MINI_DAILY_LIMIT", "1")
    other = WechatAlbumBinding(
        account_id=account.id,
        album_id="671111111111111111111111",
        album_name="第二个相册",
        keyword="相册2",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
    )
    db.add(other)
    db.commit()
    db.refresh(other)

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    with pytest.raises(WechatError) as exc:
        _unlock(db, session, other.id)
    assert exc.value.code == 45009


def test_daily_ad_view_limit(db, account, binding, wx, monkeypatch):
    monkeypatch.setenv("WECHAT_MINI_DAILY_AD_VIEWS", "2")
    from backend.app.services.wechat import mini_ads, mini_growth

    others = []
    for index in range(2):
        row = WechatAlbumBinding(
            account_id=account.id,
            album_id=f"67{'2' * 23}"[:24] if index == 0 else f"67{'3' * 23}"[:24],
            album_name=f"广告限额相册{index}",
            keyword="相册",
            link_mode="per_user_daily",
            date_mode="before_today_keep",
        )
        db.add(row)
        others.append(row)
    db.commit()
    for row in others:
        db.refresh(row)

    session = mini.read_session(_login(db)["token"])
    uid = int(session.get("uid") or 0)
    assert mini_ads.ad_view_state(db, uid)["ad_reached"] is False

    _unlock(db, session, binding.id)
    _unlock(db, session, others[0].id)
    state = mini_ads.ad_view_state(db, uid)
    assert state["ad_views_used"] == 2
    assert state["ad_views_remaining"] == 0
    assert state["ad_reached"] is True

    payload = mini.create_nonce(db, session, others[1].id)
    assert payload["quota"]["ad_reached"] is True
    assert payload["album_keyword"] == "相册"

    nonce = payload["nonce"]
    mini.mark_ad_click(db, session, others[1].id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    with pytest.raises(WechatError) as exc:
        mini.unlock(db, session, others[1].id, nonce)
    assert exc.value.code == 45009
    assert db.scalar(select(func.count()).select_from(WechatMiniUnlock)) == 2

    growth_state = mini_growth.point_state(db, uid)
    assert growth_state["ad_reached"] is True
    assert growth_state["ad_view_limit"] == 2
    checked = mini_growth.checkin(db, uid, double=True)
    assert checked["doubled"] is False


def test_album_seconds_participate_completes(db, wx):
    from backend.app.models import WechatMiniTaskProgress
    from backend.app.services.wechat import mini_growth

    session = mini.read_session(_login(db)["token"])
    uid = int(session.get("uid") or 0)

    # 参与：当天首次进入相册立即记入基数秒数
    state = mini_growth.report_task(db, uid, "album_seconds", {"participate": True})
    row = db.scalar(
        select(WechatMiniTaskProgress).where(
            WechatMiniTaskProgress.user_id == uid,
            WechatMiniTaskProgress.task_id == "album_seconds",
        )
    )
    assert row is not None
    assert row.progress == mini_growth.ALBUM_PARTICIPATE_SECONDS
    assert row.claimed is False

    # 重复参与不重复记基数
    mini_growth.report_task(db, uid, "album_seconds", {"participate": True})
    db.refresh(row)
    assert row.progress == mini_growth.ALBUM_PARTICIPATE_SECONDS

    # 停留心跳按增量累计
    mini_growth.report_task(db, uid, "album_seconds", {"value": 20})
    db.refresh(row)
    assert row.progress == mini_growth.ALBUM_PARTICIPATE_SECONDS + 20

    # 累计达到目标自动完成并发放积分
    state = mini_growth.report_task(db, uid, "album_seconds", {"value": 35})
    db.refresh(row)
    assert row.progress == 60
    assert row.claimed is True
    task = next(item for item in state["tasks"] if item["id"] == "album_seconds")
    assert task["done"] is True
    assert task["progress"] == task["limit"]
    assert state["balance"] > 0


def test_unionid_binding_filters_albums(db, account, binding, wx):
    other_account = WechatAccount(
        user_id=1,
        name="特控",
        app_id="wx-sub",
        app_secret_enc="x",
        account_type="subscription",
    )
    db.add(other_account)
    db.commit()
    db.refresh(other_account)
    db.add(
        WechatAlbumBinding(
            account_id=other_account.id,
            album_id="672222222222222222222222",
            album_name="订阅号相册",
            keyword="相册",
            link_mode="per_user_daily",
            date_mode="before_today_keep",
        )
    )
    db.commit()

    mini.record_unionid(db, account.id, "union-1", "oa-openid-1")
    logged = _login(db)
    assert logged["unionid_bound"] is True
    assert logged["account_ids"] == [account.id]
    assert [item["id"] for item in logged["albums"]] == [binding.id]


def test_read_session_rejects_tampered_token(wx):
    assert mini.read_session("abc.def") is None
    assert mini.read_session("") is None


def test_album_images_require_unlock(db, binding, wx, monkeypatch):
    from backend.app.services.wechat import sources

    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {
            "total": 1,
            "page": 1,
            "page_size": 40,
            "items": [{"id": "img-1", "url": "https://example.com/a.jpg", "thumb": ""}],
        },
    )
    session = mini.read_session(_login(db)["token"])
    with pytest.raises(WechatError):
        mini.list_album_images(db, session, binding.id)
    _unlock(db, session, binding.id)
    data = mini.list_album_images(db, session, binding.id)
    assert data["album_name"] == "测试相册"
    assert data["items"][0]["id"] == "img-1"


@pytest.mark.parametrize("mode", ["miniapp", "browser"])
def test_access_returns_configured_open_mode(db, binding, wx, mode):
    binding.unlock_open_mode = mode
    db.commit()
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    result = mini.access(db, session, binding.id)

    assert result["open_mode"] == mode
    assert "t=" in result["url"]


def test_home_url_cached_and_failure_backoff(db, monkeypatch):
    mini._HOME_URL_CACHE.clear()
    mini._HOME_URL_FAIL_UNTIL.clear()
    calls: list[dict] = []

    def fake_request(method, path, json_body=None, account=None):
        calls.append(json_body or {})
        return {"url_link": "https://wxaurl.cn/home"}

    monkeypatch.setattr(mini.mini_client, "request", fake_request)
    assert mini.home_url(db) == "https://wxaurl.cn/home"
    assert mini.home_url(db) == "https://wxaurl.cn/home"
    assert len(calls) == 1
    assert calls[0]["path"] == "pages/index/index"

    mini._HOME_URL_CACHE.clear()

    def boom(*args, **kwargs):
        raise RuntimeError("wechat down")

    monkeypatch.setattr(mini.mini_client, "request", boom)
    assert mini.home_url(db) == ""
    assert mini.home_url(db) == ""
    mini._HOME_URL_CACHE.clear()
    mini._HOME_URL_FAIL_UNTIL.clear()


def test_upload_album_image_requires_unlock(db, binding, wx):
    session = mini.read_session(_login(db)["token"])

    with pytest.raises(WechatError) as exc:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="a.jpg",
            content=b"image",
            content_type="image/jpeg",
        )

    assert exc.value.code == -1
    assert "解锁" in exc.value.message


def test_upload_album_image_forwards_to_stb_as_review(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    calls: list[dict] = []

    def fake_upload(album_id, **kwargs):
        calls.append({"album_id": album_id, **kwargs})
        return {"id": "stb-image-1", "status": "pending"}

    monkeypatch.setattr("backend.app.api.stb_admin.upload_album_image", fake_upload)

    result = mini.upload_album_image(
        db,
        session,
        binding.id,
        filename="photo.jpg",
        content=b"image-bytes",
        content_type="image/jpeg",
        client_ip="1.2.3.4",
    )

    assert result == {
        "ok": True,
        "binding_id": binding.id,
        "image_id": "stb-image-1",
        "status": "pending",
        "review": True,
        "url": "",
        "thumb": "",
        "r2_url": "",
    }
    assert calls[0]["album_id"] == binding.album_id
    assert calls[0]["filename"] == "photo.jpg"
    assert calls[0]["content"] == b"image-bytes"
    assert calls[0]["content_type"] == "image/jpeg"
    assert calls[0]["email"] == (
        f"mini-{binding.id}-{int(session.get('uid') or 0)}@wechat.local"
    )
    assert calls[0]["client_ip"] == "1.2.3.4"


def test_upload_album_image_returns_public_urls(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    def fake_upload(album_id, **kwargs):
        return {
            "id": "stb-image-2",
            "status": "pending",
            "url": "/i/xxx",
            "thumb": "/t/xxx",
            "r2Url": "https://stbfile.wo58.cn/xxx.jpg",
        }

    monkeypatch.setattr("backend.app.api.stb_admin.upload_album_image", fake_upload)

    result = mini.upload_album_image(
        db,
        session,
        binding.id,
        filename="photo.jpg",
        content=b"image-bytes",
        content_type="image/jpeg",
    )

    assert result["url"] == "/i/xxx"
    assert result["thumb"] == "/t/xxx"
    assert result["r2_url"] == "https://stbfile.wo58.cn/xxx.jpg"


def test_upload_album_image_rejects_bad_type_and_oversize(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    with pytest.raises(WechatError) as bad_type:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="photo.pdf",
            content=b"pdf",
            content_type="application/pdf",
        )
    assert "图片" in bad_type.value.message

    monkeypatch.setattr(mini, "UPLOAD_MAX_BYTES", 4)
    with pytest.raises(WechatError) as too_big:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="photo.jpg",
            content=b"12345",
            content_type="image/jpeg",
        )
    assert "20MB" in too_big.value.message


def test_upload_album_image_rejects_invisible_binding(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    monkeypatch.setattr(mini, "_visible_bindings", lambda db, session: [])

    with pytest.raises(WechatError) as exc:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="a.jpg",
            content=b"image",
            content_type="image/jpeg",
        )

    assert "无权" in exc.value.message


def test_upload_album_image_sniffs_octet_stream_image(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    calls: list[dict] = []

    def fake_upload(album_id, **kwargs):
        calls.append({"album_id": album_id, **kwargs})
        return {"id": "stb-image-2", "status": "approved"}

    monkeypatch.setattr("backend.app.api.stb_admin.upload_album_image", fake_upload)
    png = b"\x89PNG\r\n\x1a\n" + b"payload"

    result = mini.upload_album_image(
        db,
        session,
        binding.id,
        filename="photo.png",
        content=png,
        content_type="application/octet-stream",
    )

    assert calls[0]["content_type"] == "image/png"
    assert result["status"] == "approved"
    assert result["review"] is False


def test_upload_album_image_rejects_unknown_binary(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    with pytest.raises(WechatError) as exc:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="photo.jpg",
            content=b"not-an-image",
            content_type="application/octet-stream",
        )

    assert "图片" in exc.value.message


def test_upload_album_image_hides_stb_upstream_error(db, binding, wx, monkeypatch):
    from fastapi import HTTPException

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    def fake_upload(album_id, **kwargs):
        raise HTTPException(status_code=502, detail="STB 服务不可达: http://10.0.0.1:25519")

    monkeypatch.setattr("backend.app.api.stb_admin.upload_album_image", fake_upload)

    with pytest.raises(WechatError) as exc:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="photo.jpg",
            content=b"image",
            content_type="image/jpeg",
        )

    assert "相册服务暂不可用" in exc.value.message
    assert "10.0.0.1" not in exc.value.message


def test_upload_album_image_adds_missing_extension(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    calls: list[dict] = []

    def fake_upload(album_id, **kwargs):
        calls.append({"album_id": album_id, **kwargs})
        return {"id": "stb-image-3", "status": "approved"}

    monkeypatch.setattr("backend.app.api.stb_admin.upload_album_image", fake_upload)

    mini.upload_album_image(
        db,
        session,
        binding.id,
        filename="tmp_image",
        content=b"\x89PNG\r\n\x1a\n" + b"payload",
        content_type="",
    )

    assert calls[0]["filename"] == "tmp_image.png"
    assert calls[0]["content_type"] == "image/png"


def test_upload_endpoint_requires_mini_token(client, binding):
    response = client.post(
        f"/api/wechat/mini/albums/{binding.id}/upload",
        files={"file": ("photo.jpg", b"\xff\xd8\xffpayload", "image/jpeg")},
    )

    assert response.status_code == 401


def test_upload_endpoint_rejects_invalid_mini_token(client, binding):
    response = client.post(
        f"/api/wechat/mini/albums/{binding.id}/upload",
        headers={"X-Mini-Token": "invalid"},
        files={"file": ("photo.jpg", b"\xff\xd8\xffpayload", "image/jpeg")},
    )

    assert response.status_code == 401


def test_upload_album_image_rejects_empty_file(db, binding, wx):
    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)

    with pytest.raises(WechatError) as exc:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="photo.jpg",
            content=b"",
            content_type="image/jpeg",
        )

    assert "为空" in exc.value.message


def test_upload_album_image_rejects_disabled_binding(db, binding, wx):
    binding.enabled = False
    db.commit()
    session = mini.read_session(_login(db)["token"])

    with pytest.raises(WechatError) as exc:
        mini.upload_album_image(
            db,
            session,
            binding.id,
            filename="photo.jpg",
            content=b"\xff\xd8\xffpayload",
            content_type="image/jpeg",
        )

    assert "停用" in exc.value.message


def _review_template(db):
    from backend.app.models import WechatSubscribeTemplate

    db.add(
        WechatSubscribeTemplate(
            channel="mini",
            account_id=0,
            template_id="tmpl-review",
            title="审核结果通知",
            content="相册：{{thing1.DATA}}\n结果：{{phrase2.DATA}}\n说明：{{thing3.DATA}}",
            fields=["thing1", "phrase2", "thing3"],
            enabled=True,
        )
    )
    db.commit()


def _review_subscriber(db, user, *, consented=True):
    from backend.app.models import WechatSubscribeConsent, WechatSubscriber

    row = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == user.mini_openid_hash,
        )
    )
    if row is None:
        row = WechatSubscriber(
            channel="mini",
            account_id=0,
            openid="mini-openid-1",
            openid_hash=user.mini_openid_hash,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    if consented:
        db.add(
            WechatSubscribeConsent(
                channel="mini",
                account_id=0,
                subscriber_id=row.id,
                template_id="tmpl-review",
                status="accept",
                quota=1,
            )
        )
        db.commit()
    return row


def test_review_callback_sends_result_notification(db, binding, wx, monkeypatch):
    from backend.app.models import WechatMiniUser, WechatNotification, WechatSubscribeConsent
    from backend.app.services.wechat import notifications

    _login(db)
    user = db.scalar(select(WechatMiniUser))
    _review_template(db)
    _review_subscriber(db, user)

    sent: list[dict] = []

    def fake_send(db_, *, channel, account, template_id, openid, data, page):
        sent.append({"openid": openid, "data": data, "page": page})
        return "msg-1"

    monkeypatch.setattr(notifications, "_send_one", fake_send)

    result = mini.review_callback(
        db,
        album_id=binding.album_id,
        image_id="stb-image-1",
        image_name="photo.jpg",
        status="approved",
        uploader_email=f"mini-{binding.id}-{user.id}@wechat.local",
    )

    assert result["ok"] is True
    assert result["sent"] is True
    assert sent and sent[0]["openid"] == "mini-openid-1"
    assert "photo.jpg" in sent[0]["data"]["thing1"]["value"]
    assert sent[0]["data"]["phrase2"]["value"] == "已通过"
    assert sent[0]["data"]["thing3"]["value"] == "审核通过，可在相册查看"
    assert sent[0]["page"].startswith(f"pages/album/album?bindingId={binding.id}")
    assert db.scalar(select(func.count()).select_from(WechatNotification)) == 1
    assert db.scalar(select(WechatSubscribeConsent.status)) == "consumed"


def test_review_callback_skips_legacy_and_missing_consent(db, binding, wx, monkeypatch):
    from backend.app.models import WechatMiniUser
    from backend.app.services.wechat import notifications

    _login(db)
    user = db.scalar(select(WechatMiniUser))
    _review_template(db)

    legacy = mini.review_callback(
        db,
        album_id=binding.album_id,
        status="approved",
        uploader_email=f"mini-{binding.id}@wechat.local",
    )
    assert legacy == {"ok": True, "sent": False, "reason": "legacy_upload"}

    _review_subscriber(db, user, consented=False)
    blocked = mini.review_callback(
        db,
        album_id=binding.album_id,
        status="rejected",
        reason="图片模糊",
        uploader_email=f"mini-{binding.id}-{user.id}@wechat.local",
    )
    assert blocked == {"ok": True, "sent": False, "reason": "not_consented"}


def test_review_callback_endpoint_requires_service_token(client, binding, wx, monkeypatch):
    monkeypatch.setenv("STB_SERVICE_TOKEN", "service-token")

    unauthorized = client.post("/api/wechat/mini/review-callback", json={"status": "approved"})
    assert unauthorized.status_code == 403

    ok = client.post(
        "/api/wechat/mini/review-callback",
        json={"status": "approved", "uploader_email": "legacy@wechat.local"},
        headers={"X-STB-Service-Token": "service-token"},
    )
    assert ok.status_code == 200
    assert ok.json()["reason"] == "legacy_upload"


def test_profile_update_syncs_subscriber(db, binding, wx):
    from backend.app.models import WechatSubscriber

    session = mini.read_session(_login(db)["token"])

    profile = mini.profile(db, session)
    assert profile["nickname"] == ""
    assert profile["avatar_url"] == ""
    assert profile["uid"]

    result = mini.update_profile(db, session, "  海风  ")
    assert result["nickname"] == "海风"
    assert result["avatar_url"] == ""
    assert result["uid"] == profile["uid"]
    assert mini.profile(db, session)["nickname"] == "海风"
    subscriber = db.scalar(
        select(WechatSubscriber).where(WechatSubscriber.channel == "mini")
    )
    assert subscriber.nickname == "海风"

    # 清空昵称后订阅者记录也要同步为空，避免后台继续展示旧昵称。
    cleared = mini.update_profile(db, session, "")
    assert cleared["nickname"] == ""
    assert mini.profile(db, session)["nickname"] == ""
    db.refresh(subscriber)
    assert subscriber.nickname == ""


def test_profile_falls_back_to_backend_nickname(db, binding, wx):
    from backend.app.models import (
        UnifiedUser,
        UnifiedUserAction,
        UnifiedUserLink,
        WechatSubscriber,
    )
    from backend.app.services.unified import links as identity

    session = mini.read_session(_login(db)["token"])
    user = db.scalar(select(WechatMiniUser))
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.openid_hash == user.mini_openid_hash,
        )
    )
    if subscriber is None:
        subscriber = WechatSubscriber(
            channel="mini",
            account_id=0,
            openid_hash=user.mini_openid_hash,
            nickname="公众号昵称",
        )
        db.add(subscriber)
    else:
        subscriber.nickname = "公众号昵称"
    db.commit()
    assert mini.profile(db, session)["nickname"] == "公众号昵称"

    unified = UnifiedUser(uid="u-remark", display_name="后台备注")
    db.add(unified)
    db.commit()
    db.add(UnifiedUserAction(actor_user_id=None, action="rename", source_uid="u-remark"))
    db.add(
        UnifiedUserLink(
            unified_id=unified.id,
            source=identity.SOURCE_MINI,
            external_id=identity.channel_external(
                identity.SOURCE_MINI, 0, user.mini_openid_hash
            ),
        )
    )
    db.commit()
    assert mini.profile(db, session)["nickname"] == "后台备注"

    mini.update_profile(db, session, "自定义昵称")
    assert mini.profile(db, session)["nickname"] == "自定义昵称"


def test_profile_avatar_uses_public_base_and_syncs_subscriber(db, binding, wx, monkeypatch):
    from backend.app.models import WechatSubscriber

    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://xhs.example")
    monkeypatch.setattr(
        "backend.app.services.wechat.mini_assets.save_image",
        lambda album_id, content: {"file_name": "avatar.jpg"},
    )
    session = mini.read_session(_login(db)["token"])

    result = mini.update_avatar(db, session, b"image-bytes")

    expected = "https://xhs.example/api/wechat/mini/assets/0/avatar.jpg"
    assert result == {"avatar_url": expected}
    assert mini.profile(db, session)["avatar_url"] == expected
    subscriber = db.scalar(
        select(WechatSubscriber).where(WechatSubscriber.channel == "mini")
    )
    assert subscriber.avatar == expected


def test_profile_nickname_truncated_to_limit(db, binding, wx):
    session = mini.read_session(_login(db)["token"])

    result = mini.update_profile(db, session, "长" * 40)

    assert result["nickname"] == "长" * mini.PROFILE_NICKNAME_MAX


def test_upload_records_progress_and_callback_updates(db, binding, wx, monkeypatch):
    from backend.app.models import WechatMiniUpload

    session = mini.read_session(_login(db)["token"])
    _unlock(db, session, binding.id)
    monkeypatch.setattr(
        "backend.app.api.stb_admin.upload_album_image",
        lambda album_id, **kwargs: {"id": "stb-image-9", "status": "pending"},
    )
    mini.upload_album_image(
        db,
        session,
        binding.id,
        filename="photo.jpg",
        content=b"image-bytes",
        content_type="image/jpeg",
    )

    progress = mini.my_uploads(db, session)
    assert progress["pending"] == 1
    assert progress["items"][0]["status"] == "pending"
    assert progress["items"][0]["album_id"] == binding.album_id

    uid = int(session.get("uid") or 0)
    mini.review_callback(
        db,
        album_id=binding.album_id,
        image_id="stb-image-9",
        status="approved",
        uploader_email=f"mini-{binding.id}-{uid}@wechat.local",
    )
    record = db.scalar(select(WechatMiniUpload))
    assert record.status == "approved"
    assert record.reviewed_at is not None
    assert mini.my_uploads(db, session)["pending"] == 0


def test_admin_guard_requires_explicit_reviewer(db, binding, wx):
    session = mini.read_session(_login(db)["token"])

    with pytest.raises(WechatError) as exc:
        mini.admin_guard(db, session)
    assert "审核权限" in exc.value.message

    user = db.get(WechatMiniUser, int(session.get("uid") or 0))
    user.is_reviewer = True
    db.commit()
    mini.admin_guard(db, session)


def test_admin_review_queue_filters_mini_uploads(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    reviewer = db.get(WechatMiniUser, int(session.get("uid") or 0))
    reviewer.is_reviewer = True
    db.commit()
    monkeypatch.setattr(
        "backend.app.api.stb_admin.tourist_uploads",
        lambda status, page, limit: {
            "total": 2,
            "images": [
                {
                    "_id": "img-a",
                    "name": "mini.jpg",
                    "thumb": "https://example.com/t.jpg",
                    "url": "https://example.com/a.jpg",
                    "status": "pending",
                    "uploaderEmail": "mini-1-1@wechat.local",
                    "album": {"_id": binding.album_id, "name": binding.album_name},
                },
                {
                    "_id": "img-b",
                    "name": "legacy.jpg",
                    "status": "pending",
                    "uploaderEmail": "someone@example.com",
                    "album": {"_id": binding.album_id, "name": binding.album_name},
                },
            ],
        },
    )

    queue = mini.admin_review_queue(db, session)
    assert [item["image_id"] for item in queue["items"]] == ["img-a"]
    assert queue["total"] == 2


def test_admin_cannot_review_own_upload(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    reviewer = db.get(WechatMiniUser, int(session.get("uid") or 0))
    reviewer.is_reviewer = True
    _unlock(db, session, binding.id)
    monkeypatch.setattr(
        "backend.app.api.stb_admin.upload_album_image",
        lambda album_id, **kwargs: {"id": "own-image", "status": "pending"},
    )
    mini.upload_album_image(
        db,
        session,
        binding.id,
        filename="own.jpg",
        content=b"image-bytes",
        content_type="image/jpeg",
    )
    monkeypatch.setattr(
        "backend.app.api.stb_admin.review_tourist_upload",
        lambda **kwargs: {"ok": True},
    )

    with pytest.raises(WechatError) as exc:
        mini.admin_review_upload(
            db,
            session,
            album_id=binding.album_id,
            image_id="own-image",
            action="approve",
        )
    assert "自己上传" in exc.value.message


def test_admin_delete_r2_upload_marks_rejected(db, binding, monkeypatch):
    monkeypatch.setattr(
        "backend.app.services.r2_direct.delete_object",
        lambda key: True,
    )
    record = WechatMiniUpload(
        subject_hash="subject-x",
        mini_user_id=0,
        binding_id=binding.id,
        album_id=str(binding.album_id),
        album_name=binding.album_name,
        image_id="r2-" + "a" * 32,
        filename="photo.jpg",
        thumb="https://example.com/photo.jpg",
        status="approved",
        content_hash="hash-x",
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    result = mini.admin_album_delete_image(
        db, dict(mini.APP_ADMIN_SESSION), binding.id, record.image_id
    )
    assert result["ok"] is True
    db.refresh(record)
    assert record.status == "rejected"
    assert record.reason == "管理员在相册中删除"
    assert record.reviewed_at is not None

    with pytest.raises(WechatError):
        mini.admin_album_delete_image(
            db, dict(mini.APP_ADMIN_SESSION), binding.id, "r2-" + "b" * 32
        )

    with pytest.raises(WechatError):
        mini.admin_album_delete_image(
            db, dict(mini.APP_ADMIN_SESSION), binding.id, "not-an-id"
        )


def _qr_only_binding(db, account):
    row = WechatAlbumBinding(
        account_id=account.id,
        album_id="672222222222222222222222",
        album_name="扫码相册",
        keyword="扫码",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
        access_mode="qr_only",
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_qr_only_binding_hidden_from_album_list(db, account, wx):
    binding = _qr_only_binding(db, account)
    assert binding.id
    albums = mini.login(db, "code-1", ip="1.2.3.4", user_agent="MicroMessenger")["albums"]
    assert albums == []


def test_binding_id_from_scene_formats():
    assert mini._binding_id_from_scene("2.20261127") == 2
    assert mini._binding_id_from_scene("12.20261127") == 12
    assert mini._binding_id_from_scene("2.abcdef0123456789") == 2
    assert mini._binding_id_from_scene("home_20261127") == 0
    assert mini._binding_id_from_scene("20261127") == 0
    assert mini._binding_id_from_scene("") == 0
    assert mini._binding_id_from_scene("link") == 0


def test_resolve_binding_id_from_dated_scene(db, binding):
    assert mini._resolve_binding_id(db, binding.id, "") == binding.id
    assert mini._resolve_binding_id(db, 0, f"{binding.id}.20261127") == binding.id
    assert mini._binding_id_from_scene("2.20261127") == 2


def test_old_package_album_images_resolves_binding_from_scene(db, binding, wx, monkeypatch):
    """旧包 bindingId=0 + dated scene 应能打开相册列表。"""
    from backend.app.services.wechat import sources

    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {"total": 0, "page": 1, "page_size": 5, "items": [], "stats": None},
    )
    binding.ad_enabled = False
    db.commit()
    session = mini.read_session(_login(db)["token"])
    scene = f"{binding.id}.20261127"
    data = mini.list_album_images(db, session, 0, scene=scene, page=1, page_size=5)
    assert data["binding_id"] == binding.id
    assert data["album_name"] == binding.album_name


def test_old_package_create_nonce_and_unlock_via_scene(db, binding, wx, monkeypatch):
    monkeypatch.setenv("WECHAT_MINI_REQUIRE_AD_CLICK", "0")
    session = mini.read_session(_login(db)["token"])
    scene = f"{binding.id}.20261127"
    payload = mini.create_nonce(db, session, 0, scene=scene)
    assert payload["binding_id"] == binding.id
    nonce = payload["nonce"]
    clicked = mini.mark_ad_click(db, session, 0, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    assert clicked["binding_id"] == binding.id
    result = mini.unlock(db, session, 0, nonce, scene=scene)
    assert result["binding_id"] == binding.id
    assert result["already"] is False


def test_old_package_access_resolves_from_recent_nonce(db, binding, wx, monkeypatch):
    monkeypatch.setenv("WECHAT_MINI_REQUIRE_AD_CLICK", "0")
    session = mini.read_session(_login(db)["token"])
    scene = f"{binding.id}.20261127"
    payload = mini.create_nonce(db, session, 0, scene=scene)
    mini.mark_ad_click(db, session, 0, payload["nonce"], ip="1.2.3.4", user_agent="MicroMessenger")
    mini.unlock(db, session, 0, payload["nonce"], scene=scene)
    # 旧包 access 不带 scene，仅 bindingId=0
    result = mini.access(db, session, 0)
    assert result["binding_id"] == binding.id


def test_old_package_channel_scene_falls_back_to_public_share(db, account, wx, monkeypatch):
    from backend.app.services.stb_intermediate import PUBLIC_ALBUM_NAME
    from backend.app.services.wechat import sources

    monkeypatch.setattr(
        sources,
        "list_stb_images",
        lambda **kwargs: {"total": 0, "page": 1, "page_size": 5, "items": [], "stats": None},
    )
    public = WechatAlbumBinding(
        account_id=account.id,
        album_id="67aaaaaaaaaaaaaaaaaaaaaaaa",
        album_name=PUBLIC_ALBUM_NAME,
        keyword="公共",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
        account_scope="all",
        enabled=True,
        ad_enabled=False,
    )
    db.add(public)
    db.commit()
    db.refresh(public)
    session = mini.read_session(_login(db)["token"])
    assert mini._resolve_binding_id(db, 0, "home_20261127") == public.id
    assert mini._resolve_binding_id(db, 0, "20261127") == public.id
    data = mini.list_album_images(db, session, 0, scene="home_20261127", page=1, page_size=5)
    assert data["binding_id"] == public.id


def test_qr_only_requires_qrcode_entry(db, account, wx):
    binding = _qr_only_binding(db, account)
    session = mini.read_session(_login(db)["token"])
    with pytest.raises(WechatError):
        mini.create_nonce(db, session, binding.id)
    with pytest.raises(WechatError):
        mini.create_nonce(db, session, binding.id, link_token="bogus", qrcode_id=9)

    link, token, _code = album_links.issue_link(
        db, binding, openid="mini-openid-1", qrcode_id=9, channel="wx-a"
    )
    assert link.qrcode_id == 9
    nonce = mini.create_nonce(db, session, binding.id, link_token=token, qrcode_id=9)["nonce"]
    mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    result = mini.unlock(db, session, binding.id, nonce, link_token=token, qrcode_id=9)
    assert result["already"] is False
    row = db.scalar(select(WechatMiniUnlock))
    assert row.qrcode_id == 9
    assert row.channel == "wx-a"

    assert mini.create_nonce(db, session, binding.id)["nonce"]


def test_app_only_binding_listed_with_notice_and_blocked_for_mini(db, monkeypatch):
    from backend.app.models import WechatAccount, WechatAlbumBinding
    from backend.app.services.wechat import mini

    account = WechatAccount(
        user_id=1,
        name="测试号",
        app_id="wx-app-only",
        app_secret_enc="x",
        account_type="service",
        enabled=True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="a" * 24,
        album_name="仅App相册",
        app_only=True,
        enabled=True,
        access_mode="any",
    )
    db.add(binding)
    db.commit()
    db.refresh(binding)

    items = mini.list_albums(db, {"uh": "", "sh": "s" * 64, "uid": 0})
    matched = [item for item in items if item["id"] == binding.id]
    assert matched, "app_only 相册应仍在列表中展示提示"
    assert matched[0]["app_only"] is True
    assert matched[0]["app_notice"] == "请用 App 打开"
    assert matched[0]["unlock_label"] == "请用 App 打开"

    try:
        mini._binding(db, binding.id)
    except Exception as exc:  # noqa: BLE001
        assert "App" in str(exc)
    else:
        raise AssertionError("小程序侧 _binding 应拒绝 app_only")

    allowed = mini._binding(db, binding.id, allow_app_only=True)
    assert allowed.id == binding.id

def test_official_ad_fail_code_without_unionid_uses_code_owner(db, binding, wx, monkeypatch):
    session = mini.read_session(_login(db)["token"])
    nonce = mini.create_nonce(db, session, binding.id)["nonce"]
    mini.mark_ad_click(db, session, binding.id, nonce, ip="1.2.3.4", user_agent="MicroMessenger")
    issued = mini.issue_ad_fail_code(db, session, binding.id, nonce, error="广告加载失败")
    code = issued["code"]

    from backend.app.services.wechat import album_reply

    monkeypatch.setattr(album_reply, "send_miniapp_card", lambda *args, **kwargs: False)
    account = db.get(WechatAccount, binding.account_id)
    # 公众号普通消息不带 UnionID（订阅号也无法回查 UnionID），仍应完成核销
    result = mini.handle_official_ad_fail_code(
        db,
        account,
        {"MsgType": "text", "Content": code, "FromUserName": "oa-openid-1"},
    )
    assert result is not None
    card_sent, text = result
    assert card_sent is False
    assert "已解锁" in text
    unlock_row = db.scalar(select(WechatMiniUnlock))
    assert unlock_row is not None
    assert unlock_row.ad_unit_id == "ad_fail_code"
    assert unlock_row.binding_id == binding.id
    fail_row = db.scalar(select(WechatMiniAdFailCode))
    assert fail_row.status == "consumed"
    assert fail_row.consumed_account_id == account.id

    again = mini.handle_official_ad_fail_code(
        db,
        account,
        {"MsgType": "text", "Content": code, "FromUserName": "oa-openid-1"},
    )
    assert again is not None
    assert "已使用" in again[1]
