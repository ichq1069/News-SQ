from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.api import keyword_collect as keyword_api
from backend.app.core.database import Base, get_db
from backend.app.core.deps import get_current_user
from backend.app.models import (
    AccountCookieVersion,
    CollectPreference,
    KeywordCollectRun,
    KeywordCollectTask,
    Note,
    NoteAsset,
    PlatformAccount,
    User,
)

COVER_URL = (
    "http://sns-webpic-qc.xhscdn.com/202701012126/2c71b50c669c9acbc10ac574f9d6c32a/"
    "notes_pre_post/1040g3k0329ffeutoke0g5pgaabtiptqg4p7ourg!nc_n_webp_mw_1"
)
IMG2_URL = (
    "http://sns-webpic-qc.xhscdn.com/202701012126/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/"
    "notes_pre_post/1040g3k0329ffeutoke0g5pgaabtiptqg4p7ourg2!nc_n_webp_mw_1"
)


def _seed(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'kc.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    user = User(username="kc", password_hash="x", role="admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    acc = PlatformAccount(user_id=user.id, platform="xhs", sub_type="pc", status="active", nickname="tester")
    db.add(acc)
    db.commit()
    db.refresh(acc)
    db.add(AccountCookieVersion(platform_account_id=acc.id, encrypted_cookies="a=1"))
    db.commit()
    ids = (int(user.id), int(acc.id))
    db.close()
    return Session, ids[0], ids[1]


def _homefeed_item(note_id: str, title: str, *, video: bool = False):
    """首页推荐卡片形态：只有 cover，没有 image_list。"""
    card = {
        "type": "video" if video else "normal",
        "display_title": title,
        "user": {"nickname": "作者V" if video else "作者I", "user_id": "u-1"},
        "cover": {"url_default": COVER_URL},
    }
    if video:
        card["video"] = {"capa": {"duration": 12}}
    return {"id": note_id, "model_type": "note", "xsec_token": "tok-1", "note_card": card}


def _detail_payload(note_id: str, title: str, image_urls: list[str], *, video: bool = False):
    card = {
        "type": "video" if video else "normal",
        "display_title": title,
        "desc": "详情正文",
        "user": {"nickname": "作者V" if video else "作者I", "user_id": "u-1"},
        "image_list": [{"url_default": url} for url in image_urls],
        "cover": {"url_default": image_urls[0] if image_urls else COVER_URL},
    }
    return {"data": {"items": [{"id": note_id, "model_type": "note", "note_card": card}]}}


def test_run_keyword_task_homefeed_collects_and_saves_notes(tmp_path, monkeypatch):
    from backend.app.services import keyword_collect_service as svc

    Session, user_id, acc_id = _seed(tmp_path)
    db = Session()
    task = KeywordCollectTask(
        user_id=user_id,
        name="首页",
        platform_account_id=acc_id,
        keywords=[],
        collect_mode="homefeed",
        homefeed_category="homefeed.fitness_v3",
        interval_minutes=60,
        max_notes_per_keyword=20,
        enabled=1,
    )
    db.add(task)
    db.commit()
    task_id = task.id
    db.close()

    monkeypatch.setattr(svc, "SessionLocal", Session)
    monkeypatch.setattr("backend.app.core.security.decrypt_text", lambda value: value)

    feed_calls: list[tuple] = []
    detail_calls: list[str] = []

    class FakeAdapter:
        def get_homefeed_recommend(self, category, cursor_score="", refresh_type=1, note_index=0, **kwargs):
            feed_calls.append((category, cursor_score, refresh_type, note_index))
            if not cursor_score:
                return True, "成功", {
                    "data": {
                        "cursor_score": "cursor-1",
                        "items": [
                            _homefeed_item("hf-1", "首页图文"),
                            _homefeed_item("hf-2", "首页视频", video=True),
                        ],
                    }
                }
            return True, "成功", {"data": {"cursor_score": "cursor-2", "items": []}}

        def get_note_info(self, url, timeout=None):
            detail_calls.append(url)
            if "hf-1" in url:
                return True, "成功", _detail_payload("hf-1", "首页图文", [COVER_URL, IMG2_URL])
            return True, "成功", _detail_payload("hf-2", "首页视频", [COVER_URL], video=True)

    monkeypatch.setattr(
        "backend.app.api.platforms.xhs.pc.get_xhs_pc_api_adapter_factory",
        lambda: (lambda cookies: FakeAdapter()),
    )

    summary = svc.run_keyword_task_once(task_id)
    assert summary["added"] == 2
    assert summary["failed"] == 0
    assert summary["keywords"][0]["keyword"] == "首页推荐·健身"
    # 第 1 页 refresh_type=1；第 2 页沿 cursor 续翻 refresh_type=3
    assert feed_calls[0][0] == "homefeed.fitness_v3" and feed_calls[0][2] == 1
    assert feed_calls[1][1] == "cursor-1" and feed_calls[1][2] == 3 and feed_calls[1][3] == 2
    # 新笔记补拉详情，URL 带 xsec_token 与 pc_feed 来源
    assert len(detail_calls) == 2
    assert "xsec_token=tok-1" in detail_calls[0] and "xsec_source=pc_feed" in detail_calls[0]

    db = Session()
    notes = db.scalars(select(Note).where(Note.user_id == user_id).order_by(Note.id)).all()
    assert [n.note_id for n in notes] == ["hf-1", "hf-2"]
    assert all(n.source == "keyword" for n in notes)
    # 首页图文：详情补全为 2 张图，URL 清洗为 ci 无水印形态
    assets = db.scalars(select(NoteAsset).where(NoteAsset.note_id == notes[0].id)).all()
    assert len(assets) == 2
    assert "ci.xiaohongshu.com/notes_pre_post/1040g3k0329ffeutoke0g5pgaabtiptqg4p7ourg?" in assets[0].url
    # 首页视频：至少保存封面图
    video_assets = db.scalars(select(NoteAsset).where(NoteAsset.note_id == notes[1].id)).all()
    assert len(video_assets) == 1
    assert notes[0].raw_json.get("note_card", {}).get("display_title") == "首页图文"
    assert notes[0].raw_json.get("_collect_kind") == "homefeed"
    runs = db.scalars(select(KeywordCollectRun).where(KeywordCollectRun.task_id == task_id)).all()
    assert len(runs) == 1
    assert runs[0].keyword == "首页推荐·健身"
    assert runs[0].details.get("collect_kind") == "homefeed"
    assert runs[0].details.get("category") == "homefeed.fitness_v3"
    assert [s["note_id"] for s in runs[0].details.get("added_samples")] == ["hf-1", "hf-2"]
    db.close()


def test_run_keyword_task_both_runs_homefeed_and_keywords(tmp_path, monkeypatch):
    from backend.app.services import keyword_collect_service as svc

    Session, user_id, acc_id = _seed(tmp_path)
    db = Session()
    task = KeywordCollectTask(
        user_id=user_id,
        name="混合",
        platform_account_id=acc_id,
        keywords=["健身"],
        collect_mode="both",
        homefeed_category="homefeed_recommend",
        interval_minutes=60,
        max_notes_per_keyword=20,
        enabled=1,
    )
    db.add(task)
    db.commit()
    task_id = task.id
    db.close()

    monkeypatch.setattr(svc, "SessionLocal", Session)
    monkeypatch.setattr("backend.app.core.security.decrypt_text", lambda value: value)
    kinds: list[str] = []

    class FakeAdapter:
        def get_homefeed_recommend(self, category, cursor_score="", refresh_type=1, note_index=0, **kwargs):
            kinds.append(f"homefeed:{category}")
            return True, "成功", {
                "data": {
                    "cursor_score": "",
                    "items": [
                        _homefeed_item("hf-1", "健身首页1"),
                        _homefeed_item("hf-2", "无关推荐"),
                    ],
                }
            }

        def get_note_info(self, url, timeout=None):
            if "hf-1" in url:
                return True, "成功", _detail_payload("hf-1", "健身首页1", [COVER_URL])
            if "hf-2" in url:
                return True, "成功", _detail_payload("hf-2", "无关推荐", [COVER_URL])
            return True, "成功", _detail_payload("kw-1", "搜索1", [COVER_URL])

        def search_note(self, keyword, page=1, **kwargs):
            kinds.append(f"search:{keyword}:{page}")
            return True, "成功", {
                "data": {
                    "has_more": False,
                    "items": [_homefeed_item("kw-1", "搜索1")],
                }
            }

    monkeypatch.setattr(
        "backend.app.api.platforms.xhs.pc.get_xhs_pc_api_adapter_factory",
        lambda: (lambda cookies: FakeAdapter()),
    )

    summary = svc.run_keyword_task_once(task_id)
    assert summary["added"] == 2
    assert kinds == ["homefeed:homefeed_recommend", "search:健身:1"]
    db = Session()
    runs = db.scalars(select(KeywordCollectRun).where(KeywordCollectRun.task_id == task_id).order_by(KeywordCollectRun.id)).all()
    assert [r.keyword for r in runs] == ["首页推荐·推荐", "健身"]
    assert [r.details.get("collect_kind") for r in runs] == ["homefeed", "keyword"]
    # 两者都采：首页推荐中与关键词无关的笔记被过滤，只保留相关项
    assert runs[0].added == 1 and runs[0].skipped == 1
    assert runs[0].details.get("skip_reasons", {}).get("keyword_mismatch") == 1
    assert [s["note_id"] for s in runs[0].details.get("added_samples")] == ["hf-1"]
    assert runs[1].added == 1
    db.close()


@pytest.fixture()
def api_client(tmp_path):
    Session, user_id, acc_id = _seed(tmp_path)
    app = FastAPI()
    app.include_router(keyword_api.router, prefix="/api")

    def override_db():
        yield Session()

    def current_user():
        s = Session()
        try:
            return s.get(User, user_id)
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = current_user
    with TestClient(app) as client:
        yield {"client": client, "user_id": user_id, "account_id": acc_id, "Session": Session}


def test_preference_ai_budget_exhausted_rejects_homefeed_only(tmp_path):
    from backend.app.services.collect_preference import evaluate_candidate

    Session, user_id, _acc_id = _seed(tmp_path)
    db = Session()
    pref = CollectPreference(
        user_id=user_id,
        enabled=True,
        rule_enabled=False,
        ai_enabled=True,
        min_score=40,
        profile_version=1,
        profile_json={"summary": "只保留男生写真", "positive_themes": ["男生写真"], "negative_themes": ["明星八卦"]},
    )
    note = {"note_id": "n-budget-1", "title": "明星八卦", "content": "", "author_name": "", "platform": "xhs"}
    homefeed_verdict = evaluate_candidate(
        db, pref, note=note, ai_budget={"remaining": 0}, budget_fallback="reject"
    )
    assert homefeed_verdict["decision"] == "reject"
    assert homefeed_verdict["source"] == "ai_budget"
    keyword_verdict = evaluate_candidate(db, pref, note=note, ai_budget={"remaining": 0})
    assert keyword_verdict["decision"] == "keep"
    assert keyword_verdict["source"] == "ai_budget"
    db.close()


def test_keyword_terms_match_partial_note_title():
    from backend.app.services.keyword_collect_service import _keyword_terms, _matches_keywords

    terms = _keyword_terms(["黑皮体育生", "男生写真"])
    assert _matches_keywords({"title": "又帅又能打的篮球体育生", "content": "", "author_name": "", "raw": {}}, terms)
    assert _matches_keywords({"title": "男生日常写真合集", "content": "", "author_name": "", "raw": {}}, terms)
    assert not _matches_keywords({"title": "今天天气真好", "content": "", "author_name": "", "raw": {}}, terms)


def test_run_now_returns_immediately_and_blocks_duplicate(api_client, monkeypatch):
    import threading
    import time

    from backend.app.services import keyword_collect_service as svc

    client = api_client["client"]
    acc_id = api_client["account_id"]
    created = client.post(
        "/api/keyword-collect",
        json={
            "name": "立即执行",
            "platform_account_id": acc_id,
            "keywords": ["健身"],
            "collect_mode": "keyword",
        },
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["id"]

    detail = client.get(f"/api/keyword-collect/{task_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == task_id

    entered = threading.Event()
    release = threading.Event()

    def fake_run(tid, *, _claimed=False):
        entered.set()
        release.wait(3)
        return {"added": 0, "skipped": 0, "failed": 0, "keywords": []}

    monkeypatch.setattr(svc, "run_keyword_task_once", fake_run)
    started_at = time.time()
    first = client.post(f"/api/keyword-collect/{task_id}/run-now")
    elapsed = time.time() - started_at
    assert first.status_code == 200
    assert first.json().get("started") is True
    assert first.json().get("running") is True
    assert elapsed < 1.0
    assert entered.wait(1.0)

    second = client.post(f"/api/keyword-collect/{task_id}/run-now")
    assert second.status_code == 200
    assert second.json().get("started") is False
    assert second.json().get("running") is True

    release.set()
    for _ in range(40):
        if not svc.is_keyword_task_running(task_id):
            break
        time.sleep(0.05)
    assert not svc.is_keyword_task_running(task_id)


def test_keyword_collect_api_accepts_homefeed_without_keywords(api_client):
    client = api_client["client"]
    acc_id = api_client["account_id"]
    resp = client.post(
        "/api/keyword-collect",
        json={
            "name": "首页推荐任务",
            "platform_account_id": acc_id,
            "keywords": [],
            "collect_mode": "homefeed",
            "homefeed_category": "homefeed.fitness_v3",
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["collect_mode"] == "homefeed"
    assert data["homefeed_category"] == "homefeed.fitness_v3"
    assert data["keywords"] == []

    bad = client.post(
        "/api/keyword-collect",
        json={"platform_account_id": acc_id, "keywords": [], "collect_mode": "keyword"},
    )
    assert bad.status_code == 400
    bad2 = client.post(
        "/api/keyword-collect",
        json={"platform_account_id": acc_id, "keywords": [], "collect_mode": "both"},
    )
    assert bad2.status_code == 400
