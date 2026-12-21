from __future__ import annotations

import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Optional

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatAlbumBinding
from backend.app.services.background_tasks import task_manager

TASK_KIND_SCAN = "broken_scan"
TASK_KIND_REFRESH = "broken_refresh"
TASK_KINDS = (TASK_KIND_SCAN, TASK_KIND_REFRESH)

_ALBUM_OBJECT_ID = re.compile(r"^[a-fA-F0-9]{24}$")
_MAX_REFRESH_IMAGES = 2000

_snapshot_lock = threading.Lock()
_latest_scan: dict[str, Any] = {
    "items": [],
    "total": 0,
    "scanned_bindings": 0,
    "failed_bindings": 0,
    "started_at": "",
    "finished_at": "",
}


def _stb_sources():
    from backend.app.services.wechat import sources as stb_sources

    return stb_sources


def _stb_admin_call():
    from backend.app.api import stb_admin

    return stb_admin


def _display_url(value: Any) -> str:
    from backend.app.services.wechat import album_links as link_service
    from backend.app.services.wechat import sources as stb_sources

    base = stb_sources.stb_public_base()
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    resolved = f"{base}/{raw.lstrip('/')}"
    target = stb_sources.sign_remote_image_url(resolved)
    public_base = link_service.public_base()
    return f"{public_base}{target}" if public_base and target.startswith("/") else target


def list_bindings(db: Session, *, limit: int = 200) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WechatAlbumBinding).order_by(
            WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id.desc()
        )
    ).all()
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for binding in rows[: max(1, min(500, int(limit or 200)))]:
        album_id = str(binding.album_id or "")
        if not album_id or album_id in seen:
            continue
        seen.add(album_id)
        items.append(
            {
                "binding_id": int(binding.id),
                "album_id": album_id,
                "album_name": str(binding.album_name or "") or album_id,
            }
        )
    return items


def _binding(db: Session, binding_id: int) -> WechatAlbumBinding:
    try:
        key = int(binding_id or 0)
    except (TypeError, ValueError):
        key = 0
    binding = db.get(WechatAlbumBinding, key) if key > 0 else None
    if binding is None:
        raise ValueError("相册绑定不存在")
    return binding


def latest_scan() -> dict[str, Any]:
    with _snapshot_lock:
        return {
            "items": [dict(item) for item in _latest_scan.get("items") or []],
            "total": int(_latest_scan.get("total") or 0),
            "scanned_bindings": int(_latest_scan.get("scanned_bindings") or 0),
            "failed_bindings": int(_latest_scan.get("failed_bindings") or 0),
            "started_at": str(_latest_scan.get("started_at") or ""),
            "finished_at": str(_latest_scan.get("finished_at") or ""),
        }


def _set_snapshot(data: dict[str, Any]) -> None:
    global _latest_scan
    with _snapshot_lock:
        _latest_scan = {
            "items": list(data.get("items") or []),
            "total": int(data.get("total") or 0),
            "scanned_bindings": int(data.get("scanned_bindings") or 0),
            "failed_bindings": int(data.get("failed_bindings") or 0),
            "started_at": str(data.get("started_at") or ""),
            "finished_at": str(data.get("finished_at") or ""),
        }


def _set_snapshot_binding_count(binding_id: int, count: int) -> None:
    with _snapshot_lock:
        items = [dict(item) for item in _latest_scan.get("items") or []]
        changed = False
        for item in items:
            if int(item.get("binding_id") or 0) == int(binding_id):
                item["count"] = int(count)
                changed = True
                break
        if not changed:
            return
        if int(count) <= 0:
            items = [item for item in items if int(item.get("binding_id") or 0) != int(binding_id)]
        items.sort(key=lambda item: int(item.get("count") or 0), reverse=True)
        _latest_scan["items"] = items
        _latest_scan["total"] = sum(int(item.get("count") or 0) for item in items)


def _sync_snapshot_binding(binding: WechatAlbumBinding) -> None:
    snapshot = latest_scan()
    if not snapshot.get("finished_at"):
        return
    try:
        data = _stb_sources().stb_broken_images(
            binding.album_id, page=1, limit=1, raise_on_error=True
        )
        _set_snapshot_binding_count(int(binding.id), int(data.get("total") or 0))
    except Exception:  # noqa: BLE001
        logger.warning("sync broken snapshot failed binding={}", binding.id, exc_info=True)


def scan_worker(task_id: str, bindings: list[dict[str, Any]]) -> None:
    stb_sources = _stb_sources()
    started = shanghai_now().isoformat()
    items: list[dict[str, Any]] = []
    total = 0
    success = 0
    failed = 0
    last_error = ""
    try:
        for binding in bindings:
            try:
                data = stb_sources.stb_broken_images(
                    binding["album_id"], page=1, limit=1, raise_on_error=True
                )
                count = int(data.get("total") or 0)
                success += 1
                if count > 0:
                    total += count
                    items.append(
                        {
                            "binding_id": binding["binding_id"],
                            "album_id": binding["album_id"],
                            "album_name": binding["album_name"],
                            "count": count,
                        }
                    )
            except Exception as exc:  # noqa: BLE001
                failed += 1
                last_error = str(getattr(exc, "detail", None) or exc)[:200]
            task_manager.increment(task_id, "processed", 1, success=success, failed=failed, last_error=last_error)
        items.sort(key=lambda item: int(item.get("count") or 0), reverse=True)
        finished = shanghai_now().isoformat()
        _set_snapshot(
            {
                "items": items,
                "total": total,
                "scanned_bindings": len(bindings),
                "failed_bindings": failed,
                "started_at": started,
                "finished_at": finished,
            }
        )
        message = f"检测完成：{len(items)} 个相册存在失效图片，共 {total} 张"
        if failed:
            message += f"（{failed} 个相册检测失败）"
        task_manager.finish(
            task_id,
            state="done",
            message=message,
            result={"total": total, "album_count": len(items), "failed_bindings": failed},
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("broken image scan failed task={}", task_id)
        task_manager.finish(task_id, state="failed", error=str(exc)[:200], message="检测失败")


def start_scan(bindings: list[dict[str, Any]]) -> dict[str, Any]:
    existing = task_manager.find_running(kind=TASK_KIND_SCAN)
    if existing is not None:
        return {"already_running": True, "task": existing}
    task = task_manager.create(
        kind=TASK_KIND_SCAN,
        title="检测各相册失效图片",
        total=len(bindings),
        key="all",
        meta={"bindings": len(bindings)},
    )
    threading.Thread(
        target=scan_worker,
        args=(task["id"], bindings),
        daemon=True,
        name=f"broken-scan-{task['id'][:8]}",
    ).start()
    return {"already_running": False, "task": task}


def list_broken_images(
    db: Session, binding_id: int, *, page: int = 1, limit: int = 50
) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    data = _stb_sources().stb_broken_images(
        binding.album_id,
        page=max(1, int(page or 1)),
        limit=min(100, max(1, int(limit or 50))),
        raise_on_error=True,
    )
    items: list[dict[str, Any]] = []
    for row in data.get("images") or []:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        item["url"] = _display_url(item.get("url"))
        item["thumb"] = _display_url(item.get("thumb"))
        items.append(item)
    return {
        "binding_id": int(binding.id),
        "album_id": binding.album_id,
        "album_name": binding.album_name or binding.album_id,
        "total": int(data.get("total") or 0),
        "page": max(1, int(page or 1)),
        "limit": min(100, max(1, int(limit or 50))),
        "items": items,
    }


def _collect_broken_ids(album_id: str, cap: int = _MAX_REFRESH_IMAGES) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    page = 1
    while len(ids) < cap:
        data = _stb_sources().stb_broken_images(album_id, page=page, limit=100, raise_on_error=True)
        rows = data.get("images") or []
        if not isinstance(rows, list) or not rows:
            break
        total = int(data.get("total") or 0)
        for row in rows:
            if not isinstance(row, dict):
                continue
            image_id = str(row.get("_id") or row.get("id") or "").strip()
            if image_id and image_id not in seen and _ALBUM_OBJECT_ID.match(image_id):
                seen.add(image_id)
                ids.append(image_id)
        if len(rows) < 100 or (total and len(ids) >= total):
            break
        page += 1
    return ids[:cap]


def refresh_image(db: Session, binding_id: int, image_id: str) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    target = str(image_id or "").strip()
    if not _ALBUM_OBJECT_ID.match(target):
        raise ValueError("无效的图片 ID")
    try:
        data = _stb_sources().refresh_stb_image(binding.album_id, target)
    except Exception as exc:  # noqa: BLE001
        detail = getattr(exc, "detail", None)
        raise ValueError(str(detail or exc)[:200] or "重新拉取失败") from exc
    _sync_snapshot_binding(binding)
    return {"ok": True, "image_id": target, "url": data.get("url") or ""}


def delete_image(db: Session, binding_id: int, image_id: str) -> dict[str, Any]:
    from backend.app.services.background_tasks import task_manager

    binding = _binding(db, binding_id)
    target = str(image_id or "").strip()
    if not _ALBUM_OBJECT_ID.match(target):
        raise ValueError("无效的图片 ID")
    existing = task_manager.find_running(kind=TASK_KIND_REFRESH, key=str(binding.id))
    if existing is not None:
        raise ValueError("该相册正在批量恢复中，请等待完成后再删除")
    result = _stb_admin_call()._call(
        "POST", "/api/admin/images/batch", json={"action": "delete", "ids": [target]}
    )
    deleted = int(result.get("affected") or 0) if isinstance(result, dict) else 0
    snapshot = latest_scan()
    for item in snapshot.get("items") or []:
        if int(item.get("binding_id") or 0) == int(binding.id):
            _set_snapshot_binding_count(int(binding.id), max(0, int(item.get("count") or 0) - deleted))
            break
    return {"ok": True, "image_id": target, "deleted": deleted}


def refresh_worker(task_id: str, album_id: str, binding_id: int, ids: list[str]) -> None:
    stb_sources = _stb_sources()

    def one(image_id: str) -> tuple[bool, str]:
        try:
            stb_sources.refresh_stb_image(album_id, image_id)
            return True, ""
        except Exception as exc:  # noqa: BLE001
            detail = getattr(exc, "detail", None)
            return False, str(detail or exc)[:160]

    success = 0
    failed = 0
    last_error = ""
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(one, image_id): image_id for image_id in ids}
            for future in as_completed(futures):
                try:
                    ok, message = future.result()
                except Exception as exc:  # noqa: BLE001
                    ok, message = False, str(exc)[:160]
                if ok:
                    success += 1
                else:
                    failed += 1
                    if not last_error:
                        last_error = message
                task_manager.increment(
                    task_id, "processed", 1, success=success, failed=failed, last_error=last_error
                )
        task_id_value = task_id
        logger.info("broken refresh done task={} album={} success={} failed={}", task_id_value, album_id, success, failed)
        task_manager.finish(
            task_id,
            state="done",
            message=f"恢复完成：成功 {success} 张，失败 {failed} 张",
            result={"restored": success, "failed": failed},
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("broken refresh task failed task={} album={}", task_id, album_id)
        task_manager.finish(
            task_id,
            state="failed",
            error=str(exc)[:200],
            message=f"恢复中止：成功 {success} 张，失败 {failed} 张",
        )
    finally:
        # 任务结束后同步该相册的失效数量到最近一次检测结果
        class _BindingRef:
            def __init__(self, key: int, album: str) -> None:
                self.id = key
                self.album_id = album
                self.album_name = ""

        try:
            _sync_snapshot_binding(_BindingRef(int(binding_id), str(album_id)))
        except Exception:  # noqa: BLE001
            pass


def start_refresh(db: Session, binding_id: int) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    existing = task_manager.find_running(kind=TASK_KIND_REFRESH, key=str(binding.id))
    if existing is not None:
        return {"already_running": True, "task": existing}
    try:
        ids = _collect_broken_ids(binding.album_id)
    except Exception as exc:  # noqa: BLE001
        detail = getattr(exc, "detail", None)
        raise ValueError(str(detail or exc)[:200] or "读取失效图片失败") from exc
    task = task_manager.create(
        kind=TASK_KIND_REFRESH,
        title=f"恢复失效图片 · {binding.album_name or binding.album_id}",
        total=len(ids),
        key=str(binding.id),
        meta={
            "binding_id": int(binding.id),
            "album_id": binding.album_id,
            "album_name": binding.album_name or binding.album_id,
        },
    )
    if not ids:
        task_manager.finish(task["id"], state="done", message="暂无失效图片", result={"restored": 0, "failed": 0})
        return {"already_running": False, "task": task_manager.get(task["id"]) or task}
    threading.Thread(
        target=refresh_worker,
        args=(task["id"], binding.album_id, int(binding.id), ids),
        daemon=True,
        name=f"broken-refresh-{binding.id}",
    ).start()
    return {"already_running": False, "task": task}


def delete_all(db: Session, binding_id: int) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    existing = task_manager.find_running(kind=TASK_KIND_REFRESH, key=str(binding.id))
    if existing is not None:
        raise ValueError("该相册正在批量恢复中，请等待完成后再清理")
    try:
        ids = _collect_broken_ids(binding.album_id)
    except Exception as exc:  # noqa: BLE001
        detail = getattr(exc, "detail", None)
        raise ValueError(str(detail or exc)[:200] or "读取失效图片失败") from exc
    if not ids:
        _set_snapshot_binding_count(int(binding.id), 0)
        return {"ok": True, "total": 0, "deleted": 0}
    deleted = 0
    stb_admin = _stb_admin_call()
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        result = stb_admin._call(
            "POST", "/api/admin/images/batch", json={"action": "delete", "ids": chunk}
        )
        if isinstance(result, dict):
            deleted += int(result.get("affected") or 0)
    _set_snapshot_binding_count(int(binding.id), 0)
    logger.info("broken images deleted binding={} album={} deleted={}/{}", binding.id, binding.album_id, deleted, len(ids))
    return {"ok": True, "total": len(ids), "deleted": deleted}


def start_broken_image_scheduler(
    *, interval_seconds: Optional[float] = None, initial_delay_seconds: Optional[float] = None
) -> threading.Event:
    """定时在后台检测全部相册的失效图片，结果缓存给后台页面。"""
    interval = float(interval_seconds if interval_seconds is not None else os.getenv("BROKEN_IMAGE_SCAN_INTERVAL_SECONDS", "21600") or 21600)
    delay = float(initial_delay_seconds if initial_delay_seconds is not None else os.getenv("BROKEN_IMAGE_SCAN_INITIAL_DELAY_SECONDS", "120") or 120)
    stop = threading.Event()

    def _run_scan() -> None:
        from backend.app.core.database import SessionLocal

        db = SessionLocal()
        try:
            bindings = list_bindings(db)
        finally:
            db.close()
        if bindings:
            start_scan(bindings)

    def _loop() -> None:
        if stop.wait(max(0.0, delay)):
            return
        while not stop.is_set():
            try:
                _run_scan()
            except Exception:  # noqa: BLE001
                logger.warning("broken image auto scan failed", exc_info=True)
            if stop.wait(max(60.0, interval)):
                return

    threading.Thread(target=_loop, name="broken-image-scheduler", daemon=True).start()
    return stop


def shutdown_broken_image_scheduler(stop: Optional[threading.Event]) -> None:
    if stop is not None:
        stop.set()
