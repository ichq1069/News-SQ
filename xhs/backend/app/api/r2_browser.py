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
_STATS_TTL_SECONDS = 120
_stats_lock = threading.Lock()
_stats_cache: dict[str, tuple[float, dict[str, Any]]] = {}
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


def _folder_name(prefix: str, parent: str) -> str:
    rest = prefix[len(parent):] if parent and prefix.startswith(parent) else prefix
    return rest.rstrip("/").split("/")[-1] if rest else prefix.rstrip("/").split("/")[-1]


def _cache_get(key: str) -> Optional[dict[str, Any]]:
    with _stats_lock:
        item = _stats_cache.get(key)
        if not item:
            return None
        at, payload = item
        if time.time() - at > _STATS_TTL_SECONDS:
            _stats_cache.pop(key, None)
            return None
        return dict(payload)


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    with _stats_lock:
        if len(_stats_cache) > 32:
            _stats_cache.clear()
        _stats_cache[key] = (time.time(), payload)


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
    """Aggregate object count/size under prefix; break down immediate child folders."""
    client, bucket = _client_and_bucket()
    p = _normalize_prefix(prefix)
    cache_key = f"{bucket}:{p}"
    cached = _cache_get(cache_key)
    if cached is not None:
        payload = dict(cached)
        payload["cached"] = True
        return payload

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
        try:
            resp = client.list_objects_v2(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"R2 stats failed: {exc}")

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
    payload = {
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
    }
    if not truncated:
        _cache_set(cache_key, payload)
    return payload
