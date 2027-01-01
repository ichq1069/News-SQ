from __future__ import annotations

import re
import threading
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import KeywordCollectRun, KeywordCollectTask, Note, PlatformAccount
from backend.app.services.note_exclusions import is_note_excluded
from backend.app.services.url_clean import clean_media_url

_running_tasks: set[int] = set()
_running_lock = threading.Lock()


def is_keyword_task_running(task_id: int) -> bool:
    with _running_lock:
        return task_id in _running_tasks


def start_keyword_task_background(task_id: int) -> bool:
    """后台线程执行采集任务；同一任务已有运行时返回 False，避免重复执行。"""
    with _running_lock:
        if task_id in _running_tasks:
            return False
        _running_tasks.add(task_id)

    def _worker() -> None:
        try:
            run_keyword_task_once(task_id, _claimed=True)
        except Exception as exc:  # noqa: BLE001
            logger.error(f"keyword collect task {task_id} background failed: {exc}")
        finally:
            with _running_lock:
                _running_tasks.discard(task_id)

    threading.Thread(target=_worker, name=f"keyword-collect-{task_id}", daemon=True).start()
    return True

# 首页推荐频道兜底名称（频道列表接口失败时用于展示）
HOME_FEED_CHANNELS: dict[str, str] = {
    "homefeed_recommend": "推荐",
    "homefeed.fashion_v3": "穿搭",
    "homefeed.food_v3": "美食",
    "homefeed.cosmetics_v3": "彩妆",
    "homefeed.movie_and_tv_v3": "影视",
    "homefeed.career_v3": "职场",
    "homefeed.love_v3": "情感",
    "homefeed.household_product_v3": "家居",
    "homefeed.gaming_v3": "游戏",
    "homefeed.travel_v3": "旅行",
    "homefeed.fitness_v3": "健身",
    "homefeed.video_v3": "视频",
}


def homefeed_channel_name(category: str) -> str:
    value = str(category or "").strip() or "homefeed_recommend"
    return HOME_FEED_CHANNELS.get(value, value)


def _keyword_terms(keywords: list[str]) -> list[str]:
    """把任务关键词拆成匹配词：完整关键词 + 分词 + 中文二元组，避免首页推荐混入无关内容。"""
    terms: list[str] = []

    def add(value: str) -> None:
        text = str(value or "").strip().lower()
        if len(text) >= 2 and text not in terms:
            terms.append(text)

    for keyword in keywords or []:
        text = str(keyword or "").strip().lower()
        if not text:
            continue
        add(text)
        for word in re.split(r"[\s,，、;；/|]+", text):
            add(word)
            for run in re.findall(r"[\u4e00-\u9fff]+", word):
                if len(run) >= 3:
                    for index in range(len(run) - 1):
                        add(run[index:index + 2])
    return terms


def _matches_keywords(note: dict, terms: list[str]) -> bool:
    if not terms:
        return True
    raw = note.get("raw") if isinstance(note.get("raw"), dict) else {}
    card = raw.get("note_card") if isinstance(raw.get("note_card"), dict) else raw
    parts = [
        str(note.get("title") or ""),
        str(note.get("content") or ""),
        str(note.get("author_name") or ""),
    ]
    for key in ("tag_list", "tags", "topics"):
        value = card.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    parts.append(str(item.get("name") or item.get("tag") or item.get("title") or ""))
                else:
                    parts.append(str(item or ""))
    haystack = " ".join(parts).lower()
    return any(term in haystack for term in terms)


def _normalize_item(raw: dict) -> dict:
    card = raw.get("note_card") if isinstance(raw.get("note_card"), dict) else None
    if not card:
        card = raw.get("note") if isinstance(raw.get("note"), dict) else None
    if card:
        merged = dict(raw)
        merged.update(card)
        merged["id"] = raw.get("id") or card.get("note_id") or card.get("id") or ""
        raw = merged
    display = raw.get("display_title") or raw.get("title") or ""
    note_id = str(raw.get("id") or raw.get("note_id") or "")
    user = raw.get("user") if isinstance(raw.get("user"), dict) else {}
    interact = raw.get("interact_info") if isinstance(raw.get("interact_info"), dict) else {}
    cover = raw.get("cover") if isinstance(raw.get("cover"), dict) else {}
    if not note_id and isinstance(raw.get("xsec_token"), str) and raw.get("note_id"):
        note_id = str(raw.get("note_id"))
    if not note_id:
        note_id = str(raw.get("noteId") or "")
    images = []
    image_list = raw.get("image_list") or raw.get("images") or []
    if isinstance(image_list, list):
        for img in image_list:
            if isinstance(img, dict):
                url = img.get("url_default") or img.get("url") or img.get("original") or img.get("info_list", [{}])[0].get("url", "") if isinstance(img.get("info_list"), list) and img.get("info_list") else img.get("url") or ""
                if not url and isinstance(img.get("info_list"), list) and img.get("info_list"):
                    first = img["info_list"][0] if isinstance(img["info_list"][0], dict) else {}
                    url = first.get("url", "")
                if url:
                    images.append(clean_media_url(str(url)))
            elif isinstance(img, str):
                images.append(clean_media_url(img))
    return {
        "note_id": note_id,
        "title": str(display)[:200],
        "content": str(raw.get("desc") or raw.get("content") or "")[:2000],
        "author_name": str(user.get("nickname") or user.get("nick_name") or raw.get("author_name") or ""),
        "cover_url": clean_media_url(str(cover.get("url_default") or cover.get("url") or "")),
        "video_url": "",
        "image_urls": images,
        "note_url": f"https://www.xiaohongshu.com/explore/{note_id}" if note_id else "",
        "raw": raw,
    }


def _is_login_error(message: str) -> bool:
    text = str(message or "").lower()
    return any(
        key in text
        for key in ("登录已过期", "登录失效", "未登录", "expired", "login required", "not logged in")
    )


def run_keyword_task_once(task_id: int, *, _claimed: bool = False) -> dict:
    """执行一次关键词采集任务：遍历关键词、搜索、保存未保存新笔记。不推 STB。

    绑定的账号失效时，按顺序尝试同用户其它可用的小红书账号，直到全部过期。
    """
    if not _claimed:
        with _running_lock:
            if task_id in _running_tasks:
                return {
                    "added": 0,
                    "skipped": 0,
                    "failed": 0,
                    "keywords": [],
                    "running": True,
                    "message": "任务正在执行中",
                }
            _running_tasks.add(task_id)
    from backend.app.api.notes import _run_note_jobs, _track_author
    from backend.app.api.platforms.xhs.pc import _cookies_to_string, get_xhs_pc_api_adapter_factory
    from backend.app.core.security import decrypt_text
    from backend.app.models import AccountCookieVersion, NoteAsset, User

    def _cookies_for_account(db, account):
        cookie_version = db.scalars(
            select(AccountCookieVersion)
            .where(AccountCookieVersion.platform_account_id == account.id)
            .order_by(AccountCookieVersion.created_at.desc())
        ).first()
        if cookie_version is None:
            raise RuntimeError("account has no cookies")
        return _cookies_to_string(decrypt_text(cookie_version.encrypted_cookies))

    db = SessionLocal()
    summary = {"added": 0, "skipped": 0, "failed": 0, "keywords": []}
    try:
        task = db.get(KeywordCollectTask, task_id)
        if task is None or not int(task.enabled or 0):
            return summary
        primary_account = db.get(PlatformAccount, task.platform_account_id)
        if primary_account is None:
            raise RuntimeError("platform account not found")
        user = db.get(User, task.user_id)
        adapter_factory = get_xhs_pc_api_adapter_factory()

        # 候选账号：优先任务绑定账号，其次同用户、同平台、同类型的其它账号。
        # 已标记 expired 的不再尝试；状态未知的排在 active 之后。
        candidates: list[PlatformAccount] = []
        if str(primary_account.status or "") != "expired":
            candidates.append(primary_account)
        others = db.scalars(
            select(PlatformAccount)
            .where(
                PlatformAccount.user_id == task.user_id,
                PlatformAccount.platform == primary_account.platform,
                PlatformAccount.sub_type == primary_account.sub_type,
                PlatformAccount.id != primary_account.id,
                PlatformAccount.status != "deleted",
            )
            .order_by(PlatformAccount.id.asc())
        ).all()
        others = sorted(others, key=lambda a: 0 if str(a.status or "") == "active" else 1)
        for candidate in others:
            if str(candidate.status or "") != "expired":
                candidates.append(candidate)

        adapter_cache: dict[int, object] = {}

        def _adapter_for(account: PlatformAccount):
            if account.id not in adapter_cache:
                cookies = _cookies_for_account(db, account)
                adapter_cache[account.id] = adapter_factory(cookies)
            return adapter_cache[account.id]

        def _all_expired_message() -> str:
            names = [f"{a.nickname or ('#' + str(a.id))}" for a in [primary_account, *others] if a is not None]
            return f"所有小红书账号均已过期（{'、'.join(names) or '无可用账号'}），请重新登录后再执行"

        keywords = [str(k).strip() for k in (task.keywords or []) if str(k).strip()]
        max_notes = int(task.max_notes_per_keyword or 20)
        mode = str(getattr(task, "collect_mode", "") or "keyword").strip().lower()
        if mode not in ("keyword", "homefeed", "both"):
            mode = "keyword"
        homefeed_category = str(getattr(task, "homefeed_category", "") or "homefeed_recommend").strip() or "homefeed_recommend"
        units: list[dict[str, str]] = []
        if mode in ("homefeed", "both"):
            units.append(
                {
                    "kind": "homefeed",
                    "label": f"首页推荐·{homefeed_channel_name(homefeed_category)}",
                    "keyword": "",
                    "category": homefeed_category,
                }
            )
        if mode in ("keyword", "both"):
            for keyword in keywords:
                units.append({"kind": "keyword", "label": keyword, "keyword": keyword, "category": ""})
        # 两者都采时，首页推荐只保留与关键词相关的内容，避免通用推荐流污染内容库
        homefeed_terms = _keyword_terms(keywords) if mode == "both" else []

        if not candidates:
            message = _all_expired_message()
            for unit in units:
                db.add(
                    KeywordCollectRun(
                        task_id=task.id,
                        keyword=unit["label"],
                        added=0,
                        skipped=0,
                        failed=1,
                        error=message,
                        details={
                            "fetched": 0,
                            "raw_total": 0,
                            "pages": 0,
                            "max_notes": max_notes,
                            "stop_reason": "all_accounts_expired",
                            "message": message,
                            "skip_reasons": {},
                            "samples": [],
                            "collect_kind": unit["kind"],
                            "category": unit["category"],
                            "account_id": primary_account.id,
                            "account_nickname": primary_account.nickname or "",
                            "account_status": primary_account.status or "",
                            "account_status_message": primary_account.status_message or "",
                            "fallback_used": False,
                            "accounts_tried": [],
                        },
                    )
                )
                summary["failed"] += 1
                summary["keywords"].append(
                    {
                        "keyword": unit["label"],
                        "added": 0,
                        "skipped": 0,
                        "failed": 1,
                        "error": message,
                        "stop_reason": "all_accounts_expired",
                    }
                )
            db.commit()
            task.last_run_at = shanghai_now()
            task.last_result = summary
            db.commit()
            return summary

        pref = None
        ai_budget: dict[str, int] = {"remaining": 0}
        try:
            from backend.app.services.collect_preference import prepare_for_run

            pref = prepare_for_run(db, task.user_id)
            if pref is not None and pref.enabled:
                ai_budget["remaining"] = max(1, int(pref.ai_max_calls_per_run or 25))
        except Exception as pref_exc:  # noqa: BLE001
            logger.warning(f"collect preference prepare failed user={task.user_id}: {pref_exc}")
            pref = None

        for unit in units:
            keyword = unit["label"]
            is_homefeed = unit["kind"] == "homefeed"
            added = skipped = failed = 0
            error = ""
            fetched = 0
            raw_total = 0
            pages = 0
            stop_reason = "completed"
            search_message = ""
            skip_reasons = {
                "already_exists": 0,
                "duplicate": 0,
                "invalid_item": 0,
                "missing_note_id": 0,
                "save_conflict": 0,
                "save_error": 0,
                "preference_blocked": 0,
                "low_relevance": 0,
                "ai_budget": 0,
                "keyword_mismatch": 0,
            }
            samples: list[dict] = []
            added_samples: list[dict] = []
            accounts_tried: list[dict] = []
            tried_ids: set[int] = set()
            current_account: Optional[PlatformAccount] = None

            def mark_skip(note_id: str, title: str, reason: str) -> None:
                skip_reasons[reason] = int(skip_reasons.get(reason, 0)) + 1
                if len(samples) < 10:
                    samples.append({"note_id": note_id, "title": title, "reason": reason})

            def next_account() -> Optional[PlatformAccount]:
                for candidate in candidates:
                    if candidate.id not in tried_ids:
                        tried_ids.add(candidate.id)
                        return candidate
                return None

            current_account = next_account()
            try:
                seen = set()
                page = 1
                cursor_score = ""
                refresh_type = 1
                note_index = 0
                while page <= 3:
                    if added + skipped >= max_notes:
                        stop_reason = "limit_reached"
                        break
                    if current_account is None:
                        error = _all_expired_message()
                        failed += 1
                        stop_reason = "all_accounts_expired"
                        search_message = error
                        break
                    try:
                        adapter = _adapter_for(current_account)
                    except Exception as exc:
                        accounts_tried.append(
                            {
                                "id": current_account.id,
                                "nickname": current_account.nickname or "",
                                "error": str(exc),
                            }
                        )
                        current_account = next_account()
                        continue

                    if is_homefeed:
                        ok, msg, raw = adapter.get_homefeed_recommend(
                            unit["category"],
                            cursor_score,
                            refresh_type,
                            note_index,
                        )
                    else:
                        ok, msg, raw = adapter.search_note(keyword, page=page)
                    if not ok:
                        msg_text = str(msg or ("homefeed failed" if is_homefeed else "search failed"))
                        if _is_login_error(msg_text):
                            current_account.status = "expired"
                            current_account.status_message = f"采集时检测到登录失效：{msg_text}"[:500]
                            db.commit()
                            accounts_tried.append(
                                {
                                    "id": current_account.id,
                                    "nickname": current_account.nickname or "",
                                    "error": msg_text,
                                }
                            )
                            next_candidate = next_account()
                            if next_candidate is not None:
                                current_account = next_candidate
                                continue
                            error = _all_expired_message()
                            failed += 1
                            stop_reason = "all_accounts_expired"
                            search_message = error
                            break
                        error = msg_text
                        failed += 1
                        stop_reason = "search_failed"
                        search_message = (
                            f"首页推荐采集失败：{error}" if is_homefeed else f"搜索「{keyword}」失败：{error}"
                        )
                        break

                    pages += 1
                    data = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else {}
                    items = data.get("items") or data.get("notes") or []
                    if not isinstance(items, list):
                        items = []
                    raw_total += len(items)
                    if not items:
                        stop_reason = "empty_result"
                        search_message = (
                            "首页推荐返回 0 条结果，可能账号登录失效或触发平台风控"
                            if is_homefeed
                            else f"搜索「{keyword}」返回 0 条结果，可能该关键词暂无内容、账号登录失效或触发平台风控"
                        )
                        break
                    from backend.app.api.platforms.xhs.pc import is_note_card

                    for raw_item in items:
                        if added + skipped >= max_notes:
                            stop_reason = "limit_reached"
                            break
                        if not isinstance(raw_item, dict):
                            mark_skip("", "", "invalid_item")
                            continue
                        if not is_note_card(raw_item):
                            mark_skip("", "", "invalid_item")
                            continue
                        note = _normalize_item(raw_item)
                        nid = note.get("note_id") or ""
                        if not nid:
                            mark_skip("", str(note.get("title") or "")[:120], "missing_note_id")
                            continue
                        if nid in seen:
                            mark_skip(nid, str(note.get("title") or "")[:120], "duplicate")
                            continue
                        seen.add(nid)
                        fetched += 1
                        existing = db.scalars(
                            select(Note).where(
                                Note.user_id == task.user_id,
                                Note.note_id == nid,
                                Note.deleted_at.is_(None),
                            )
                        ).first()
                        if existing is not None:
                            skipped += 1
                            mark_skip(nid, str(note.get("title") or "")[:120], "already_exists")
                            continue
                        if is_note_excluded(
                            db,
                            user_id=task.user_id,
                            note_id=nid,
                            platform=current_account.platform,
                        ):
                            skipped += 1
                            mark_skip(nid, str(note.get("title") or "")[:120], "excluded")
                            continue
                        if is_homefeed and homefeed_terms and not _matches_keywords(note, homefeed_terms):
                            skipped += 1
                            mark_skip(nid, str(note.get("title") or "")[:120], "keyword_mismatch")
                            continue
                        if is_homefeed:
                            # 首页推荐卡片只带封面图，补拉详情以拿到完整图片列表/正文/作者
                            xsec_token = str(raw_item.get("xsec_token") or "").strip()
                            if xsec_token:
                                try:
                                    from backend.app.api.platforms.xhs.pc import _normalize_detail_payload

                                    detail_url = (
                                        f"https://www.xiaohongshu.com/explore/{nid}"
                                        f"?xsec_token={xsec_token}&xsec_source=pc_feed"
                                    )
                                    ds, _dm, dp = adapter.get_note_info(detail_url)
                                    if ds:
                                        detail = _normalize_detail_payload(dp or {}, source_url=detail_url)
                                        detail_images = [u for u in (detail.get("image_urls") or []) if u]
                                        if detail_images:
                                            note["image_urls"] = detail_images
                                        if detail.get("title"):
                                            note["title"] = detail.get("title")
                                        if detail.get("content"):
                                            note["content"] = detail.get("content")
                                        if detail.get("author_name"):
                                            note["author_name"] = detail.get("author_name")
                                        detail_item = None
                                        if isinstance(dp, dict):
                                            data_obj = dp.get("data") if isinstance(dp.get("data"), dict) else {}
                                            items_obj = data_obj.get("items") if isinstance(data_obj.get("items"), list) else []
                                            if items_obj and isinstance(items_obj[0], dict):
                                                detail_item = items_obj[0]
                                        base_raw = note.get("raw") if isinstance(note.get("raw"), dict) else {}
                                        merged_raw = dict(detail_item) if detail_item else dict(base_raw)
                                        for key in ("xsec_token", "xsec_source"):
                                            if not merged_raw.get(key) and base_raw.get(key):
                                                merged_raw[key] = base_raw.get(key)
                                        merged_raw["_collect_kind"] = "homefeed"
                                        merged_raw["_homefeed_category"] = unit.get("category") or ""
                                        note["raw"] = merged_raw
                                except Exception as detail_exc:  # noqa: BLE001
                                    logger.debug(f"homefeed detail fetch skipped {nid}: {detail_exc}")
                        if pref is not None and getattr(pref, "enabled", False):
                            try:
                                from backend.app.services.collect_preference import evaluate_candidate

                                raw_note = note.get("raw") if isinstance(note.get("raw"), dict) else {}
                                card = raw_note.get("note_card") if isinstance(raw_note.get("note_card"), dict) else raw_note
                                if not isinstance(card, dict):
                                    card = {}
                                if not card.get("type"):
                                    items_in_raw = ((raw_note.get("data") or {}).get("items") if isinstance(raw_note.get("data"), dict) else None) or []
                                    if items_in_raw and isinstance(items_in_raw[0], dict):
                                        inner = items_in_raw[0].get("note_card")
                                        card = inner if isinstance(inner, dict) else {}
                                verdict = evaluate_candidate(
                                    db,
                                    pref,
                                    note={
                                        "note_id": nid,
                                        "title": note.get("title") or "",
                                        "content": note.get("content") or "",
                                        "author_name": note.get("author_name") or "",
                                        "platform": current_account.platform,
                                        "media_type": str(card.get("type") or ""),
                                    },
                                    ai_budget=ai_budget,
                                    budget_fallback="reject" if is_homefeed else "keep",
                                )
                                if verdict.get("decision") == "reject":
                                    skipped += 1
                                    verdict_source = str(verdict.get("source") or "")
                                    if verdict_source == "rule":
                                        reason_key = "preference_blocked"
                                    elif verdict_source == "ai_budget":
                                        reason_key = "ai_budget"
                                    else:
                                        reason_key = "low_relevance"
                                    mark_skip(nid, str(note.get("title") or "")[:120], reason_key)
                                    continue
                            except Exception as pref_eval_exc:  # noqa: BLE001
                                logger.debug(f"collect preference evaluate skipped {nid}: {pref_eval_exc}")
                        try:
                            raw_payload = note.get("raw") if isinstance(note.get("raw"), dict) else {}
                            if is_homefeed:
                                raw_payload = {
                                    **raw_payload,
                                    "_collect_kind": "homefeed",
                                    "_homefeed_category": unit.get("category") or "",
                                }
                            n = Note(
                                user_id=task.user_id,
                                platform_account_id=current_account.id,
                                platform=current_account.platform,
                                note_id=nid,
                                title=note.get("title", ""),
                                content=note.get("content", ""),
                                author_name=note.get("author_name", ""),
                                source="keyword",
                                raw_json=raw_payload,
                            )
                            db.add(n)
                            db.flush()
                            for i, url in enumerate(note.get("image_urls") or []):
                                db.add(NoteAsset(note_id=n.id, asset_type="image", url=url, local_path="", sort_order=i))
                            if note.get("cover_url") and not note.get("image_urls"):
                                db.add(NoteAsset(note_id=n.id, asset_type="image", url=note["cover_url"], local_path=""))
                            _track_author(db, task.user_id, note.get("author_name", ""))
                            db.commit()
                            try:
                                from backend.app.services.library_storage import enqueue_note_storage
                                enqueue_note_storage(db, n.id, task.user_id)
                            except Exception as enq_exc:
                                logger.warning(f"keyword enqueue storage failed: {enq_exc}")
                                db.rollback()
                            added += 1
                            if len(added_samples) < 10:
                                added_samples.append(
                                    {
                                        "note_id": nid,
                                        "title": str(note.get("title") or "")[:120],
                                        "author_name": str(note.get("author_name") or "")[:60],
                                    }
                                )
                        except IntegrityError:
                            db.rollback()
                            skipped += 1
                            mark_skip(nid, str(note.get("title") or "")[:120], "save_conflict")
                        except Exception as exc:
                            db.rollback()
                            logger.warning(f"keyword {keyword} save note failed: {exc}")
                            failed += 1
                            mark_skip(nid, str(note.get("title") or "")[:120], "save_error")
                    if stop_reason in ("limit_reached", "search_failed", "empty_result", "all_accounts_expired"):
                        break
                    if is_homefeed:
                        next_cursor = str(data.get("cursor_score") or "")
                        if not next_cursor or next_cursor == cursor_score:
                            stop_reason = "no_more"
                            break
                        cursor_score = next_cursor
                        refresh_type = 3
                        note_index += len(items)
                        page += 1
                    else:
                        if not data.get("has_more"):
                            stop_reason = "no_more"
                            break
                        page += 1
                if page > 3 and stop_reason == "completed":
                    stop_reason = "page_limit"
                    search_message = "已抓取 3 页，达到单轮翻页上限"
                if fetched == 0 and added == 0 and skipped == 0 and raw_total > 0 and stop_reason not in (
                    "search_failed",
                    "empty_result",
                    "exception",
                    "all_accounts_expired",
                ):
                    stop_reason = "filtered_out"
                    search_message = f"返回 {raw_total} 条内容，但没有可入库的有效笔记 ID"
            except Exception as exc:
                error = str(exc)
                logger.warning(f"keyword {keyword} failed: {exc}")
                stop_reason = "exception"
                search_message = f"执行异常：{error}"

            used_account = current_account or primary_account
            if stop_reason == "all_accounts_expired":
                search_message = error or _all_expired_message()
            elif _is_login_error(error):
                hint = "该任务使用的小红书账号登录已过期，请在账号管理重新登录后再执行"
                search_message = hint
                if error and hint not in error:
                    error = f"{error}；{hint}"

            db.add(
                KeywordCollectRun(
                    task_id=task.id,
                    keyword=keyword,
                    added=added,
                    skipped=skipped,
                    failed=failed,
                    error=error or None,
                    details={
                        "fetched": fetched,
                        "raw_total": raw_total,
                        "pages": pages,
                        "max_notes": max_notes,
                        "stop_reason": stop_reason,
                        "message": search_message,
                        "skip_reasons": skip_reasons,
                        "samples": samples,
                        "added_samples": added_samples,
                        "collect_kind": unit["kind"],
                        "category": unit["category"],
                        "account_id": used_account.id,
                        "account_nickname": used_account.nickname or "",
                        "account_status": used_account.status or "",
                        "account_status_message": used_account.status_message or "",
                        "fallback_used": used_account.id != primary_account.id,
                        "primary_account_id": primary_account.id,
                        "primary_account_nickname": primary_account.nickname or "",
                        "accounts_tried": accounts_tried,
                    },
                )
            )
            summary["added"] += added
            summary["skipped"] += skipped
            summary["failed"] += failed
            summary["keywords"].append(
                {
                    "keyword": keyword,
                    "added": added,
                    "skipped": skipped,
                    "failed": failed,
                    "error": error,
                    "stop_reason": stop_reason,
                    "account": used_account.nickname or "",
                }
            )
            db.commit()
        task.last_run_at = shanghai_now()
        task.last_result = summary
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error(f"keyword collect task {task_id} failed: {exc}")
        summary["failed"] += 1
        summary["error"] = str(exc)
    finally:
        db.close()
        with _running_lock:
            _running_tasks.discard(task_id)
    return summary


def check_due_tasks() -> None:
    """扫描到期任务并执行（每分钟由 scheduler 调用）。最小间隔 30 分钟。"""
    db = SessionLocal()
    try:
        now = shanghai_now()
        tasks = db.scalars(
            select(KeywordCollectTask).where(KeywordCollectTask.enabled == 1)
        ).all()
        due_ids = []
        for t in tasks:
            interval = max(int(t.interval_minutes or 60), 30)
            if t.last_run_at is None:
                due_ids.append(t.id)
                continue
            elapsed = (now - t.last_run_at).total_seconds() / 60.0
            if elapsed >= interval:
                due_ids.append(t.id)
    finally:
        db.close()
    for tid in due_ids:
        logger.info(f"keyword collect task {tid} due, running")
        run_keyword_task_once(tid)


def start_keyword_collect_poller() -> Optional[BackgroundScheduler]:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        check_due_tasks,
        "interval",
        minutes=1,
        id="keyword_collect_poller",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("keyword collect poller started")
    return scheduler
