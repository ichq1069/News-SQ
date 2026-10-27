from __future__ import annotations

import threading
from datetime import timedelta

import httpx
from sqlalchemy.orm import Session

from backend.app.core.security import decrypt_text, encrypt_text
from backend.app.core.time import shanghai_now
from backend.app.models import WechatAccount
from backend.app.services.wechat.errors import WechatError, raise_for_payload

STABLE_TOKEN_URL = "https://api.weixin.qq.com/cgi-bin/stable_token"
_REFRESH_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(account_id: int) -> threading.Lock:
    with _LOCKS_GUARD:
        lock = _REFRESH_LOCKS.get(account_id)
        if lock is None:
            lock = threading.Lock()
            _REFRESH_LOCKS[account_id] = lock
        return lock


def _cached_token(account: WechatAccount) -> str:
    if not account.access_token_enc:
        return ""
    try:
        return decrypt_text(account.access_token_enc)
    except Exception:
        return ""


def _valid(account: WechatAccount) -> bool:
    if not account.token_expires_at:
        return False
    return account.token_expires_at > shanghai_now() + timedelta(seconds=300)


def _fetch_token(account: WechatAccount, force: bool, timeout: float = 20) -> tuple[str, int]:
    try:
        secret = decrypt_text(account.app_secret_enc)
    except Exception as exc:
        raise WechatError(-1, "AppSecret 解密失败，请重新保存账号") from exc
    if not secret:
        raise WechatError(-1, "账号未配置 AppSecret")
    body = {
        "grant_type": "client_credential",
        "appid": account.app_id,
        "secret": secret,
    }
    if force:
        body["force_refresh"] = True
    try:
        response = httpx.post(STABLE_TOKEN_URL, json=body, timeout=timeout)
        payload = response.json()
    except Exception as exc:
        raise WechatError(-1, f"获取 access_token 失败: {exc}", retryable=True) from exc
    raise_for_payload(payload)
    token = str(payload.get("access_token") or "")
    if not token:
        raise WechatError(-1, "微信未返回 access_token")
    return token, int(payload.get("expires_in") or 7200)


def get_access_token(
    db: Session,
    account: WechatAccount,
    *,
    force: bool = False,
    timeout: float = 20,
) -> str:
    if not account.enabled:
        raise WechatError(-1, "公众号账号已停用")
    if not force and _valid(account):
        token = _cached_token(account)
        if token:
            return token
    with _lock_for(account.id):
        db.refresh(account)
        if not force and _valid(account):
            token = _cached_token(account)
            if token:
                return token
        token, expires_in = _fetch_token(account, force, timeout=timeout)
        account.access_token_enc = encrypt_text(token)
        account.token_expires_at = shanghai_now() + timedelta(seconds=max(60, expires_in))
        account.last_error = ""
        db.commit()
        return token
