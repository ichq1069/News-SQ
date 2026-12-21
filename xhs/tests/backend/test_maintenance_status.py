from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now
from backend.app.models import WechatMiniFeedback, WechatMiniNotice, WechatMiniUser
from backend.app.services.wechat import mini_notices, mini_segments


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'maintenance-status.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _mini_user(db, uid: str, openid_hash: str = "") -> WechatMiniUser:
    row = WechatMiniUser(
        uid=uid,
        mini_openid_hash=openid_hash or f"hash-{uid}",
        nickname=f"用户{uid}",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _maintenance_hit(db, user: WechatMiniUser, *, created_at=None) -> WechatMiniFeedback:
    row = WechatMiniFeedback(
        user_id=user.id,
        uid=user.uid,
        nickname=user.nickname,
        page="pages/index/index",
        error_type="maintenance_hit",
        error_message="系统升级维护期间请求失败",
        created_at=created_at or (shanghai_now() - timedelta(minutes=2)),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _status_for(payload: dict, user: WechatMiniUser) -> dict:
    for item in payload["items"]:
        if int(item.get("user_id") or 0) == int(user.id) and (item.get("uid") or "") == user.uid:
            return item
    raise AssertionError("用户未出现在受影响列表中")


def test_notice_pickup_action_is_valid(db):
    data = mini_notices._validate_payload(
        db,
        {
            "title": "资料已更新",
            "body": "点击查看最新在线取件内容",
            "scope": "all",
            "show_inbox": True,
            "action_type": "pickup",
        },
    )
    assert data["action_type"] == "pickup"
    created = mini_notices.create_notice(db, data, created_by=1)
    assert created["action_type"] == "pickup"


def test_maintenance_status_ignore_issue_and_legacy_notice(db):
    ignored_user = _mini_user(db, "GZ91001")
    issued_user = _mini_user(db, "GZ91002")
    legacy_user = _mini_user(db, "GZ91003")
    for user in (ignored_user, issued_user, legacy_user):
        _maintenance_hit(db, user)

    initial = mini_segments.maintenance_affected_users(db, days=7)
    assert initial["status_counts"] == {"pending": 3, "issued": 0, "ignored": 0}
    assert _status_for(initial, ignored_user)["status"] == "pending"
    assert _status_for(initial, ignored_user)["status_label"] == "未发放"

    ignored = mini_segments.ignore_maintenance_users(
        db,
        [{"user_id": ignored_user.id, "uid": ignored_user.uid, "nickname": ignored_user.nickname}],
        created_by=7,
    )
    assert ignored["ignored"] == 1
    after_ignore = mini_segments.maintenance_affected_users(db, days=7)
    row = _status_for(after_ignore, ignored_user)
    assert row["status"] == "ignored"
    assert row["status_label"] == "已忽略"
    assert row["handled_at"]

    result = mini_segments.send_gift_to_users(
        db,
        {
            "uids": [issued_user.uid],
            "action": "unlock",
            "quantity": 1,
            "title": "系统升级补偿",
            "body": "因系统升级维护给你带来不便，补偿 1 次解锁次数，请查收。",
            "maintenance_compensation": True,
            "show_popup": False,
        },
        created_by=7,
    )
    assert result["granted"] == 1
    after_issue = mini_segments.maintenance_affected_users(db, days=7)
    assert _status_for(after_issue, issued_user)["status"] == "issued"
    assert _status_for(after_issue, issued_user)["status_label"] == "已发放"

    # 历史已发放（只有“系统升级补偿”站内通知，没有新标记）也要识别为已发放
    db.add(
        WechatMiniNotice(
            title="系统升级补偿",
            body="因系统升级维护给你带来不便，补偿 1 次解锁次数，请查收。",
            scope="users",
            target_user_ids=[legacy_user.id],
            show_popup=False,
            created_at=shanghai_now(),
        )
    )
    db.commit()
    after_legacy = mini_segments.maintenance_affected_users(db, days=7)
    assert _status_for(after_legacy, legacy_user)["status"] == "issued"
    assert after_legacy["status_counts"] == {"pending": 0, "issued": 2, "ignored": 1}

    # 已发放后再次出现新的维护失败，应重新变为未发放
    _maintenance_hit(db, issued_user, created_at=shanghai_now() + timedelta(minutes=1))
    reopened = mini_segments.maintenance_affected_users(db, days=7)
    assert _status_for(reopened, issued_user)["status"] == "pending"
