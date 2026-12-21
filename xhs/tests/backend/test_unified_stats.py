from __future__ import annotations

import hashlib
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api.wechat import audience_router, notify_router
from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.core.time import SHANGHAI_TZ
from backend.app.models import (
    DownloadJob,
    Note,
    NoteAsset,
    Task,
    UnifiedUser,
    UnifiedUserLink,
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatAlbumLink,
    WechatAlbumLinkEvent,
    WechatDraft,
    WechatMessage,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatPublishRecord,
    WechatQrcodeEvent,
    WechatSubscribeConsent,
    WechatSubscriber,
)
from backend.app.services.unified import audience as audience_service
from backend.app.services.unified import links as identity
from backend.app.services.unified import stats as stats_service
from backend.app.services.unified import stb as stb_client


@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'unified_stats.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    app = FastAPI()
    app.include_router(audience_router.router, prefix="/api")
    app.include_router(notify_router.router, prefix="/api")

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    stats_service.reset_cache()
    try:
        yield TestClient(app), session
    finally:
        stats_service.reset_cache()
        session.close()


def _user(session, *, username: str, role: str = "admin") -> User:
    row = User(username=username, password_hash="x", role=role)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _beijing(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0) -> datetime:
    # 数据库存北京 naive datetime，与服务器时区无关。
    return datetime(year, month, day, hour, minute, second, tzinfo=SHANGHAI_TZ).replace(tzinfo=None)


def _account(session, category: str = "service") -> WechatAccount:
    row = WechatAccount(
        user_id=1,
        name="测试号",
        app_id=f"wx-{category}-{datetime.now().timestamp()}",
        app_secret_enc="x",
        account_type=category,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _fixed_now(monkeypatch) -> datetime:
    moment = _beijing(2026, 10, 27, 10, 0)
    monkeypatch.setattr(stats_service, "shanghai_now", lambda: moment)
    return moment


def _scan_event_hash(account: WechatAccount, openid: str) -> str:
    """二维码事件按 sha256(app_id:openid) 存 openid_hash，与订阅者 hmac 口径不同。"""
    return hashlib.sha256(f"{account.app_id}:{openid}".encode("utf-8")).hexdigest()


def _seed_stats(session) -> dict:
    account = _account(session)
    subscriber = WechatSubscriber(
        channel="official",
        account_id=account.id,
        openid="official-openid",
        openid_hash="a" * 64,
        unionid_hash="u" * 64,
        nickname="公众号昵称",
        subscribed=True,
        first_seen_at=_beijing(2026, 10, 20),
        last_seen_at=_beijing(2026, 10, 26),
    )
    session.add(subscriber)
    session.add(
        WechatMiniUser(
            mini_openid_hash="b" * 64,
            unionid_hash="u" * 64,
            login_count=3,
            last_login_at=_beijing(2026, 10, 26),
        )
    )

    unified = UnifiedUser(
        uid="U7K3M2Q9",
        status="active",
        last_seen_at=_beijing(2026, 10, 26),
        created_at=_beijing(2026, 10, 22),
    )
    session.add(unified)
    session.flush()
    session.add(
        UnifiedUserLink(
            unified_id=unified.id,
            source=identity.SOURCE_OFFICIAL,
            external_id=identity.unionid_external("u" * 64),
            username="公众号昵称",
            meta={"account_id": account.id, "channels": ["official", "mini"], "openid_masked": "aaaaaa****aaaa"},
        )
    )
    old_unified = UnifiedUser(uid="UOLD0000", status="active", created_at=_beijing(2026, 10, 20))
    session.add(old_unified)

    session.add_all(
        [
            WechatMessage(account_id=account.id, openid="official-openid", direction="in", content="旧", created_at=_beijing(2026, 10, 20, 23, 59, 59)),
            WechatMessage(account_id=account.id, openid="official-openid", direction="in", content="边界内", created_at=_beijing(2026, 10, 21, 0, 0, 0)),
            WechatMessage(account_id=account.id, openid="official-openid", direction="in", content="今天", created_at=_beijing(2026, 10, 27, 9, 0, 0)),
            WechatQrcodeEvent(account_id=account.id, qrcode_id=1, openid_hash=_scan_event_hash(account, "official-openid"), event_type="scan", created_at=_beijing(2026, 10, 22, 12)),
            WechatQrcodeEvent(account_id=account.id, qrcode_id=1, openid_hash=_scan_event_hash(account, "official-openid"), event_type="subscribe", created_at=_beijing(2026, 10, 22, 12)),
            WechatQrcodeEvent(account_id=account.id, qrcode_id=1, openid_hash=_scan_event_hash(account, "other-openid"), event_type="scan", created_at=_beijing(2026, 10, 15, 13)),
            WechatMiniUnlock(subject_hash="u" * 64, binding_id=1, day_key="2026-10-23", created_at=_beijing(2026, 10, 23, 8)),
            WechatSubscribeConsent(
                channel="official",
                account_id=account.id,
                subscriber_id=1,
                template_id="tpl-1",
                status="accept",
                created_at=_beijing(2026, 10, 24),
                updated_at=_beijing(2026, 10, 24),
            ),
            WechatDraft(account_id=account.id, user_id=1, title="草稿", created_at=_beijing(2026, 10, 24)),
            WechatPublishRecord(account_id=account.id, draft_id=1, status="success", created_at=_beijing(2026, 10, 24)),
            Note(platform="xhs", platform_account_id=1, note_id="n1", created_at=_beijing(2026, 10, 25)),
            Note(platform="xhs", platform_account_id=1, note_id="n2", created_at=_beijing(2026, 10, 25), deleted_at=_beijing(2026, 10, 26)),
            NoteAsset(note_id=1, asset_type="image", url="https://example.com/a.jpg"),
            NoteAsset(note_id=1, asset_type="video", url="https://example.com/b.mp4"),
            Task(user_id=1, platform="xhs", task_type="crawl", created_at=_beijing(2026, 10, 26)),
            DownloadJob(user_id=1, note_id=1, status="done", finished_at=_beijing(2026, 10, 26)),
            DownloadJob(user_id=1, note_id=1, status="failed", finished_at=_beijing(2026, 10, 26)),
        ]
    )
    session.commit()

    binding = WechatAlbumBinding(account_id=account.id, album_id="670f0b6f0f0f0f0f0f0f0f0f", album_name="相册")
    session.add(binding)
    session.flush()
    link = WechatAlbumLink(
        binding_id=binding.id,
        account_id=account.id,
        album_id=binding.album_id,
        subject_hash="s" * 64,
        openid_hash="a" * 64,
        period_key="2026-10-24",
        status="issued",
        authorized_at=_beijing(2026, 10, 24, 9),
        last_open_at=_beijing(2026, 10, 24, 10),
        open_count=5,
        created_at=_beijing(2026, 10, 24, 8),
    )
    session.add(link)
    session.flush()
    link2 = WechatAlbumLink(
        binding_id=binding.id,
        account_id=account.id,
        album_id=binding.album_id,
        subject_hash="s" * 64,
        openid_hash="b" * 64,
        period_key="2026-10-25",
        status="issued",
        authorized_at=_beijing(2026, 10, 25, 9),
        last_open_at=_beijing(2026, 10, 25, 10),
        open_count=0,
        created_at=_beijing(2026, 10, 25, 8),
    )
    session.add(link2)
    session.flush()
    session.add(
        WechatAlbumLinkEvent(
            link_id=link.id,
            event_type="open",
            created_at=_beijing(2026, 10, 24, 10),
        )
    )
    session.commit()
    return {"account": account, "subscriber": subscriber, "unified": unified, "binding": binding, "link": link, "link2": link2}


def test_overview_metrics_and_beijing_range(app_client, monkeypatch):
    http, session = app_client
    admin = _user(session, username="stats-admin")
    monkeypatch.setattr(
        stats_service,
        "_stb_stats",
        lambda days: {"available": True, "albums": 2, "images": 10, "storage_bytes": 1024, "uploads": 3, "daily": [{"day": "2026-10-24", "images": 3}]},
    )
    _fixed_now(monkeypatch)
    _seed_stats(session)

    response = http.get("/api/wechat/stats/overview?days=7", headers=_headers(admin))
    assert response.status_code == 200
    payload = response.json()

    assert payload["range"]["days"] == 7
    assert payload["range"]["timezone"] == "Asia/Shanghai"
    assert payload["range"]["start"] == "2026-10-21T00:00:00+08:00"
    assert payload["range"]["end"] == "2026-10-27T10:00:00+08:00"

    audience = payload["audience"]
    assert audience["unified"] == 2
    assert audience["new"] == 1
    assert audience["official_fans"] == 1
    assert audience["mini_users"] == 1
    assert audience["dual_channel"] == 1
    assert audience["messages"] == 2
    assert audience["scans"] == 1
    assert audience["follows"] == 1
    assert audience["unlocks"] == 1
    assert audience["consents"] == 1
    assert audience["album_opens"] == 5
    assert audience["drafts"] == 1
    assert audience["publishes"] == 1

    sq = payload["sq"]
    assert sq["notes"] == 1
    assert sq["image_assets"] == 1
    assert sq["video_assets"] == 1
    assert sq["collect_tasks"] == 1
    assert sq["downloads_done"] == 1
    assert sq["downloads_failed"] == 1

    assert payload["stb"]["available"] is True
    assert payload["stb"]["albums"] == 2

    assert len(payload["daily"]) == 7
    by_day = {item["day"]: item for item in payload["daily"]}
    assert "2026-10-20" not in by_day
    assert by_day["2026-10-21"]["messages"] == 1
    assert by_day["2026-10-22"]["scans"] == 1
    assert by_day["2026-10-23"]["unlocks"] == 1
    assert by_day["2026-10-24"]["album_opens"] == 1
    assert by_day["2026-10-25"]["sq_notes"] == 1
    assert by_day["2026-10-24"]["stb_uploads"] == 3
    assert by_day["2026-10-27"]["messages"] == 1
    days = [item["day"] for item in payload["daily"]]
    assert days == [
        "2026-10-21",
        "2026-10-22",
        "2026-10-23",
        "2026-10-24",
        "2026-10-25",
        "2026-10-26",
        "2026-10-27",
    ]
    assert all(item["messages"] >= 0 for item in payload["daily"])


def test_overview_stb_failure_keeps_other_sections(app_client, monkeypatch):
    http, session = app_client
    admin = _user(session, username="stb-admin")

    def _boom(days):
        raise stb_client.StbUnavailable("STB 服务不可达: ConnectionError")

    monkeypatch.setattr(stats_service, "_stb_stats", stats_service._stb_stats)
    monkeypatch.setattr(stb_client, "stats", _boom)
    _fixed_now(monkeypatch)
    _seed_stats(session)

    response = http.get("/api/wechat/stats/overview?days=7", headers=_headers(admin))
    assert response.status_code == 200
    payload = response.json()
    assert payload["stb"]["available"] is False
    assert payload["audience"]["messages"] == 2
    assert payload["daily"][-1]["stb_uploads"] == 0


def test_overview_cache_and_refresh(app_client, monkeypatch):
    http, session = app_client
    admin = _user(session, username="cache-admin")
    calls = {"count": 0}

    def _fake_stb(days):
        calls["count"] += 1
        return {"available": True, "albums": calls["count"], "images": 0, "storage_bytes": 0, "uploads": 0, "daily": []}

    monkeypatch.setattr(stats_service, "_stb_stats", _fake_stb)
    _fixed_now(monkeypatch)

    first = http.get("/api/wechat/stats/overview?days=7", headers=_headers(admin))
    second = http.get("/api/wechat/stats/overview?days=7", headers=_headers(admin))
    refreshed = http.get("/api/wechat/stats/overview?days=7&refresh=1", headers=_headers(admin))

    assert first.status_code == second.status_code == refreshed.status_code == 200
    assert first.json()["stb"]["albums"] == 1
    assert second.json()["stb"]["albums"] == 1
    assert refreshed.json()["stb"]["albums"] == 2
    assert calls["count"] == 2


def test_album_records_use_stb_dedup_days_and_degrade(app_client, monkeypatch):
    http, session = app_client
    admin = _user(session, username="album-admin")
    data = _seed_stats(session)
    uid = data["unified"].uid
    link = data["link"]
    link2 = data["link2"]

    monkeypatch.setattr(
        audience_service.stb_client,
        "album_views",
        lambda link_ids: {
            link.id: {
                "count": 7,
                "days": 3,
                "date_keys": ["2026-10-24", "2026-10-25", "2026-10-26"],
                "first_at": "2026-10-24T09:00:00+08:00",
                "last_at": "2026-10-26T09:00:00+08:00",
            },
            link2.id: {
                "count": 2,
                "days": 3,
                "date_keys": ["2026-10-25", "2026-10-26", "2026-10-27"],
                "first_at": "2026-10-25T09:00:00+08:00",
                "last_at": "2026-10-27T09:00:00+08:00",
            },
        },
    )
    monkeypatch.setattr(
        audience_service.stb_client,
        "albums",
        lambda album_ids: {data["binding"].album_id: {"view_count": 100, "follower_count": 20, "image_count": 8}},
    )

    response = http.get(
        f"/api/wechat/audience/{uid}/records?type=albums",
        headers=_headers(admin),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["stb"]["available"] is True
    assert payload["total"] == 1
    row = payload["items"][0]
    assert row["album_name"] == "相册"
    assert row["open_count"] == 5
    assert row["reads"] == 4
    assert row["views"] == 9
    assert row["album_view_count"] == 100
    assert row["album_follower_count"] == 20

    def _boom(link_ids):
        raise stb_client.StbUnavailable("STB 服务不可达: Timeout")

    monkeypatch.setattr(audience_service.stb_client, "album_views", _boom)
    degraded = http.get(
        f"/api/wechat/audience/{uid}/records?type=albums",
        headers=_headers(admin),
    )
    assert degraded.status_code == 200
    degraded_payload = degraded.json()
    assert degraded_payload["stb"]["available"] is False
    degraded_row = degraded_payload["items"][0]
    assert degraded_row["open_count"] == 5
    assert degraded_row["album_name"] == "相册"
    assert degraded_row["reads"] is None
    assert degraded_row["views"] is None
    assert degraded_row["album_view_count"] is None


def test_default_search_archive_and_records(app_client, monkeypatch):
    http, session = app_client
    admin = _user(session, username="archive-admin")
    data = _seed_stats(session)
    uid = data["unified"].uid

    search = http.get("/api/wechat/audience?q=U7K3", headers=_headers(admin))
    assert search.status_code == 200
    assert search.json()["total"] == 1
    item = search.json()["items"][0]
    assert item["uid"] == uid
    assert item["nickname"] == "公众号昵称"
    assert item["channels"] == ["mini", "official"]

    archive = http.get(f"/api/wechat/audience/{uid}", headers=_headers(admin))
    assert archive.status_code == 200
    overview = archive.json()
    assert overview["uid"] == uid
    assert overview["unionid_merged"] is True
    assert overview["login_count"] == 3
    assert overview["unlock_count"] == 1
    assert overview["binding"]["bind_code_used"] is False
    assert len(overview["identities"]) >= 1

    messages = http.get(
        f"/api/wechat/audience/{uid}/records?type=messages",
        headers=_headers(admin),
    )
    assert messages.status_code == 200
    assert messages.json()["total"] == 3

    scans = http.get(
        f"/api/wechat/audience/{uid}/records?type=scans",
        headers=_headers(admin),
    )
    assert scans.status_code == 200
    assert scans.json()["total"] == 2

    empty = http.get(
        "/api/wechat/audience/UNOTFOUND/records?type=messages",
        headers=_headers(admin),
    )
    assert empty.status_code == 404


def test_admin_permissions_and_login_required(app_client):
    http, session = app_client
    normal = _user(session, username="normal", role="user")
    data = _seed_stats(session)
    uid = data["unified"].uid

    assert http.get("/api/wechat/audience", headers=None).status_code == 401
    assert http.get("/api/wechat/stats/overview", headers=None).status_code == 401
    assert http.get(f"/api/wechat/audience/{uid}", headers=None).status_code == 401
    assert http.get(f"/api/wechat/audience/{uid}/records?type=messages", headers=None).status_code == 401

    assert http.get("/api/wechat/stats/overview", headers=_headers(normal)).status_code == 403
    assert http.get(f"/api/wechat/audience/{uid}", headers=_headers(normal)).status_code == 403
    assert http.get(f"/api/wechat/audience/{uid}/records?type=messages", headers=_headers(normal)).status_code == 403

    link_id = data["link"].id
    attach = http.post(
        f"/api/wechat/audience/{uid}/links",
        json={"external_id": data["unified"].uid},
        headers=_headers(normal),
    )
    assert attach.status_code == 403
    detach = http.delete(
        f"/api/wechat/audience/{uid}/links/{link_id}",
        headers=_headers(normal),
    )
    assert detach.status_code == 403

    rename = http.patch(
        f"/api/wechat/audience/{uid}",
        json={"display_name": "备注"},
        headers=_headers(normal),
    )
    assert rename.status_code == 403
    merge = http.post(
        "/api/wechat/audience/merge",
        json={"source_uid": uid, "target_uid": "UOTHER00"},
        headers=_headers(normal),
    )
    assert merge.status_code == 403
    sync = http.post("/api/wechat/audience/sync", headers=_headers(normal))
    assert sync.status_code == 403

    admin = _user(session, username="admin-2")
    renamed = http.patch(
        f"/api/wechat/audience/{uid}",
        json={"display_name": "管理员备注"},
        headers=_headers(admin),
    )
    assert renamed.status_code == 200
    archive = http.get(f"/api/wechat/audience/{uid}", headers=_headers(admin)).json()
    assert archive["display_name"] == "管理员备注"
    assert archive["nickname"] == "管理员备注"


def test_wechat_users_endpoint_backfills_uid(app_client):
    http, session = app_client
    admin = _user(session, username="users-admin")
    account = _account(session)
    session.add(
        WechatSubscriber(
            channel="official",
            account_id=account.id,
            openid="users-openid",
            openid_hash="c" * 64,
            nickname="用户昵称",
            source="test",
        )
    )
    session.commit()

    first = http.get("/api/wechat/users", headers=_headers(admin))
    assert first.status_code == 200
    payload = first.json()
    assert payload["total"] == 1
    source = payload["items"][0]["sources"][0]
    assert source["uid"].startswith("GZ")
    assert len(source["uid"]) == 7
    assert payload["items"][0]["uid"] == source["uid"]

    second = http.get("/api/wechat/users", headers=_headers(admin))
    assert second.status_code == 200
    assert second.json()["items"][0]["sources"][0]["uid"] == source["uid"]
