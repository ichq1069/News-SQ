from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any, Optional
from urllib.parse import quote

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatMessage,
    WechatMiniUnlock,
    WechatQrcode,
    WechatQrcodeEvent,
)
from backend.app.services.unified import audience as audience_service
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


ACTION_TYPES = ("album", "group", "page", "points")


# 相册动作需保留的业务键：编辑绑定时不能被 _normalize_action 剥掉
_ALBUM_CONFIG_KEYS = ("business_day", "page", "base_qrcode_id", "code_type", "base_channel")


def _normalize_action(action_type: str, config: dict[str, Any], binding_id: Any = None) -> tuple[str, dict[str, Any]]:
    kind = (action_type or "album").strip()
    if kind not in ACTION_TYPES:
        raise WechatError(-1, "不支持的二维码动作")
    data: dict[str, Any] = {}
    if binding_id:
        data["binding_id"] = int(binding_id)
    if kind == "album":
        for key in _ALBUM_CONFIG_KEYS:
            if key in config:
                data[key] = config[key]
    elif kind == "group":
        try:
            data["group_id"] = int(config.get("group_id") or 0)
        except (TypeError, ValueError):
            data["group_id"] = 0
        if data["group_id"] <= 0:
            raise WechatError(-1, "请选择要加入的用户组")
    elif kind == "page":
        page_key = str(config.get("page_key") or "").strip()
        if not page_key:
            raise WechatError(-1, "请填写要打开的小程序页面标识")
        data["page_key"] = page_key[:32]
    elif kind == "points":
        try:
            points = int(config.get("points") or 0)
        except (TypeError, ValueError):
            points = 0
        if points <= 0 or points > 1000:
            raise WechatError(-1, "积分需设置为 1-1000")
        data["points"] = points
        data["once"] = bool(config.get("once", True))
    return kind, data


def _mini_user_for_openid(db: Session, account: WechatAccount, openid: str) -> Optional[Any]:
    from backend.app.models import WechatMiniUser, WechatUnionidBinding
    from backend.app.services.wechat import album_links as link_service

    openid_hash = link_service.hmac_hex(openid, "openid")
    binding = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.account_id == account.id,
            WechatUnionidBinding.openid_hash == openid_hash,
        )
    )
    if binding is None or not binding.unionid_hash:
        return None
    return db.scalar(
        select(WechatMiniUser).where(WechatMiniUser.unionid_hash == binding.unionid_hash)
    )


def _page_url_link(db: Session, page_key: str) -> str:
    from backend.app.services.wechat import mini as mini_service
    from backend.app.services.wechat import mini_client

    path = "pages/index/index" if page_key == "home" else f"pages/diy/diy?pageKey={page_key}"
    try:
        payload = mini_client.post(
            "/wxa/generate_urllink",
            {"path": path, "query": "", "expire_type": 1, "expire_interval": 30},
            account=mini_service.runtime_account(db),
        )
        return str(payload.get("url_link") or "")
    except Exception:
        return ""


def _schedule_page_card(
    account_id: int,
    qrcode_id: int,
    openid: str,
    *,
    runner=None,
) -> None:
    """后台发送小程序页面卡片，避免阻塞微信被动回复；失败时回落文本链接。"""

    def job() -> None:
        from backend.app.core.database import SessionLocal
        from backend.app.services.wechat import album_reply, messages

        db = SessionLocal()
        try:
            account = db.get(WechatAccount, account_id)
            row = db.get(WechatQrcode, qrcode_id)
            if account is None or row is None or not openid:
                return
            config = dict(row.action_config or {})
            page_key = str(config.get("page_key") or "home")
            ok, media_id = album_reply.send_page_card(
                db,
                account,
                openid,
                page_key,
                media_id=str(config.get("thumb_media_id") or ""),
            )
            if ok:
                if media_id and config.get("thumb_media_id") != media_id:
                    row.action_config = {**config, "thumb_media_id": media_id}
                    db.commit()
                return
            url = _page_url_link(db, page_key)
            content = f"点击打开小程序页面：{url}" if url else "请进入小程序查看指定页面"
            messages.send_text_reply(db, account, openid=openid, content=content)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"小程序页面卡片后台任务失败 qrcode={qrcode_id}: {exc}")
        finally:
            db.close()

    if runner is not None:
        runner(job)
        return
    import threading

    threading.Thread(target=job, daemon=True, name=f"wechat-page-card-{qrcode_id}").start()


def _detail(
    row: WechatQrcode,
    account: Optional[WechatAccount] = None,
    unlock_count: int = 0,
) -> dict[str, Any]:
    return {
        "id": row.id,
        "account_id": row.account_id,
        "account_name": account.name if account else "",
        "account_type": account.account_type if account else "",
        "name": row.name,
        "channel": row.channel,
        "scene_str": row.scene_str,
        "ticket": row.ticket,
        "qr_url": row.qr_url,
        "subscribe_reply": row.subscribe_reply,
        "scan_reply": row.scan_reply,
        "binding_id": row.binding_id,
        "action_type": row.action_type or "album",
        "action_config": row.action_config or {},
        "enabled": row.enabled,
        "scan_count": row.scan_count,
        "subscribe_count": row.subscribe_count,
        "unlock_count": int(unlock_count or 0),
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
    account_ids = {row.account_id for row in rows}
    accounts = {
        account.id: account
        for account in db.scalars(select(WechatAccount).where(WechatAccount.id.in_(account_ids))).all()
    } if account_ids else {}
    unlock_map: dict[int, int] = {}
    if rows:
        counts = db.execute(
            select(WechatMiniUnlock.qrcode_id, func.count())
            .where(WechatMiniUnlock.qrcode_id.in_([row.id for row in rows]))
            .group_by(WechatMiniUnlock.qrcode_id)
        ).all()
        unlock_map = {int(qid): int(count) for qid, count in counts if qid}
    return [
        _detail(row, accounts.get(row.account_id), unlock_map.get(row.id, 0))
        for row in rows
    ]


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


def request_scene_ticket(db: Session, account: WechatAccount, scene: str) -> str:
    """对外暴露带参二维码 ticket 申请（App 登录等非相册场景复用）。"""
    return _request_ticket(db, account, scene)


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
    action_type: str = "album",
    action_config: Optional[dict[str, Any]] = None,
) -> WechatQrcode:
    scene = _normalize_channel(channel)
    action_type, config = _normalize_action(action_type, action_config or {}, binding_id)
    existing = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.account_id == account.id,
            WechatQrcode.channel == scene,
        )
    )
    if existing is not None:
        raise WechatError(-1, "该渠道标识已存在，请换一个")
    binding = None
    if config.get("binding_id"):
        binding = db.get(WechatAlbumBinding, int(config["binding_id"]))
        if binding is None or binding.account_id != account.id:
            raise WechatError(-1, "绑定的相册不存在或不属于该公众号")
    ticket = _request_ticket(db, account, scene)
    row = WechatQrcode(
        account_id=account.id,
        binding_id=binding.id if binding else None,
        action_type=action_type,
        action_config=config,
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


def _base_channel_of(row: WechatQrcode, cfg: dict[str, Any]) -> str:
    stored = str(cfg.get("base_channel") or "").strip()
    if stored:
        return re.sub(r"[^A-Za-z0-9_-]", "", stored)[:16] or "home"
    ch = str(row.channel or "home")
    matched = re.match(r"^(?:b\d+_)?([A-Za-z0-9_-]+?)_\d{8}$", ch)
    if matched:
        return re.sub(r"[^A-Za-z0-9_-]", "", matched.group(1))[:16] or "home"
    return re.sub(r"[^A-Za-z0-9_-]", "", ch)[:16] or "home"


def _sync_dated_qr_scene(row: WechatQrcode) -> None:
    """编辑日期码绑定后同步 scene/channel/qr_url，避免扫码 scene 与 binding 不一致。"""
    from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

    cfg = dict(row.action_config or {})
    business_day = str(cfg.get("business_day") or "").strip()
    if not business_day:
        return
    qr_url = str(row.qr_url or "")
    if "brandcode" not in qr_url:
        return
    yyyymmdd = business_day.replace("-", "")
    base_ch = _base_channel_of(row, cfg)
    if row.binding_id:
        scene = f"{int(row.binding_id)}.{yyyymmdd}"
        channel = f"b{int(row.binding_id)}_{yyyymmdd}"
        page = "pages/album/album"
        row.action_type = "album"
        cfg["binding_id"] = int(row.binding_id)
    else:
        scene = f"{base_ch}_{yyyymmdd}"
        channel = scene
        page = "pages/index/index"
        cfg.pop("binding_id", None)
    scene = scene[:32]
    channel = channel[:64]
    cfg["page"] = page
    cfg["base_channel"] = base_ch
    cfg["code_type"] = cfg.get("code_type") or "miniprogram"
    parsed = urlparse(qr_url)
    query_pairs = [(key, values[0]) for key, values in parse_qs(parsed.query).items() if values]
    query_pairs = [(key, value) for key, value in query_pairs if key not in ("scene", "page")]
    query_pairs.extend([("scene", scene), ("page", page)])
    row.scene_str = scene
    row.channel = channel
    row.qr_url = urlunparse(
        (parsed.scheme, parsed.netloc, parsed.path, parsed.params, urlencode(query_pairs), parsed.fragment)
    )
    row.action_config = cfg


def update_qrcode(
    db: Session,
    row: WechatQrcode,
    *,
    name: Optional[str] = None,
    subscribe_reply: Optional[str] = None,
    scan_reply: Optional[str] = None,
    binding_id: Optional[int] = None,
    action_type: Optional[str] = None,
    action_config: Optional[dict[str, Any]] = None,
    enabled: Optional[bool] = None,
) -> WechatQrcode:
    if name is not None:
        row.name = name.strip()[:64]
    if subscribe_reply is not None:
        row.subscribe_reply = subscribe_reply.strip()
    if scan_reply is not None:
        row.scan_reply = scan_reply.strip()
    if action_type is not None or action_config is not None:
        target_type = action_type if action_type is not None else (row.action_type or "album")
        merged = dict(row.action_config or {})
        merged.update(action_config or {})
        if binding_id is not None:
            if binding_id:
                merged["binding_id"] = int(binding_id)
            else:
                merged.pop("binding_id", None)
        target_type, config = _normalize_action(target_type, merged, merged.get("binding_id"))
        row.action_type = target_type
        row.action_config = config
        # 仅在未显式传入 binding_id 时从 config 回读；显式 0 表示清空，不能被 None 吞掉
        if binding_id is None:
            binding_id = config.get("binding_id")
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
    _sync_dated_qr_scene(row)
    db.commit()
    db.refresh(row)
    return row


def remove_qrcode(db: Session, row: WechatQrcode) -> None:
    row.enabled = False
    db.commit()


def _openid_hash(account: WechatAccount, openid: str) -> str:
    if not openid:
        return ""
    return hashlib.sha256(f"{account.app_id}:{openid}".encode("utf-8")).hexdigest()


def _mask_openid(openid: str) -> str:
    if not openid:
        return ""
    if len(openid) <= 10:
        return f"{openid[:3]}***"
    return f"{openid[:6]}****{openid[-4:]}"


def _record_event(
    db: Session,
    account: WechatAccount,
    row: WechatQrcode,
    *,
    event_type: str,
    openid: str,
    source_message_id: Optional[int] = None,
    created_at: Optional[datetime] = None,
    uid: str = "",
    subject_hash: str = "",
) -> bool:
    if source_message_id is not None:
        existing = db.scalar(
            select(WechatQrcodeEvent.id).where(
                WechatQrcodeEvent.source_message_id == source_message_id
            )
        )
        if existing:
            return False
    event = WechatQrcodeEvent(
        account_id=account.id,
        qrcode_id=row.id,
        openid_hash=_openid_hash(account, openid),
        openid_masked=_mask_openid(openid),
        uid=str(uid or ""),
        subject_hash=str(subject_hash or ""),
        event_type="subscribe" if event_type == "subscribe" else "scan",
        source_message_id=source_message_id,
        created_at=created_at or shanghai_now(),
    )
    db.add(event)
    return True


def record_mini_scene_scan(
    db: Session,
    scene: str,
    *,
    uid: str = "",
    subject_hash: str = "",
) -> bool:
    """小程序码 scene 入口：按 scene_str 匹配后递增 scan_count 并记事件。"""
    clean = (scene or "").strip()
    if not clean:
        return False
    if clean.startswith("qrscene_"):
        clean = clean[len("qrscene_"):]
    row = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.scene_str == clean,
            WechatQrcode.enabled.is_(True),
        )
    )
    if row is None:
        row = db.scalar(
            select(WechatQrcode).where(
                WechatQrcode.channel == clean,
                WechatQrcode.enabled.is_(True),
            )
        )
    if row is None:
        return False
    account = db.get(WechatAccount, row.account_id)
    if account is None:
        return False
    row.scan_count = int(row.scan_count or 0) + 1
    _record_event(
        db,
        account,
        row,
        event_type="scan",
        openid="",
        source_message_id=None,
        uid=uid,
        subject_hash=subject_hash,
    )
    db.commit()
    return True


def handle_scan_event(
    db: Session,
    account: WechatAccount,
    *,
    event: str,
    event_key: str,
    openid: str = "",
    message_id: Optional[int] = None,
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
    _record_event(
        db,
        account,
        row,
        event_type=normalized,
        openid=openid,
        source_message_id=message_id,
    )
    reply = row.subscribe_reply if normalized == "subscribe" else row.scan_reply
    action = row.action_type or "album"
    config = row.action_config or {}
    schedule_page_card = False
    if action == "album" and row.binding_id and openid:
        binding = db.get(WechatAlbumBinding, row.binding_id)
        if binding is not None and binding.account_id == account.id:
            try:
                _, token, _ = album_links.issue_link(
                    db,
                    binding,
                    openid=openid,
                    qrcode_id=row.id,
                    channel=row.channel,
                )
                base = album_links.public_base() or album_links.album_base(binding)
                link = album_links.short_url(base, token)
                reply = f"{reply} 相册直达链接：{link}".strip()
            except Exception:
                pass
    elif action in ("group", "points") and openid:
        from backend.app.models import WechatMiniUserGroup, WechatMiniUserGroupMember
        from backend.app.services.wechat import mini_growth

        user = _mini_user_for_openid(db, account, openid)
        if user is None:
            reply = f"{reply} 请先进入小程序登录并绑定微信后再扫码领取".strip()
        elif action == "group":
            group = db.get(WechatMiniUserGroup, int(config.get("group_id") or 0))
            if group is not None:
                member_row = db.scalar(
                    select(WechatMiniUserGroupMember).where(
                        WechatMiniUserGroupMember.group_id == group.id,
                        WechatMiniUserGroupMember.user_id == user.id,
                    )
                )
                exists = member_row.id if member_row is not None else None
                if member_row is not None and member_row.expires_at is not None and member_row.expires_at <= shanghai_now():
                    member_row.expires_at = mini_growth.duration_expires_at(
                        group.default_duration
                    )
                if exists is None:
                    db.add(
                        WechatMiniUserGroupMember(
                            group_id=group.id,
                            user_id=user.id,
                            expires_at=mini_growth.duration_expires_at(
                                group.default_duration
                            ),
                        )
                    )
                reply = f"{reply} 已加入用户组「{group.name}」".strip()
        elif action == "points":
            points = int(config.get("points") or 0)
            reason = f"扫码奖励 #{row.id}"
            if bool(config.get("once", True)):
                from backend.app.models import WechatMiniPointLog

                already = db.scalar(
                    select(WechatMiniPointLog.id).where(
                        WechatMiniPointLog.user_id == user.id,
                        WechatMiniPointLog.reason == reason,
                    )
                )
                if already is not None:
                    reply = f"{reply} 该渠道积分已领取".strip()
                else:
                    mini_growth.add_points(db, user.id, points, reason)
                    reply = f"{reply} 已获得 {points} 积分".strip()
            else:
                mini_growth.add_points(db, user.id, points, reason)
                reply = f"{reply} 已获得 {points} 积分".strip()
    elif action == "page":
        schedule_page_card = True
        reply = f"{reply} 已发送小程序卡片".strip()
    account_id = account.id
    db.commit()
    if schedule_page_card and openid:
        _schedule_page_card(account_id, row.id, openid)
    if openid:
        try:
            from backend.app.services.unified import links as unified_links

            unified_links.ensure_official_openid(
                db,
                account_id=account_id,
                openid=openid,
                last_seen_at=shanghai_now(),
            )
        except Exception as exc:
            # 统一观众建档失败不能影响扫码计数与回复；计数已在上面提交。
            logger.warning(f"unified identity hook failed for scan event, account {account_id}: {exc}")
            db.rollback()
    return row, (reply or "").strip()


def backfill_qrcode_events(db: Session, account: WechatAccount, row: WechatQrcode) -> int:
    existing = db.scalar(
        select(func.count()).select_from(WechatQrcodeEvent).where(
            WechatQrcodeEvent.qrcode_id == row.id
        )
    ) or 0
    if existing:
        return 0
    messages = db.scalars(
        select(WechatMessage)
        .where(
            WechatMessage.account_id == account.id,
            WechatMessage.direction == "in",
            func.lower(WechatMessage.event).in_(("scan", "subscribe")),
        )
        .order_by(WechatMessage.id)
        .limit(10000)
    ).all()
    created = 0
    for message in messages:
        scene = (message.content or "").strip()
        if scene.startswith("qrscene_"):
            scene = scene[len("qrscene_"):]
        if scene != row.scene_str:
            continue
        event_type = "subscribe" if (message.event or "").lower() == "subscribe" else "scan"
        if _record_event(
            db,
            account,
            row,
            event_type=event_type,
            openid=message.openid or "",
            source_message_id=message.id,
            created_at=message.created_at,
        ):
            created += 1
    if created:
        db.commit()
    return created


def _parse_date(value: str) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def qrcode_stats(
    db: Session,
    user: User,
    row: WechatQrcode,
    *,
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    account = db.get(WechatAccount, row.account_id)
    if account is None:
        raise WechatError(-1, "二维码所属公众号不存在")
    backfill_qrcode_events(db, account, row)

    today = shanghai_now().date()
    start_date = _parse_date(date_from) or (today - timedelta(days=29))
    end_date = _parse_date(date_to) or today
    if start_date > end_date:
        start_date, end_date = end_date, start_date
    if (end_date - start_date).days > 366:
        start_date = end_date - timedelta(days=366)
    start_at = datetime.combine(start_date, time.min)
    end_at = datetime.combine(end_date + timedelta(days=1), time.min)

    base_filters = [
        WechatQrcodeEvent.qrcode_id == row.id,
        WechatQrcodeEvent.created_at >= start_at,
        WechatQrcodeEvent.created_at < end_at,
    ]
    total_range = db.scalar(
        select(func.count()).select_from(WechatQrcodeEvent).where(*base_filters)
    ) or 0
    subscribe_range = db.scalar(
        select(func.count()).select_from(WechatQrcodeEvent).where(
            *base_filters, WechatQrcodeEvent.event_type == "subscribe"
        )
    ) or 0
    unique_range = db.scalar(
        select(func.count(func.distinct(WechatQrcodeEvent.openid_hash))).where(*base_filters)
    ) or 0
    unique_all = db.scalar(
        select(func.count(func.distinct(WechatQrcodeEvent.openid_hash))).where(
            WechatQrcodeEvent.qrcode_id == row.id,
            WechatQrcodeEvent.openid_hash != "",
        )
    ) or 0

    rows = db.scalars(
        select(WechatQrcodeEvent).where(*base_filters).order_by(WechatQrcodeEvent.created_at)
    ).all()
    buckets: dict[str, dict[str, int]] = {}
    for event in rows:
        key = event.created_at.date().isoformat() if event.created_at else start_date.isoformat()
        bucket = buckets.setdefault(key, {"date": key, "scan": 0, "subscribe": 0})
        bucket["scan"] += 1
        if event.event_type == "subscribe":
            bucket["subscribe"] += 1
    trend = []
    cursor = start_date
    while cursor <= end_date:
        key = cursor.isoformat()
        trend.append(buckets.get(key, {"date": key, "scan": 0, "subscribe": 0}))
        cursor += timedelta(days=1)

    total_events = db.scalar(
        select(func.count()).select_from(WechatQrcodeEvent).where(
            WechatQrcodeEvent.qrcode_id == row.id
        )
    ) or 0
    event_rows = db.scalars(
        select(WechatQrcodeEvent)
        .where(*base_filters)
        .order_by(WechatQrcodeEvent.created_at.desc(), WechatQrcodeEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    uid_map: dict[str, str] = {}
    subject_uid_map: dict[str, str] = {}
    valid_stored_uids: set[str] = set()
    if event_rows:
        try:
            uid_map = audience_service.uids_for_scan_hashes(
                db,
                account_id=account.id,
                app_id=account.app_id or "",
                hashes=[event.openid_hash for event in event_rows if event.openid_hash],
            )
        except Exception:  # 档案解析失败不影响扫码统计
            logger.warning("扫码统计解析统一 uid 失败", exc_info=True)
        try:
            # 小程序扫码事件存的是小程序用户 uid，不是统一观众 uid；优先按 subject 重新映射。
            subject_uid_map = audience_service.uids_for_mini_subjects(
                db, [event.subject_hash for event in event_rows if event.subject_hash]
            )
        except Exception:  # 档案解析失败不影响扫码统计
            logger.warning("扫码统计解析小程序统一 uid 失败", exc_info=True)
        try:
            valid_stored_uids = audience_service.existing_uids(
                db, [event.uid for event in event_rows if event.uid]
            )
        except Exception:  # 档案解析失败不影响扫码统计
            logger.warning("扫码统计校验历史 uid 失败", exc_info=True)

    unlock_total = db.scalar(
        select(func.count()).select_from(WechatMiniUnlock).where(
            WechatMiniUnlock.qrcode_id == row.id
        )
    ) or 0
    unlock_range = db.scalar(
        select(func.count()).select_from(WechatMiniUnlock).where(
            WechatMiniUnlock.qrcode_id == row.id,
            WechatMiniUnlock.created_at >= start_at,
            WechatMiniUnlock.created_at < end_at,
        )
    ) or 0
    scan_count = int(row.scan_count or 0) or total_events
    subscribe_count = int(row.subscribe_count or 0)
    event_items: list[dict[str, Any]] = []
    for event in event_rows:
        resolved_uid = (
            uid_map.get(event.openid_hash)
            or subject_uid_map.get(event.subject_hash)
            or (event.uid if event.uid in valid_stored_uids else "")
        ) or None
        event_items.append(
            {
                "id": event.id,
                "event_type": event.event_type,
                "openid_masked": event.openid_masked,
                "uid": resolved_uid,
                "subject_hash": event.subject_hash or "",
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
        )
    nickname_map: dict[str, str] = {}
    resolved_uids = {str(item["uid"]) for item in event_items if item.get("uid")}
    if resolved_uids:
        try:
            from backend.app.models import UnifiedUser, UnifiedUserLink

            name_rows = db.execute(
                select(UnifiedUser.uid, UnifiedUser.display_name, UnifiedUserLink.username)
                .outerjoin(UnifiedUserLink, UnifiedUserLink.unified_id == UnifiedUser.id)
                .where(UnifiedUser.uid.in_(list(resolved_uids)))
            ).all()
            for uid_value, display_name, link_username in name_rows:
                name = str(display_name or link_username or "").strip()
                if uid_value and name and str(uid_value) not in nickname_map:
                    nickname_map[str(uid_value)] = name
        except Exception:  # noqa: BLE001
            logger.warning("扫码统计解析用户昵称失败", exc_info=True)
    for item in event_items:
        item["nickname"] = nickname_map.get(str(item.get("uid") or ""), "")

    return {
        "qrcode": _detail(row, account, unlock_total),
        "range": {"date_from": start_date.isoformat(), "date_to": end_date.isoformat()},
        "summary": {
            "scan_count": scan_count,
            "subscribe_count": subscribe_count,
            "unique_scanners": unique_all,
            "conversion_rate": round(subscribe_count / scan_count * 100, 2) if scan_count else 0,
            "range_scan": total_range,
            "range_subscribe": subscribe_range,
            "range_unique": unique_range,
            "range_conversion_rate": round(subscribe_range / total_range * 100, 2) if total_range else 0,
            "unlock_count": unlock_total,
            "range_unlock": unlock_range,
        },
        "trend": trend,
        "events": {
            "total": total_range,
            "page": page,
            "page_size": page_size,
            "items": event_items,
        },
    }
