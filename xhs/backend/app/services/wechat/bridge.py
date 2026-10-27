from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional
from urllib.parse import quote

from loguru import logger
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
from backend.app.services.wechat.client import WechatClient

BIND_KEYWORDS = {"绑定", "绑定账号", "账号绑定", "关联账号"}
CODE_RE = re.compile(r"^\d{6}$")
CODE_TTL_SECONDS = 600
BIND_SCENE_PREFIX = "bindcode_"
_SHOW_URL = "https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket="
# 被动回复预算 4 秒：二维码创建只占一小段，超时直接回退纯文本绑定指引。
QR_CREATE_TIMEOUT_SECONDS = 1.5


@dataclass
class BridgeReply:
    text: str = ""
    qr_url: str = ""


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
    bound_account_id = row.account_id
    bound_openid_hash = row.openid_hash
    db.commit()
    try:
        from backend.app.services.unified import links as unified_links
        from backend.app.services.unified import sync as unified_sync

        unified_links.ensure_identity(
            db,
            source=unified_links.SOURCE_OFFICIAL,
            account_id=bound_account_id,
            openid_hash=bound_openid_hash,
            unionid_hash=unionid_hash,
            last_seen_at=now,
            meta={
                "account_id": bound_account_id,
                "openid_masked": unified_links.mask_identity(bound_openid_hash),
            },
        )
        unified_sync.sync_unionid(db, unionid_hash=unionid_hash)
    except Exception as exc:
        # 统一观众合并失败不能影响绑定码结果；绑定结果已在上面提交，后续定时同步兜底。
        logger.warning(f"unified identity hook failed after bind code, account {bound_account_id}: {exc}")
        db.rollback()
    return "绑定成功，已把订阅号与当前微信账号关联。"


def service_account(db: Session) -> Optional[WechatAccount]:
    return db.scalar(
        select(WechatAccount)
        .where(WechatAccount.account_type == "service", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )


def _service_hint(db: Session) -> str:
    row = service_account(db)
    return f"「{row.name}」" if row and row.name else "服务号"


def bind_qr_url(db: Session, account: WechatAccount, code: str) -> str:
    """为绑定码生成服务号带参二维码，扫码即可自动回传绑定码。"""
    try:
        payload = WechatClient(db, account).post(
            "/cgi-bin/qrcode/create",
            {
                "action_name": "QR_LIMIT_STR_SCENE",
                "action_info": {"scene": {"scene_str": f"{BIND_SCENE_PREFIX}{code}"}},
            },
            timeout=QR_CREATE_TIMEOUT_SECONDS,
        )
    except Exception:
        return ""
    ticket = str(payload.get("ticket") or "")
    if not ticket:
        return ""
    return f"{_SHOW_URL}{quote(ticket, safe='')}"


def _consume_bind_scene(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
) -> str:
    if (message.msg_type or "").lower() != "event":
        return ""
    if (message.event or "").lower() not in ("subscribe", "scan"):
        return ""
    scene = (message.content or "").strip()
    if scene.startswith("qrscene_"):
        scene = scene[len("qrscene_"):]
    if not scene.startswith(BIND_SCENE_PREFIX):
        return ""
    code = scene[len(BIND_SCENE_PREFIX):].strip()
    if not CODE_RE.match(code):
        return ""
    mini_service.capture_unionid(db, account, message.openid, timeout=5.0)
    openid_hash = link_service.hmac_hex(message.openid, "openid")
    binding = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.account_id == account.id,
            WechatUnionidBinding.openid_hash == openid_hash,
        )
    )
    if binding is None:
        return "未获取到 UnionID，请确认当前服务号已认证后再试。"
    return redeem_bind_code(
        db,
        code=code,
        service_account=account,
        unionid_hash=binding.unionid_hash,
    ) or ""


def handle_bridge_message(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
    *,
    base: str = "",
) -> Optional[BridgeReply]:
    if account.account_type == "service":
        scene_reply = _consume_bind_scene(db, account, message)
        if scene_reply:
            return BridgeReply(text=scene_reply)
    if (message.msg_type or "").lower() != "text":
        return None
    content = (message.content or "").strip()
    if account.account_type == "subscription" and content in BIND_KEYWORDS:
        code = create_bind_code(db, account, message.openid)
        if not code:
            return None
        service = service_account(db)
        qr_url = bind_qr_url(db, service, code) if service else ""
        if qr_url:
            text = (
                f"绑定码 {code}，10 分钟内有效。\n"
                f"长按识别下方服务号二维码{_service_hint(db)}，扫码后会自动完成绑定，无需手动输入。"
            )
        else:
            text = (
                f"绑定码 {code}，10 分钟内有效。\n"
                f"请关注服务号{_service_hint(db)}，在对话框发送这 6 位数字，即可把订阅号与微信账号打通。"
            )
        return BridgeReply(text=text, qr_url=qr_url)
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
            return BridgeReply(text="未获取到 UnionID，请确认当前服务号已认证并关注后再试。")
        reply_text = redeem_bind_code(
            db,
            code=content,
            service_account=account,
            unionid_hash=binding.unionid_hash,
        ) or ""
        return BridgeReply(text=reply_text) if reply_text else None
    return None
