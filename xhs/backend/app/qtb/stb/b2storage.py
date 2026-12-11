"""Backblaze B2 存储（S3 兼容 API，对齐一代 r2 存储的上传/删除语义）。

配置（configs.storage.sources 中 type=b2 的源）：
- b2.endpoint    S3 兼容端点（默认 https://s3.us-west-004.backblazeb2.com）
- b2.region      区域（默认 us-west-004）
- b2.keyID       applicationKeyId
- b2.applicationKey applicationKey
- b2.bucket      桶名
- b2.publicBase  公开访问域名（如 https://xhs-b2.wo58.cn，Cloudflare 前置）
"""

from __future__ import annotations

import time

from backend.app.qtb.stb.crypto import decrypt_secret

_DEFAULT_ENDPOINT = "https://s3.us-west-004.backblazeb2.com"
_DEFAULT_REGION = "us-west-004"
_CACHE_CONTROL = "public, max-age=31536000, immutable"

_CONTENT_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "bmp": "image/bmp",
}


def content_type_for(ext: str) -> str:
    return _CONTENT_TYPES.get((ext or "").lower(), "application/octet-stream")


def _client(cfg: dict):
    import boto3
    from botocore.config import Config as BotoConfig

    return boto3.client(
        "s3",
        endpoint_url=(cfg.get("endpoint") or _DEFAULT_ENDPOINT).strip() or _DEFAULT_ENDPOINT,
        aws_access_key_id=(cfg.get("keyID") or "").strip(),
        aws_secret_access_key=(decrypt_secret(cfg.get("applicationKey")) or "").strip(),
        region_name=(cfg.get("region") or _DEFAULT_REGION).strip() or _DEFAULT_REGION,
        config=BotoConfig(signature_version="s3v4", retries={"max_attempts": 3}),
    )


def public_url(cfg: dict, key: str) -> str:
    base = (cfg.get("publicBase") or "").strip().rstrip("/")
    return f"{base}/{key.lstrip('/')}"


def key_from_url(cfg: dict, url: str) -> str:
    base = (cfg.get("publicBase") or "").strip().rstrip("/")
    text = str(url or "")
    if base and text.startswith(base + "/"):
        return text[len(base) + 1:]
    return ""


def upload_bytes(cfg: dict, key: str, data: bytes, content_type: str) -> None:
    _client(cfg).put_object(
        Bucket=cfg.get("bucket"), Key=key, Body=data,
        ContentType=content_type, CacheControl=_CACHE_CONTROL,
    )


def delete_object(cfg: dict, key: str) -> None:
    _client(cfg).delete_object(Bucket=cfg.get("bucket"), Key=key)


def test_connection(cfg: dict) -> str:
    bucket = (cfg.get("bucket") or "").strip()
    client = _client(cfg)
    client.head_bucket(Bucket=bucket)
    test_key = f"stb-test-{int(time.time() * 1000)}.txt"
    client.put_object(Bucket=bucket, Key=test_key, Body=b"stb-test", ContentType="text/plain")
    client.delete_object(Bucket=bucket, Key=test_key)
    return f"B2 连接正常（{bucket}）"
