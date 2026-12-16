"""对齐 server/src/services/albumSession.js 与 utils/albumCutoff.js。

- verify_entry_token: 校验公众号入口令牌（ALBUM_LINK_SECRET, aud=stb-album, sub=album-entry）
- create_album_session / resolve_album_session: 基于 Mongo album_sessions 集合的短期会话
- build_album_cutoff / cutoff_label: 可见时间范围过滤

回传 SQ 内部事件（reportEvent）与 AlbumLinkView 统计在 QTB 中可省，这里仅保留会话与截止逻辑。
"""

from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from backend.app.qtb.stb.db import get_collection


def _link_secret() -> str:
    return os.getenv("ALBUM_LINK_SECRET", "") or os.getenv("JWT_SECRET", "")


def _sha256(value) -> str:
    return hashlib.sha256(str(value or "").encode()).hexdigest()


def verify_entry_token(token: str) -> dict:
    secret = os.getenv("ALBUM_LINK_SECRET", "")
    if not secret:
        raise RuntimeError("ALBUM_LINK_SECRET 未配置")
    payload = jwt.decode(str(token or ""), secret, algorithms=["HS256"], options={"verify_aud": False})
    if payload.get("sub") != "album-entry" or payload.get("aud") != "stb-album":
        err = RuntimeError("入口令牌无效")
        err.status = 403  # type: ignore[attr-defined]
        raise err
    return payload


def create_album_session(album_id: str, token: str) -> dict:
    payload = verify_entry_token(token)
    if str(payload.get("albumId")) != str(album_id):
        err = RuntimeError("入口令牌与相册不匹配")
        err.status = 403  # type: ignore[attr-defined]
        raise err
    raw = secrets.token_urlsafe(32)
    ttl = max(300, int(payload.get("sessionTtl") or 7200))
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl)
    doc = {
        "album": _to_oid(album_id),
        "tokenHash": _sha256(raw),
        "entryJti": str(payload.get("jti") or ""),
        "linkId": int(payload.get("linkId") or 0),
        "viewerHash": str(payload.get("viewerHash") or ""),
        "dateMode": str(payload.get("dateMode") or ""),
        "cutoff": _parse_dt(payload.get("cutoff")),
        "dayStart": _parse_dt(payload.get("dayStart")),
        "dayEnd": _parse_dt(payload.get("dayEnd")),
        "expiresAt": expires_at,
        "createdAt": now,
    }
    get_collection("album_sessions").insert_one(doc)
    return {
        "token": raw,
        "cutoff": doc["cutoff"],
        "dateMode": doc["dateMode"],
        "dayStart": doc["dayStart"],
        "dayEnd": doc["dayEnd"],
        "expiresAt": expires_at,
    }


def resolve_album_session(album_id, token: str) -> Optional[dict]:
    if not token:
        return None
    return get_collection("album_sessions").find_one({
        "album": _to_oid(album_id),
        "tokenHash": _sha256(token),
        "expiresAt": {"$gt": datetime.now(timezone.utc)},
    })


def _to_oid(value):
    from bson import ObjectId
    try:
        return ObjectId(str(value))
    except Exception:
        return value


def _parse_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        from datetime import datetime as _dt
        return _dt.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


def _visible_at_or_upload(rng):
    return [
        {
            "publishAt": None,
            "$or": [
                {"createdAt": rng},
                {"createdAt": None, "capturedAt": rng},
            ],
        },
        {"publishAt": rng},
    ]


def build_album_cutoff(session: Optional[dict]) -> dict:
    if not session:
        return {}
    if session.get("dateMode") == "same_day_only":
        ds, de = session.get("dayStart"), session.get("dayEnd")
        if not ds or not de:
            return {}
        return {"$or": _visible_at_or_upload({"$gte": ds, "$lt": de})}
    cutoff = session.get("cutoff")
    if cutoff:
        return {"$or": _visible_at_or_upload({"$lt": cutoff})}
    return {}


def _fmt_shanghai(value, with_time: bool) -> str:
    import datetime as _dt
    dt = _dt.datetime.fromisoformat(str(value)) if not isinstance(value, _dt.datetime) else value
    dt = dt.astimezone(_dt.timezone(_dt.timedelta(hours=8)))
    if with_time:
        return dt.strftime("%Y-%m-%d %H:%M")
    return dt.strftime("%Y-%m-%d")


def cutoff_label(session: Optional[dict]) -> str:
    if not session:
        return ""
    if session.get("dateMode") == "same_day_only" and session.get("dayStart"):
        return f"仅显示 {_fmt_shanghai(session['dayStart'], False)} 当天内容"
    if session.get("cutoff"):
        return f"当前可见：截至 {_fmt_shanghai(session['cutoff'], True)}"
    return ""