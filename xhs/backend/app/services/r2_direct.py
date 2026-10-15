from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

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
    """Upload storage media file to R2 under key `xhs/{filename}` and return public URL."""
    s = get_settings()
    name = Path(local_path).name
    fp = Path(s.storage_dir) / "media" / name
    if not fp.is_file():
        raise FileNotFoundError(f"local media missing: {name}")
    key = f"xhs/{name}"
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
