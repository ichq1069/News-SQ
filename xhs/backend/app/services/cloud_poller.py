from __future__ import annotations

from pathlib import Path
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import select

from backend.app.core.database import SessionLocal
from backend.app.core.time import shanghai_now
from backend.app.models import CloudAssetBatch, Note, NoteAsset
from backend.app.services.r2down import get_status, query_asset, query_r2_url, r2_enabled

MAX_POLL_FAILURES = 40  # 40 * 30s = 20min，覆盖大视频转存
POLL_INTERVAL_SECONDS = 30

DONE_STATES = {"done", "completed", "success", "succeeded", "duplicate"}
FAILED_STATES = {"failed", "error", "cancelled"}


def _status_counts(data: dict) -> tuple[int, int, int, int]:
    return (
        int(data.get("total") or 0),
        int(data.get("completed") or 0),
        int(data.get("pending") or 0),
        int(data.get("failed") or 0),
    )


def _entries(batch: CloudAssetBatch) -> list[dict]:
    result: list[dict] = []
    for item in batch.urls or []:
        if isinstance(item, dict) and item.get("submit_url"):
            result.append(item)
        elif isinstance(item, str):
            result.append({"submit_url": item, "source_url": item})
    return result


def _split_task_urls(data: dict) -> tuple[list[str], list[str], dict[str, dict]]:
    tasks = data.get("tasks") or data.get("items") or []
    done: list[str] = []
    failed: list[str] = []
    meta: dict[str, dict] = {}
    for task in tasks:
        if not isinstance(task, dict):
            continue
        origin = str(task.get("original_url") or task.get("url") or "").strip()
        state = str(task.get("status") or task.get("state") or "").lower()
        if not origin:
            continue
        if state in DONE_STATES:
            done.append(origin)
            meta[origin] = {
                "r2_url": str(task.get("r2_url") or ""),
                "md5": str(task.get("md5") or ""),
                "sha1": str(task.get("sha1") or ""),
                "sha256": str(task.get("sha256") or ""),
                "file_size": task.get("file_size"),
            }
        elif state in FAILED_STATES:
            failed.append(origin)
    return done, failed, meta


def _r2_url_reachable(url: str, timeout: float = 8.0) -> bool:
    """HEAD/GET 探测 R2 对象是否可访问；失败时保留本地。"""
    if not url or not url.startswith(("http://", "https://")):
        return False
    try:
        import requests

        headers = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
        resp = requests.head(url, timeout=timeout, allow_redirects=True, headers=headers)
        if resp.status_code == 405 or resp.status_code == 403:
            resp = requests.get(url, timeout=timeout, allow_redirects=True, headers=headers, stream=True)
        return resp.status_code == 200
    except Exception as exc:
        logger.debug(f"r2 reachability check failed {url[:80]}: {exc}")
        return False

def _delete_local_media(local_path: str) -> None:
    from backend.app.core.config import get_settings

    if not local_path or "/" in local_path or ".." in local_path:
        return
    base = Path(get_settings().storage_dir) / "media"
    target = base / local_path
    try:
        if target.is_file():
            target.unlink()
    except OSError as exc:
        logger.warning(f"failed to delete local media {local_path}: {exc}")


def _apply_done_entries(db, batch: CloudAssetBatch, done_submit_urls: set[str], task_meta: dict[str, dict] | None = None) -> int:
    from backend.app.services.r2down import query_asset

    task_meta = task_meta or {}
    updated = 0
    touched_note_ids: set[int] = set()
    for entry in _entries(batch):
        submit_url = str(entry.get("submit_url") or "")
        if submit_url not in done_submit_urls:
            continue
        asset_id = entry.get("asset_id")
        asset = db.get(NoteAsset, int(asset_id)) if asset_id else None
        if asset is None:
            continue
        meta = task_meta.get(submit_url) or {}
        r2_url = str(meta.get("r2_url") or "").strip()
        md5 = str(meta.get("md5") or "").strip()
        sha1 = str(meta.get("sha1") or "").strip()
        sha256 = str(meta.get("sha256") or "").strip()
        file_size = meta.get("file_size")
        if not (r2_url and md5):
            try:
                q = query_asset(submit_url)
            except Exception as exc:
                logger.warning(f"cloud poll: query_asset failed for {submit_url}: {exc}")
                continue
            r2_url = r2_url or str(q.get("r2_url") or "").strip()
            md5 = md5 or str(q.get("md5") or "").strip()
            sha1 = sha1 or str(q.get("sha1") or "").strip()
            sha256 = sha256 or str(q.get("sha256") or "").strip()
            if file_size is None:
                file_size = q.get("file_size")
        if not r2_url:
            logger.warning(f"cloud poll: r2_url empty for {submit_url}")
            continue
        old_local = asset.local_path
        old_url = asset.url or ""
        r2_ok = _r2_url_reachable(r2_url)
        if not r2_ok and not md5:
            # Metadata-less and unreachable: do not wipe local or point url at a dead R2 object.
            logger.warning(
                f"cloud poll: skip asset {asset.id}, r2 not reachable and md5 empty: {r2_url[:80]}"
            )
            continue
        asset.url = r2_url
        # Always drop local_path once cloud-marked, so display/TG/STB never hit deleted media paths.
        asset.local_path = ""
        if not asset.xhs_token:
            try:
                from backend.app.services.url_clean import extract_xhs_token

                asset.xhs_token = extract_xhs_token(old_url)
            except Exception:
                pass
        asset.cloud_marked_at = shanghai_now()
        if md5:
            asset.md5 = md5
        if sha1:
            asset.sha1 = sha1
        if sha256:
            asset.sha256 = sha256
        if file_size is not None:
            try:
                asset.file_size = int(file_size) or 0
            except (TypeError, ValueError):
                pass
        updated += 1
        touched_note_ids.add(asset.note_id)
        logger.info(
            f"cloud poll: asset {asset.id} -> r2 md5={md5[:12] or '-'} sha256={sha256[:12] or '-'} size={file_size} r2_ok={r2_ok}"
        )
        if old_local and r2_ok:
            _delete_local_media(old_local)
        elif old_local:
            logger.warning(
                f"cloud poll: keep local media for asset {asset.id}, r2 not reachable: {r2_url[:80]}"
            )
        # 同步中间库行：TG 入库的 pending 行只有 local_path，本地文件删除后会 404 破图。
        # 一旦切到 R2，把中间库行的 source_url 回填为 R2 地址并清空 local_path，预览即走公网直链。
        if r2_url:
            _sync_intermediate_source(db, old_local, asset.id, r2_url, md5)
    mark_notes_cloud_ready(db, touched_note_ids)
    return updated


def _sync_intermediate_source(db, old_local: str, asset_id: int, r2_url: str, md5: str) -> int:
    """回填中间库待补入行的 source_url，避免本地文件被删后的破图。"""
    try:
        from sqlalchemy import or_, select

        from backend.app.models import StbIntermediateImage

        conds = [StbIntermediateImage.asset_id == asset_id]
        if old_local:
            conds.append(StbIntermediateImage.local_path == old_local)
        rows = db.scalars(
            select(StbIntermediateImage).where(
                StbIntermediateImage.status == "pending",
                or_(*conds),
            )
        ).all()
        changed = 0
        for row in rows:
            if row.source_url == r2_url and not row.local_path:
                continue
            row.source_url = r2_url
            row.local_path = ""
            if getattr(row, "asset_id", None) in (None, 0):
                row.asset_id = asset_id
            changed += 1
        if changed:
            logger.info(f"cloud poll: synced {changed} intermediate rows -> r2 (asset={asset_id}, md5={md5[:12] or '-'})")
        return changed
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"cloud poll: sync intermediate rows failed asset={asset_id}: {exc}")
        return 0


def mark_notes_cloud_ready(db, note_ids) -> int:
    """按笔记聚合：同类资产全部 cloud_marked 后给 note 打 cloud_marked_at。"""
    marked = 0
    for note_id in note_ids:
        note = db.get(Note, int(note_id))
        if note is None:
            continue
        note_assets = list(db.scalars(select(NoteAsset).where(NoteAsset.note_id == note.id, NoteAsset.deleted_at.is_(None))).all())
        if not note_assets:
            continue
        images = [a for a in note_assets if a.asset_type == "image"]
        videos = [a for a in note_assets if a.asset_type == "video"]
        if images and videos:
            ready = all(a.cloud_marked_at for a in note_assets)
        elif images:
            ready = all(a.cloud_marked_at for a in images)
        elif videos:
            ready = all(a.cloud_marked_at for a in videos)
        else:
            ready = all(a.cloud_marked_at for a in note_assets)
        if ready and not note.cloud_marked_at:
            note.cloud_marked_at = shanghai_now()
            marked += 1
            logger.info(f"cloud: note {note.id} marked cloud")
    return marked


def _is_batch_finished(data: dict, done_count: int, failed_count: int) -> bool:
    total, completed, pending, failed = _status_counts(data)
    if total > 0 and pending == 0 and completed + failed >= total:
        return True
    tasks = data.get("tasks") or data.get("items") or []
    task_total = len(tasks)
    if task_total and pending == 0 and done_count + failed_count >= task_total:
        return True
    # 云端返回空 completed 批次（不存在/已清理/全部去重入队失败）时结束本地 pending
    if not task_total and total == 0 and pending == 0 and str(data.get("status") or "").lower() in DONE_STATES | {"completed", "empty"}:
        return True
    return False


def _clear_stale_cloud_local_paths(db) -> int:
    """云存已标记但本地文件被删时清空 local_path，避免 TG/STB/浏览器再打已 404 的媒体 URL。"""
    from backend.app.core.config import get_settings

    media_dir = Path(get_settings().storage_dir) / "media"
    cleared = 0
    rows = db.scalars(
        select(NoteAsset).where(
            NoteAsset.cloud_marked_at.is_not(None),
            NoteAsset.local_path != "",
        )
    ).all()
    for a in rows:
        fp = media_dir / a.local_path
        if not fp.is_file():
            a.local_path = ""
            cleared += 1
    if cleared:
        db.commit()
        logger.info(f"cloud poll: cleared {cleared} stale local_path on cloud-marked assets")
    return cleared


def poll_cloud_batches_once() -> None:
    if not r2_enabled():
        return
    db = SessionLocal()
    try:
        try:
            _clear_stale_cloud_local_paths(db)
        except Exception as exc:
            logger.debug(f"clear stale local_path failed: {exc}")
        batches = db.scalars(
            select(CloudAssetBatch).where(CloudAssetBatch.status == "pending")
        ).all()
        for batch in batches:
            try:
                status_data = get_status(batch.batch_id)
            except Exception as exc:
                batch.poll_failures = (batch.poll_failures or 0) + 1
                batch.last_polled_at = shanghai_now()
                if batch.poll_failures >= MAX_POLL_FAILURES:
                    batch.status = "failed"
                    batch.error = f"poll failed {batch.poll_failures} times: {exc}"
                    logger.error(f"cloud batch {batch.batch_id} marked failed: {exc}")
                db.commit()
                continue

            done_urls, failed_urls, task_meta = _split_task_urls(status_data)
            logger.info(
                "cloud poll: batch_id={} total={} completed={} pending={} failed={} done_urls={}".format(
                    batch.batch_id,
                    status_data.get("total"),
                    status_data.get("completed"),
                    status_data.get("pending"),
                    status_data.get("failed"),
                    len(done_urls),
                )
            )
            if done_urls:
                _apply_done_entries(db, batch, set(done_urls), task_meta)
            # status 空/无任务时按 submit_url 逐条 query 兜底（云端去重命中时批次列表可能为空）
            entries = _entries(batch)
            if entries and not done_urls:
                query_meta: dict[str, dict] = {}
                query_done: list[str] = []
                for entry in entries:
                    submit_url = str(entry.get("submit_url") or "")
                    if not submit_url:
                        continue
                    try:
                        q = query_asset(submit_url)
                    except Exception as exc:
                        logger.debug(f"cloud poll query fallback {submit_url}: {exc}")
                        continue
                    if str(q.get("status") or "").lower() in DONE_STATES or q.get("stored") is True or q.get("r2_url"):
                        query_done.append(submit_url)
                        query_meta[submit_url] = {
                            "r2_url": str(q.get("r2_url") or ""),
                            "md5": str(q.get("md5") or ""),
                            "sha1": str(q.get("sha1") or ""),
                            "sha256": str(q.get("sha256") or ""),
                            "file_size": q.get("file_size"),
                        }
                if query_done:
                    _apply_done_entries(db, batch, set(query_done), query_meta)
                    done_urls = list(dict.fromkeys(done_urls + query_done))
            batch.failed_urls = failed_urls
            batch.last_polled_at = shanghai_now()
            if _is_batch_finished(status_data, len(done_urls), len(failed_urls)):
                if failed_urls and not done_urls:
                    batch.status = "failed"
                    batch.error = f"{len(failed_urls)} urls failed in cloud batch"
                elif failed_urls:
                    batch.status = "partial"
                    batch.error = f"{len(failed_urls)} urls failed in cloud batch"
                else:
                    batch.status = "completed"
                    batch.error = None
            _commit_with_retry(db)
            try:
                from backend.app.services.telegram_sync import maybe_auto_sync

                auto_note_ids: set[int] = set()
                for entry in _entries(batch):
                    aid = entry.get("asset_id")
                    if not aid:
                        continue
                    asset = db.get(NoteAsset, int(aid))
                    if (
                        asset
                        and asset.asset_type in ("image", "video")
                        and asset.cloud_marked_at
                        and asset.telegram_synced_at is None
                    ):
                        auto_note_ids.add(asset.note_id)
                if auto_note_ids:
                    maybe_auto_sync(batch.user_id, note_ids=sorted(auto_note_ids))
            except Exception as sync_exc:
                logger.debug(f"telegram auto sync after poll: {sync_exc}")
            try:
                from backend.app.services.yike_sync import maybe_auto_sync as yike_auto_sync

                if auto_note_ids:
                    yike_auto_sync(batch.user_id, note_ids=sorted(auto_note_ids))
            except Exception as yike_exc:
                logger.debug(f"yike auto sync after poll: {yike_exc}")
    except Exception as exc:
        db.rollback()
        logger.error(f"cloud batch poll failed: {exc}")
    finally:
        db.close()


def _commit_with_retry(db, attempts: int = 5) -> None:
    import time
    from sqlalchemy.exc import OperationalError
    last: Exception | None = None
    for i in range(attempts):
        try:
            db.commit()
            return
        except OperationalError as exc:
            last = exc
            db.rollback()
            time.sleep(0.5 * (i + 1))
    raise last  # type: ignore[misc]


def start_cloud_poller() -> Optional[BackgroundScheduler]:
    if not r2_enabled():
        logger.info("r2-down not configured, cloud poller disabled")
        return None
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        poll_cloud_batches_once,
        "interval",
        seconds=POLL_INTERVAL_SECONDS,
        id="cloud_asset_batch_poller",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("cloud asset batch poller started")
    return scheduler


def shutdown_cloud_poller(scheduler: Optional[BackgroundScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
