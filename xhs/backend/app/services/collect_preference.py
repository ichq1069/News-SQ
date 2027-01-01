"""采集偏好学习：从用户已保留/已删除的采集结果中学习规则与 AI 偏好画像，在采集入库前过滤无效内容。"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import timedelta
from typing import Any, Optional

from loguru import logger
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    CollectPreference,
    CollectPreferenceDecision,
    ModelConfig,
    Note,
)

PROFILE_MAX_SAMPLES = 50
PROFILE_MAX_AGE_HOURS = 24
PROFILE_REFRESH_FEEDBACK_STEP = 10
AUTHOR_MIN_TOTAL = 3
AUTHOR_DELETE_RATIO = 0.6
TERM_MIN_DELETED = 4
TERM_MAX_KEEP_RATIO = 0.15
TERM_MIN_TOTAL = 15
TERM_MAX_DELETE_RATIO = 0.03
MAX_LEARNED_TERMS = 30
MAX_LEARNED_AUTHORS = 30
MAX_MANUAL_ITEMS = 100

_STOPWORDS = set(
    "的 了 我 你 他 她 它 是 在 有 不 这 那 一个 什么 怎么 可以 真的 我们 他们 自己 没有 就是 还是 这个 那个 这么 那么 为什么 如何 一起 时候 今天 明天 现在 已经 因为 所以 但是 如果 然后 而且 只是 不是 我的 你的 他的 一些 这种 那种 有点 非常 好像 感觉 知道 觉得 喜欢 分享 推荐 大家 朋友 宝宝 家人们 男生 帅哥 女孩 女生".split()
)
_ASCII_TERM_RE = re.compile(r"^[a-z0-9]{2,12}$")


def _extract_terms(title: str) -> set[str]:
    """从标题提取 2-4 字中文 n-gram 与短英文词，作为规则学习的候选词。"""
    text_value = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", " ", title or "")
    terms: set[str] = set()
    for seg in text_value.split():
        if re.search(r"[\u4e00-\u9fff]", seg):
            length = len(seg)
            for n in (2, 3, 4):
                for i in range(0, max(0, length - n + 1)):
                    gram = seg[i : i + n]
                    if gram not in _STOPWORDS:
                        terms.add(gram)
        else:
            low = seg.lower()
            if _ASCII_TERM_RE.match(low):
                terms.add(low)
    return terms


def get_or_create_preference(db: Session, user_id: int) -> CollectPreference:
    pref = db.scalar(select(CollectPreference).where(CollectPreference.user_id == user_id))
    if pref is not None:
        return pref
    pref = CollectPreference(user_id=user_id)
    db.add(pref)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    pref = db.scalar(select(CollectPreference).where(CollectPreference.user_id == user_id))
    if pref is None:
        raise RuntimeError("采集偏好配置创建失败")
    return pref


def feedback_count(db: Session, user_id: int) -> int:
    """反馈计数：删除笔记/删图/排除/私密整理/推 STB 等人工行为的总量，用于判断是否需要重学画像。"""
    row = db.execute(
        text(
            """
            SELECT
              (SELECT COUNT(*) FROM notes WHERE user_id = :u AND deleted_at IS NOT NULL)
            + (SELECT COUNT(*) FROM note_assets a JOIN notes n ON n.id = a.note_id WHERE n.user_id = :u AND a.deleted_at IS NOT NULL)
            + (SELECT COUNT(*) FROM note_exclusions WHERE user_id = :u)
            + (SELECT COUNT(*) FROM note_assets a JOIN notes n ON n.id = a.note_id WHERE n.user_id = :u AND (a.private_at IS NOT NULL OR a.tidied_at IS NOT NULL))
            + (SELECT COUNT(*) FROM notes WHERE user_id = :u AND stb_pushed_at IS NOT NULL)
            """
        ),
        {"u": user_id},
    ).scalar()
    return int(row or 0)


def learn_rules(db: Session, pref: CollectPreference) -> CollectPreference:
    """从已保留 vs 已删除的小红书笔记中学习：屏蔽作者、负向词、正向词。"""
    rows = db.execute(
        select(Note.title, Note.author_name, Note.deleted_at, Note.stb_pushed_at).where(
            Note.user_id == pref.user_id,
            Note.platform == "xhs",
        )
    ).all()
    author_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    term_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    deleted_total = kept_total = 0
    for title, author, deleted_at, _pushed in rows:
        deleted = deleted_at is not None
        if deleted:
            deleted_total += 1
        else:
            kept_total += 1
        name = (author or "").strip()
        if name:
            author_stats[name][1 if deleted else 0] += 1
        for term in _extract_terms(title or ""):
            term_stats[term][1 if deleted else 0] += 1

    blocked: list[dict[str, Any]] = []
    for name, (kept, deleted) in author_stats.items():
        total = kept + deleted
        if total >= AUTHOR_MIN_TOTAL and deleted / total >= AUTHOR_DELETE_RATIO:
            blocked.append({"name": name, "kept": kept, "deleted": deleted, "ratio": round(deleted / total, 2)})
    blocked.sort(key=lambda item: (-item["deleted"], -item["ratio"]))
    blocked = blocked[:MAX_LEARNED_AUTHORS]

    negative: list[dict[str, Any]] = []
    positive: list[dict[str, Any]] = []
    for term, (kept, deleted) in term_stats.items():
        total = kept + deleted
        if deleted >= TERM_MIN_DELETED and kept <= deleted * TERM_MAX_KEEP_RATIO:
            negative.append({"term": term, "kept": kept, "deleted": deleted})
        if total >= TERM_MIN_TOTAL and deleted <= total * TERM_MAX_DELETE_RATIO:
            positive.append({"term": term, "kept": kept, "deleted": deleted})
    negative.sort(key=lambda item: (-item["deleted"], len(item["term"])))
    positive.sort(key=lambda item: -item["kept"])

    negative_terms: list[dict[str, Any]] = []
    for item in negative:
        term = item["term"]
        if any(term != other["term"] and term in other["term"] for other in negative):
            continue
        negative_terms.append(item)
        if len(negative_terms) >= MAX_LEARNED_TERMS:
            break

    pref.blocked_authors = blocked
    pref.negative_terms = negative_terms
    pref.positive_terms = positive[:MAX_LEARNED_TERMS]
    pref.stats = {
        "xhs_notes": len(rows),
        "kept": kept_total,
        "deleted": deleted_total,
        "blocked_authors": len(blocked),
        "negative_terms": len(negative_terms),
        "positive_terms": len(pref.positive_terms or []),
    }
    pref.rules_updated_at = shanghai_now()
    db.commit()
    return pref


def _text_model_for(db: Session, user_id: int) -> tuple[Optional[ModelConfig], str]:
    from backend.app.core.security import decrypt_text

    config = db.scalar(
        select(ModelConfig).where(
            ModelConfig.user_id == user_id,
            ModelConfig.model_type == "text",
            ModelConfig.is_default.is_(True),
        )
    )
    if config is None:
        config = db.scalar(
            select(ModelConfig)
            .where(ModelConfig.user_id == user_id, ModelConfig.model_type == "text")
            .order_by(ModelConfig.id.asc())
        )
    if config is None or not config.base_url or not config.model_name or not config.encrypted_api_key:
        return None, ""
    try:
        return config, decrypt_text(config.encrypted_api_key)
    except Exception:  # noqa: BLE001
        return None, ""


def _ai_complete(db: Session, user_id: int, system_prompt: str, user_prompt: str, *, temperature: float = 0.2) -> str:
    from backend.app.services.ai_service import OpenAICompatibleTextClient

    config, api_key = _text_model_for(db, user_id)
    if config is None:
        raise RuntimeError("未配置可用的文本模型")
    return OpenAICompatibleTextClient()._complete(
        model_config=config,
        api_key=api_key,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
    )


def _parse_json_object(content: str) -> Optional[dict[str, Any]]:
    raw = (content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        payload = json.loads(raw[start : end + 1])
    except (ValueError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


def build_profile(db: Session, pref: CollectPreference, *, force: bool = False) -> bool:
    """用默认文本模型把最近的保留/删除样本总结成偏好画像；过期或反馈变化达到阈值时自动重建。"""
    now = shanghai_now()
    feedback = feedback_count(db, pref.user_id)
    if not force:
        fresh = pref.profile_updated_at is not None and (now - pref.profile_updated_at) < timedelta(hours=PROFILE_MAX_AGE_HOURS)
        unchanged = (feedback - int(pref.profile_feedback_mark or 0)) < PROFILE_REFRESH_FEEDBACK_STEP
        if pref.profile_text and fresh and unchanged:
            return False

    # 正样本优先取用户精选推送过 STB 的笔记（强正样本，0 删除），没有推送记录时退回最近保留笔记；
    # 不能只取最新保留笔记：最近一轮关键词采集可能混入未审核的噪声内容，会把画像带偏。
    positives: list[str] = []
    pushed_rows = db.execute(
        select(Note.title)
        .where(
            Note.user_id == pref.user_id,
            Note.platform == "xhs",
            Note.deleted_at.is_(None),
            Note.stb_pushed_at.is_not(None),
        )
        .order_by(Note.stb_pushed_at.desc())
        .limit(PROFILE_MAX_SAMPLES)
    ).all()
    for (title,) in pushed_rows:
        value = (title or "").strip()
        if value and value[:60] not in positives:
            positives.append(value[:60])
    if not positives:
        kept_rows = db.execute(
            select(Note.title)
            .where(Note.user_id == pref.user_id, Note.platform == "xhs", Note.deleted_at.is_(None))
            .order_by(Note.id.desc())
            .limit(PROFILE_MAX_SAMPLES)
        ).all()
        for (title,) in kept_rows:
            value = (title or "").strip()
            if value and value[:60] not in positives:
                positives.append(value[:60])

    negatives: list[str] = []
    deleted_rows = db.execute(
        select(Note.title)
        .where(Note.user_id == pref.user_id, Note.platform == "xhs", Note.deleted_at.is_not(None))
        .order_by(Note.deleted_at.desc())
        .limit(PROFILE_MAX_SAMPLES)
    ).all()
    for (title,) in deleted_rows:
        value = (title or "").strip()
        if value and value[:60] not in negatives:
            negatives.append(value[:60])
    if not positives and not negatives:
        return False

    system_prompt = "你是内容采集偏好分析助手。根据用户已精选保留和已删除的小红书笔记样本，总结用户的偏好画像。只输出 JSON，不要输出其他文字。"
    user_prompt = (
        "以下是用户内容库中的小红书笔记标题样本。\n"
        "【用户精选保留 / 推送过的内容（强正样本）】\n"
        + ("\n".join(f"- {item}" for item in positives) or "- （暂无）")
        + "\n\n【用户已删除的内容（负样本）】\n"
        + ("\n".join(f"- {item}" for item in negatives) or "- （暂无）")
        + "\n\n请总结：\n"
        "1. summary：一句话概括用户想要的内容方向与明确不要的内容；\n"
        "2. positive_themes：用户偏好的内容主题/关键词（中文短语数组，5-12 个）；\n"
        "3. negative_themes：用户不喜欢、会删除的内容主题/关键词（中文短语数组，3-12 个）。\n"
        '输出 JSON：{"summary":"...","positive_themes":["..."],"negative_themes":["..."]}'
    )
    try:
        content = _ai_complete(db, pref.user_id, system_prompt, user_prompt, temperature=0.2)
        payload = _parse_json_object(content) or {}
        summary = str(payload.get("summary") or "").strip()
        pos_themes = [str(item).strip() for item in (payload.get("positive_themes") or []) if str(item).strip()][:12]
        neg_themes = [str(item).strip() for item in (payload.get("negative_themes") or []) if str(item).strip()][:12]
        if not summary and not pos_themes and not neg_themes:
            raise ValueError("AI 画像为空")
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"collect preference profile build failed user={pref.user_id}: {exc}")
        return False

    pref.profile_json = {"summary": summary, "positive_themes": pos_themes, "negative_themes": neg_themes}
    text_lines = [summary] if summary else []
    if pos_themes:
        text_lines.append("偏好主题：" + "、".join(pos_themes))
    if neg_themes:
        text_lines.append("不喜欢：" + "、".join(neg_themes))
    pref.profile_text = "\n".join(text_lines)
    pref.profile_version = int(pref.profile_version or 0) + 1
    pref.profile_updated_at = now
    pref.profile_feedback_mark = feedback
    db.commit()
    logger.info(f"collect preference profile rebuilt user={pref.user_id} version={pref.profile_version}")
    return True


def prepare_for_run(db: Session, user_id: int) -> CollectPreference:
    """每轮采集开始前：重学规则；画像过期或反馈变化时重建画像。"""
    pref = get_or_create_preference(db, user_id)
    if not pref.enabled:
        return pref
    if pref.rule_enabled:
        try:
            learn_rules(db, pref)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(f"collect preference learn rules failed user={user_id}: {exc}")
            pref = get_or_create_preference(db, user_id)
    if pref.ai_enabled:
        try:
            build_profile(db, pref)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(f"collect preference build profile failed user={user_id}: {exc}")
            pref = get_or_create_preference(db, user_id)
    return pref


def _term_hit(text_value: str, terms: list[Any]) -> str:
    lower = (text_value or "").lower()
    if not lower:
        return ""
    for item in terms or []:
        term = item.get("term") if isinstance(item, dict) else item
        term = str(term or "").strip()
        if term and term.lower() in lower:
            return term
    return ""


def _author_names(items: list[Any]) -> list[str]:
    names: list[str] = []
    for item in items or []:
        name = item.get("name") if isinstance(item, dict) else item
        name = str(name or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def _judge_with_ai(db: Session, pref: CollectPreference, *, title: str, content: str, author: str, media_type: str = "") -> Optional[dict[str, Any]]:
    profile = pref.profile_json if isinstance(pref.profile_json, dict) else {}
    system_prompt = "你是内容采集筛选助手，判断候选小红书笔记是否值得加入用户的内容库。只输出 JSON，不要输出其他文字。"
    user_prompt = (
        f"用户偏好画像：{profile.get('summary') or pref.profile_text or ''}\n"
        f"偏好主题：{'、'.join(profile.get('positive_themes') or [])}\n"
        f"不喜欢的主题：{'、'.join(profile.get('negative_themes') or [])}\n\n"
        f"候选笔记：\n标题：{title[:80]}\n正文：{content[:200]}\n作者：{author[:40]}\n类型：{media_type or '图文'}\n\n"
        "请判断保留(keep)还是跳过(reject)，给出 0-100 的匹配度分数（越高越相关）和不超过 30 字的理由。\n"
        '输出 JSON：{"decision":"keep 或 reject","score":0-100,"reason":"..."}'
    )
    try:
        content_text = _ai_complete(db, pref.user_id, system_prompt, user_prompt, temperature=0.1)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"collect preference ai judge failed user={pref.user_id}: {exc}")
        return None
    payload = _parse_json_object(content_text)
    if payload is None:
        return None
    decision = str(payload.get("decision") or "").strip().lower()
    try:
        score = int(float(payload.get("score") or 0))
    except (TypeError, ValueError):
        score = 0
    score = max(0, min(100, score))
    if decision not in ("keep", "reject"):
        decision = "keep" if score >= 60 else "reject"
    reason = str(payload.get("reason") or "").strip()[:200]
    return {"decision": decision, "score": score, "reason": reason}


def evaluate_candidate(
    db: Session,
    pref: Optional[CollectPreference],
    *,
    note: dict[str, Any],
    ai_budget: Optional[dict[str, int]] = None,
    budget_fallback: str = "keep",
) -> dict[str, Any]:
    """对候选笔记做偏好过滤：规则层（作者/负向词）优先，其次 AI 文本判别（带缓存）。"""
    if pref is None or not pref.enabled:
        return {"decision": "keep", "source": "off", "reason": "", "score": 100}
    title = str(note.get("title") or "")
    content = str(note.get("content") or "")
    author = str(note.get("author_name") or "").strip()
    platform = str(note.get("platform") or "xhs") or "xhs"
    note_id = str(note.get("note_id") or "")

    if pref.rule_enabled:
        author_lower = author.lower()
        for name in _author_names(pref.blocked_authors) + _author_names(pref.manual_blocked_authors):
            if author_lower and name.lower() == author_lower:
                return {"decision": "reject", "source": "rule", "reason": f"屏蔽作者「{name}」", "score": 0}
        hit = _term_hit(f"{title} {content[:300]}", list(pref.manual_negative_terms or []) + list(pref.negative_terms or []))
        if hit:
            return {"decision": "reject", "source": "rule", "reason": f"命中负向词「{hit}」", "score": 0}

    if (
        pref.ai_enabled
        and note_id
        and int(pref.profile_version or 0) > 0
        and isinstance(pref.profile_json, dict)
        and (pref.profile_json.get("summary") or pref.profile_json.get("positive_themes") or pref.profile_json.get("negative_themes"))
    ):
        version = int(pref.profile_version or 0)
        cached = db.scalar(
            select(CollectPreferenceDecision).where(
                CollectPreferenceDecision.user_id == pref.user_id,
                CollectPreferenceDecision.platform == platform,
                CollectPreferenceDecision.note_id == note_id,
                CollectPreferenceDecision.profile_version == version,
            )
        )
        if cached is None:
            if ai_budget is not None and int(ai_budget.get("remaining", 0)) <= 0:
                if budget_fallback == "reject":
                    return {
                        "decision": "reject",
                        "source": "ai_budget",
                        "reason": "AI 判定配额已用尽",
                        "score": 0,
                    }
                return {"decision": "keep", "source": "ai_budget", "reason": "", "score": 100}
            verdict = _judge_with_ai(db, pref, title=title, content=content, author=author, media_type=str(note.get("media_type") or ""))
            if verdict is None:
                return {"decision": "keep", "source": "ai_error", "reason": "", "score": 100}
            if ai_budget is not None:
                ai_budget["remaining"] = int(ai_budget.get("remaining", 0)) - 1
            cached = CollectPreferenceDecision(
                user_id=pref.user_id,
                platform=platform,
                note_id=note_id,
                profile_version=version,
                decision=verdict["decision"],
                score=int(verdict["score"]),
                reason=verdict["reason"][:255],
                source="ai",
            )
            db.add(cached)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                cached = db.scalar(
                    select(CollectPreferenceDecision).where(
                        CollectPreferenceDecision.user_id == pref.user_id,
                        CollectPreferenceDecision.platform == platform,
                        CollectPreferenceDecision.note_id == note_id,
                        CollectPreferenceDecision.profile_version == version,
                    )
                )
        if cached is not None:
            score = int(cached.score or 0)
            if cached.decision == "reject" or score < int(pref.min_score or 0):
                return {
                    "decision": "reject",
                    "source": "ai",
                    "reason": f"AI 判定低相关（{score} 分）：{cached.reason or ''}".strip(),
                    "score": score,
                }
            return {"decision": "keep", "source": "ai", "reason": cached.reason or "", "score": score}
    return {"decision": "keep", "source": "pass", "reason": "", "score": 100}


def _clean_manual_list(values: Any, *, max_len: int = 64) -> list[str]:
    result: list[str] = []
    if not isinstance(values, list):
        return result
    for raw in values:
        item = str(raw or "").strip()[:max_len]
        if item and item not in result:
            result.append(item)
        if len(result) >= MAX_MANUAL_ITEMS:
            break
    return result


def update_preference(db: Session, pref: CollectPreference, payload: dict[str, Any]) -> CollectPreference:
    if "enabled" in payload:
        pref.enabled = bool(payload.get("enabled"))
    if "rule_enabled" in payload:
        pref.rule_enabled = bool(payload.get("rule_enabled"))
    if "ai_enabled" in payload:
        pref.ai_enabled = bool(payload.get("ai_enabled"))
    if "min_score" in payload:
        try:
            pref.min_score = max(0, min(100, int(payload.get("min_score") or 0)))
        except (TypeError, ValueError):
            pass
    if "ai_max_calls_per_run" in payload:
        try:
            pref.ai_max_calls_per_run = max(1, min(200, int(payload.get("ai_max_calls_per_run") or 25)))
        except (TypeError, ValueError):
            pass
    if "manual_blocked_authors" in payload:
        pref.manual_blocked_authors = _clean_manual_list(payload.get("manual_blocked_authors"), max_len=64)
    if "manual_negative_terms" in payload:
        pref.manual_negative_terms = _clean_manual_list(payload.get("manual_negative_terms"), max_len=64)
    if "manual_positive_terms" in payload:
        pref.manual_positive_terms = _clean_manual_list(payload.get("manual_positive_terms"), max_len=64)
    db.commit()
    db.refresh(pref)
    return pref


def serialize_preference(db: Session, pref: CollectPreference) -> dict[str, Any]:
    feedback = feedback_count(db, pref.user_id)
    return {
        "enabled": bool(pref.enabled),
        "rule_enabled": bool(pref.rule_enabled),
        "ai_enabled": bool(pref.ai_enabled),
        "min_score": int(pref.min_score or 40),
        "ai_max_calls_per_run": int(pref.ai_max_calls_per_run or 25),
        "profile_text": pref.profile_text or "",
        "profile_json": pref.profile_json or {},
        "profile_version": int(pref.profile_version or 0),
        "profile_updated_at": pref.profile_updated_at.isoformat() if pref.profile_updated_at else None,
        "blocked_authors": pref.blocked_authors or [],
        "negative_terms": pref.negative_terms or [],
        "positive_terms": pref.positive_terms or [],
        "manual_blocked_authors": pref.manual_blocked_authors or [],
        "manual_negative_terms": pref.manual_negative_terms or [],
        "manual_positive_terms": pref.manual_positive_terms or [],
        "stats": pref.stats or {},
        "rules_updated_at": pref.rules_updated_at.isoformat() if pref.rules_updated_at else None,
        "feedback_count": feedback,
        "pending_feedback": max(0, feedback - int(pref.profile_feedback_mark or 0)),
    }


def refresh_preference(db: Session, pref: CollectPreference, *, rebuild_profile: bool = True) -> dict[str, Any]:
    if pref.rule_enabled:
        learn_rules(db, pref)
    if rebuild_profile and pref.ai_enabled:
        build_profile(db, pref, force=True)
    db.refresh(pref)
    return serialize_preference(db, pref)
