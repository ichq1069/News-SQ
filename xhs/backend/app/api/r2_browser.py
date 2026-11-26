from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.services.r2_direct import public_url_for_key, r2_direct_enabled

router = APIRouter(prefix="/r2", tags=["r2"])

_STATS_MAX_OBJECTS = 200_000
_page_size = 1000
# CDN ~30s 超时，全量冷扫约 50s：过期先回旧数据并后台重扫（SWR）
_STATS_FRESH_SECONDS = 300
_STATS_STALE_SECONDS = 86400
_stats_lock = threading.Lock()
_stats_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_stats_refreshing: set[str] = set()
# Collect CommonPrefixes across this many pages when first page has no folders.
_FOLDER_SCAN_PAGES = 8


def _client_and_bucket():
    if not r2_direct_enabled():
        raise HTTPException(status_code=503, detail="R2 direct storage is not configured")
    from backend.app.services.r2_direct import _client
    from backend.app.core.config import get_settings

    s = get_settings()
    return _client(), s.r2_bucket.strip()


def _normalize_prefix(prefix: str) -> str:
    p = (prefix or "").strip().lstrip("/")
    if p and not p.endswith("/"):
        p += "/"
    return p


def user_r2_prefixes(user_id: int) -> tuple[str, ...]:
    return (
        f"xhs-notes-u{user_id}-",
        f"xhs-asset-u{user_id}-",
        f"xhs-upload-u{user_id}-",
        f"xhs-report-u{user_id}-",
        f"xhs-image-u{user_id}-",
    )


def assert_r2_prefix_allowed(prefix: str, user: User) -> None:
    if (user.role or "user") == "admin":
        return
    p = _normalize_prefix(prefix)
    if not p:
        raise HTTPException(status_code=403, detail="无权访问该目录")
    allowed = user_r2_prefixes(user.id)
    if not any(p.startswith(a) for a in allowed):
        raise HTTPException(status_code=403, detail="无权访问该目录")


def _folder_name(prefix: str, parent: str) -> str:
    rest = prefix[len(parent):] if parent and prefix.startswith(parent) else prefix
    return rest.rstrip("/").split("/")[-1] if rest else prefix.rstrip("/").split("/")[-1]


def _cache_entry(key: str) -> Optional[tuple[float, dict[str, Any]]]:
    with _stats_lock:
        item = _stats_cache.get(key)
        if not item:
            return None
        at, payload = item
        age = time.time() - at
        if age > _STATS_STALE_SECONDS:
            _stats_cache.pop(key, None)
            return None
        return age, payload


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    with _stats_lock:
        if len(_stats_cache) > 32:
            _stats_cache.clear()
        _stats_cache[key] = (time.time(), payload)


def _scan_stats(p: str) -> dict[str, Any]:
    """Full walk under prefix; never hits the HTTP request path (runs in thread)."""
    client, bucket = _client_and_bucket()
    started = time.time()
    total_objects = 0
    total_size = 0
    direct_objects = 0
    direct_size = 0
    folder_agg: dict[str, dict[str, int]] = {}
    truncated = False
    token: Optional[str] = None

    while True:
        kwargs: dict[str, Any] = {"Bucket": bucket, "MaxKeys": _page_size}
        if p:
            kwargs["Prefix"] = p
        if token:
            kwargs["ContinuationToken"] = token
        resp = client.list_objects_v2(**kwargs)

        for obj in resp.get("Contents") or []:
            key = str(obj.get("Key") or "")
            if not key or key.endswith("/"):
                continue
            size = int(obj.get("Size") or 0)
            total_objects += 1
            total_size += size
            rest = key[len(p):] if p and key.startswith(p) else key
            if "/" not in rest:
                direct_objects += 1
                direct_size += size
            else:
                child = rest.split("/", 1)[0]
                if child:
                    bucket_key = f"{p}{child}/"
                    agg = folder_agg.setdefault(bucket_key, {"name": child, "prefix": bucket_key, "objects": 0, "size": 0})
                    agg["objects"] += 1
                    agg["size"] += size

        if total_objects >= _STATS_MAX_OBJECTS:
            truncated = True
            break
        if not resp.get("IsTruncated"):
            break
        token = resp.get("NextContinuationToken")
        if not token:
            break

    folders = sorted(folder_agg.values(), key=lambda x: (-x["size"], x["name"]))
    return {
        "enabled": True,
        "bucket": bucket,
        "prefix": p,
        "total_objects": total_objects,
        "total_size": total_size,
        "direct_objects": direct_objects,
        "direct_size": direct_size,
        "folders": folders,
        "truncated": truncated,
        "elapsed_ms": int((time.time() - started) * 1000),
        "cached": False,
        "stale": False,
        "refreshing": False,
    }


def _spawn_refresh(cache_key: str, p: str) -> bool:
    """Kick a single background rescan; False if one is already running."""
    with _stats_lock:
        if cache_key in _stats_refreshing:
            return False
        _stats_refreshing.add(cache_key)

    def _work() -> None:
        try:
            payload = _scan_stats(p)
            if not payload.get("truncated"):
                _cache_set(cache_key, payload)
        except Exception:  # noqa: BLE001 — keep old cache; next request retries
            pass
        finally:
            with _stats_lock:
                _stats_refreshing.discard(cache_key)

    threading.Thread(target=_work, daemon=True, name=f"r2-stats-{cache_key}").start()
    return True


def _refreshing_payload(bucket: str, p: str) -> dict[str, Any]:
    return {
        "enabled": True,
        "bucket": bucket,
        "prefix": p,
        "total_objects": 0,
        "total_size": 0,
        "direct_objects": 0,
        "direct_size": 0,
        "folders": [],
        "truncated": False,
        "elapsed_ms": 0,
        "cached": False,
        "stale": False,
        "refreshing": True,
    }


@router.get("/directory")
def r2_directory(
    prefix: str = Query("", max_length=1024),
    continuation_token: Optional[str] = Query(None, max_length=2048),
    max_keys: int = Query(200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
):
    """List one R2 directory level: immediate subfolders + files.

    Loose root files can fill early pages before any CommonPrefixes appear.
    Folder discovery therefore uses a separate MaxKeys=1000 walk so the first
    screen still shows subfolders, while file paging stays on the client token.
    """
    client, bucket = _client_and_bucket()
    assert_r2_prefix_allowed(prefix, current_user)
    p = _normalize_prefix(prefix)
    include_folders = continuation_token is None

    kwargs: dict[str, Any] = {"Bucket": bucket, "Delimiter": "/", "MaxKeys": max_keys}
    if p:
        kwargs["Prefix"] = p
    if continuation_token:
        kwargs["ContinuationToken"] = continuation_token

    try:
        resp = client.list_objects_v2(**kwargs)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"R2 list failed: {exc}")

    folders: list[dict[str, str]] = []
    files: list[dict[str, Any]] = []
    seen_folder: set[str] = set()

    if include_folders:
        scan_kwargs: dict[str, Any] = {"Bucket": bucket, "Delimiter": "/", "MaxKeys": 1000}
        if p:
            scan_kwargs["Prefix"] = p
        scan_token: Optional[str] = None
        for _ in range(_FOLDER_SCAN_PAGES):
            page = client.list_objects_v2(**(scan_kwargs if not scan_token else {**scan_kwargs, "ContinuationToken": scan_token}))
            for item in page.get("CommonPrefixes") or []:
                cp = str(item.get("Prefix") or "")
                if not cp or cp in seen_folder:
                    continue
                seen_folder.add(cp)
                folders.append({"name": _folder_name(cp, p), "prefix": cp})
            if folders or not page.get("IsTruncated"):
                break
            scan_token = page.get("NextContinuationToken") or None
            if not scan_token:
                break

    for obj in resp.get("Contents") or []:
        key = str(obj.get("Key") or "")
        if not key or key.endswith("/"):
            continue
        name = key[len(p):] if p and key.startswith(p) else key
        files.append({
            "key": key,
            "name": name,
            "size": int(obj.get("Size") or 0),
            "last_modified": obj.get("LastModified").isoformat() if isinstance(obj.get("LastModified"), datetime) else "",
            "url": public_url_for_key(key),
        })

    # Merge any folders discovered only on the file page (rare when folders sort first).
    if include_folders:
        for item in resp.get("CommonPrefixes") or []:
            cp = str(item.get("Prefix") or "")
            if not cp or cp in seen_folder:
                continue
            seen_folder.add(cp)
            folders.append({"name": _folder_name(cp, p), "prefix": cp})

    return {
        "enabled": True,
        "bucket": bucket,
        "prefix": p,
        "folders": folders,
        "files": files,
        "is_truncated": bool(resp.get("IsTruncated")),
        "next_token": resp.get("NextContinuationToken") or None,
    }


@router.get("/stats")
def r2_stats(
    prefix: str = Query("", max_length=1024),
    current_user: User = Depends(get_current_user),
):
    """Aggregate object count/size under prefix.

    Fresh cache returns immediately. Stale cache returns old data right away and
    refreshes in a background thread (CDN kills requests over ~30s; cold scan
    takes ~50s). Cold miss returns refreshing=true for the client to poll.
    """
    _client_and_bucket()  # 503 when R2 unconfigured
    assert_r2_prefix_allowed(prefix, current_user)
    from backend.app.core.config import get_settings

    p = _normalize_prefix(prefix)
    bucket = get_settings().r2_bucket.strip()
    cache_key = f"{bucket}:{p}"

    entry = _cache_entry(cache_key)
    if entry is not None:
        age, cached = entry
        payload = dict(cached)
        payload["cached"] = True
        if age <= _STATS_FRESH_SECONDS:
            payload["stale"] = False
            payload["refreshing"] = False
            return payload
        payload["stale"] = True
        payload["refreshing"] = _spawn_refresh(cache_key, p)
        return payload

    # Cold: never block the HTTP/CDN path on a full scan.
    _spawn_refresh(cache_key, p)
    return _refreshing_payload(bucket, p)
