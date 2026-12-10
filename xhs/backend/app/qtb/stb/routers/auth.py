"""移植 server/src/routes/auth.js（P1 增量）。

已移植：
- POST /api/auth/config                站点配置（公开）
- POST /api/auth/login                 账号密码登录
- POST /api/auth/register/send-code    注册验证码
- POST /api/auth/register              注册
- POST /api/auth/verify-code           校验验证码（重置流程）
- POST /api/auth/reset-password        重置密码
- POST /api/auth/change-password       修改密码
"""

from __future__ import annotations

import datetime as _dt
import random
import string

import bcrypt
from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel

from backend.app.qtb.stb import mailer
from backend.app.qtb.stb.auth import resolve_user_for_request, sign_access_token, verify_access_token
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


_CODE_CHARS = string.digits + string.ascii_uppercase


def _gen_code() -> str:
    return "".join(random.choices(_CODE_CHARS, k=6))


def _expiry_5min() -> _dt.datetime:
    return _dt.datetime.utcnow() + _dt.timedelta(minutes=5)


def _require_user(request: Request, authorization: str | None, x_stb_service_token: str | None) -> dict:
    user = resolve_user_for_request(authorization, x_stb_service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    return user


def _store_code(email: str, code_type: str) -> str:
    codes = get_collection("verificationcodes")
    rec = codes.find_one({"email": email, "type": code_type})
    code = _gen_code()
    doc = {"email": email, "type": code_type, "code": code, "expires": _expiry_5min(),
           "createdAt": _dt.datetime.utcnow()}
    if rec:
        codes.update_one({"_id": rec.get("_id")}, {"$set": doc})
    else:
        codes.insert_one(doc)
    return code


def _consume_code(email: str, code_type: str, code: str) -> bool:
    codes = get_collection("verificationcodes")
    rec = codes.find_one({"email": email, "type": code_type})
    now = _dt.datetime.utcnow()
    if not rec or rec.get("code") != code:
        if rec:
            codes.delete_one({"_id": rec.get("_id")})
        return False
    exp = rec.get("expires")
    if isinstance(exp, _dt.datetime) and exp < now:
        codes.delete_one({"_id": rec.get("_id")})
        return False
    codes.delete_one({"_id": rec.get("_id")})
    return True


def _smtp_enabled() -> bool:
    conf = get_collection("configs").find_one() or {}
    return bool((conf.get("smtp") or {}).get("enabled"))


def _hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


@router.post("/auth/register/send-code")
def register_send_code(body: dict):
    email = (body or {}).get("email")
    username = (body or {}).get("username")
    conf = get_collection("configs").find_one() or {}
    reg = conf.get("registration") or {}
    if not reg.get("enabled"):
        raise HTTPException(status_code=403, detail="注册已关闭")
    if reg.get("mode") != "verify_code":
        raise HTTPException(status_code=400, detail="当前注册方式无需验证码")
    if not _smtp_enabled():
        raise HTTPException(status_code=400, detail="未开启邮箱验证功能")
    users = get_collection("users")
    if users.find_one({"username": username}):
        raise HTTPException(status_code=400, detail="用户名已存在")
    if users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="该邮箱已注册")
    code = _store_code(email, "register")
    try:
        mailer.send_verification_code(email, code, "register")
    except mailer.MailError:
        raise HTTPException(status_code=500, detail="发送邮件失败")
    return {"message": "验证码已发送"}


@router.post("/auth/register")
def register(body: dict):
    b = body or {}
    username = b.get("username")
    password = b.get("password")
    email = b.get("email")
    code = b.get("code")
    invite_code = b.get("inviteCode")
    conf = get_collection("configs").find_one() or {}
    reg = conf.get("registration") or {}
    if not reg.get("enabled"):
        raise HTTPException(status_code=403, detail="注册已关闭")
    mode = reg.get("mode")
    invites = get_collection("invitecodes")
    if mode == "invite_code":
        if not invite_code:
            raise HTTPException(status_code=400, detail="需要提供邀请码才能注册")
        rec = invites.find_one({"code": invite_code})
        if not rec or rec.get("status") == "used":
            raise HTTPException(status_code=400, detail="无效的邀请码或邀请码已被使用")
    users = get_collection("users")
    if users.find_one({"username": username}):
        raise HTTPException(status_code=400, detail="用户名已存在")
    if users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="邮箱已被注册")
    if mode == "verify_code" and _smtp_enabled():
        if not code:
            raise HTTPException(status_code=400, detail="请输入验证码")
        if not _consume_code(email, "register", code):
            raise HTTPException(status_code=400, detail="验证码错误或已过期")
    if not password or len(password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能小于6位")
    user_count = users.count_documents({})
    now = _dt.datetime.utcnow()
    doc = {
        "username": username,
        "password": _hash_password(password),
        "email": email,
        "role": "admin" if user_count == 0 else "user",
        "founder": user_count == 0,
        "lastLogin": now,
        "status": "active",
        "createdAt": now,
        "socialType": "email",
        "avatar": None,
        "oauth": {},
    }
    res = users.insert_one(doc)
    user_id = res.inserted_id
    get_collection("images").update_many(
        {"uploaderEmail": email, "user": None}, {"$set": {"user": user_id}}
    )
    if mode == "invite_code" and invite_code:
        rec = invites.find_one({"code": invite_code})
        if rec:
            invites.update_one({"_id": rec["_id"]},
                               {"$set": {"status": "used", "usedBy": user_id, "usedAt": now}})
    token = sign_access_token({"userId": str(user_id), "role": doc["role"]})
    return {
        "message": "注册成功",
        "token": token,
        "user": {
            "_id": str(user_id), "username": username, "role": doc["role"],
            "status": doc["status"], "email": email, "founder": doc["founder"],
            "avatar": None, "oauth": {},
        },
    }


@router.post("/auth/verify-code")
def verify_code(body: dict):
    b = body or {}
    email = b.get("email")
    code = b.get("code")
    if not email:
        raise HTTPException(status_code=400, detail="邮箱为空")
    if not code:
        raise HTTPException(status_code=400, detail="请输入验证码")
    user = get_collection("users").find_one({"email": email})
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if not _consume_code(email, "reset", code) and not _consume_code(email, "register", code):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    token = sign_access_token({"userId": str(user["_id"]), "type": "reset"},
                              expires_in=_dt.timedelta(minutes=15))
    return {"token": token}


@router.post("/auth/reset-password")
def reset_password(body: dict):
    b = body or {}
    token = b.get("token")
    password = b.get("password") or ""
    try:
        decoded = verify_access_token(token)
    except Exception:
        raise HTTPException(status_code=400, detail="令牌已过期")
    if decoded.get("type") != "reset":
        raise HTTPException(status_code=400, detail="无效的令牌")
    users = get_collection("users")
    try:
        user = users.find_one({"_id": ObjectId(str(decoded.get("userId")))})
    except Exception:
        user = None
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能小于6位")
    users.update_one({"_id": user["_id"]},
                     {"$set": {"password": _hash_password(password), "verificationCode": None}})
    return {"message": "密码重置成功"}


@router.post("/auth/change-password")
def change_password(body: dict, request: Request,
                    authorization: str | None = Header(None),
                    x_stb_service_token: str | None = Header(None)):
    user = _require_user(request, authorization, x_stb_service_token)
    b = body or {}
    old = b.get("oldPassword") or ""
    new = b.get("newPassword") or ""
    if not _check_password(old, str(user.get("password") or "")):
        raise HTTPException(status_code=400, detail="旧密码错误")
    if len(new) < 6:
        raise HTTPException(status_code=400, detail="新密码长度不能小于6位")
    get_collection("users").update_one({"_id": user["_id"]}, {"$set": {"password": _hash_password(new)}})
    return {"message": "密码修改成功"}


@router.post("/auth/send-code")
def send_code(body: dict):
    b = body or {}
    email = b.get("email")
    code_type = b.get("type")
    if not _smtp_enabled():
        raise HTTPException(status_code=400, detail="未开启邮箱验证功能")
    if not get_collection("users").find_one({"email": email}):
        raise HTTPException(status_code=404, detail="用户不存在")
    code = _store_code(email, code_type or "reset")
    try:
        mailer.send_verification_code(email, code, code_type or "reset")
    except mailer.MailError:
        raise HTTPException(status_code=500, detail="发送邮件失败")
    return {"message": "验证码已发送"}
