from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional
from urllib.parse import quote

from loguru import logger
from sqlalchemy import or_, select, update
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
UNBIND_KEYWORDS = {"解绑", "解除绑定", "取消绑定", "解绑账号"}
CODE_RE = re.compile(r"^\d{6}$")
CODE_TTL_SECONDS = 600
BIND_SCENE_PREFIX = "bindcode_"
_SHOW_URL = "https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket="
# 二维码在后台生成并发送，给微信接口留足超时；失败时用户仍可用文本里的绑定码手动绑定。
QR_CREATE_TIMEOUT_SECONDS = 5.0


@dataclass
class BridgeReply:
    text: str = ""
    bind_code: str = ""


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


def bound_unionid_hash(db: Session, *, account_id: int, openid_hash: str) -> str:
    """返回该公众号下这个微信身份已绑定的 unionid；未绑定返回空串。"""
    row = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.account_id == account_id,
            WechatUnionidBinding.openid_hash == openid_hash,
        )
    )
    if row is not None and row.unionid_hash:
        return row.unionid_hash
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.account_id == account_id,
            WechatSubscriber.openid_hash == openid_hash,
        )
    )
    return (subscriber.unionid_hash if subscriber else "") or ""


def is_bound(db: Session, *, account_id: int, openid_hash: str) -> bool:
    """该公众号下当前微信是否已经完成绑定；绑定后需先解绑才能再次绑定。"""
    if (
        db.scalar(
            select(WechatUnionidBinding.id).where(
                WechatUnionidBinding.account_id == account_id,
                WechatUnionidBinding.openid_hash == openid_hash,
            )
        )
        is not None
    ):
        return True
    unionid_hash = bound_unionid_hash(db, account_id=account_id, openid_hash=openid_hash)
    if not unionid_hash:
        return False
    return (
        db.scalar(
            select(WechatUnionidBinding.id).where(
                WechatUnionidBinding.account_id == account_id,
                WechatUnionidBinding.unionid_hash == unionid_hash,
            )
        )
        is not None
    )


def unbind_binding(db: Session, *, account: WechatAccount, openid: str) -> str:
    """解除当前微信与公众号的绑定；解绑后才能重新绑定。"""
    if not openid:
        return "未获取到当前微信身份，请稍后再试。"
    openid_hash = link_service.hmac_hex(openid, "openid")
    unionid_hash = bound_unionid_hash(db, account_id=account.id, openid_hash=openid_hash)
    if not unionid_hash:
        return "当前微信尚未绑定账号，无需解绑。"
    rows = db.scalars(
        select(WechatUnionidBinding).where(WechatUnionidBinding.unionid_hash == unionid_hash)
    ).all()
    for row in rows:
        db.delete(row)
    db.execute(
        update(WechatSubscriber)
        .where(WechatSubscriber.unionid_hash == unionid_hash)
        .values(unionid_hash="")
    )
    db.commit()
    return "已解绑成功，如需重新绑定请发送「绑定」获取新的绑定码。"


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
    if is_bound(db, account_id=row.account_id, openid_hash=row.openid_hash):
        return "当前微信已绑定账号，如需重新绑定请先发送「解绑」。"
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
    return "绑定成功，已把订阅号与当前微信账号关联。如需更换账号，请先发送「解绑」。"


def service_account(db: Session) -> Optional[WechatAccount]:
    return db.scalar(
        select(WechatAccount)
        .where(WechatAccount.account_type == "service", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )


def _service_hint(db: Session) -> str:
    row = service_account(db)
    return f"「{row.name}」" if row and row.name else "服务号"


def bind_qr_url(
    db: Session,
    account: WechatAccount,
    code: str,
    *,
    timeout: float | None = None,
) -> str:
    """为绑定码生成服务号带参二维码，扫码即可自动回传绑定码。"""
    budget = QR_CREATE_TIMEOUT_SECONDS if timeout is None else max(0.1, float(timeout))
    try:
        payload = WechatClient(db, account).post(
            "/cgi-bin/qrcode/create",
            {
                "action_name": "QR_LIMIT_STR_SCENE",
                "action_info": {"scene": {"scene_str": f"{BIND_SCENE_PREFIX}{code}"}},
            },
            timeout=budget,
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


def _handle_unsubscribe(db: Session, account: WechatAccount, openid: str) -> None:
    """取关后同步订阅者与小程序关联状态，避免继续显示「已关注」。"""
    openid = (openid or "").strip()
    if not openid:
        return
    openid_hash = link_service.hmac_hex(openid, "openid")
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.account_id == account.id,
            or_(
                WechatSubscriber.openid == openid,
                WechatSubscriber.openid_hash == openid_hash,
            ),
        )
    )
    hashes = {openid_hash}
    if subscriber is not None:
        hashes.add(subscriber.openid_hash or "")
        subscriber.subscribed = False
        if not subscriber.unionid_hash:
            binding = db.scalar(
                select(WechatUnionidBinding).where(
                    WechatUnionidBinding.account_id == account.id,
                    WechatUnionidBinding.openid_hash.in_(list(hashes)),
                )
            )
            if binding is not None:
                subscriber.unionid_hash = binding.unionid_hash
    db.query(WechatUnionidBinding).filter(
        WechatUnionidBinding.account_id == account.id,
        WechatUnionidBinding.openid_hash.in_([value for value in hashes if value]),
    ).delete(synchronize_session=False)
    db.commit()


def handle_bridge_message(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
    *,
    base: str = "",
) -> Optional[BridgeReply]:
    if (
        (message.msg_type or "").lower() == "event"
        and (message.event or "").lower() == "unsubscribe"
    ):
        _handle_unsubscribe(db, account, message.openid)
        return None
    if account.account_type == "service":
        scene = ""
        if (message.msg_type or "").lower() == "event" and (message.event or "").lower() in (
            "subscribe",
            "scan",
        ):
            scene = (message.content or "").strip()
            if scene.startswith("qrscene_"):
                scene = scene[len("qrscene_"):]
            if scene == mini_service.MINI_BIND_SCENE:
                mini_service.capture_unionid(db, account, message.openid, timeout=5.0)
                return BridgeReply(text="公众号已关联，回到小程序即可免切换使用。")
            if not scene.startswith(BIND_SCENE_PREFIX):
                # 关注/扫码即尽力补齐 UnionID，小程序侧据此自动显示已关联
                mini_service.capture_unionid(db, account, message.openid, timeout=5.0)
        scene_reply = _consume_bind_scene(db, account, message)
        if scene_reply:
            return BridgeReply(text=scene_reply)
    if account.account_type == "subscription":
        scene = ""
        if (message.msg_type or "").lower() == "event" and (message.event or "").lower() in (
            "subscribe",
            "scan",
        ):
            scene = (message.content or "").strip()
            if scene.startswith("qrscene_"):
                scene = scene[len("qrscene_"):]
            if scene == mini_service.MINI_BIND_SCENE:
                openid_hash = link_service.hmac_hex(message.openid, "openid")
                if is_bound(db, account_id=account.id, openid_hash=openid_hash):
                    return BridgeReply(text="公众号已关联，回到小程序即可免切换使用。")
                code = create_bind_code(db, account, message.openid)
                if code:
                    return BridgeReply(
                        text=(
                            f"绑定码 {code}，10 分钟内有效。\n"
                            "请直接回复这 6 位数字完成关联；如需更换账号，请先发送「解绑」。"
                        )
                    )
                return BridgeReply(text="请发送「绑定」获取绑定码。")
    if (message.msg_type or "").lower() != "text":
        return None
    content = (message.content or "").strip()
    if content in UNBIND_KEYWORDS and account.account_type in ("subscription", "service"):
        return BridgeReply(text=unbind_binding(db, account=account, openid=message.openid))
    if account.account_type == "subscription" and content in BIND_KEYWORDS:
        openid_hash = link_service.hmac_hex(message.openid, "openid")
        if is_bound(db, account_id=account.id, openid_hash=openid_hash):
            return BridgeReply(text="当前微信已绑定账号，如需重新绑定请先发送「解绑」。")
        code = create_bind_code(db, account, message.openid)
        if not code:
            return None
        text = (
            f"绑定码 {code}，10 分钟内有效。\n"
            f"服务号二维码稍后发送，扫码后会自动完成绑定；也可以关注{_service_hint(db)}后发送这 6 位数字。\n"
            "绑定成功后如需更换账号，请先发送「解绑」。"
        )
        return BridgeReply(text=text, bind_code=code)
    if account.account_type == "subscription" and CODE_RE.match(content):
        unionid = mini_service.capture_unionid(
            db, account, message.openid, timeout=3.0, record=False
        )
        if not unionid:
            return BridgeReply(
                text="未获取到 UnionID，请改为关注服务号后发送该绑定码完成关联。"
            )
        reply_text = redeem_bind_code(
            db,
            code=content,
            service_account=account,
            unionid_hash=link_service.hmac_hex(unionid, "unionid"),
        ) or ""
        return BridgeReply(text=reply_text) if reply_text else None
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
