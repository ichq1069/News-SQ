from __future__ import annotations

import re
import secrets
from datetime import timedelta
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatBindCode,
    WechatMessage,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import mini as mini_service

BIND_KEYWORDS = {"绑定", "绑定账号", "账号绑定", "关联账号"}
CODE_RE = re.compile(r"^\d{6}$")
CODE_TTL_SECONDS = 600


def create_bind_code(db: Session, account: WechatAccount, openid: str) -> Optional[str]:
    if account.account_type != "subscription" or not openid:
        return None
    openid_hash = link_service.hmac_hex(openid, "openid")
    now = shanghai_now()
    db.execute(
        update(WechatBindCode)
        .where(
            WechatBindCode.account_id == account.id,
            WechatBindCode.openid_hash == openid_hash,
            WechatBindCode.used_at.is_(None),
        )
        .values(used_at=now)
    )
    for _ in range(5):
        code = f"{secrets.randbelow(1000000):06d}"
        row = WechatBindCode(
            account_id=account.id,
            openid_hash=openid_hash,
            code_hash=link_service.hmac_hex(code, "bindcode"),
            expires_at=now + timedelta(seconds=CODE_TTL_SECONDS),
        )
        db.add(row)
        try:
            db.commit()
            return code
        except IntegrityError:
            db.rollback()
    return None


def redeem_bind_code(
    db: Session,
    *,
    code: str,
    service_account: WechatAccount,
    unionid_hash: str,
) -> Optional[str]:
    if not unionid_hash:
        return "未获取到 UnionID，请确认当前服务号已认证并关注后再试。"
    row = db.scalar(
        select(WechatBindCode).where(WechatBindCode.code_hash == link_service.hmac_hex(code.strip(), "bindcode"))
    )
    if row is None:
        return None
    now = shanghai_now()
    if row.used_at is not None:
        return "该绑定码已使用，请在订阅号重新发送「绑定」获取新码。"
    if row.expires_at <= now:
        return "绑定码已过期，请在订阅号重新发送「绑定」获取新码。"
    existing = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.account_id == row.account_id,
            WechatUnionidBinding.unionid_hash == unionid_hash,
        )
    )
    if existing is None:
        existing = db.scalar(
            select(WechatUnionidBinding).where(
                WechatUnionidBinding.account_id == row.account_id,
                WechatUnionidBinding.openid_hash == row.openid_hash,
            )
        )
    if existing is None:
        db.add(
            WechatUnionidBinding(
                unionid_hash=unionid_hash,
                account_id=row.account_id,
                openid_hash=row.openid_hash,
            )
        )
    else:
        existing.unionid_hash = unionid_hash
        existing.openid_hash = row.openid_hash
    db.execute(
        update(WechatSubscriber)
        .where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.account_id == row.account_id,
            WechatSubscriber.openid_hash == row.openid_hash,
        )
        .values(unionid_hash=unionid_hash)
    )
    row.used_at = now
    row.unionid_hash = unionid_hash
    row.service_account_id = service_account.id
    db.commit()
    return "绑定成功，已把订阅号与当前微信账号关联。"


def _service_hint(db: Session) -> str:
    row = db.scalar(
        select(WechatAccount)
        .where(WechatAccount.account_type == "service", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )
    return f"「{row.name}」" if row and row.name else "服务号"


def handle_bridge_message(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
    *,
    base: str = "",
) -> str:
    if (message.msg_type or "").lower() != "text":
        return ""
    content = (message.content or "").strip()
    if account.account_type == "subscription" and content in BIND_KEYWORDS:
        code = create_bind_code(db, account, message.openid)
        if not code:
            return ""
        return (
            f"绑定码 {code}，10 分钟内有效。\n"
            f"请关注服务号{_service_hint(db)}，在对话框发送这 6 位数字，即可把订阅号与微信账号打通。"
        )
    if account.account_type == "service" and CODE_RE.match(content):
        mini_service.capture_unionid(db, account, message.openid, timeout=3.0)
        openid_hash = link_service.hmac_hex(message.openid, "openid")
        binding = db.scalar(
            select(WechatUnionidBinding).where(
                WechatUnionidBinding.account_id == account.id,
                WechatUnionidBinding.openid_hash == openid_hash,
            )
        )
        if binding is None:
            return "未获取到 UnionID，请确认当前服务号已认证并关注后再试。"
        return redeem_bind_code(
            db,
            code=content,
            service_account=account,
            unionid_hash=binding.unionid_hash,
        ) or ""
    return ""
