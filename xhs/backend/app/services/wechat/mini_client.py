from __future__ import annotations

import os
import threading
import time
from typing import Any, Optional

import httpx

from backend.app.core.security import decrypt_text
from backend.app.models import WechatAccount
from backend.app.services.wechat.errors import WechatError, raise_for_payload

API_BASE = "https://api.weixin.qq.com"
STABLE_TOKEN_URL = f"{API_BASE}/cgi-bin/stable_token"

_CACHE: dict[str, tuple[str, float]] = {}
_LOCK = threading.Lock()


def _config(account: Optional[WechatAccount] = None) -> tuple[str, str]:
    if account is not None:
        try:
            secret = decrypt_text(account.app_secret_enc)
        except Exception as exc:
            raise WechatError(-1, "小程序 AppSecret 解密失败，请重新保存账号") from exc
        if not account.app_id or not secret:
            raise WechatError(-1, "小程序账号未配置 AppID/AppSecret")
        return account.app_id, secret
    appid = (os.getenv("WECHAT_MINI_APPID") or "").strip()
    secret = (os.getenv("WECHAT_MINI_SECRET") or "").strip()
    if not appid or not secret:
        raise WechatError(-1, "小程序未配置 AppID/AppSecret")
    return appid, secret


def get_access_token(force: bool = False, account: Optional[WechatAccount] = None) -> str:
    appid, secret = _config(account)
    now = time.time()
    if not force:
        cached = _CACHE.get(appid)
        if cached and cached[1] > now + 300:
            return cached[0]
    with _LOCK:
        cached = _CACHE.get(appid)
        if not force and cached and cached[1] > time.time() + 300:
            return cached[0]
        body: dict[str, Any] = {"grant_type": "client_credential", "appid": appid, "secret": secret}
        if force:
            body["force_refresh"] = True
        try:
            response = httpx.post(STABLE_TOKEN_URL, json=body, timeout=20)
            payload = response.json()
        except Exception as exc:
            raise WechatError(-1, f"获取小程序 access_token 失败: {exc}", retryable=True) from exc
        raise_for_payload(payload)
        token = str(payload.get("access_token") or "")
        if not token:
            raise WechatError(-1, "微信未返回小程序 access_token")
        expires_in = int(payload.get("expires_in") or 7200)
        _CACHE[appid] = (token, time.time() + max(300, expires_in))
        return token


def request(
    method: str,
    path: str,
    *,
    params: Optional[dict[str, Any]] = None,
    json_body: Optional[dict[str, Any]] = None,
    account: Optional[WechatAccount] = None,
) -> dict[str, Any]:
    query = dict(params or {})
    query["access_token"] = get_access_token(account=account)
    try:
        response = httpx.request(
            method,
            f"{API_BASE}{path}",
            params=query,
            json=json_body,
            timeout=60,
        )
        payload = response.json()
    except WechatError:
        raise
    except Exception as exc:
        raise WechatError(-1, f"小程序接口请求失败: {exc}", retryable=True) from exc
    if not isinstance(payload, dict):
        raise WechatError(-1, "小程序接口返回格式异常")
    if payload.get("errcode") in (40001, 42001):
        appid, _ = _config(account)
        _CACHE.pop(appid, None)
    raise_for_payload(payload)
    return payload


def get(path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    return request("GET", path, params=params)


def post(
    path: str,
    body: Optional[dict[str, Any]] = None,
    *,
    account: Optional[WechatAccount] = None,
) -> dict[str, Any]:
    return request("POST", path, json_body=body, account=account)
