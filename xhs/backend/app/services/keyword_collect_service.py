from __future__ import annotations

from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import KeywordCollectRun, KeywordCollectTask, Note, PlatformAccount
from backend.app.services.url_clean import clean_media_url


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


def run_keyword_task_once(task_id: int) -> dict:
    """执行一次关键词采集任务：遍历关键词、搜素、保存未保存新笔记。不推 STB。"""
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
        account = db.get(PlatformAccount, task.platform_account_id)
        if account is None:
            raise RuntimeError("platform account not found")
        user = db.get(User, task.user_id)
        cookies = _cookies_for_account(db, account)
        adapter_factory = get_xhs_pc_api_adapter_factory()
        adapter = adapter_factory(cookies)
        keywords = [str(k).strip() for k in (task.keywords or []) if str(k).strip()]
        max_notes = int(task.max_notes_per_keyword or 20)
        for keyword in keywords:
            added = skipped = failed = 0
            error = ""
            try:
                seen = set()
                for page in range(1, 4):
                    if added + skipped >= max_notes:
                        break
                    ok, msg, raw = adapter.search_note(keyword, page=page)
                    if not ok:
                        error = msg or "search failed"
                        failed += 1
                        break
                    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
                    items = data.get("items") or data.get("notes") or []
                    if not items:
                        break
                    from backend.app.api.platforms.xhs.pc import is_note_card

                    for raw_item in items:
                        if added + skipped >= max_notes:
                            break
                        if not isinstance(raw_item, dict):
                            continue
                        if not is_note_card(raw_item):
                            continue
                        note = _normalize_item(raw_item)
                        nid = note.get("note_id") or ""
                        if not nid or nid in seen:
                            continue
                        seen.add(nid)
                        existing = db.scalars(
                            select(Note).where(
                                Note.user_id == task.user_id,
                                Note.note_id == nid,
                                Note.deleted_at.is_(None),
                            )
                        ).first()
                        if existing is not None:
                            skipped += 1
                            continue
                        try:
                            n = Note(
                                user_id=task.user_id,
                                platform_account_id=account.id,
                                platform=account.platform,
                                note_id=nid,
                                title=note.get("title", ""),
                                content=note.get("content", ""),
                                author_name=note.get("author_name", ""),
                                source="keyword",
                                raw_json=note.get("raw") or {},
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
                        except IntegrityError:
                            db.rollback()
                            skipped += 1
                        except Exception as exc:
                            db.rollback()
                            logger.warning(f"keyword {keyword} save note failed: {exc}")
                            failed += 1
                    if not data.get("has_more"):
                        break
            except Exception as exc:
                error = str(exc)
                logger.warning(f"keyword {keyword} failed: {exc}")
            db.add(
                KeywordCollectRun(
                    task_id=task.id,
                    keyword=keyword,
                    added=added,
                    skipped=skipped,
                    failed=failed,
                    error=error or None,
                )
            )
            summary["added"] += added
            summary["skipped"] += skipped
            summary["failed"] += failed
            summary["keywords"].append({"keyword": keyword, "added": added, "skipped": skipped, "failed": failed, "error": error})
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
