from __future__ import annotations

import hashlib
import secrets
import time
from typing import Any

from sqlalchemy.orm import Session

from backend.app.models import WechatAccount
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError

_TICKET_CACHE: dict[int, tuple[str, int]] = {}
_TICKET_SAFETY_SECONDS = 300


def ticket(db: Session, account: WechatAccount) -> str:
    cached = _TICKET_CACHE.get(account.id)
    now = int(time.time())
    if cached and cached[1] > now:
        return cached[0]
    payload = WechatClient(db, account).get("/cgi-bin/ticket/getticket", {"type": "jsapi"})
    value = str(payload.get("ticket") or "")
    if not value:
        raise WechatError(-1, "获取 JS-SDK ticket 失败")
    expires_in = int(payload.get("expires_in") or 7200)
    _TICKET_CACHE[account.id] = (value, now + max(expires_in - _TICKET_SAFETY_SECONDS, 60))
    return value


def signature(jsapi_ticket: str, url: str, *, nonce: str = "", timestamp: int = 0) -> dict[str, Any]:
    nonce = nonce or secrets.token_urlsafe(12)
    timestamp = timestamp or int(time.time())
    raw = f"jsapi_ticket={jsapi_ticket}&noncestr={nonce}&timestamp={timestamp}&url={url}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()
    return {"timestamp": timestamp, "nonce_str": nonce, "signature": digest}


def config(db: Session, account: WechatAccount, url: str) -> dict[str, Any]:
    signed = signature(ticket(db, account), url)
    return {
        "app_id": account.app_id,
        "timestamp": signed["timestamp"],
        "nonce_str": signed["nonce_str"],
        "signature": signed["signature"],
    }
