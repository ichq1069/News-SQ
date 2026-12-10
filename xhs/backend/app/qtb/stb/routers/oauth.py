"""移植 server/src/routes/oauth.js —— 第三方登录（GitHub / Google / Linux.do）。

- GET  /oauth/{type}           发起登录/绑定（重定向到服务商）
- GET  /oauth/{type}/callback  回调：换取令牌、拉取资料、登录或绑定
- POST /oauth/bind             生成绑定跳转地址
- POST /oauth/unbind           解绑第三方账号

用标准库 urllib 完成服务商 HTTP 交互，PyJWT 处理 bindToken（与 STB 一致的
无 aud/iss HS256 短期 token）。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from backend.app.qtb.stb.db import get_collection

router = APIRouter()

SUPPORTED = {"github", "google", "linuxdo"}

GITHUB_AUTH = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN = "https://github.com/login/oauth/access_token"
GITHUB_USER = "https://api.github.com/user"
GITHUB_EMAILS = "https://api.github.com/user/emails"

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO = "https://www.googleapis.com/oauth2/v3/userinfo"

LINUXDO_AUTH = "https://connect.linux.do/oauth2/authorize"
LINUXDO_TOKEN = "https://connect.linux.do/oauth2/token"
LINUXDO_USERINFO = "https://connect.linux.do/api/user"


def _secret() -> str:
    return os.getenv("JWT_SECRET", "")


def _conf() -> dict:
    return get_collection("configs").find_one() or {}


def _sign_bind_token(payload: dict, minutes: int = 5) -> str:
    now = datetime.now(timezone.utc)
    body = dict(payload)
    body["iat"] = now
    body["exp"] = now + timedelta(minutes=minutes)
    return jwt.encode(body, _secret(), algorithm="HS256")


def _verify_bind_token(token: str) -> dict:
    return jwt.decode(token, _secret(), algorithms=["HS256"])


def _is_bind_state(value: Optional[str]) -> bool:
    return bool(value and value.startswith("eyJ"))


def _http_json(url: str, method: str = "GET", headers: Optional[dict] = None,
               data: Optional[bytes] = None, timeout: int = 15):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "replace")
    return json.loads(raw) if raw else {}


def _http_form_json(url: str, fields: dict, headers: Optional[dict] = None):
    data = urllib.parse.urlencode(fields).encode("utf-8")
    h = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    if headers:
        h.update(headers)
    return _http_json(url, method="POST", headers=h, data=data)


def _oauth_conf(conf: dict, provider: str) -> dict:
    return ((conf.get("oauth") or {}).get(provider)) or {}


def _site_url(conf: dict) -> str:
    return (conf.get("site") or {}).get("url") or ""


def _redirect_uri(conf: dict, provider: str) -> str:
    oc = _oauth_conf(conf, provider)
    cb = oc.get("callbackUrl") or ""
    return f"{_site_url(conf)}{cb}"


def _build_auth_url(conf: dict, provider: str, state: str) -> str:
    oc = _oauth_conf(conf, provider)
    redirect_uri = _redirect_uri(conf, provider)
    if provider == "github":
        params = {
            "client_id": oc.get("clientId") or "",
            "redirect_uri": redirect_uri,
            "scope": "user:email",
            "state": state,
        }
        return f"{GITHUB_AUTH}?{urllib.parse.urlencode(params)}"
    if provider == "google":
        params = {
            "client_id": oc.get("clientId") or "",
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "consent",
        }
        return f"{GOOGLE_AUTH}?{urllib.parse.urlencode(params)}"
    if provider == "linuxdo":
        params = {
            "client_id": oc.get("clientId") or "",
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "user:profile",
            "state": state or "",
        }
        return f"{LINUXDO_AUTH}?{urllib.parse.urlencode(params)}"
    raise HTTPException(status_code=400, detail="不支持的 OAuth 类型")


def _fetch_profile(conf: dict, provider: str, code: str) -> dict:
    """返回 {id, username, email, accessToken}。"""
    oc = _oauth_conf(conf, provider)
    redirect_uri = _redirect_uri(conf, provider)
    client_id = oc.get("clientId") or ""
    client_secret = oc.get("clientSecret") or ""

    if provider == "github":
        tokens = _http_form_json(GITHUB_TOKEN, {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
        })
        access = tokens.get("access_token")
        if not access:
            raise HTTPException(status_code=400, detail="获取访问令牌失败")
        h = {"Authorization": f"Bearer {access}", "Accept": "application/json",
             "User-Agent": "stb-qtb"}
        user = _http_json(GITHUB_USER, headers=h)
        email = user.get("email")
        if not email:
            try:
                emails = _http_json(GITHUB_EMAILS, headers=h)
                primary = next((e for e in emails if e.get("primary")), emails[0] if emails else None)
                email = primary.get("email") if primary else None
            except Exception:
                email = None
        return {"id": str(user.get("id")), "username": user.get("login"),
                "email": email, "accessToken": access}

    if provider == "google":
        tokens = _http_form_json(GOOGLE_TOKEN, {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        })
        access = tokens.get("access_token")
        if not access:
            raise HTTPException(status_code=400, detail="获取访问令牌失败")
        info = _http_json(GOOGLE_USERINFO, headers={"Authorization": f"Bearer {access}"})
        return {"id": str(info.get("sub") or info.get("id")),
                "username": info.get("name") or info.get("email"),
                "email": info.get("email"), "accessToken": access}

    if provider == "linuxdo":
        tokens = _http_form_json(LINUXDO_TOKEN, {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        })
        access = tokens.get("access_token")
        if not access:
            raise HTTPException(status_code=400, detail="获取访问令牌失败")
        info = _http_json(LINUXDO_USERINFO, headers={
            "Authorization": f"Bearer {access}",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0",
        })
        return {"id": str(info.get("id") or info.get("sub")),
                "username": info.get("username") or info.get("name"),
                "email": info.get("email"), "accessToken": access}

    raise HTTPException(status_code=400, detail="不支持的 OAuth 类型")


def _find_oauth_user(provider: str, oauth_id: str):
    return get_collection("users").find_one({f"oauth.{provider}.id": oauth_id})


def _handle_login(provider: str, profile: dict) -> dict:
    users = get_collection("users")
    user = _find_oauth_user(provider, profile["id"])
    if user:
        return {"user": user, "needRegister": False}
    if profile.get("email"):
        user = users.find_one({"email": profile["email"]})
        if user:
            users.update_one({"_id": user["_id"]}, {"$set": {
                f"oauth.{provider}": {
                    "id": profile["id"], "username": profile.get("username"),
                    "email": profile.get("email"), "accessToken": profile.get("accessToken"),
                }
            }})
            return {"user": user, "needRegister": False}
    return {"needRegister": True, "oauthData": {"type": provider, **profile}}


def _attach_oauth(provider: str, profile: dict) -> None:
    existing = _find_oauth_user(provider, profile["id"])
    user_id = profile["_userId"]
    if existing and str(existing["_id"]) != str(user_id):
        raise HTTPException(status_code=400, detail="该账号已被其他用户绑定")
    from bson import ObjectId

    get_collection("users").update_one({"_id": ObjectId(str(user_id))}, {"$set": {
        f"oauth.{provider}": {
            "id": profile["id"], "username": profile.get("username"),
            "email": profile.get("email"), "accessToken": profile.get("accessToken"),
        }
    }})


def _append_token(redirect_url: str, token: str) -> str:
    sep = "&" if "?" in redirect_url else "?"
    return f"{redirect_url}{sep}{urllib.parse.urlencode({'token': token})}"


@router.get("/oauth/{provider}")
def oauth_start(provider: str, bindToken: str | None = None, redirectUrl: str | None = None,
):
    conf = _conf()
    oauth = conf.get("oauth") or {}
    if not oauth.get("enabled"):
        raise HTTPException(status_code=400, detail="社会化登录功能未开启")
    if provider not in SUPPORTED:
        raise HTTPException(status_code=400, detail="不支持的 OAuth 类型")
    oc = _oauth_conf(conf, provider)
    if not oc.get("enabled"):
        raise HTTPException(status_code=400, detail=f"{provider} 登录功能未开启")
    if not oc.get("clientId") or not oc.get("clientSecret"):
        raise HTTPException(status_code=400, detail="OAuth 未正确配置")
    state = bindToken or redirectUrl or ""
    return RedirectResponse(_build_auth_url(conf, provider, state), status_code=302)


@router.get("/oauth/{provider}/callback")
def oauth_callback(provider: str, code: str | None = None, state: str | None = None):
    if provider not in SUPPORTED:
        raise HTTPException(status_code=400, detail="不支持的 OAuth 类型")
    if not code:
        raise HTTPException(status_code=400, detail="缺少授权码")
    conf = _conf()
    profile = _fetch_profile(conf, provider, code)

    from backend.app.qtb.stb.auth import sign_access_token

    if _is_bind_state(state):
        decoded = _verify_bind_token(state)
        profile["_userId"] = decoded.get("id")
        _attach_oauth(provider, profile)
        return RedirectResponse(decoded.get("redirectUrl") or "/", status_code=302)

    result = _handle_login(provider, profile)
    if result.get("needRegister"):
        return RedirectResponse("/register?oauth=true", status_code=302)
    user = result["user"]
    login_token = sign_access_token({"userId": str(user["_id"]), "role": user.get("role")})
    redirect_url = state or "/"
    return RedirectResponse(_append_token(redirect_url, login_token), status_code=302)


@router.post("/oauth/bind")
def oauth_bind(body: dict | None = None):
    conf = _conf()
    oauth = conf.get("oauth") or {}
    if not oauth.get("enabled"):
        raise HTTPException(status_code=400, detail="社会化登录功能未开启")
    body = body or {}
    provider = body.get("type")
    user_id = body.get("userId")
    redirect_url = body.get("redirectUrl")
    if not provider or not user_id:
        raise HTTPException(status_code=400, detail="参数错误")
    if not _oauth_conf(conf, provider).get("enabled"):
        raise HTTPException(status_code=400, detail=f"{provider} 登录功能未开启")
    from bson import ObjectId

    try:
        user = get_collection("users").find_one({"_id": ObjectId(str(user_id))})
    except Exception:
        user = None
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    bind_token = _sign_bind_token({"id": str(user_id), "redirectUrl": redirect_url or "/"})
    return {"authUrl": f"{_site_url(conf)}/oauth/{provider}?bindToken={bind_token}"}


@router.post("/oauth/unbind")
def oauth_unbind(body: dict | None = None):
    conf = _conf()
    oauth = conf.get("oauth") or {}
    if not oauth.get("enabled"):
        raise HTTPException(status_code=400, detail="社会化登录功能未开启")
    body = body or {}
    provider = body.get("type")
    user_id = body.get("userId")
    if not provider or not user_id:
        raise HTTPException(status_code=400, detail="参数错误")
    if not _oauth_conf(conf, provider).get("enabled"):
        raise HTTPException(status_code=400, detail=f"{provider} 登录功能未开启")
    from bson import ObjectId

    try:
        user = get_collection("users").find_one({"_id": ObjectId(str(user_id))})
    except Exception:
        user = None
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    get_collection("users").update_one({"_id": user["_id"]}, {"$unset": {f"oauth.{provider}": ""}})
    return {"message": "解绑成功"}
