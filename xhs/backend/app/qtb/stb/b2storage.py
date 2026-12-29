"""Backblaze B2 存储（S3 兼容 API + 官方 native SDK）。

配置（configs.storage.sources 中 type=b2 的源）：
- b2.endpoint    S3 兼容端点（默认 https://s3.us-west-004.backblazeb2.com）
- b2.region      区域（默认 us-west-004）
- b2.keyID       applicationKeyId
- b2.applicationKey applicationKey
- b2.bucket      桶名
- b2.publicBase  公开访问域名（如 https://xhs-b2.wo58.cn，Cloudflare 前置）

上传/删除走 S3 兼容接口（boto3）；连接测试与账户级管理操作走官方
b2sdk（native API，主密钥与桶级密钥均可授权）。
"""

from __future__ import annotations

import time

from backend.app.qtb.stb.crypto import decrypt_secret

_DEFAULT_ENDPOINT = "https://s3.us-west-004.backblazeb2.com"
_DEFAULT_REGION = "us-west-004"
_CACHE_CONTROL = "public, max-age=31536000, immutable"
_KEY_CAPABILITIES = ["listBuckets", "listAllBucketNames", "listFiles",
                     "readFiles", "writeFiles", "deleteFiles"]

_CONTENT_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "mp4": "video/mp4",
    "m4v": "video/x-m4v",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "mkv": "video/x-matroska",
    "avi": "video/x-msvideo",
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


def _clean_base(value) -> str:
    return str(value or "").strip().rstrip("/")


def public_base(cfg: dict) -> str:
    provider = str(cfg.get("cdnProvider") or "").strip()
    bases = cfg.get("cdnBases")
    if provider and isinstance(bases, dict):
        chosen = _clean_base(bases.get(provider))
        if chosen:
            return chosen
    return _clean_base(cfg.get("publicBase"))


def configured_public_bases(cfg: dict) -> list[str]:
    bases = [_clean_base(cfg.get("publicBase"))]
    raw = cfg.get("cdnBases")
    if isinstance(raw, dict):
        bases.extend(_clean_base(value) for value in raw.values())
    out = []
    for base in bases:
        if base and base not in out:
            out.append(base)
    return out


def public_url(cfg: dict, key: str) -> str:
    base = public_base(cfg)
    return f"{base}/{key.lstrip('/')}"


def key_from_url(cfg: dict, url: str) -> str:
    text = str(url or "")
    for base in sorted(configured_public_bases(cfg), key=len, reverse=True):
        if text.startswith(base + "/"):
            return text[len(base) + 1:]
    return ""


def upload_bytes(cfg: dict, key: str, data: bytes, content_type: str) -> None:
    _client(cfg).put_object(
        Bucket=cfg.get("bucket"), Key=key, Body=data,
        ContentType=content_type, CacheControl=_CACHE_CONTROL,
    )


def upload_file(cfg: dict, key: str, path, content_type: str) -> None:
    """上传本地文件（大视频走分片/流式，不一次性读入内存）。"""
    _client(cfg).upload_file(
        str(path),
        cfg.get("bucket"),
        key,
        ExtraArgs={"ContentType": content_type, "CacheControl": _CACHE_CONTROL},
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


def _native_api(key_id: str, application_key: str):
    from b2sdk.v3 import B2Api, InMemoryAccountInfo

    info = InMemoryAccountInfo()
    api = B2Api(info)
    api.authorize_account((key_id or "").strip(), decrypt_secret(application_key).strip())
    return api


def _find_bucket(api, bucket: str):
    from b2sdk.v3.exception import NonExistentBucket

    try:
        found = api.get_bucket_by_name(bucket)
    except NonExistentBucket:
        raise ValueError(f"桶 {bucket} 不存在或当前密钥无权查看")
    if found is None:
        raise ValueError(f"桶 {bucket} 不存在或当前密钥无权查看")
    return found


def native_test_connection(cfg: dict) -> str:
    """native authorize 验证（主密钥/桶级密钥均可），并校验桶可见性。"""
    bucket = (cfg.get("bucket") or "").strip()
    api = _native_api(cfg.get("keyID"), cfg.get("applicationKey"))
    if bucket:
        _find_bucket(api, bucket)
    return f"B2 native 授权正常（{bucket or '全部桶'}）"


def native_create_bucket_key(master_key_id: str, master_key: str,
                             bucket: str, key_name: str = "qtb-s3") -> dict:
    """用主密钥创建桶级 S3 密钥（绕开网页 keyID 显示格式不一致的坑）。"""
    api = _native_api(master_key_id, master_key)
    target = _find_bucket(api, bucket)
    result = api.create_key(_KEY_CAPABILITIES, key_name or "qtb-s3", bucket_ids=[target.id_])
    data = result.as_dict()
    return {
        "keyID": data["applicationKeyId"],
        "applicationKey": data["applicationKey"],
        "bucket": bucket,
        "keyName": key_name or "qtb-s3",
    }


def native_set_bucket_public(master_key_id: str, master_key: str, bucket: str) -> str:
    """用主密钥把桶设为 allPublic（公开读）。"""
    api = _native_api(master_key_id, master_key)
    target = _find_bucket(api, bucket)
    updated = target.update(bucket_type="allPublic")
    return f"桶 {bucket} 已设为 {updated.type_}"
