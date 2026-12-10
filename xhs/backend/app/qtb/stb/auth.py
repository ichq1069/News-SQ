"""STB JWT 与鉴权工具，对齐 server/src/utils/jwt.js 与 middleware/auth.js。

- 签名/校验 HS256，audience/issuer 与 STB 默认值一致，保证存量 token 可用。
- Service Token 头 X-STB-Service-Token 校验。
"""

from __future__ import annotations

import hmac
import os
from typing import Optional

import jwt

from backend.app.qtb.stb.db import get_collection


def _secret() -> str:
    return os.getenv("JWT_SECRET", "")


def _audience() -> str:
    return os.getenv("JWT_AUDIENCE", "stb-web")


def _issuer() -> str:
    return os.getenv("JWT_ISSUER", "stb")


def sign_access_token(payload: dict, expires_in=None) -> str:
    import datetime as _dt

    body = dict(payload)
    now = _dt.datetime.now(_dt.timezone.utc)
    body["iat"] = now
    if expires_in is None:
        delta = _dt.timedelta(days=7)
    elif isinstance(expires_in, (int, float)):
        delta = _dt.timedelta(days=expires_in)
    else:
        delta = expires_in
    body["exp"] = now + delta
    body["aud"] = _audience()
    body["iss"] = _issuer()
    return jwt.encode(body, _secret(), algorithm="HS256")


def verify_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        _secret(),
        algorithms=["HS256"],
        audience=_audience(),
        issuer=_issuer(),
    )


def _service_token_ok(provided: str) -> bool:
    expected = os.getenv("STB_SERVICE_TOKEN", "")
    if not (expected and provided):
        return False
    return hmac.compare_digest(provided.encode(), expected.encode())


def _is_service_path(url: str) -> bool:
    if url.startswith("/api/admin/"):
        return True
    import re

    if re.match(r"^/api/images/albums/[^/]+/upload/?(?:\?|$)", url):
        return True
    if url.startswith("/api/parse/admin/"):
        return True
    return bool(re.match(r"^/api/auth/albums/[^/]+/tourist-uploads/", url))


def _service_user() -> Optional[dict]:
    username = os.getenv("STB_SERVICE_USER", "boy").strip()
    coll = get_collection("users")
    user = coll.find_one({"username": username}) if username else None
    if not user:
        user = coll.find_one({"role": "admin"})
    return user


def resolve_user_for_request(
    authorization: Optional[str],
    service_token: Optional[str],
    original_url: str,
) -> Optional[dict]:
    """返回 STB 用户文档（dict），失败返回 None。"""
    if _service_token_ok(service_token or "") and _is_service_path(original_url):
        user = _service_user()
        if user:
            return user
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        return None
    token = authorization[len("Bearer "):]
    try:
        decoded = verify_access_token(token)
    except Exception:
        return None
    user_id = decoded.get("userId")
    if not user_id:
        return None
    coll = get_collection("users")
    from bson import ObjectId

    try:
        return coll.find_one({"_id": ObjectId(str(user_id))})
    except Exception:
        return None
