from __future__ import annotations

import re
import uuid
from typing import Any, Optional
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import User, WechatAccount, WechatAlbumBinding, WechatQrcode
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError

_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SHOW_URL = "https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket="


def _normalize_channel(channel: str) -> str:
    value = (channel or "").strip()
    if not value:
        value = f"ch_{uuid.uuid4().hex[:10]}"
    if not _CHANNEL_RE.fullmatch(value):
        raise WechatError(-1, "渠道标识只能包含字母、数字、下划线和短横线，最长 64 位")
    return value


def _detail(row: WechatQrcode) -> dict[str, Any]:
    return {
        "id": row.id,
        "account_id": row.account_id,
        "name": row.name,
        "channel": row.channel,
        "scene_str": row.scene_str,
        "ticket": row.ticket,
        "qr_url": row.qr_url,
        "subscribe_reply": row.subscribe_reply,
        "scan_reply": row.scan_reply,
        "binding_id": row.binding_id,
        "enabled": row.enabled,
        "scan_count": row.scan_count,
        "subscribe_count": row.subscribe_count,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_qrcodes(db: Session, user: User, *, account_id: Optional[int] = None) -> list[dict[str, Any]]:
    statement = select(WechatQrcode)
    if user.role != "admin":
        statement = statement.where(WechatQrcode.user_id == user.id)
    if account_id:
        statement = statement.where(WechatQrcode.account_id == account_id)
    rows = db.scalars(statement.order_by(WechatQrcode.id.desc())).all()
    return [_detail(row) for row in rows]


def _request_ticket(db: Session, account: WechatAccount, scene: str) -> str:
    payload = WechatClient(db, account).post(
        "/cgi-bin/qrcode/create",
        {
            "action_name": "QR_LIMIT_STR_SCENE",
            "action_info": {"scene": {"scene_str": scene}},
        },
    )
    ticket = str(payload.get("ticket") or "")
    if not ticket:
        raise WechatError(-1, "微信未返回二维码 ticket")
    return ticket


def create_qrcode(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    name: str,
    channel: str,
    subscribe_reply: str = "",
    scan_reply: str = "",
    binding_id: Optional[int] = None,
) -> WechatQrcode:
    scene = _normalize_channel(channel)
    existing = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.account_id == account.id,
            WechatQrcode.channel == scene,
        )
    )
    if existing is not None:
        raise WechatError(-1, "该渠道标识已存在，请换一个")
    binding = None
    if binding_id is not None:
        binding = db.get(WechatAlbumBinding, binding_id)
        if binding is None or binding.account_id != account.id:
            raise WechatError(-1, "绑定的相册不存在或不属于该公众号")
    ticket = _request_ticket(db, account, scene)
    row = WechatQrcode(
        account_id=account.id,
        binding_id=binding.id if binding else None,
        user_id=user.id,
        name=(name or scene).strip()[:64],
        channel=scene,
        scene_str=scene,
        ticket=ticket,
        qr_url=f"{_SHOW_URL}{quote(ticket, safe='')}",
        subscribe_reply=(subscribe_reply or "").strip(),
        scan_reply=(scan_reply or "").strip(),
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def rebuild_qrcode(db: Session, account: WechatAccount, row: WechatQrcode) -> WechatQrcode:
    ticket = _request_ticket(db, account, row.scene_str)
    row.ticket = ticket
    row.qr_url = f"{_SHOW_URL}{quote(ticket, safe='')}"
    db.commit()
    db.refresh(row)
    return row


def update_qrcode(
    db: Session,
    row: WechatQrcode,
    *,
    name: Optional[str] = None,
    subscribe_reply: Optional[str] = None,
    scan_reply: Optional[str] = None,
    binding_id: Optional[int] = None,
    enabled: Optional[bool] = None,
) -> WechatQrcode:
    if name is not None:
        row.name = name.strip()[:64]
    if subscribe_reply is not None:
        row.subscribe_reply = subscribe_reply.strip()
    if scan_reply is not None:
        row.scan_reply = scan_reply.strip()
    if binding_id is not None:
        if binding_id:
            binding = db.get(WechatAlbumBinding, binding_id)
            if binding is None or binding.account_id != row.account_id:
                raise WechatError(-1, "绑定的相册不存在或不属于该公众号")
            row.binding_id = binding.id
        else:
            row.binding_id = None
    if enabled is not None:
        row.enabled = bool(enabled)
    db.commit()
    db.refresh(row)
    return row


def remove_qrcode(db: Session, row: WechatQrcode) -> None:
    row.enabled = False
    db.commit()


def handle_scan_event(
    db: Session,
    account: WechatAccount,
    *,
    event: str,
    event_key: str,
    openid: str = "",
) -> tuple[Optional[WechatQrcode], str]:
    from backend.app.services.wechat import album_links

    scene = (event_key or "").strip()
    if scene.startswith("qrscene_"):
        scene = scene[len("qrscene_"):]
    if not scene:
        return None, ""
    row = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.account_id == account.id,
            WechatQrcode.scene_str == scene,
            WechatQrcode.enabled.is_(True),
        )
    )
    if row is None:
        return None, ""
    row.scan_count = int(row.scan_count or 0) + 1
    normalized = (event or "").lower()
    if normalized == "subscribe":
        row.subscribe_count = int(row.subscribe_count or 0) + 1
    reply = row.subscribe_reply if normalized == "subscribe" else row.scan_reply
    if row.binding_id and openid:
        binding = db.get(WechatAlbumBinding, row.binding_id)
        if binding is not None and binding.account_id == account.id:
            try:
                _, token, _ = album_links.issue_link(db, binding, openid=openid)
                base = album_links.public_base() or album_links.album_base(binding)
                link = album_links.short_url(base, token)
                reply = f"{reply} 相册直达链接：{link}".strip()
            except Exception:
                pass
    db.commit()
    return row, (reply or "").strip()
