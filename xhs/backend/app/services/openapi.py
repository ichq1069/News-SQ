from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import quote, urljoin, urlsplit

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from backend.app.core.signed_url import sign_media_url
from backend.app.core.time import shanghai_now
from backend.app.models import OpenApiKey, OpenApiUsageLog

SCOPES: dict[str, str] = {
    "images:read": "读取相册与图片列表",
    "images:write": "上传图片（本地文件 / 远程 URL）",
    "albums:read": "读取相册列表",
}
DEFAULT_SCOPES: list[str] = ["images:read", "images:write", "albums:read"]

KEY_PREFIX = "stb_"

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[int, deque[float]] = {}


def _hash_key(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def _mask_key(value: str) -> str:
    if len(value) <= 12:
        return value
    return f"{value[:10]}...{value[-4:]}"


def _today() -> str:
    return shanghai_now().strftime("%Y-%m-%d")


def normalize_scopes(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return list(DEFAULT_SCOPES)
    seen: list[str] = []
    for item in raw:
        value = str(item or "").strip()
        if value in SCOPES and value not in seen:
            seen.append(value)
    return seen or list(DEFAULT_SCOPES)


def serialize_key(row: OpenApiKey, *, plain: str = "") -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": row.id,
        "name": row.name or "",
        "prefix": row.key_prefix or "",
        "masked": _mask_key(row.key_prefix or ""),
        "scopes": list(row.scopes or []),
        "note": row.note or "",
        "enabled": bool(row.enabled),
        "quota_daily": int(row.quota_daily or 0),
        "rate_limit_per_min": int(row.rate_limit_per_min or 0),
        "used_today": int(row.used_today or 0),
        "used_day": row.used_day or "",
        "request_count": int(row.request_count or 0),
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    if plain:
        payload["key"] = plain
    return payload


def list_keys(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(OpenApiKey).order_by(OpenApiKey.id.desc())).all()
    return [serialize_key(row) for row in rows]


def create_key(
    db: Session,
    *,
    name: str = "",
    note: str = "",
    scopes: Any = None,
    quota_daily: int = 1000,
    rate_limit_per_min: int = 60,
    expires_at: Optional[datetime] = None,
) -> dict[str, Any]:
    plain = KEY_PREFIX + secrets.token_hex(24)
    prefix = plain[:12]
    row = OpenApiKey(
        name=(name or "").strip()[:64] or "未命名 Key",
        key_prefix=prefix,
        key_hash=_hash_key(plain),
        scopes=normalize_scopes(scopes),
        note=(note or "").strip(),
        enabled=True,
        quota_daily=max(0, int(quota_daily or 0)),
        rate_limit_per_min=max(0, int(rate_limit_per_min or 0)),
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_key(row, plain=plain)


def update_key(db: Session, key_id: int, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    row = db.get(OpenApiKey, key_id)
    if row is None:
        return None
    plain = ""
    if "name" in payload:
        row.name = str(payload.get("name") or "").strip()[:64]
    if "note" in payload:
        row.note = str(payload.get("note") or "").strip()
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
        row.revoked_at = None if row.enabled else shanghai_now()
    if "scopes" in payload:
        row.scopes = normalize_scopes(payload.get("scopes"))
    if "quota_daily" in payload:
        row.quota_daily = max(0, int(payload.get("quota_daily") or 0))
    if "rate_limit_per_min" in payload:
        row.rate_limit_per_min = max(0, int(payload.get("rate_limit_per_min") or 0))
    if "expires_at" in payload:
        value = payload.get("expires_at")
        if not value:
            row.expires_at = None
        elif isinstance(value, str):
            try:
                row.expires_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                pass
    if payload.get("rotate"):
        plain = KEY_PREFIX + secrets.token_hex(24)
        row.key_prefix = plain[:12]
        row.key_hash = _hash_key(plain)
    row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return serialize_key(row, plain=plain)


def delete_key(db: Session, key_id: int) -> bool:
    row = db.get(OpenApiKey, key_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def authenticate(db: Session, provided: str) -> Optional[OpenApiKey]:
    value = (provided or "").strip()
    if not value or not value.startswith(KEY_PREFIX):
        return None
    prefix = value[:12]
    row = db.scalar(
        select(OpenApiKey).where(
            OpenApiKey.key_prefix == prefix, OpenApiKey.enabled.is_(True)
        )
    )
    if row is None:
        return None
    if not secrets.compare_digest(row.key_hash or "", _hash_key(value)):
        return None
    if row.revoked_at is not None:
        return None
    if row.expires_at is not None and row.expires_at < shanghai_now():
        return None
    return row


def has_scope(row: OpenApiKey, scope: str) -> bool:
    scopes = list(row.scopes or [])
    return scope in scopes


def check_rate_limit(key_id: int, limit_per_min: int) -> bool:
    """滑动窗口限流：limit_per_min <= 0 表示不限。"""
    if limit_per_min <= 0:
        return True
    now = time.monotonic()
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS.get(key_id)
        if bucket is None:
            bucket = deque()
            _RATE_BUCKETS[key_id] = bucket
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= limit_per_min:
            return False
        bucket.append(now)
        if len(_RATE_BUCKETS) > 4096:
            _RATE_BUCKETS.clear()
        return True


def reset_daily_if_needed(row: OpenApiKey) -> None:
    today = _today()
    if (row.used_day or "") != today:
        row.used_day = today
        row.used_today = 0


def quota_exceeded(row: OpenApiKey) -> bool:
    reset_daily_if_needed(row)
    limit = int(row.quota_daily or 0)
    if limit <= 0:
        return False
    return int(row.used_today or 0) >= limit


def consume(db: Session, row: OpenApiKey) -> None:
    reset_daily_if_needed(row)
    row.used_today = int(row.used_today or 0) + 1
    row.request_count = int(row.request_count or 0) + 1
    row.last_used_at = shanghai_now()
    db.commit()


def record_usage(
    db: Session,
    row: OpenApiKey,
    *,
    endpoint: str,
    method: str,
    status_code: int,
    bytes_out: int = 0,
    latency_ms: int = 0,
    ip: str = "",
) -> None:
    log = OpenApiUsageLog(
        key_id=row.id,
        endpoint=endpoint[:160],
        method=method[:8],
        status_code=int(status_code or 0),
        bytes_out=max(0, int(bytes_out or 0)),
        latency_ms=max(0, int(latency_ms or 0)),
        ip=(ip or "")[:64],
    )
    db.add(log)
    try:
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()


def usage_summary(db: Session, *, days: int = 7, key_id: int | None = None) -> dict[str, Any]:
    days = max(1, min(90, int(days or 7)))
    since = shanghai_now() - timedelta(days=days - 1)
    since = since.replace(hour=0, minute=0, second=0, microsecond=0)
    cond: list[Any] = [OpenApiUsageLog.created_at >= since]
    if key_id:
        cond.append(OpenApiUsageLog.key_id == int(key_id))
    total = int(db.scalar(select(func.count()).select_from(OpenApiUsageLog).where(*cond)) or 0)
    errors = int(
        db.scalar(
            select(func.count())
            .select_from(OpenApiUsageLog)
            .where(*cond, OpenApiUsageLog.status_code >= 400)
        )
        or 0
    )
    bytes_out = int(
        db.scalar(select(func.coalesce(func.sum(OpenApiUsageLog.bytes_out), 0)).where(*cond)) or 0
    )
    avg_latency = float(
        db.scalar(select(func.coalesce(func.avg(OpenApiUsageLog.latency_ms), 0)).where(*cond)) or 0
    )
    day_col = func.date(OpenApiUsageLog.created_at)
    day_rows = db.execute(
        select(
            day_col.label("day"),
            func.count().label("count"),
            func.sum(
                case((OpenApiUsageLog.status_code >= 400, 1), else_=0)
            ).label("errors"),
            func.coalesce(func.sum(OpenApiUsageLog.bytes_out), 0).label("bytes"),
        )
        .where(*cond)
        .group_by(day_col)
        .order_by(day_col.asc())
    ).all()
    by_day = [
        {
            "date": str(row.day)[:10],
            "count": int(row.count or 0),
            "errors": int(row.errors or 0),
            "bytes": int(row.bytes or 0),
        }
        for row in day_rows
    ]
    endpoint_rows = db.execute(
        select(
            OpenApiUsageLog.endpoint.label("endpoint"),
            func.count().label("count"),
            func.sum(
                case((OpenApiUsageLog.status_code >= 400, 1), else_=0)
            ).label("errors"),
            func.coalesce(func.avg(OpenApiUsageLog.latency_ms), 0).label("avg_latency"),
        )
        .where(*cond)
        .group_by(OpenApiUsageLog.endpoint)
        .order_by(func.count().desc())
    ).all()
    by_endpoint = [
        {
            "endpoint": row.endpoint or "",
            "count": int(row.count or 0),
            "errors": int(row.errors or 0),
            "avg_latency_ms": round(float(row.avg_latency or 0), 1),
        }
        for row in endpoint_rows
    ]
    key_rows = db.execute(
        select(
            OpenApiUsageLog.key_id.label("key_id"),
            func.count().label("count"),
            func.sum(
                case((OpenApiUsageLog.status_code >= 400, 1), else_=0)
            ).label("errors"),
        )
        .where(*cond)
        .group_by(OpenApiUsageLog.key_id)
        .order_by(func.count().desc())
    ).all()
    by_key = [
        {
            "key_id": int(row.key_id or 0),
            "count": int(row.count or 0),
            "errors": int(row.errors or 0),
        }
        for row in key_rows
    ]
    error_rows = db.scalars(
        select(OpenApiUsageLog)
        .where(*cond, OpenApiUsageLog.status_code >= 400)
        .order_by(OpenApiUsageLog.id.desc())
        .limit(20)
    ).all()
    recent_errors = [
        {
            "id": row.id,
            "key_id": row.key_id,
            "endpoint": row.endpoint,
            "method": row.method,
            "status_code": row.status_code,
            "latency_ms": row.latency_ms,
            "ip": row.ip,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in error_rows
    ]
    return {
        "days": days,
        "total": total,
        "success": max(0, total - errors),
        "errors": errors,
        "bytes": bytes_out,
        "avg_latency_ms": round(avg_latency, 1),
        "by_day": by_day,
        "by_endpoint": by_endpoint,
        "by_key": by_key,
        "recent_errors": recent_errors,
    }


# ---------------------------------------------------------------------------
# 远程图片抓取（带 SSRF 校验，复用 notes 的白名单与重定向校验）
# ---------------------------------------------------------------------------

_REMOTE_MAX_BYTES = 20 * 1024 * 1024
_REMOTE_MAX_REDIRECTS = 3
_REMOTE_TIMEOUT = (10, 30)


def _sniff_image_ext(content: bytes) -> str:
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return ""


def fetch_remote_image(url: str) -> tuple[bytes, str, str]:
    """下载远程图片，返回 (内容, content_type, 扩展名)。域名/跳转均在白名单内。"""
    import requests
    from backend.app.api import notes as notes_api

    current = (url or "").strip()
    if not current:
        raise ValueError("url 不能为空")
    for _ in range(_REMOTE_MAX_REDIRECTS + 1):
        parsed = urlsplit(current)
        if parsed.scheme not in ("http", "https"):
            raise ValueError("仅支持 http/https 图片地址")
        if not notes_api._thumb_allowed(current):
            raise ValueError("该图片域名不在允许列表内")
        try:
            response = requests.get(
                current,
                stream=True,
                timeout=_REMOTE_TIMEOUT,
                allow_redirects=False,
                headers={"User-Agent": "stb-openapi/1.0"},
            )
        except requests.RequestException as exc:
            raise ValueError(f"下载失败: {exc}") from exc
        try:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location") or ""
                if not location:
                    raise ValueError("重定向缺少 Location")
                current = notes_api._resolve_thumb_redirect(current, location)
                continue
            if response.status_code >= 400:
                raise ValueError(f"源站返回 HTTP {response.status_code}")
            content_type = (response.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type and not content_type.startswith("image/"):
                raise ValueError("目标不是图片")
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_content(64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > _REMOTE_MAX_BYTES:
                    raise ValueError("图片超过 20MB 限制")
                chunks.append(chunk)
            content = b"".join(chunks)
            if not content:
                raise ValueError("图片内容为空")
            ext = _sniff_image_ext(content)
            if not ext:
                raise ValueError("不是受支持的图片格式")
            return content, content_type or "image/jpeg", ext
        finally:
            response.close()
    raise ValueError("重定向次数过多")


def build_media_payload(
    file_name: str,
    *,
    size: int = 0,
    public_base: str = "",
) -> dict[str, Any]:
    """生成对外返回的图片信息：绝对 URL + 缩略图（480/1080）。"""
    base = (public_base or "").rstrip("/")
    rel = sign_media_url(file_name)
    abs_url = f"{base}{rel}" if base else rel
    thumb_rel = f"/api/notes/assets/thumb?url={quote(rel, safe='')}&w=480"
    thumb_hd_rel = f"/api/notes/assets/thumb?url={quote(rel, safe='')}&w=1080"
    return {
        "id": file_name,
        "file_name": file_name,
        "url": abs_url,
        "thumb": f"{base}{thumb_rel}" if base else thumb_rel,
        "thumb_hd": f"{base}{thumb_hd_rel}" if base else thumb_hd_rel,
        "size": int(size or 0),
    }
