from __future__ import annotations

import logging
import mimetypes
import threading
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_CACHE_TTL = 30.0
_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"at": 0.0, "cfg": None}
_CACHE_CONTROL = "public, max-age=31536000, immutable"


def _content_type(name: str) -> str:
    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed
    lower = (name or "").lower()
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".mp4"):
        return "video/mp4"
    return "application/octet-stream"


def _resolve_public_base(raw: dict[str, Any]) -> str:
    provider = str(raw.get("cdnProvider") or "").strip()
    bases = raw.get("cdnBases")
    if provider and isinstance(bases, dict):
        chosen = str(bases.get(provider) or "").strip().rstrip("/")
        if chosen:
            return chosen
    return str(raw.get("publicBase") or "").strip().rstrip("/")


def _read_b2_source_cfg() -> Optional[dict[str, Any]]:
    from backend.app.qtb.stb.db import get_collection

    doc = get_collection("configs").find_one() or {}
    storage = doc.get("storage") or {}
    sources = storage.get("sources") or []
    default_id = storage.get("defaultSourceId")
    chosen: Optional[dict[str, Any]] = None
    for source in sources:
        if not source or not source.get("enabled") or source.get("type") != "b2":
            continue
        raw = source.get("b2") or {}
        bucket = str(raw.get("bucket") or "").strip()
        key_id = str(raw.get("keyID") or "").strip()
        app_key = str(raw.get("applicationKey") or "").strip()
        public_base = _resolve_public_base(raw)
        if not (bucket and key_id and app_key and public_base):
            continue
        candidate = {
            "sourceId": str(source.get("id") or ""),
            "name": str(source.get("name") or "B2"),
            "endpoint": str(raw.get("endpoint") or "https://s3.us-west-004.backblazeb2.com").strip(),
            "region": str(raw.get("region") or "us-west-004").strip() or "us-west-004",
            "keyID": key_id,
            "applicationKey": app_key,
            "bucket": bucket,
            "publicBase": public_base,
        }
        if source.get("id") == default_id:
            chosen = candidate
            break
        if chosen is None:
            chosen = candidate
    return chosen


def _b2_cfg() -> Optional[dict[str, Any]]:
    now = time.monotonic()
    with _CACHE_LOCK:
        if now - float(_CACHE.get("at") or 0.0) < _CACHE_TTL:
            cached = _CACHE.get("cfg")
            return dict(cached) if cached else None
    try:
        cfg = _read_b2_source_cfg()
    except Exception as exc:  # noqa: BLE001 - Mongo 短暂不可用时按未配置处理
        logger.warning("b2 config load failed: %s", exc)
        cfg = None
    with _CACHE_LOCK:
        _CACHE["at"] = now
        _CACHE["cfg"] = cfg
    return dict(cfg) if cfg else None


def b2_direct_enabled() -> bool:
    return _b2_cfg() is not None


def _client(cfg: dict[str, Any]):
    import boto3
    from botocore.config import Config as BotoConfig
    from backend.app.qtb.stb.crypto import decrypt_secret

    return boto3.client(
        "s3",
        endpoint_url=(cfg.get("endpoint") or "https://s3.us-west-004.backblazeb2.com").strip(),
        region_name=(cfg.get("region") or "us-west-004").strip() or "us-west-004",
        aws_access_key_id=(cfg.get("keyID") or "").strip(),
        aws_secret_access_key=(decrypt_secret(cfg.get("applicationKey")) or "").strip(),
        config=BotoConfig(signature_version="s3v4", connect_timeout=10, retries={"max_attempts": 2}),
    )


def public_url_for_key(key: str) -> str:
    cfg = _b2_cfg()
    if cfg is None:
        return ""
    return f"{cfg['publicBase']}/{str(key or '').lstrip('/')}"


def put_bytes(key: str, content: bytes, content_type: str = "") -> str:
    """上传内存字节到配置的 B2 桶，返回公开访问 URL。"""
    cfg = _b2_cfg()
    if cfg is None:
        raise RuntimeError("B2 direct storage is not configured")
    if not content:
        raise ValueError("content is empty")
    clean_key = str(key or "").strip().lstrip("/")
    if not clean_key:
        raise ValueError("object key is empty")
    resolved_type = (content_type or "").strip() or _content_type(clean_key)
    kwargs: dict[str, Any] = {
        "Bucket": cfg["bucket"],
        "Key": clean_key,
        "Body": content,
        "CacheControl": _CACHE_CONTROL,
    }
    if resolved_type:
        kwargs["ContentType"] = resolved_type
    _client(cfg).put_object(**kwargs)
    url = f"{cfg['publicBase']}/{clean_key}"
    logger.info("b2 put_bytes ok: %s (%sB) -> %s", clean_key, len(content), url)
    return url


def put_local_media(local_path: str) -> str:
    """上传内容库本地素材（{storage_dir}/media/<name>）到 B2，返回公开访问 URL。"""
    from backend.app.core.config import get_settings

    cfg = _b2_cfg()
    if cfg is None:
        raise RuntimeError("B2 direct storage is not configured")
    raw = str(local_path or "").strip()
    if not raw or "/" in raw or "\\" in raw or ".." in raw:
        raise ValueError(f"invalid local media path: {local_path}")
    fp = Path(get_settings().storage_dir) / "media" / raw
    if not fp.is_file():
        raise FileNotFoundError(f"local media missing: {raw}")
    platform = raw.split("-asset-")[0] if "-asset-" in raw else "xhs"
    platform = platform.strip().lower() or "xhs"
    key = f"{platform}/{raw}"
    content_type = _content_type(raw)
    _client(cfg).upload_file(
        str(fp),
        cfg["bucket"],
        key,
        ExtraArgs={"ContentType": content_type, "CacheControl": _CACHE_CONTROL},
    )
    url = f"{cfg['publicBase']}/{key}"
    logger.info("b2 put_local_media ok: %s -> %s", key, url)
    return url


def delete_object(key: str) -> bool:
    cfg = _b2_cfg()
    if cfg is None:
        logger.warning("b2 direct not configured, skip delete: %s", key)
        return False
    clean_key = str(key or "").strip().lstrip("/")
    if not clean_key:
        return False
    try:
        _client(cfg).delete_object(Bucket=cfg["bucket"], Key=clean_key)
        logger.info("b2 delete ok: %s", clean_key)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("b2 delete failed: %s: %s", clean_key, exc)
        return False
