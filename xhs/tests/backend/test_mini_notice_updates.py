from __future__ import annotations

import time
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api.ai import get_text_ai_client
from backend.app.api.wechat import mini_notice_router
from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.core.time import shanghai_now
from backend.app.models import (
    ModelConfig,
    User,
    WechatAlbumBinding,
    WechatMiniAdFailCode,
    WechatMiniImageDownload,
    WechatMiniUser,
)
from backend.app.services import ai_service
from backend.app.services.background_tasks import task_manager
from backend.app.services.wechat import broken_images, image_detail, mini as mini_service, mini_notices, mini_segments
from backend.app.services.wechat import sources as stb_sources


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'notice-updates.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _admin(db, username="admin1") -> User:
    row = User(username=username, password_hash="x", role="admin")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _mini_user(db, uid: str, *, last_login_at=None) -> WechatMiniUser:
    row = WechatMiniUser(
        uid=uid,
        mini_openid_hash=f"hash-{uid}",
        nickname=f"昵称{uid}",
        last_login_at=last_login_at,
        created_at=shanghai_now() - timedelta(days=10),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_segment_scope_notice_covers_later_login(db):
    _mini_user(db, "GZ93001", last_login_at=shanghai_now())
    later = _mini_user(db, "GZ93002", last_login_at=None)
    admin = _admin(db)
    created = mini_notices.create_notice(
        db,
        {
            "title": "今日签到提醒",
            "body": "今天签到可领积分。",
            "scope": "segment",
            "target_segments": ["dau"],
            "show_inbox": True,
            "show_popup": True,
        },
        created_by=admin.id,
    )
    assert created["scope"] == "segment"
    assert created["target_segments"] == ["dau"]
    assert created["target_group_ids"] == []
    notice_id = created["id"]

    assert mini_notices.list_inbox(db, later.id)["total"] == 0
    assert mini_notices.unread_count(db, later.id)["unread"] == 0
    assert mini_notices.list_popup(db, later.id)["items"] == []

    # 今日登录分群为动态范围：稍后登录的用户也能命中这条通知
    later.last_login_at = shanghai_now()
    db.commit()
    inbox = mini_notices.list_inbox(db, later.id)
    assert [item["id"] for item in inbox["items"]] == [notice_id]
    assert mini_notices.unread_count(db, later.id)["unread"] == 1
    assert [item["id"] for item in mini_notices.list_popup(db, later.id)["items"]] == [notice_id]

    other = _mini_user(db, "GZ93003", last_login_at=None)
    assert mini_notices.list_inbox(db, other.id)["total"] == 0


def test_admin_targets_include_segments(db):
    _mini_user(db, "GZ93201", last_login_at=shanghai_now())
    targets = mini_notices.admin_targets(db)
    keys = {item["key"] for item in targets["segments"]}
    assert "dau" in keys and "total" in keys


def test_segment_send_notice_auto_repeat_and_snapshot(db):
    current = _mini_user(db, "GZ93101", last_login_at=shanghai_now())
    later = _mini_user(db, "GZ93102", last_login_at=None)
    admin = _admin(db)
    result = mini_segments.send_notice(
        db,
        "dau",
        {
            "title": "今日登录有礼",
            "body": "今日登录即可查看。",
            "show_inbox": True,
            "show_popup": False,
            "auto_repeat": True,
        },
        created_by=admin.id,
    )
    assert result["scope"] == "segment"
    assert result["recipients"] == 1
    assert result["auto_repeat"] is True
    assert result["covers_later_today"] is True
    later.last_login_at = shanghai_now()
    db.commit()
    assert mini_notices.list_inbox(db, later.id)["total"] == 1

    # 关闭覆盖后续登录时保持快照模式
    other = _mini_user(db, "GZ93103", last_login_at=shanghai_now())
    untouched = _mini_user(db, "GZ93104", last_login_at=None)
    snapshot = mini_segments.send_notice(
        db,
        "dau",
        {
            "title": "当前用户专享",
            "body": "只发给发送时的分群用户。",
            "show_inbox": True,
            "show_popup": False,
            "auto_repeat": False,
        },
        created_by=admin.id,
    )
    assert snapshot["scope"] == "users"
    assert snapshot["auto_repeat"] is False
    untouched.last_login_at = shanghai_now()
    db.commit()
    untouched_titles = [item["title"] for item in mini_notices.list_inbox(db, untouched.id)["items"]]
    assert "当前用户专享" not in untouched_titles
    other_titles = [item["title"] for item in mini_notices.list_inbox(db, other.id)["items"]]
    assert "当前用户专享" in other_titles
    assert current.id != other.id

    with pytest.raises(ValueError):
        mini_segments.send_notice(
            db,
            "silent_30",
            {"title": "x", "body": "y", "auto_repeat": True},
            created_by=admin.id,
        )


class _FakeAiClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def compose_mini_notice(self, **kwargs):
        self.calls.append(kwargs)
        return {"title": "AI 标题", "body": "AI 编写的通知正文"}


def test_parse_mini_notice_content():
    assert ai_service._parse_mini_notice_content("""```json
{"title":"标题","body":"正文"}
```""") == {
        "title": "标题",
        "body": "正文",
    }
    assert ai_service._parse_mini_notice_content("标题：周末有礼\n正文：周末登录即可领取积分。") == {
        "title": "周末有礼",
        "body": "周末登录即可领取积分。",
    }
    with pytest.raises(ValueError):
        ai_service._parse_mini_notice_content("没有结构化内容")


def test_ai_compose_notice_endpoint(db):
    admin = _admin(db, "admin-ai")
    db.add(
        ModelConfig(
            user_id=admin.id,
            name="测试文本模型",
            model_type="text",
            provider="test",
            model_name="test-text",
            base_url="http://example.invalid",
            encrypted_api_key="",
            is_default=True,
        )
    )
    db.commit()
    app = FastAPI()
    app.include_router(mini_notice_router.router, prefix="/api")

    def override_db():
        yield db

    fake = _FakeAiClient()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_text_ai_client] = lambda: fake
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {create_access_token(admin.id)}"}
    resp = client.post(
        "/api/wechat/mini-admin/notices/ai-compose",
        headers=headers,
        json={"prompt": "提醒签到", "segment_label": "今日登录"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"title": "AI 标题", "body": "AI 编写的通知正文"}
    assert fake.calls and fake.calls[0]["prompt"] == "提醒签到"
    assert fake.calls[0]["segment_label"] == "今日登录"

    empty = client.post("/api/wechat/mini-admin/notices/ai-compose", headers=headers, json={})
    assert empty.status_code == 400


def test_download_stats_adds_nickname_and_trend(db):
    user = _mini_user(db, "GZ93301", last_login_at=shanghai_now())
    now = shanghai_now()
    db.add_all(
        [
            WechatMiniImageDownload(
                account_id=1,
                binding_id=1,
                album_id="alb",
                image_id="img1",
                image_url="https://example.com/a.jpg",
                thumb="",
                filename="a.jpg",
                uid=user.id,
                group_ids=[],
                created_at=now,
            ),
            WechatMiniImageDownload(
                account_id=1,
                binding_id=1,
                album_id="alb",
                image_id="img1",
                image_url="https://example.com/a.jpg",
                thumb="",
                filename="a.jpg",
                uid=user.id,
                group_ids=[],
                created_at=now - timedelta(days=1),
            ),
        ]
    )
    db.commit()
    data = image_detail.download_stats(db, 1, days=7)
    assert data["total"] == 2
    assert data["records"][0]["user_nickname"] == user.nickname
    assert data["trend"][-1]["day"] == now.date().isoformat()
    assert data["trend"][-1]["count"] == 1
    assert sum(item["count"] for item in data["trend"]) == 2
    days = [item["day"] for item in data["trend"]]
    assert days == sorted(days)


def _wait_task(task_id: str, timeout: float = 3.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        task = task_manager.get(task_id)
        if task and task["state"] != "running":
            return task
        time.sleep(0.02)
    raise AssertionError("后台任务超时未完成")


def test_broken_scan_and_refresh_background_tasks(db, monkeypatch):
    binding = WechatAlbumBinding(account_id=1, album_id="a" * 24, album_name="测试相册", enabled=True)
    db.add(binding)
    db.commit()
    db.refresh(binding)
    calls = {"list": 0, "refresh": []}

    def fake_broken(album_id, *, access_token="", page=1, limit=50, raise_on_error=False):
        calls["list"] += 1
        if page == 1:
            return {
                "total": 2,
                "images": [
                    {"_id": "b" * 24, "url": "/uploads/x.jpg", "thumb": "/uploads/t.jpg"},
                    {"_id": "c" * 24, "url": "https://example.com/c.jpg"},
                ],
            }
        return {"total": 2, "images": []}

    def fake_refresh(album_id, image_id):
        calls["refresh"].append(image_id)
        if image_id == "c" * 24:
            raise RuntimeError("恢复失败")
        return {"url": "https://example.com/new.jpg"}

    monkeypatch.setattr(stb_sources, "stb_broken_images", fake_broken)
    monkeypatch.setattr(stb_sources, "refresh_stb_image", fake_refresh)

    started = broken_images.start_scan(broken_images.list_bindings(db))
    scan_task = _wait_task(started["task"]["id"])
    assert scan_task["state"] == "done"
    assert scan_task["result"]["total"] == 2
    snap = broken_images.latest_scan()
    assert snap["total"] == 2
    assert snap["items"][0]["binding_id"] == binding.id

    listed = broken_images.list_broken_images(db, binding.id)
    assert listed["total"] == 2
    assert listed["items"][0]["url"].startswith("http")

    started_refresh = broken_images.start_refresh(db, binding.id)
    refresh_task = _wait_task(started_refresh["task"]["id"])
    assert refresh_task["state"] == "done"
    assert refresh_task["result"] == {"restored": 1, "failed": 1}
    assert set(calls["refresh"]) == {"b" * 24, "c" * 24}

def test_ad_fail_codes_include_user_nickname(db):
    binding = WechatAlbumBinding(account_id=1, album_id="d" * 24, album_name="测试相册", enabled=True)
    db.add(binding)
    db.commit()
    db.refresh(binding)
    user = _mini_user(db, "GZ93401", last_login_at=shanghai_now())
    db.add(
        WechatMiniAdFailCode(
            subject_hash=user.mini_openid_hash,
            binding_id=binding.id,
            day_key="2026-12-21",
            code_hint="ab12",
            status="issued",
            ad_unit_id="ad-unit",
            scene="",
            error="",
            code_hash="codehash-001",
            expires_at=shanghai_now() + timedelta(hours=1),
        )
    )
    db.commit()
    items = mini_service.list_ad_fail_codes(db, 1, day_key="2026-12-21")
    assert items
    assert items[0]["user_uid"] == user.uid
    assert items[0]["user_nickname"] == user.nickname
