from __future__ import annotations

import hashlib

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import (
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniUnlock,
    WechatNotification,
    WechatQrcode,
    WechatSubscribeConsent,
    WechatSubscribeTemplate,
    WechatSubscriber,
)
from backend.app.services.wechat import album_entry, jsapi, mini, miniprogram_ci, notifications, qrcodes
from backend.app.services.wechat.errors import WechatError


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("WECHAT_MINI_APPID", "wx-mini-test")
    monkeypatch.setenv("WECHAT_MINI_SECRET", "mini-secret")
    engine = create_engine(f"sqlite:///{tmp_path / 'notify.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def user(db):
    row = User(username="tester", password_hash="x", role="admin")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def account(db, user):
    row = WechatAccount(
        user_id=user.id,
        name="爱特控",
        app_id="wx-service",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _template_payload():
    return {
        "data": [
            {
                "priTmplId": "tmpl-mini-1",
                "title": "相册更新提醒",
                "content": "相册：{{thing1.DATA}}\n时间：{{time2.DATA}}",
                "example": "相册：测试\n时间：2026-10-25",
                "type": "2",
            }
        ]
    }


def test_sync_templates_parses_fields(db, monkeypatch):
    monkeypatch.setattr(notifications.mini_client, "get", lambda path, params=None, **kwargs: _template_payload())
    items = notifications.sync_templates(db, "mini")
    assert len(items) == 1
    assert items[0]["template_id"] == "tmpl-mini-1"
    assert items[0]["fields"] == ["thing1", "time2"]
    assert notifications.mini_template_ids(db) == ["tmpl-mini-1"]


def test_jsapi_signature_is_stable():
    signed = jsapi.signature("ticket", "https://example.com/a?b=1", nonce="nonce", timestamp=123)
    expected = hashlib.sha1(
        b"jsapi_ticket=ticket&noncestr=nonce&timestamp=123&url=https://example.com/a?b=1"
    ).hexdigest()
    assert signed["signature"] == expected


def test_subscribe_page_contains_open_tag():
    body, status = album_entry.subscribe_page(
        state="signed-state",
        target="https://example.com/album",
        templates=[{"template_id": "tmpl-1", "title": "相册更新"}],
    )
    assert status == 200
    assert "wx-open-subscribe" in body
    assert "tmpl-1" in body
    assert "https://example.com/album" in body
    assert body.index('id="tip"') < body.index("var tip = document.getElementById('tip')")
    assert "微信授权初始化失败" in body


def test_guide_page_script_runs_after_button():
    body, status = album_entry.guide_page("https://example.com/album", in_wechat=True)
    assert status == 200
    assert body.index('id="copy"') < body.index("var btn = document.getElementById('copy')")


def test_normalize_data_wraps_and_truncates():
    result = notifications._normalize_data({"thing1": "长" * 30, "number2": "3"})
    assert result["thing1"]["value"] == "长" * 20
    assert result["number2"]["value"] == "3"
    with pytest.raises(WechatError):
        notifications._normalize_data({"number1": "abc"})
    with pytest.raises(WechatError):
        notifications._normalize_data({"thing1": ""})


def test_field_defs_use_content_labels():
    defs = notifications._field_defs(
        "相册名称：{{thing1.DATA}}\n更新时间：{{time2.DATA}}\n数量：{{number3.DATA}}"
    )
    assert [item["key"] for item in defs] == ["thing1", "time2", "number3"]
    assert [item["label"] for item in defs] == ["相册名称", "更新时间", "数量"]
    assert defs[0]["type"] == "thing"
    assert defs[0]["max_length"] == 20
    assert defs[1]["type"] == "time"
    assert defs[2]["type"] == "number"
    assert defs[2]["numeric"] is True
    assert notifications.field_label_map("相册名称：{{thing1.DATA}}") == {"thing1": "相册名称"}


def test_normalize_data_reports_chinese_label():
    with pytest.raises(WechatError) as blank:
        notifications._normalize_data({"thing1": ""}, {"thing1": "相册名称"})
    assert "相册名称" in str(blank.value)
    with pytest.raises(WechatError) as invalid:
        notifications._normalize_data({"number1": "abc"}, {"number1": "数量"})
    assert "数量" in str(invalid.value)


def test_primary_template_limit(db, monkeypatch):
    payload = {
        "data": [
            {
                "priTmplId": f"tmpl-{index}",
                "title": f"模板 {index}",
                "content": "字段：{{thing1.DATA}}",
                "type": "2",
            }
            for index in range(4)
        ]
    }
    monkeypatch.setattr(notifications.mini_client, "get", lambda path, params=None, **kwargs: payload)
    items = notifications.sync_templates(db, "mini")
    assert sum(1 for item in items if item["is_primary"]) == 3
    assert len(notifications.mini_template_ids(db)) == 3
    extra = next(item for item in items if not item["is_primary"])
    with pytest.raises(WechatError):
        notifications.set_template_primary(db, extra["id"], True)
    primary = next(item for item in items if item["is_primary"])
    notifications.set_template_primary(db, primary["id"], False)
    updated = notifications.set_template_primary(db, extra["id"], True)
    assert updated["is_primary"] is True


def test_mini_send_requires_consent(db, user, monkeypatch):
    monkeypatch.setattr(notifications.mini_client, "get", lambda path, params=None, **kwargs: _template_payload())
    notifications.sync_templates(db, "mini")
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": f"mini-{args[1]}", "unionid": "", "session_key": ""},
    )
    first = mini.login(db, "a")
    second = mini.login(db, "b")
    first_session = mini.read_session(first["token"])
    second_session = mini.read_session(second["token"])
    assert first_session and second_session

    notifications.record_mini_consent(
        db,
        first_session,
        [{"template_id": "tmpl-mini-1", "status": "accept"}],
    )
    assert db.scalar(select(func.count()).select_from(WechatSubscriber)) == 2

    calls: list[str] = []

    def fake_send(db_, *, channel, account, template_id, openid, data, page):
        calls.append(openid)
        return "msg-1"

    monkeypatch.setattr(notifications, "_send_one", fake_send)
    result = notifications.send_notification(
        db,
        user,
        channel="mini",
        account=None,
        template_id="tmpl-mini-1",
        audience_type="all",
        data={"thing1": "测试", "time2": "2026-10-25"},
    )
    assert result["total"] == 1
    assert result["sent"] == 1
    assert len(calls) == 1
    assert db.scalar(select(func.count()).select_from(WechatNotification)) == 1
    assert db.scalar(select(WechatSubscribeConsent.status)) == "consumed"
    with pytest.raises(WechatError):
        notifications.send_notification(
            db,
            user,
            channel="mini",
            account=None,
            template_id="tmpl-mini-1",
            audience_type="all",
            data={"thing1": "测试", "time2": "2026-10-25"},
        )


def test_official_audience_selected_and_tag(db, user, account):
    a = notifications.ensure_subscriber(
        db, channel="official", account_id=account.id, openid="oa-1", tags=[2], nickname="甲"
    )
    notifications.ensure_subscriber(
        db, channel="official", account_id=account.id, openid="oa-2", tags=[3], nickname="乙"
    )
    selected = notifications.resolve_audience(
        db,
        channel="official",
        account_id=account.id,
        audience_type="selected",
        audience={"subscriber_ids": [a.id]},
    )
    assert [row.openid for row in selected] == ["oa-1"]
    tagged = notifications.resolve_audience(
        db,
        channel="official",
        account_id=account.id,
        audience_type="tag",
        audience={"tag_id": 3},
    )
    assert [row.openid for row in tagged] == ["oa-2"]


def test_official_send_requires_consent(db, user, account, monkeypatch):
    db.add(
        WechatSubscribeTemplate(
            channel="official",
            account_id=account.id,
            template_id="tmpl-official-1",
            title="更新提醒",
            content="内容：{{thing1.DATA}}",
            fields=["thing1"],
        )
    )
    db.commit()
    subscriber = notifications.ensure_subscriber(
        db, channel="official", account_id=account.id, openid="oa-consent", nickname="甲"
    )
    with pytest.raises(WechatError):
        notifications.send_notification(
            db,
            user,
            channel="official",
            account=account,
            template_id="tmpl-official-1",
            audience_type="all",
            data={"thing1": "更新"},
        )
    notifications.record_official_consent(
        db,
        subscriber=subscriber,
        account_id=account.id,
        template_ids=["tmpl-official-1"],
    )
    calls: list[str] = []

    def fake_send(db_, *, channel, account, template_id, openid, data, page):
        calls.append(openid)
        return "msg-official-1"

    monkeypatch.setattr(notifications, "_send_one", fake_send)
    result = notifications.send_notification(
        db,
        user,
        channel="official",
        account=account,
        template_id="tmpl-official-1",
        audience_type="all",
        data={"thing1": "更新"},
    )
    assert result["total"] == 1
    assert result["sent"] == 1
    assert calls == ["oa-consent"]
    assert db.scalar(select(WechatSubscribeConsent.status)) == "consumed"


def test_mini_unlocked_audience(db, user, monkeypatch):
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-u1", "unionid": "union-u1", "session_key": ""},
    )
    logged = mini.login(db, "u1")
    session = mini.read_session(logged["token"])
    notifications.ensure_subscriber(
        db,
        channel="mini",
        account_id=0,
        openid="mini-u1",
        unionid_hash=str(session["uh"]),
    )
    db.add(
        WechatMiniUnlock(
            subject_hash=str(session["sh"]),
            unionid_hash=str(session["uh"]),
            mini_openid_hash=str(session["moh"]),
            binding_id=1,
            day_key=notifications.link_service.day_key(),
        )
    )
    db.commit()
    rows = notifications.resolve_audience(
        db,
        channel="mini",
        account_id=0,
        audience_type="unlocked_today",
    )
    assert [row.openid for row in rows] == ["mini-u1"]


class _FakeClient:
    bodies: list[dict] = []

    def __init__(self, db, account):
        self.db = db
        self.account = account

    def post(self, path, body=None, params=None):
        _FakeClient.bodies.append(body)
        return {"ticket": f"ticket-{len(_FakeClient.bodies)}"}


def test_qrcode_binding_scan_reply_contains_album_link(db, user, account, monkeypatch):
    _FakeClient.bodies = []
    monkeypatch.setattr(qrcodes, "WechatClient", _FakeClient)
    binding = WechatAlbumBinding(
        account_id=account.id,
        album_id="6ac3319b47a09b12a08a0ed4",
        album_name="测试相册",
        link_mode="per_user_daily",
        date_mode="same_day_only",
        enabled=True,
    )
    db.add(binding)
    db.commit()
    db.refresh(binding)
    row = qrcodes.create_qrcode(
        db,
        account,
        user,
        name="相册渠道",
        channel="album-qr",
        binding_id=binding.id,
    )
    assert row.binding_id == binding.id
    _, content = qrcodes.handle_scan_event(
        db,
        account,
        event="scan",
        event_key=row.scene_str,
        openid="openid-test",
    )
    assert "/api/wechat/album-entry/" in content
    other = WechatAccount(
        user_id=user.id,
        name="其他账号",
        app_id="wx-other",
        app_secret_enc="x",
        account_type="service",
    )
    db.add(other)
    db.commit()
    db.refresh(other)
    with pytest.raises(WechatError):
        qrcodes.create_qrcode(
            db,
            other,
            user,
            name="错误绑定",
            channel="bad-bind",
            binding_id=binding.id,
        )


def test_miniprogram_upload_async_reports_success(monkeypatch, account):
    mini_account = WechatAccount(
        user_id=account.user_id,
        name="小程序",
        app_id="wx-mini",
        app_secret_enc="x",
        account_type="mini",
    )
    def fake_upload(account, *, version="", desc="", robot=1):
        return {"version": "0.1.4", "output": "上传完成", "uploaded_at": "2026-10-26T12:00:00"}

    monkeypatch.setattr(miniprogram_ci, "upload", fake_upload)
    job = miniprogram_ci.upload_async(mini_account, version="0.1.4")
    for _ in range(50):
        current = miniprogram_ci.get_job(job["job_id"])
        if current and current["status"] != "running":
            break
        import time

        time.sleep(0.05)
    assert current["status"] == "success"
    assert current["version"] == "0.1.4"


def test_qrcode_uses_permanent_action_and_rebuild(db, user, account, monkeypatch):
    _FakeClient.bodies = []
    monkeypatch.setattr(qrcodes, "WechatClient", _FakeClient)
    row = qrcodes.create_qrcode(db, account, user, name="测试", channel="chan-1")
    assert _FakeClient.bodies[0]["action_name"] == "QR_LIMIT_STR_SCENE"
    assert row.ticket == "ticket-1"
    rebuilt = qrcodes.rebuild_qrcode(db, account, row)
    assert _FakeClient.bodies[1]["action_name"] == "QR_LIMIT_STR_SCENE"
    assert rebuilt.ticket == "ticket-2"
    assert db.scalar(select(func.count()).select_from(WechatQrcode)) == 1
