from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)


def r2_direct_enabled() -> bool:
    s = get_settings()
    return bool(
        s.r2_account_id.strip()
        and s.r2_access_key_id.strip()
        and s.r2_secret_access_key.strip()
        and s.r2_bucket.strip()
    )


def _client():
    import boto3
    from botocore.config import Config as BotoConfig

    s = get_settings()
    return boto3.client(
        "s3",
        region_name="auto",
        endpoint_url=f"https://{s.r2_account_id.strip()}.r2.cloudflarestorage.com",
        aws_access_key_id=s.r2_access_key_id.strip(),
        aws_secret_access_key=s.r2_secret_access_key.strip(),
        config=BotoConfig(signature_version="s3v4", retries={"max_attempts": 2}),
    )


def _content_type(name: str) -> str:
    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed
    lower = name.lower()
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".mp4"):
        return "video/mp4"
    return "application/octet-stream"


def put_local_media(local_path: str) -> str:
    """Upload storage media file to R2 under key `{platform}/{filename}` and return public URL.

    The platform segment is derived from the filename prefix (e.g. `douyin-asset-...`
    -> `douyin/`, `xhs-asset-...` -> `xhs/`) so douyin and xhs objects stay isolated.
    """
    s = get_settings()
    name = Path(local_path).name
    fp = Path(s.storage_dir) / "media" / name
    if not fp.is_file():
        raise FileNotFoundError(f"local media missing: {name}")
    platform = name.split("-asset-")[0] if "-asset-" in name else "xhs"
    platform = platform.strip().lower() or "xhs"
    key = f"{platform}/{name}"
    _client().upload_file(
        str(fp),
        s.r2_bucket.strip(),
        key,
        ExtraArgs={"ContentType": _content_type(name)},
    )
    base = (s.r2_public_url or f"https://{s.r2_bucket.strip()}.r2.dev").rstrip("/")
    url = f"{base}/{key}"
    logger.info(f"r2 direct upload ok: {key} -> {url}")
    return url


def public_url_for_key(key: str) -> str:
    s = get_settings()
    base = (s.r2_public_url or f"https://{s.r2_bucket.strip()}.r2.dev").rstrip("/")
    return f"{base}/{key.lstrip('/')}"


def put_bytes(key: str, content: bytes, content_type: str = "") -> str:
    """Upload in-memory bytes to R2 under the given object key and return the public URL."""
    if not r2_direct_enabled():
        raise RuntimeError("R2 direct storage is not configured")
    if not content:
        raise ValueError("content is empty")
    clean_key = (key or "").strip().lstrip("/")
    if not clean_key:
        raise ValueError("object key is empty")
    s = get_settings()
    resolved_type = (content_type or "").strip() or _content_type(clean_key)
    kwargs: dict[str, Any] = {
        "Bucket": s.r2_bucket.strip(),
        "Key": clean_key,
        "Body": content,
    }
    if resolved_type:
        kwargs["ContentType"] = resolved_type
    _client().put_object(**kwargs)
    url = public_url_for_key(clean_key)
    logger.info(f"r2 put_bytes ok: {clean_key} ({len(content)}B) -> {url}")
    return url


def delete_object(key: str) -> bool:
    """Delete an R2 object by key. Returns True when the delete call succeeds."""
    if not r2_direct_enabled():
        logger.warning(f"r2 direct not configured, skip delete: {key}")
        return False
    s = get_settings()
    try:
        _client().delete_object(Bucket=s.r2_bucket.strip(), Key=key)
        logger.info(f"r2 delete ok: {key}")
        return True
    except Exception as exc:
        logger.warning(f"r2 delete failed: {key}: {exc}")
        return False
