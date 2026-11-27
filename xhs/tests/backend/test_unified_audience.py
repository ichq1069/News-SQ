from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.core.time import shanghai_day_start, shanghai_range, to_shanghai_iso
from backend.app.models import (
    UnifiedUser,
    UnifiedUserAction,
    UnifiedUserLink,
    User,
    WechatAccount,
    WechatMessage,
    WechatMiniUser,
    WechatQrcode,
    WechatQrcodeEvent,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.unified import audience as audience_service
from backend.app.services.unified import links, sync
from backend.app.services.unified.uid import generate_uid, is_valid_uid
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import messages as message_service
from backend.app.services.wechat import notifications as notify_service
from backend.app.services.wechat import qrcodes as qrcode_service


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'unified.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _hash(value: str, purpose: str) -> str:
    return link_service.hmac_hex(value, purpose)


def _count(db, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _subscriber(
    db,
    *,
    account_id: int = 1,
    openid: str = "off-open",
    unionid_hash: str = "",
    nickname: str = "",
) -> WechatSubscriber:
    row = WechatSubscriber(
        channel="official",
        account_id=account_id,
        openid=openid,
        openid_hash=_hash(openid, "openid"),
        unionid_hash=unionid_hash,
        nickname=nickname,
        source="test",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _mini_user(db, *, openid: str = "mini-open", unionid_hash: str = "", login_count: int = 1) -> WechatMiniUser:
    row = WechatMiniUser(
        mini_openid_hash=_hash(openid, "mini_openid"),
        unionid_hash=unionid_hash,
        account_id=None,
        login_count=login_count,
        last_login_at=datetime(2026, 10, 27, 9, 0, 0),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_uid_format_and_uniqueness():
    values = {generate_uid() for _ in range(500)}
    assert len(values) == 500
    for value in values:
        assert is_valid_uid(value)
        assert len(value) == 9
        assert value.startswith("U")
    assert not is_valid_uid("UIIIIIIII")
    assert not is_valid_uid("UUUUUUUU")
    assert not is_valid_uid("U1234567")
    assert not is_valid_uid("")


def test_shanghai_time_helpers_use_beijing_boundary():
    moment = datetime(2026, 10, 27, 0, 0, 0)
    assert shanghai_day_start(datetime(2026, 10, 27, 23, 59, 59)) == moment
    start, end = shanghai_range(7, now=datetime(2026, 10, 27, 15, 30))
    assert start == datetime(2026, 10, 21, 0, 0, 0)
    assert end == datetime(2026, 10, 28, 0, 0, 0)
    assert to_shanghai_iso(datetime(2026, 10, 27, 0, 0, 0)) == "2026-10-27T00:00:00+08:00"
    assert to_shanghai_iso(None) is None
    # UTC 16:30 已是北京次日 00:30，日界线与服务器时区无关。
    utc_moment = datetime(2026, 10, 26, 16, 30, tzinfo=timezone.utc)
    assert shanghai_day_start(utc_moment) == moment
    assert to_shanghai_iso(utc_moment) == "2026-10-27T00:30:00+08:00"
    utc_start, utc_end = shanghai_range(7, now=utc_moment)
    assert utc_start == datetime(2026, 10, 21, 0, 0, 0)
    assert utc_end == datetime(2026, 10, 28, 0, 0, 0)


def test_same_unionid_groups_mini_and_official_into_one_user(db):
    unionid_hash = _hash("union-1", "unionid")
    subscriber = _subscriber(db, openid="off-1", unionid_hash=unionid_hash, nickname="公众号昵称")
    mini_user = _mini_user(db, openid="mini-1", unionid_hash=unionid_hash, login_count=3)

    first = sync.sync_audience(db)
    assert first["errors"] == 0
    assert _count(db, UnifiedUser) == 1
    user = db.scalar(select(UnifiedUser))
    assert user.status == "active"
    assert user.display_name == "公众号昵称"
    assert user.last_seen_at is not None
    link_rows = list(db.scalars(select(UnifiedUserLink)).all())
    assert len(link_rows) == 1
    assert link_rows[0].external_id == f"unionid:{unionid_hash}"
    assert sorted(link_rows[0].meta["channels"]) == ["mini", "official"]

    # 重复同步保持幂等，uid 不变。
    second = sync.sync_audience(db)
    assert second["errors"] == 0
    assert _count(db, UnifiedUser) == 1
    assert _count(db, UnifiedUserLink) == 1
    assert db.scalar(select(UnifiedUser.uid)) == user.uid

    links.ensure_subscriber_identity(db, subscriber)
    links.ensure_mini_user_identity(db, mini_user)
    assert _count(db, UnifiedUser) == 1
    assert _count(db, UnifiedUserLink) == 1


def test_without_unionid_each_identity_gets_own_archive(db):
    _subscriber(db, openid="off-2")
    _mini_user(db, openid="mini-2")

    stats = sync.sync_audience(db)
    assert stats["errors"] == 0
    assert _count(db, UnifiedUser) == 2
    assert _count(db, UnifiedUserLink) == 2
    external_ids = {row.external_id for row in db.scalars(select(UnifiedUserLink)).all()}
    assert any(item.startswith("wechat_official:1:") for item in external_ids)
    assert any(item.startswith("wechat_mini:0:") for item in external_ids)


def test_bindcode_unionid_merges_existing_archives(db):
    subscriber = _subscriber(db, openid="off-3")
    mini_user = _mini_user(db, openid="mini-3")
    sync.sync_audience(db)
    assert _count(db, UnifiedUser) == 2
    mini_before = db.scalar(
        select(UnifiedUserLink).where(UnifiedUserLink.source == links.SOURCE_MINI)
    )
    official_before = db.scalar(
        select(UnifiedUserLink).where(UnifiedUserLink.source == links.SOURCE_OFFICIAL)
    )
    assert mini_before is not None and official_before is not None
    assert mini_before.unified_id != official_before.unified_id
    official_uid = db.get(UnifiedUser, official_before.unified_id).uid

    unionid_hash = _hash("union-3", "unionid")
    mini_user.unionid_hash = unionid_hash
    subscriber.unionid_hash = unionid_hash
    db.add(
        WechatUnionidBinding(
            unionid_hash=unionid_hash,
            account_id=subscriber.account_id,
            openid_hash=subscriber.openid_hash,
        )
    )
    db.commit()

    result = sync.sync_unionid(db, unionid_hash=unionid_hash)
    assert result["identified"] == 2
    assert _count(db, UnifiedUser) == 2
    target = db.scalar(select(UnifiedUser).where(UnifiedUser.status == "active"))
    assert target.status == "active"
    assert target.uid == official_uid
    for row in db.scalars(select(UnifiedUserLink)).all():
        assert row.unified_id == target.id

    merged = list(db.scalars(select(UnifiedUser).where(UnifiedUser.status == "merged")).all())
    assert len(merged) == 1
    assert merged[0].merged_into_id == target.id


def test_manual_merge_unlink_and_rename(db):
    first, _ = links.ensure_identity(
        db, source=links.SOURCE_OFFICIAL, account_id=9, openid_hash="a" * 64, username="甲"
    )
    second, _ = links.ensure_identity(
        db, source=links.SOURCE_MINI, openid_hash="b" * 64, username="乙"
    )
    assert first.id != second.id

    renamed = links.set_display_name(db, uid=first.uid, display_name="备注名", actor_user_id=None)
    assert renamed.display_name == "备注名"
    assert [row.action for row in db.scalars(select(UnifiedUserAction)).all()] == ["rename"]

    target = links.merge_users(db, source_uid=first.uid, target_uid=second.uid)
    assert target is not None and target.uid == second.uid
    db.refresh(first)
    assert first.status == "merged"
    assert first.merged_into_id == second.id
    for row in db.scalars(select(UnifiedUserLink).where(UnifiedUserLink.unified_id == second.id)).all():
        assert row.unified_id == second.id
    # 合并保留目标档案的展示名。
    db.refresh(second)
    assert second.display_name == "乙"

    resolved, merged_from = links.resolve_user(db, first.uid)
    assert resolved is not None and resolved.uid == second.uid
    assert merged_from == first.uid

    link_rows = list(db.scalars(select(UnifiedUserLink).where(UnifiedUserLink.unified_id == second.id)).all())
    assert len(link_rows) == 2
    result = links.unlink_identity(db, link_id=link_rows[0].id)
    assert result is not None and result["remaining_links"] == 1
    db.refresh(second)
    assert second.status == "active"

    result = links.unlink_identity(db, link_id=link_rows[1].id)
    assert result is not None and result["remaining_links"] == 0
    db.refresh(second)
    assert second.status == "archived"

    actions = list(db.scalars(select(UnifiedUserAction).order_by(UnifiedUserAction.id)).all())
    assert [row.action for row in actions] == ["rename", "merge", "unlink", "unlink"]
    assert all(row.actor_user_id is None for row in actions)
    assert actions[0].payload["merged_from"] == first.uid
    assert actions[1].payload["links"] == 1


def test_unionid_link_is_reused_when_mini_logs_in_first(db):
    unionid_hash = _hash("union-4", "unionid")
    _mini_user(db, openid="mini-4", unionid_hash=unionid_hash)
    sync.sync_audience(db)
    mini_uid = db.scalar(select(UnifiedUser.uid))

    subscriber = _subscriber(db, openid="off-4", unionid_hash=unionid_hash, nickname="后来关注")
    links.ensure_subscriber_identity(db, subscriber)
    assert _count(db, UnifiedUser) == 1
    assert db.scalar(select(UnifiedUser.uid)) == mini_uid
    assert _count(db, UnifiedUserLink) == 1


def test_official_uid_lookup_falls_back_to_unionid_for_multiple_openids(db):
    unionid_hash = _hash("union-6", "unionid")
    user = UnifiedUser(uid=generate_uid(), status="active")
    db.add(user)
    db.flush()
    db.add(
        UnifiedUserLink(
            unified_id=user.id,
            source=links.SOURCE_OFFICIAL,
            external_id=links.unionid_external(unionid_hash),
        )
    )
    db.commit()
    _subscriber(db, account_id=1, openid="off-6a", unionid_hash=unionid_hash)
    _subscriber(db, account_id=2, openid="off-6b", unionid_hash=unionid_hash)

    pairs = [(1, _hash("off-6a", "openid")), (2, _hash("off-6b", "openid"))]
    result = audience_service.uids_for_official_openids(db, pairs)

    assert result == {pair: user.uid for pair in pairs}


def test_backfill_is_idempotent_and_keeps_manual_name(db):
    unionid_hash = _hash("union-5", "unionid")
    subscriber = _subscriber(db, openid="off-5", unionid_hash=unionid_hash, nickname="旧昵称")
    _mini_user(db, openid="mini-5", unionid_hash=unionid_hash)
    sync.sync_audience(db)
    user = db.scalar(select(UnifiedUser))
    links.set_display_name(db, uid=user.uid, display_name="管理员备注")

    subscriber.nickname = "新昵称"
    db.commit()
    stats = sync.sync_audience(db)
    assert stats["users"] == 1
    assert stats["links"] == 1
    db.refresh(user)
    assert user.display_name == "管理员备注"
    link_row = db.scalar(select(UnifiedUserLink))
    assert link_row.username == "新昵称"


def test_merge_chain_resolution_and_archived_target_reactivated(db):
    first, _ = links.ensure_identity(
        db, source=links.SOURCE_OFFICIAL, account_id=9, openid_hash="1" * 64
    )
    second, _ = links.ensure_identity(
        db, source=links.SOURCE_MINI, openid_hash="2" * 64
    )
    third, _ = links.ensure_identity(
        db, source=links.SOURCE_OFFICIAL, account_id=9, openid_hash="3" * 64
    )

    links.merge_users(db, source_uid=first.uid, target_uid=second.uid)
    links.merge_users(db, source_uid=second.uid, target_uid=third.uid)

    resolved, merged_from = links.resolve_user(db, first.uid)
    assert resolved is not None and resolved.uid == third.uid
    # 多级合并仍返回最初查询的 uid。
    assert merged_from == first.uid

    db.refresh(third)
    third.status = links.ARCHIVED_STATUS
    db.commit()
    fourth, _ = links.ensure_identity(
        db, source=links.SOURCE_MINI, openid_hash="4" * 64
    )
    target = links.merge_users(db, source_uid=fourth.uid, target_uid=third.uid)
    assert target is not None and target.uid == third.uid
    db.refresh(third)
    assert third.status == links.ACTIVE_STATUS


def test_unified_scheduler_registers_single_ten_minute_job():
    scheduler = sync.start_unified_sync_scheduler(interval_minutes=10)
    try:
        jobs = scheduler.get_jobs()
        assert len(jobs) == 1
        assert jobs[0].id == "unified_audience_sync"
        assert jobs[0].max_instances == 1
        assert jobs[0].trigger.interval.total_seconds() == 600
    finally:
        sync.shutdown_unified_sync_scheduler(scheduler)
    assert scheduler.running is False


def test_identity_hook_failure_keeps_committed_subscriber(db, monkeypatch):
    def _boom(*args, **kwargs):
        raise RuntimeError("unified hook down")

    monkeypatch.setattr(links, "ensure_subscriber_identity", _boom)
    subscriber = notify_service.ensure_subscriber(
        db,
        channel="official",
        account_id=7,
        openid="hook-failure-openid",
        nickname="写入点昵称",
        source="message",
    )
    assert subscriber.id
    persisted = db.scalar(select(WechatSubscriber).where(WechatSubscriber.id == subscriber.id))
    assert persisted is not None
    assert persisted.nickname == "写入点昵称"
    # 钩子失败只跳过统一档案，不产生半成品。
    assert _count(db, UnifiedUser) == 0
    assert _count(db, UnifiedUserLink) == 0


def test_subscriber_write_point_creates_unified_identity(db):
    subscriber = notify_service.ensure_subscriber(
        db,
        channel="official",
        account_id=7,
        openid="write-point-openid",
        nickname="写入点昵称",
        source="message",
    )
    assert subscriber.id
    assert _count(db, UnifiedUser) == 1
    user = db.scalar(select(UnifiedUser))
    assert user.display_name == "写入点昵称"
    link_row = db.scalar(select(UnifiedUserLink))
    assert link_row.source == links.SOURCE_OFFICIAL
    assert link_row.meta["account_id"] == 7


def test_message_and_scan_events_carry_uid(db):
    account = WechatAccount(user_id=1, name="测试公众号", app_id="wx-test-app", account_type="service")
    db.add(account)
    db.commit()
    db.refresh(account)
    admin = User(username="uid-entry-admin", password_hash="x", role="admin")
    db.add(admin)
    db.commit()
    db.refresh(admin)

    subscriber = _subscriber(db, account_id=account.id, openid="scan-openid", nickname="扫码观众")
    user, _ = links.ensure_subscriber_identity(db, subscriber)

    db.add(
        WechatMessage(
            account_id=account.id,
            openid="scan-openid",
            msg_id="msg-known",
            direction="in",
            msg_type="text",
            content="hello",
            event="",
            status="received",
            created_at=datetime(2026, 10, 27, 10, 0, 0),
        )
    )
    db.add(
        WechatMessage(
            account_id=account.id,
            openid="unknown-openid",
            msg_id="msg-unknown",
            direction="in",
            msg_type="text",
            content="hello",
            event="",
            status="received",
            created_at=datetime(2026, 10, 27, 10, 1, 0),
        )
    )
    qrcode = WechatQrcode(
        account_id=account.id,
        user_id=admin.id,
        name="测试渠道",
        channel="test-channel",
        scene_str="scene-1",
    )
    db.add(qrcode)
    db.commit()
    db.refresh(qrcode)
    known_hash = hashlib.sha256(f"{account.app_id}:scan-openid".encode("utf-8")).hexdigest()
    unknown_hash = hashlib.sha256(f"{account.app_id}:unknown-openid".encode("utf-8")).hexdigest()
    db.add_all(
        [
            WechatQrcodeEvent(
                account_id=account.id,
                qrcode_id=qrcode.id,
                openid_hash=known_hash,
                openid_masked="known****",
                event_type="scan",
                created_at=datetime(2026, 10, 27, 10, 2, 0),
            ),
            WechatQrcodeEvent(
                account_id=account.id,
                qrcode_id=qrcode.id,
                openid_hash=unknown_hash,
                openid_masked="unknown****",
                event_type="scan",
                created_at=datetime(2026, 10, 27, 10, 3, 0),
            ),
        ]
    )
    db.commit()

    messages = message_service.list_messages(db, page_size=10)
    by_msg = {item["msg_id"]: item for item in messages["items"]}
    assert by_msg["msg-known"]["uid"] == user.uid
    assert by_msg["msg-unknown"]["uid"] is None

    stats = qrcode_service.qrcode_stats(
        db,
        admin,
        qrcode,
        date_from="2026-10-27",
        date_to="2026-10-27",
        page_size=10,
    )
    events = {item["openid_masked"]: item for item in stats["events"]["items"]}
    assert events["known****"]["uid"] == user.uid
    assert events["unknown****"]["uid"] is None


def test_attach_uids_uses_remark_name_first(db):
    profile, _ = links.ensure_identity(
        db, source=links.SOURCE_OFFICIAL, account_id=9, openid_hash="c" * 64, username="昵称"
    )
    links.set_display_name(db, uid=profile.uid, display_name="备注名", actor_user_id=None)
    payload = {
        "items": [
            {
                "display_name": "昵称",
                "sources": [
                    {"channel": "official", "account_id": 9, "openid_hash": "c" * 64}
                ],
            }
        ]
    }

    result = audience_service.attach_uids_to_users(db, payload)

    item = result["items"][0]
    assert item["uid"] == profile.uid
    assert item["remark"] == "备注名"
    assert item["display_name"] == "备注名"


def test_attach_uids_keeps_display_name_without_remark(db):
    profile, _ = links.ensure_identity(
        db, source=links.SOURCE_OFFICIAL, account_id=9, openid_hash="d" * 64, username="昵称"
    )
    payload = {
        "items": [
            {
                "display_name": "昵称",
                "sources": [
                    {"channel": "official", "account_id": 9, "openid_hash": "d" * 64}
                ],
            }
        ]
    }

    result = audience_service.attach_uids_to_users(db, payload)

    item = result["items"][0]
    assert item["uid"] == profile.uid
    assert item["remark"] == ""
    assert item["display_name"] == "昵称"


def test_list_audience_sorts_by_created_and_last_seen(db):
    from datetime import datetime, timezone

    early = UnifiedUser(
        uid="GZEARLY0",
        display_name="早建档",
        status="active",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        last_seen_at=datetime(2026, 7, 1, tzinfo=timezone.utc),
    )
    late = UnifiedUser(
        uid="GZLATE00",
        display_name="晚建档",
        status="active",
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        last_seen_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
    )
    db.add_all([early, late])
    db.commit()

    by_first_desc = audience_service.list_audience(db, sort="first_seen", order="desc")
    assert [item["uid"] for item in by_first_desc["items"]][:2] == ["GZLATE00", "GZEARLY0"]

    by_first_asc = audience_service.list_audience(db, sort="first_seen", order="asc")
    assert [item["uid"] for item in by_first_asc["items"]][:2] == ["GZEARLY0", "GZLATE00"]

    by_last_desc = audience_service.list_audience(db, sort="last_seen", order="desc")
    assert [item["uid"] for item in by_last_desc["items"]][:2] == ["GZEARLY0", "GZLATE00"]
    assert by_last_desc["items"][0]["first_seen_at"]
