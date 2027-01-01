from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import CollectPreference, CollectPreferenceDecision, ModelConfig, Note, User
from backend.app.services import collect_preference as pref_service


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'pref.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _user(db):
    user = User(username="pref", password_hash="x", role="admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _note(db, user_id, note_id, title, author, *, deleted=False):
    from backend.app.core.time import shanghai_now

    row = Note(
        user_id=user_id,
        platform="xhs",
        note_id=note_id,
        title=title,
        author_name=author,
        deleted_at=shanghai_now() if deleted else None,
    )
    db.add(row)
    return row


def test_learn_rules_and_rule_filter(db):
    user = _user(db)
    # 15 篇保留的「少年感写真」→ 正向词
    for i in range(15):
        _note(db, user.id, f"keep-{i}", f"少年感写真 {i}", f"好作者{i % 3}")
    # 4 篇已删的「婚纱照」→ 负向词（作者各不相同，避免命中作者规则）
    for i in range(4):
        _note(db, user.id, f"neg-{i}", f"婚纱照 样片 {i}", f"婚纱作者{i}", deleted=True)
    # 3 篇已删 + 0 保留的同一作者 → 屏蔽作者
    for i in range(3):
        _note(db, user.id, f"bad-{i}", f"随机内容 {i}", "噪声作者", deleted=True)
    db.commit()

    pref = pref_service.get_or_create_preference(db, user.id)
    pref_service.learn_rules(db, pref)
    assert any(item["name"] == "噪声作者" for item in pref.blocked_authors)
    assert any(item["term"] == "婚纱照" for item in pref.negative_terms)
    assert any(item["term"] == "少年感" for item in pref.positive_terms)
    assert pref.stats["kept"] == 15 and pref.stats["deleted"] == 7

    blocked_author = pref_service.evaluate_candidate(
        db, pref, note={"note_id": "x1", "title": "随便发发", "content": "", "author_name": "噪声作者", "platform": "xhs"}
    )
    assert blocked_author["decision"] == "reject" and blocked_author["source"] == "rule"
    assert "屏蔽作者" in blocked_author["reason"]

    blocked_term = pref_service.evaluate_candidate(
        db, pref, note={"note_id": "x2", "title": "本地婚纱照样片分享", "content": "", "author_name": "路人甲", "platform": "xhs"}
    )
    assert blocked_term["decision"] == "reject" and "负向词" in blocked_term["reason"]

    keep = pref_service.evaluate_candidate(
        db, pref, note={"note_id": "x3", "title": "少年感写真分享", "content": "", "author_name": "好作者0", "platform": "xhs"}
    )
    assert keep["decision"] == "keep"


def test_ai_profile_build_and_judge_with_cache(db, monkeypatch):
    user = _user(db)
    for i in range(6):
        _note(db, user.id, f"k-{i}", f"少年感写真 {i}", "好作者")
    for i in range(4):
        _note(db, user.id, f"d-{i}", f"AI 提示词教程 {i}", "教程号", deleted=True)
    db.commit()
    pref = pref_service.get_or_create_preference(db, user.id)

    calls: list[str] = []

    def fake_complete(db_arg, user_id, system_prompt, user_prompt, *, temperature=0.2):
        calls.append(user_prompt)
        if "内容采集偏好分析助手" in system_prompt:
            return '{"summary":"喜欢少年感男生写真，不要 AI 教程类内容","positive_themes":["少年感写真","男生摄影"],"negative_themes":["AI 提示词","教程"]}'
        if "标题：AI 提示词" in user_prompt:
            return '{"decision":"reject","score":15,"reason":"AI 教程与偏好无关"}'
        return '{"decision":"keep","score":88,"reason":"符合少年感写真"}'

    monkeypatch.setattr(pref_service, "_ai_complete", fake_complete)

    assert pref_service.build_profile(db, pref, force=True) is True
    assert pref.profile_version == 1
    assert "少年感" in pref.profile_text
    assert pref.profile_json["negative_themes"] == ["AI 提示词", "教程"]
    # 本用例专测 AI 判别：关闭规则层，避免标题命中刚学到的负向词先被规则拦截
    pref.rule_enabled = False
    db.commit()

    # 第二次非强制构建：画像新鲜且反馈无变化，不重复调用模型
    assert pref_service.build_profile(db, pref, force=False) is False
    profile_calls = len(calls)

    reject = pref_service.evaluate_candidate(
        db,
        pref,
        note={"note_id": "ai-1", "title": "AI 提示词教程合集", "content": "", "author_name": "某人", "platform": "xhs"},
        ai_budget={"remaining": 5},
    )
    assert reject["decision"] == "reject" and reject["source"] == "ai"
    assert reject["score"] == 15
    assert len(calls) == profile_calls + 1

    # 同一笔记再次判定命中缓存，不再调用模型
    again = pref_service.evaluate_candidate(
        db,
        pref,
        note={"note_id": "ai-1", "title": "AI 提示词教程合集", "content": "", "author_name": "某人", "platform": "xhs"},
        ai_budget={"remaining": 5},
    )
    assert again["decision"] == "reject"
    assert len(calls) == profile_calls + 1

    keep = pref_service.evaluate_candidate(
        db,
        pref,
        note={"note_id": "ai-2", "title": "少年感男生写真分享", "content": "", "author_name": "好作者", "platform": "xhs"},
        ai_budget={"remaining": 5},
    )
    assert keep["decision"] == "keep" and keep["score"] == 88
    assert db.scalar(select(CollectPreferenceDecision).where(CollectPreferenceDecision.note_id == "ai-1")) is not None


def test_build_profile_prefers_stb_pushed_samples(db, monkeypatch):
    from backend.app.core.time import shanghai_now

    user = _user(db)
    # 最近保留但未审核的噪声内容
    for i in range(5):
        _note(db, user.id, f"noise-{i}", f"游戏解说 第{i}期", "噪声号")
    # 早期精选推送过 STB 的赛道内容（强正样本）
    for i in range(3):
        row = _note(db, user.id, f"good-{i}", f"少年感男生写真 {i}", "摄影号")
        row.stb_pushed_at = shanghai_now()
    db.commit()
    pref = pref_service.get_or_create_preference(db, user.id)
    captured: dict[str, str] = {}

    def fake_complete(db_arg, user_id, system_prompt, user_prompt, *, temperature=0.2):
        captured["prompt"] = user_prompt
        return '{"summary":"喜欢男生写真","positive_themes":["少年感写真"],"negative_themes":["游戏解说"]}'

    monkeypatch.setattr(pref_service, "_ai_complete", fake_complete)
    assert pref_service.build_profile(db, pref, force=True) is True
    assert "少年感男生写真 0" in captured["prompt"]
    assert "游戏解说 第0期" not in captured["prompt"]


def test_ai_score_below_threshold_rejects_and_budget_limits_calls(db, monkeypatch):
    user = _user(db)
    _note(db, user.id, "k-0", "少年感写真", "好作者")
    db.commit()
    pref = pref_service.get_or_create_preference(db, user.id)
    pref.min_score = 40
    pref.ai_enabled = True
    pref.rule_enabled = False
    pref.profile_version = 1
    pref.profile_json = {"summary": "喜欢少年感写真", "positive_themes": ["少年感"], "negative_themes": ["AI 教程"]}
    db.commit()

    ai_calls: list[str] = []

    def fake_complete(db_arg, user_id, system_prompt, user_prompt, *, temperature=0.2):
        ai_calls.append(user_prompt)
        return '{"decision":"keep","score":25,"reason":"相关性一般"}'

    monkeypatch.setattr(pref_service, "_ai_complete", fake_complete)
    low = pref_service.evaluate_candidate(
        db, pref, note={"note_id": "low-1", "title": "普通内容", "content": "", "author_name": "某人", "platform": "xhs"}, ai_budget={"remaining": 1}
    )
    assert low["decision"] == "reject" and low["source"] == "ai"
    # 预算耗尽后不再调用 AI，直接放行
    budget = {"remaining": 0}
    exhausted = pref_service.evaluate_candidate(
        db, pref, note={"note_id": "low-2", "title": "普通内容2", "content": "", "author_name": "某人", "platform": "xhs"}, ai_budget=budget
    )
    assert exhausted["decision"] == "keep" and exhausted["source"] == "ai_budget"
    assert len(ai_calls) == 1


def test_update_and_serialize_preference(db):
    user = _user(db)
    pref = pref_service.get_or_create_preference(db, user.id)
    pref = pref_service.update_preference(
        db,
        pref,
        {
            "enabled": True,
            "rule_enabled": True,
            "ai_enabled": False,
            "min_score": 55,
            "ai_max_calls_per_run": 10,
            "manual_blocked_authors": [" 某人 ", "某人", ""],
            "manual_negative_terms": ["AI 提示词"],
            "manual_positive_terms": ["少年感"],
        },
    )
    data = pref_service.serialize_preference(db, pref)
    assert data["min_score"] == 55 and data["ai_max_calls_per_run"] == 10
    assert data["ai_enabled"] is False
    assert data["manual_blocked_authors"] == ["某人"]
    assert data["manual_negative_terms"] == ["AI 提示词"]

    rejected = pref_service.evaluate_candidate(
        db, pref, note={"note_id": "m1", "title": "AI 提示词", "content": "", "author_name": "路人", "platform": "xhs"}
    )
    assert rejected["decision"] == "reject" and rejected["source"] == "rule"
