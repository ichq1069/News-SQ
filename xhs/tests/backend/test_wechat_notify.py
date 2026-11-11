from __future__ import annotations

import hashlib

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.api.wechat.router import MaterialFromAssetPayload, material_from_asset
from backend.app.core.database import Base
from backend.app.models import (
    Note,
    NoteAsset,
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniUnlock,
    WechatMessage,
    WechatNotification,
    WechatQrcode,
    WechatQrcodeEvent,
    WechatSubscribeConsent,
    WechatSubscribeTemplate,
    WechatSubscriber,
)
from backend.app.services.wechat import album_entry, drafts, jsapi, mini, mini_pages, miniprogram_ci, notifications, qrcodes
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


def _add_notify_template(db, template_id, title, *, channel="mini", account_id=0, enabled=True):
    db.add(
        WechatSubscribeTemplate(
            channel=channel,
            account_id=account_id,
            template_id=template_id,
            title=title,
            content="内容：{{thing1.DATA}}",
            fields=["thing1"],
            enabled=enabled,
        )
    )
    db.commit()


def test_mini_notification_templates_slots(db):
    _add_notify_template(db, "tmpl-review-old", "审核结果通知")
    _add_notify_template(db, "tmpl-review-new", "相册审核结果")
    _add_notify_template(db, "tmpl-album", "相册更新提醒")
    _add_notify_template(db, "tmpl-access", "访问提醒")
    _add_notify_template(db, "tmpl-disabled", "审核结果通知", enabled=False)
    _add_notify_template(db, "tmpl-other-account", "审核结果通知", account_id=9)
    _add_notify_template(db, "tmpl-official", "审核结果通知", channel="official")

    slots = notifications.mini_notification_templates(db)
    assert slots == {
        "review": "tmpl-review-new",
        "album": "tmpl-album",
        "access": "tmpl-access",
    }
    assert notifications.mini_review_template_id(db) == "tmpl-review-new"


def test_mini_notification_templates_review_optional(db):
    _add_notify_template(db, "tmpl-album-only", "相册更新提醒")
    slots = notifications.mini_notification_templates(db)
    assert slots["review"] == ""
    assert slots["album"] == "tmpl-album-only"
    assert notifications.mini_review_template_id(db) == ""


def test_mini_login_returns_notification_templates(db, monkeypatch):
    _add_notify_template(db, "tmpl-review", "审核结果通知")
    _add_notify_template(db, "tmpl-album", "相册更新提醒")
    _add_notify_template(db, "tmpl-access", "访问提醒")
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-login-1", "unionid": "", "session_key": ""},
    )

    logged = mini.login(db, "code-login")
    assert logged["notification_templates"] == {
        "review": "tmpl-review",
        "album": "tmpl-album",
        "access": "tmpl-access",
    }
    assert logged["review_template_id"] == "tmpl-review"
    assert "subscribe_template_ids" in logged

    session = mini.read_session(logged["token"])
    state = mini.status(db, session)
    assert state["notification_templates"] == logged["notification_templates"]
    assert state["review_template_id"] == "tmpl-review"


def test_mini_login_review_template_empty_when_missing(db, monkeypatch):
    _add_notify_template(db, "tmpl-album-only", "相册更新提醒")
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-login-2", "unionid": "", "session_key": ""},
    )

    logged = mini.login(db, "code-no-review")
    assert logged["notification_templates"]["review"] == ""
    assert logged["review_template_id"] == ""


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


def test_guide_page_shows_mini_unlock_button():
    body, status = album_entry.guide_page(
        "https://example.com/album",
        in_wechat=False,
        mini_url="https://wxaurl.cn/abc",
    )
    assert status == 200
    assert "打开小程序解锁（推荐）" in body
    assert "https://wxaurl.cn/abc" in body


def test_code_page_shows_mini_unlock_button():
    body, status = album_entry.code_page("token-value", mini_url="https://wxaurl.cn/abc")
    assert status == 200
    assert "打开小程序解锁（推荐）" in body
    assert "https://wxaurl.cn/abc" in body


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


def test_mini_consent_full_reject_resets_all(db, monkeypatch):
    monkeypatch.setattr(notifications.mini_client, "get", lambda path, params=None, **kwargs: _template_payload())
    notifications.sync_templates(db, "mini")
    monkeypatch.setattr(
        mini,
        "code2session",
        lambda *args, **kwargs: {"openid": "mini-reset", "unionid": "", "session_key": ""},
    )
    session = mini.read_session(mini.login(db, "reset")["token"])
    notifications.record_mini_consent(
        db, session, [{"template_id": "tmpl-mini-1", "status": "accept"}]
    )
    notifications.record_mini_consent(
        db, session, [{"template_id": "tmpl-mini-1", "status": "accept"}]
    )
    notifications.record_mini_consent(
        db, session, [{"template_id": "tmpl-mini-extra", "status": "accept"}]
    )

    rejected = notifications.record_mini_consent(
        db, session, [{"template_id": "tmpl-mini-1", "status": "reject"}]
    )
    assert all(item["quota"] == 0 for item in rejected["items"])
    assert all(item["status"] == "reject" for item in rejected["items"])

    restored = notifications.record_mini_consent(
        db, session, [{"template_id": "tmpl-mini-1", "status": "accept"}]
    )
    by_id = {item["template_id"]: item for item in restored["items"]}
    assert by_id["tmpl-mini-1"]["quota"] == 1
    assert by_id["tmpl-mini-extra"]["quota"] == 0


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


def test_qrcode_stats_records_events_and_backfills_messages(db, user, account, monkeypatch):
    _FakeClient.bodies = []
    monkeypatch.setattr(qrcodes, "WechatClient", _FakeClient)
    row = qrcodes.create_qrcode(db, account, user, name="统计渠道", channel="stats-qr")

    qrcodes.handle_scan_event(db, account, event="subscribe", event_key=f"qrscene_{row.scene_str}", openid="openid-a")
    qrcodes.handle_scan_event(db, account, event="scan", event_key=row.scene_str, openid="openid-a")
    qrcodes.handle_scan_event(db, account, event="scan", event_key=row.scene_str, openid="openid-b")

    today = qrcodes.shanghai_now().date().isoformat()
    data = qrcodes.qrcode_stats(db, user, row, date_from=today, date_to=today)
    assert data["summary"]["scan_count"] == 3
    assert data["summary"]["subscribe_count"] == 1
    assert data["summary"]["unique_scanners"] == 2
    assert data["summary"]["range_scan"] == 3
    assert data["events"]["total"] == 3
    assert "***" in data["events"]["items"][0]["openid_masked"]

    historical = qrcodes.create_qrcode(db, account, user, name="历史渠道", channel="history-qr")
    db.add(
        WechatMessage(
            account_id=account.id,
            openid="openid-c",
            msg_id="msg-history-1",
            direction="in",
            msg_type="event",
            content=historical.scene_str,
            event="SCAN",
            status="received",
        )
    )
    db.commit()
    history = qrcodes.qrcode_stats(db, user, historical, date_from=today, date_to=today)
    assert history["events"]["total"] == 1
    assert db.scalar(select(func.count()).select_from(WechatQrcodeEvent).where(WechatQrcodeEvent.qrcode_id == historical.id)) == 1


def test_single_multi_mode_builds_news_with_hidden_images():
    built = drafts.build_wechat_articles(
        "single_multi",
        [
            {
                "title": "单条多图",
                "content_html": "说明文字",
                "image_media_ids": ["media-1", "media-2", "media-3"],
                "image_urls": ["https://example.com/1.jpg", "https://example.com/2.jpg", "https://example.com/3.jpg"],
            }
        ],
    )
    assert len(built) == 1
    article = built[0]
    assert article["article_type"] == "news"
    assert article["thumb_media_id"] == "media-1"
    assert "说明文字" in article["content"]
    assert "https://example.com/1.jpg" in article["content"]
    assert "height:1px" in article["content"]
    assert "https://example.com/2.jpg" in article["content"]

    local = drafts.build_wechat_articles(
        "single_multi",
        [{"title": "空草稿", "content_html": "", "image_media_ids": [], "image_urls": []}],
        strict=False,
    )
    assert local[0]["title"] == "空草稿"


def test_material_from_asset_reports_unreadable_image(db, user, account, monkeypatch):
    note = Note(
        user_id=user.id,
        platform_account_id=1,
        platform="xhs",
        note_id="note-unreadable",
        title="图片不可读",
        content="",
        author_name="作者",
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    asset = NoteAsset(note_id=note.id, asset_type="image", url="https://example.com/missing.jpg")
    db.add(asset)
    db.commit()
    db.refresh(asset)
    monkeypatch.setattr(drafts, "_asset_material", lambda *args, **kwargs: None)

    with pytest.raises(HTTPException) as exc:
        material_from_asset(
            MaterialFromAssetPayload(account_id=account.id, asset_id=asset.id, usage="content"),
            current_user=user,
            db=db,
        )
    assert exc.value.status_code == 422
    assert "无法读取该笔记图片" in str(exc.value.detail)


def test_create_from_notes_single_multi_collects_images(db, user, account, monkeypatch):
    from types import SimpleNamespace

    note = Note(
        user_id=user.id,
        platform_account_id=1,
        platform="xhs",
        note_id="note-single-multi",
        title="单多图来源",
        content="笔记说明",
        author_name="作者",
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    for index in range(3):
        db.add(
            NoteAsset(
                note_id=note.id,
                asset_type="image",
                url=f"https://example.com/{index}.jpg",
                local_path=f"/tmp/{index}.jpg",
                sort_order=index,
            )
        )
    db.commit()

    monkeypatch.setattr(
        drafts,
        "_asset_material",
        lambda db, account, user, asset, usage: SimpleNamespace(
            media_id=f"media-{asset.id}", wx_url=f"https://cdn.example.com/{asset.id}.jpg"
        ),
    )
    draft = drafts.create_from_notes(
        db,
        account,
        user,
        note_ids=[note.id],
        article_type="single_multi",
        limit=2,
    )
    assert draft.article_type == "single_multi"
    article = drafts.draft_detail(db, draft)["articles"][0]
    assert article["title"] == "单多图来源"
    assert len(article["image_media_ids"]) == 2
    built = drafts.build_wechat_articles("single_multi", [article])
    assert built[0]["thumb_media_id"] == article["image_media_ids"][0]
    assert "height:1px" in built[0]["content"]


def test_create_from_notes_newspic_builds_news_big_multi(db, user, account, monkeypatch):
    from types import SimpleNamespace

    note = Note(
        user_id=user.id,
        platform_account_id=1,
        platform="xhs",
        note_id="note-newspic-to-news",
        title="图文合并",
        content="正文说明",
        author_name="作者",
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    for index in range(4):
        db.add(
            NoteAsset(
                note_id=note.id,
                asset_type="image",
                url=f"https://example.com/n{index}.jpg",
                local_path=f"/tmp/n{index}.jpg",
                sort_order=index,
            )
        )
    db.commit()

    monkeypatch.setattr(
        drafts,
        "_asset_material",
        lambda db, account, user, asset, usage: SimpleNamespace(
            media_id=f"media-{asset.id}", wx_url=f"https://cdn.example.com/{asset.id}.jpg"
        ),
    )
    draft = drafts.create_from_notes(
        db,
        account,
        user,
        note_ids=[note.id],
        article_type="newspic",
        limit=9,
    )
    assert draft.article_type == "news"
    article = drafts.draft_detail(db, draft)["articles"][0]
    assert article["title"] == "图文合并"
    assert article["thumb_media_id"].startswith("media-")
    assert len(article.get("image_urls") or []) == 4
    assert "height:1px" in article["content_html"]
    assert article["content_html"].count('<img') >= 4
    built = drafts.build_wechat_articles("news", [article])
    assert built[0]["article_type"] == "news"
    assert built[0]["thumb_media_id"] == article["thumb_media_id"]


def test_create_from_image_items_newspic_layout_builds_news(db, user, account, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        drafts,
        "_resolve_item_material",
        lambda db, account, user, item, usage: (
            SimpleNamespace(media_id=f"m-{item.get('url')}", wx_url=item.get("url")),
            None,
            item.get("url"),
        ),
    )
    items = [{"url": f"https://example.com/{i}.jpg", "filename": f"{i}.jpg"} for i in range(5)]
    draft = drafts.create_from_image_items(
        db,
        account,
        user,
        items=items,
        layout="newspic",
        title="定时图文",
        description="",
    )
    assert draft.article_type == "news"
    article = drafts.draft_detail(db, draft)["articles"][0]
    assert article["title"] == "定时图文"
    assert article["thumb_media_id"]
    assert "height:1px" in article["content_html"]
    built = drafts.build_wechat_articles("news", [article])
    assert built[0]["article_type"] == "news"


def _mini_page_account(db, user, app_id="wx-mini-page", name="装修小程序"):
    row = WechatAccount(
        user_id=user.id,
        name=name,
        app_id=app_id,
        app_secret_enc="x",
        account_type="mini",
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_mini_page_publish_and_restore(db, user):
    account = _mini_page_account(db, user)
    pages = mini_pages.list_pages(db, account.id)
    assert len(pages) == 1
    assert pages[0]["page_key"] == "home"
    assert pages[0]["published_version"] == 0

    draft = {
        "title": "我的相册首页",
        "theme": {"background": "#000000"},
        "components": [
            {"id": "banner-1", "type": "banner", "props": {"height": 320, "images": [{"url": "https://example.com/a.jpg"}]}},
            {"id": "text-1", "type": "text", "props": {"content": "欢迎", "size": 36}},
            {"id": "albums-1", "type": "albums", "props": {"title": "相册"}},
        ],
    }
    saved = mini_pages.save_draft(db, account.id, "home", draft, user.id)
    assert saved["draft_config"]["title"] == "我的相册首页"

    public = mini_pages.public_config(db, account.app_id, "home")
    assert public["version"] == 0
    assert public["config"]["components"][0]["type"] == "albums"

    published = mini_pages.publish(db, account.id, "home", user.id, note="首次发布")
    assert published["published_version"] == 1
    public = mini_pages.public_config(db, account.app_id, "home")
    assert public["version"] == 1
    assert public["config"]["components"][0]["id"] == "banner-1"

    versions = mini_pages.list_versions(db, account.id, "home")
    assert [item["version"] for item in versions] == [1]

    draft["components"] = [{"id": "text-2", "type": "text", "props": {"content": "第二版"}}]
    mini_pages.save_draft(db, account.id, "home", draft, user.id)
    published = mini_pages.publish(db, account.id, "home", user.id)
    assert published["published_version"] == 2

    restored = mini_pages.restore_version(db, account.id, "home", versions[0]["id"], user.id)
    assert restored["draft_config"]["components"][0]["id"] == "banner-1"
    assert mini_pages.public_config(db, account.app_id, "home")["version"] == 2


def test_mini_page_rejects_unknown_component(db, user):
    account = _mini_page_account(db, user, app_id="wx-mini-invalid")
    with pytest.raises(ValueError):
        mini_pages.save_draft(
            db,
            account.id,
            "home",
            {"title": "首页", "components": [{"type": "unknown", "props": {}}]},
            user.id,
        )
    with pytest.raises(ValueError):
        mini_pages.save_draft(db, account.id, "home", {"components": "bad"}, user.id)


def test_mini_page_isolated_by_account(db, user):
    first = _mini_page_account(db, user, app_id="wx-mini-first", name="一号")
    second = _mini_page_account(db, user, app_id="wx-mini-second", name="二号")
    mini_pages.save_draft(
        db,
        first.id,
        "home",
        {"title": "一号首页", "components": [{"type": "notice", "props": {"text": "只属于一号"}}]},
        user.id,
    )
    mini_pages.publish(db, first.id, "home", user.id)
    assert mini_pages.public_config(db, first.app_id, "home")["config"]["title"] == "一号首页"
    assert mini_pages.public_config(db, second.app_id, "home")["version"] == 0


def _review_template(content: str) -> WechatSubscribeTemplate:
    return WechatSubscribeTemplate(
        channel="mini",
        account_id=0,
        template_id="tmpl-review",
        title="审核结果通知",
        content=content,
        fields=[],
        enabled=True,
    )


def test_review_payload_maps_field_labels():
    template = _review_template(
        "相册：{{thing1.DATA}}\n结果：{{phrase2.DATA}}\n说明：{{thing3.DATA}}"
    )

    payload = notifications._review_payload(
        template,
        album_name="测试相册",
        image_name="photo.jpg",
        status="rejected",
        reason="图片模糊",
    )

    assert payload["thing1"] == "测试相册·photo.jpg"
    assert payload["phrase2"] == "已拒绝"
    assert payload["thing3"] == "图片模糊"


def test_review_payload_falls_back_when_no_fields():
    payload = notifications._review_payload(
        _review_template(""),
        album_name="测试相册",
        image_name="photo.jpg",
        status="approved",
    )

    assert payload == {
        "thing2": "测试相册·photo.jpg",
        "phrase1": "已通过",
        "thing5": "审核通过，可在相册查看",
    }
