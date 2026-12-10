"""移植 server/src/routes/auth.js 的公共与登录部分（P1 增量）。

已移植：
- POST /api/auth/config   站点配置（公开）
- POST /api/auth/login    账号密码登录
"""

from __future__ import annotations

import bcrypt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel

from backend.app.qtb.stb.auth import resolve_user_for_request, sign_access_token
from backend.app.qtb.stb.db import get_collection

router = APIRouter()


class LoginBody(BaseModel):
    username: str
    password: str


def _serialize_id(value):
    return str(value) if value is not None else None


def _describe_active_storage(user) -> dict:
    try:
        conf = get_collection("configs").find_one() or {}
    except Exception:
        conf = {}
    sources = ((conf.get("storage") or {}).get("sources")) or []
    source = sources[0] if sources else None
    if not source:
        return {"sourceId": None, "name": "本地存储", "type": "local"}
    return {"sourceId": source.get("id"), "name": source.get("name") or source.get("type"), "type": source.get("type")}


@router.post("/auth/config")
def auth_config(
    request: Request,
    authorization: str | None = Header(None),
    x_stb_service_token: str | None = Header(None),
):
    conf = get_collection("configs").find_one()
    if not conf:
        return {"error": None}
    site = conf.get("site") or {}
    upload = conf.get("upload") or {}
    ai = conf.get("ai") or {}
    smtp = conf.get("smtp") or {}
    oauth = conf.get("oauth") or {}
    registration = conf.get("registration") or {}
    thumbnail = conf.get("thumbnail") or {}
    user = resolve_user_for_request(authorization, x_stb_service_token, str(request.url.path))
    storage = _describe_active_storage(user)
    reg_mode = registration.get("mode") if registration.get("mode") in ("direct", "verify_code", "invite_code") else "verify_code"
    return {
        "upload": upload,
        "thumbnail": thumbnail,
        "site": site,
        "storage": storage,
        "registration": {"enabled": registration.get("enabled", True) is not False, "mode": reg_mode},
        "ai": {"enabled": ai.get("enabled")},
        "smtp": {"enabled": smtp.get("enabled")},
        "oauth": {
            "enabled": oauth.get("enabled"),
            "github": {"enabled": (oauth.get("github") or {}).get("enabled")},
            "google": {"enabled": (oauth.get("google") or {}).get("enabled")},
            "linuxdo": {"enabled": (oauth.get("linuxdo") or {}).get("enabled")},
        },
    }


def _check_password(plain: str, hashed: str) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


@router.post("/auth/login")
def login(body: LoginBody):
    users = get_collection("users")
    user = users.find_one({"username": body.username})
    if not user or not _check_password(body.password, str(user.get("password") or "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名或密码错误")
    if user.get("status") == "disabled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号已被禁用")
    users.update_one({"_id": user["_id"]}, {"$set": {"lastLogin": __import__("datetime").datetime.utcnow()}})
    token = sign_access_token({"userId": str(user["_id"]), "role": user.get("role")})
    return {
        "token": token,
        "user": {
            "_id": _serialize_id(user.get("_id")),
            "username": user.get("username"),
            "role": user.get("role"),
            "status": user.get("status"),
            "email": user.get("email"),
            "founder": user.get("founder"),
            "avatar": user.get("avatar"),
            "oauth": user.get("oauth"),
        },
    }
