from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.models import WechatAccount, WechatAlbumBinding
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import album_reply
from backend.app.services.wechat.errors import WechatError


def _qr_only_reply(binding: WechatAlbumBinding) -> str:
    name = binding.album_name or "该相册"
    return f"「{name}」仅支持扫码进入，请扫描相册对应的渠道二维码打开。"


DEFAULT_LIST_WORDS = ("相册", "相册列表", "我的相册")


def _bindings(db: Session, account: WechatAccount) -> list[WechatAlbumBinding]:
    return list(
        db.scalars(
            select(WechatAlbumBinding)
            .where(
                or_(
                    WechatAlbumBinding.account_id == account.id,
                    WechatAlbumBinding.account_scope == "all",
                ),
                WechatAlbumBinding.enabled.is_(True),
            )
            .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id.asc())
        ).all()
    )


def _match_text(bindings: list[WechatAlbumBinding], text: str) -> Optional[WechatAlbumBinding]:
    value = (text or "").strip().lower()
    if not value:
        return None
    for binding in bindings:
        keyword = (binding.keyword or "").strip().lower()
        if keyword and binding.match_type == "exact" and value == keyword:
            return binding
    for binding in bindings:
        keyword = (binding.keyword or "").strip().lower()
        if keyword and binding.match_type == "contains" and keyword in value:
            return binding
    return None


def _list_text(bindings: list[WechatAlbumBinding]) -> str:
    if not bindings:
        return ""
    lines = ["回复对应关键词获取相册访问链接："]
    for binding in bindings:
        lines.append(f"· {binding.keyword}：{binding.album_name or binding.album_id}")
    return "\n".join(lines)


def _reply_for_binding(
    db: Session,
    account: WechatAccount,
    binding: WechatAlbumBinding,
    openid: str,
    base: str,
) -> str:
    """按相册配置回复：仅扫码 → 二维码图片；小程序打开 → 小程序卡片；浏览器打开 → 文字链接。"""
    viewer = link_service.hmac_hex(openid, "openid") if openid else ""
    try:
        # 跨账号共用（account_scope=all）时，链接必须归属当前接待的公众号，
        # 否则网页授权会用原绑定账号换取 openid，造成 openid 不匹配。
        link, token, code = link_service.issue_link(
            db, binding, openid=openid, viewer_hash=viewer, base=base, account_id=account.id
        )
    except WechatError:
        if album_reply.send_qrcode_image(db, account, binding, openid):
            return album_reply.QRCODE_HINT
        return _qr_only_reply(binding)
    force_card = bool(binding.miniapp_reply) or (binding.unlock_open_mode or "miniapp") in ("miniapp", "both")
    if album_reply.send_miniapp_card(db, account, binding, openid, force=force_card):
        return album_reply.CARD_HINT
    return link_service.issue_reply_text(binding, account, link, token, code, base)


def handle_album_message(
    db: Session,
    account: WechatAccount,
    data: dict[str, Any],
    *,
    base: str = "",
) -> Optional[str]:
    msg_type = str(data.get("MsgType") or "").lower()
    openid = str(data.get("FromUserName") or "")
    bindings = _bindings(db, account)
    if not bindings:
        return None

    if msg_type == "event":
        event = str(data.get("Event") or "").lower()
        if event != "click":
            return None
        event_key = str(data.get("EventKey") or "").strip()
        if not event_key:
            return None
        for binding in bindings:
            if binding.menu_key and binding.menu_key == event_key:
                return _reply_for_binding(db, account, binding, openid, base)
        return None

    if msg_type != "text":
        return None
    content = str(data.get("Content") or "").strip()
    binding = _match_text(bindings, content)
    if binding is not None:
        return _reply_for_binding(db, account, binding, openid, base)
    if content in DEFAULT_LIST_WORDS:
        return _list_text(bindings)
    return None
