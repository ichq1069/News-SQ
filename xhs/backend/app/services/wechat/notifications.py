from __future__ import annotations

import re
from datetime import timedelta
from typing import Any, Iterable, Optional

from loguru import logger
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    UnifiedUser,
    UnifiedUserAction,
    UnifiedUserLink,
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniUnlock,
    WechatNotification,
    WechatNotificationDelivery,
    WechatSubscribeConsent,
    WechatSubscribeTemplate,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.wechat import mini_client
from backend.app.services.wechat import mini as mini_service
from backend.app.services.unified import links as identity
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat.album_links import mask_openid
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError

CHANNELS = ("official", "mini")
AUDIENCE_TYPES = ("all", "tag", "selected", "unlocked_today", "unlocked_ever")
MAX_RECIPIENTS = 200
PRIMARY_TEMPLATE_LIMIT = 3
_PRIMARY_KEYWORDS = ("相册", "更新", "通知", "提醒")

_FIELD_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\.DATA\s*\}\}")
_VALUE_LIMITS = {
    "thing": 20,
    "character_string": 32,
    "phrase": 5,
    "name": 10,
    "letter": 32,
    "symbol": 5,
    "phone_number": 17,
    "car_number": 8,
    "number": 32,
    "amount": 12,
}
_NUMERIC_FIELDS = {"number", "amount"}


def _fields(content: str) -> list[str]:
    return sorted({match.group(1) for match in _FIELD_RE.finditer(content or "")})


def _field_type(key: str) -> str:
    match = re.match(r"([A-Za-z_]+)", key or "")
    return (match.group(1) if match else "thing").lower()


def _field_defs(content: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in (content or "").splitlines():
        line = line.strip()
        if not line:
            continue
        cursor = 0
        for match in _FIELD_RE.finditer(line):
            key = match.group(1)
            if key in seen:
                cursor = match.end()
                continue
            label = line[cursor : match.start()].strip()
            label = label.strip(" \t:：,，、-")
            if not label:
                label = key
            field_type = _field_type(key)
            result.append(
                {
                    "key": key,
                    "label": label,
                    "type": field_type,
                    "max_length": _VALUE_LIMITS.get(field_type),
                    "numeric": field_type in _NUMERIC_FIELDS,
                }
            )
            seen.add(key)
            cursor = match.end()
    for key in _fields(content):
        if key in seen:
            continue
        field_type = _field_type(key)
        result.append(
            {
                "key": key,
                "label": key,
                "type": field_type,
                "max_length": _VALUE_LIMITS.get(field_type),
                "numeric": field_type in _NUMERIC_FIELDS,
            }
        )
    return result


def field_label_map(content: str) -> dict[str, str]:
    return {item["key"]: item["label"] for item in _field_defs(content)}


def _template_detail(row: WechatSubscribeTemplate) -> dict[str, Any]:
    return {
        "id": row.id,
        "channel": row.channel,
        "account_id": row.account_id,
        "template_id": row.template_id,
        "title": row.title,
        "content": row.content,
        "example": row.example,
        "kind": row.kind,
        "fields": row.fields or _fields(row.content),
        "field_defs": _field_defs(row.content),
        "enabled": row.enabled,
        "is_primary": row.is_primary,
        "synced_at": row.synced_at.isoformat() if row.synced_at else None,
    }


def _subscriber_detail(row: WechatSubscriber) -> dict[str, Any]:
    return {
        "id": row.id,
        "channel": row.channel,
        "account_id": row.account_id,
        "openid_masked": f"{row.openid[:6]}****{row.openid[-4:]}" if row.openid else "",
        "nickname": row.nickname,
        "avatar": row.avatar,
        "tags": row.tags or [],
        "subscribed": row.subscribed,
        "source": row.source,
        "first_seen_at": row.first_seen_at.isoformat() if row.first_seen_at else None,
        "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
    }


def ensure_subscriber(
    db: Session,
    *,
    channel: str,
    account_id: int,
    openid: str,
    unionid_hash: str = "",
    nickname: str = "",
    avatar: str = "",
    tags: Optional[list] = None,
    subscribed: bool = True,
    source: str = "",
) -> WechatSubscriber:
    openid = (openid or "").strip()
    if not openid:
        raise WechatError(-1, "OpenID 不能为空")
    purpose = "mini_openid" if channel == "mini" else "openid"
    openid_hash = link_service.hmac_hex(openid, purpose)
    if not unionid_hash and channel == "official" and account_id:
        unionid_row = db.scalar(
            select(WechatUnionidBinding).where(
                WechatUnionidBinding.account_id == account_id,
                WechatUnionidBinding.openid_hash == openid_hash,
            )
        )
        if unionid_row is not None:
            unionid_hash = unionid_row.unionid_hash
    row = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == channel,
            WechatSubscriber.account_id == account_id,
            WechatSubscriber.openid_hash == openid_hash,
        )
    )
    if row is None and channel == "official":
        row = db.scalar(
            select(WechatSubscriber).where(
                WechatSubscriber.channel == "official",
                WechatSubscriber.account_id == account_id,
                WechatSubscriber.openid == openid,
            )
        )
        if row is not None and row.openid_hash != openid_hash:
            conflict = db.scalar(
                select(WechatSubscriber.id).where(
                    WechatSubscriber.channel == "official",
                    WechatSubscriber.account_id == account_id,
                    WechatSubscriber.openid_hash == openid_hash,
                    WechatSubscriber.id != row.id,
                )
            )
            if conflict is None:
                row.openid_hash = openid_hash
    now = shanghai_now()
    if row is None:
        row = WechatSubscriber(
            channel=channel,
            account_id=account_id,
            openid=openid,
            openid_hash=openid_hash,
            unionid_hash=unionid_hash,
            nickname=nickname[:128],
            avatar=avatar,
            tags=tags or [],
            subscribed=subscribed,
            source=source[:32],
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(row)
    else:
        row.openid = openid
        row.last_seen_at = now
        row.subscribed = bool(subscribed)
        if unionid_hash:
            row.unionid_hash = unionid_hash
        if nickname:
            row.nickname = nickname[:128]
        if avatar:
            row.avatar = avatar
        if tags is not None:
            row.tags = tags
        if source:
            row.source = source[:32]
    db.commit()
    db.refresh(row)
    subscriber_id = row.id
    try:
        from backend.app.services.unified import links as unified_links

        unified_links.ensure_subscriber_identity(db, row)
    except Exception as exc:
        # 统一观众建档失败不能影响订阅者入库与主流程；订阅者已在上面提交。
        logger.warning(f"unified identity hook failed for subscriber {subscriber_id}: {exc}")
        db.rollback()
    return row


def record_inbound_subscriber(db: Session, account: WechatAccount, openid: str) -> Optional[WechatSubscriber]:
    if not openid:
        return None
    try:
        return ensure_subscriber(
            db,
            channel="official",
            account_id=account.id,
            openid=openid,
            source="message",
        )
    except Exception:
        db.rollback()
        return None


def sync_templates(db: Session, channel: str, account: Optional[WechatAccount] = None) -> list[dict[str, Any]]:
    if channel == "official":
        if account is None:
            raise WechatError(-1, "请选择公众号")
        payload = WechatClient(db, account).get("/wxaapi/newtmpl/gettemplate")
        account_id = account.id
    elif channel == "mini":
        payload = mini_client.get(
            "/wxaapi/newtmpl/gettemplate",
            account=mini_service.runtime_account(db),
        )
        account_id = 0
    else:
        raise WechatError(-1, "不支持的通知渠道")

    rows = payload.get("data") or []
    now = shanghai_now()
    for item in rows:
        template_id = str(item.get("priTmplId") or item.get("template_id") or "").strip()
        if not template_id:
            continue
        content = str(item.get("content") or "")
        row = db.scalar(
            select(WechatSubscribeTemplate).where(
                WechatSubscribeTemplate.channel == channel,
                WechatSubscribeTemplate.account_id == account_id,
                WechatSubscribeTemplate.template_id == template_id,
            )
        )
        if row is None:
            row = WechatSubscribeTemplate(
                channel=channel,
                account_id=account_id,
                template_id=template_id,
                title=str(item.get("title") or "")[:128],
                content=content,
                example=str(item.get("example") or ""),
                kind=str(item.get("type") or ""),
                fields=_fields(content),
                enabled=True,
                synced_at=now,
            )
            db.add(row)
        else:
            row.title = str(item.get("title") or row.title)[:128]
            row.content = content or row.content
            row.example = str(item.get("example") or row.example)
            row.kind = str(item.get("type") or row.kind)
            row.fields = _fields(row.content)
            row.synced_at = now
    db.commit()
    _ensure_primary_templates(db, channel, account_id)
    return list_templates(db, channel=channel, account_id=account_id)


def _ensure_primary_templates(db: Session, channel: str, account_id: int) -> None:
    statement = select(WechatSubscribeTemplate).where(
        WechatSubscribeTemplate.channel == channel,
        WechatSubscribeTemplate.account_id == account_id,
        WechatSubscribeTemplate.enabled.is_(True),
    )
    rows = db.scalars(statement).all()
    if not rows or any(row.is_primary for row in rows):
        return
    ranked = sorted(
        rows,
        key=lambda row: (
            0 if any(keyword in (row.title or "") for keyword in _PRIMARY_KEYWORDS) else 1,
            row.id,
        ),
    )
    for row in ranked[:PRIMARY_TEMPLATE_LIMIT]:
        row.is_primary = True
    db.commit()


def set_template_primary(db: Session, template_pk: int, is_primary: bool) -> dict[str, Any]:
    row = db.get(WechatSubscribeTemplate, template_pk)
    if row is None:
        raise WechatError(-1, "模板不存在")
    if is_primary and not row.is_primary:
        count = db.scalar(
            select(func.count())
            .select_from(WechatSubscribeTemplate)
            .where(
                WechatSubscribeTemplate.channel == row.channel,
                WechatSubscribeTemplate.account_id == row.account_id,
                WechatSubscribeTemplate.is_primary.is_(True),
            )
        ) or 0
        if count >= PRIMARY_TEMPLATE_LIMIT:
            raise WechatError(-1, f"最多设置 {PRIMARY_TEMPLATE_LIMIT} 个授权模板")
    row.is_primary = is_primary
    db.commit()
    db.refresh(row)
    return _template_detail(row)


def list_templates(db: Session, *, channel: str, account_id: Optional[int] = None) -> list[dict[str, Any]]:
    statement = select(WechatSubscribeTemplate).where(WechatSubscribeTemplate.channel == channel)
    if channel == "mini":
        statement = statement.where(WechatSubscribeTemplate.account_id == 0)
    elif account_id:
        statement = statement.where(WechatSubscribeTemplate.account_id == account_id)
    rows = db.scalars(statement.order_by(WechatSubscribeTemplate.id.desc())).all()
    return [_template_detail(row) for row in rows]


_MINI_TEMPLATE_SLOTS: dict[str, tuple[str, ...]] = {
    "review": ("审核",),
    "album": ("相册", "更新"),
    "access": ("访问", "解锁"),
}


def mini_notification_templates(db: Session) -> dict[str, str]:
    """按页面语义识别启用的审核/相册更新/访问提醒模板，每槽取 id 最大的一条。"""
    rows = db.scalars(
        select(WechatSubscribeTemplate)
        .where(
            WechatSubscribeTemplate.channel == "mini",
            WechatSubscribeTemplate.account_id == 0,
            WechatSubscribeTemplate.enabled.is_(True),
        )
        .order_by(WechatSubscribeTemplate.id.desc())
    ).all()
    result = {"review": "", "album": "", "access": ""}
    for slot, keywords in _MINI_TEMPLATE_SLOTS.items():
        for row in rows:
            title = row.title or ""
            if any(keyword in title for keyword in keywords):
                result[slot] = row.template_id
                break
    return result


def mini_review_template_id(db: Session) -> str:
    return mini_notification_templates(db)["review"]


def mini_template_ids(db: Session) -> list[str]:
    statement = select(WechatSubscribeTemplate).where(
        WechatSubscribeTemplate.channel == "mini",
        WechatSubscribeTemplate.account_id == 0,
        WechatSubscribeTemplate.enabled.is_(True),
    )
    rows = db.scalars(statement).all()
    primary = [row for row in rows if row.is_primary]
    if not primary:
        primary = sorted(
            rows,
            key=lambda row: (
                0 if any(keyword in (row.title or "") for keyword in _PRIMARY_KEYWORDS) else 1,
                row.id,
            ),
        )[:PRIMARY_TEMPLATE_LIMIT]
    return [row.template_id for row in primary[:PRIMARY_TEMPLATE_LIMIT]]


def official_consent_map(db: Session, subscriber_id: int, template_ids: Iterable[str]) -> dict[str, str]:
    ids = [str(item) for item in template_ids if item]
    if not ids:
        return {}
    rows = db.scalars(
        select(WechatSubscribeConsent).where(
            WechatSubscribeConsent.subscriber_id == subscriber_id,
            WechatSubscribeConsent.template_id.in_(ids),
        )
    ).all()
    return {row.template_id: row.status for row in rows}


def record_official_consent(
    db: Session,
    *,
    subscriber: WechatSubscriber,
    account_id: int,
    template_ids: Iterable[str],
    status: str = "accept",
    page: str = "",
) -> int:
    saved = 0
    for template_id in {str(item) for item in template_ids if item}:
        row = db.scalar(
            select(WechatSubscribeConsent).where(
                WechatSubscribeConsent.subscriber_id == subscriber.id,
                WechatSubscribeConsent.template_id == template_id,
            )
        )
        if row is None:
            db.add(
                WechatSubscribeConsent(
                    channel="official",
                    account_id=account_id,
                    subscriber_id=subscriber.id,
                    template_id=template_id,
                    status=status,
                    page=page[:255],
                )
            )
        else:
            row.status = status
            row.page = page[:255]
        saved += 1
    db.commit()
    return saved


def record_mini_consent(
    db: Session,
    session: dict[str, Any],
    items: Iterable[dict[str, Any]],
    *,
    page: str = "",
    button_key: str = "",
) -> dict[str, Any]:
    openid_hash = str(session.get("moh") or "")
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == openid_hash,
        )
    )
    if subscriber is None:
        raise WechatError(-1, "请重新登录后再开启通知")
    now = shanghai_now()
    normalized: list[tuple[str, str]] = []
    for item in items:
        template_id = str(item.get("template_id") or "").strip()
        status = str(item.get("status") or "").strip().lower()
        if template_id and status in ("accept", "reject", "ban"):
            normalized.append((template_id, status))
    if normalized and not any(status == "accept" for _, status in normalized):
        rows = db.scalars(
            select(WechatSubscribeConsent).where(
                WechatSubscribeConsent.subscriber_id == subscriber.id,
                WechatSubscribeConsent.channel == "mini",
            )
        ).all()
        for row in rows:
            row.quota = 0
            if row.status == "accept":
                row.status = "reject"
            row.updated_at = now
    saved = 0
    for template_id, status in normalized:
        row = db.scalar(
            select(WechatSubscribeConsent).where(
                WechatSubscribeConsent.subscriber_id == subscriber.id,
                WechatSubscribeConsent.template_id == template_id,
            )
        )
        if row is None:
            db.add(
                WechatSubscribeConsent(
                    channel="mini",
                    account_id=0,
                    subscriber_id=subscriber.id,
                    template_id=template_id,
                    status=status,
                    quota=1 if status == "accept" else 0,
                    page=(page or "")[:255],
                    button_key=(button_key or "")[:32],
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            row.status = status
            row.quota = (int(row.quota or 0) + 1) if status == "accept" else 0
            row.page = (page or row.page)[:255]
            if button_key:
                row.button_key = button_key[:32]
            row.updated_at = now
        saved += 1
    db.commit()
    return {"saved": saved, "items": mini_consent_items(db, subscriber.id)}


def mini_consents_for_session(db: Session, session: dict[str, Any]) -> list[dict[str, Any]]:
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == str(session.get("moh") or ""),
        )
    )
    if subscriber is None:
        return []
    return mini_consent_items(db, subscriber.id)


def mini_consent_items(db: Session, subscriber_id: int) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WechatSubscribeConsent).where(
            WechatSubscribeConsent.subscriber_id == subscriber_id,
            WechatSubscribeConsent.channel == "mini",
        )
    ).all()
    return [
        {
            "template_id": row.template_id,
            "status": row.status,
            "quota": int(row.quota or 0),
            "page": row.page,
            "button_key": row.button_key or "",
        }
        for row in rows
    ]


def reset_mini_consent(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    openid_hash = str(session.get("moh") or "")
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == openid_hash,
        )
    )
    if subscriber is None:
        raise WechatError(-1, "请重新登录后再操作")
    rows = db.scalars(
        select(WechatSubscribeConsent).where(
            WechatSubscribeConsent.subscriber_id == subscriber.id,
            WechatSubscribeConsent.channel == "mini",
        )
    ).all()
    for row in rows:
        row.quota = 0
        row.status = "reject" if row.status == "accept" else row.status
    db.commit()
    return {"items": mini_consent_items(db, subscriber.id)}


def sync_official_subscribers(db: Session, account: WechatAccount, *, limit: int = 2000) -> dict[str, Any]:
    client = WechatClient(db, account)
    openids: list[str] = []
    next_openid = ""
    for _ in range(20):
        params = {"next_openid": next_openid} if next_openid else None
        payload = client.get("/cgi-bin/user/get", params)
        data = payload.get("data") or {}
        batch = [str(item) for item in (data.get("openid") or []) if item]
        openids.extend(batch)
        next_openid = str(payload.get("next_openid") or "")
        if not batch or not next_openid or len(openids) >= limit:
            break
    openids = openids[:limit]

    added = 0
    for index in range(0, len(openids), 100):
        chunk = openids[index : index + 100]
        payload = client.post(
            "/cgi-bin/user/info/batchget",
            {"user_list": [{"openid": openid, "lang": "zh_CN"} for openid in chunk]},
        )
        for item in payload.get("user_info_list") or []:
            openid = str(item.get("openid") or "")
            if not openid:
                continue
            ensure_subscriber(
                db,
                channel="official",
                account_id=account.id,
                openid=openid,
                nickname=str(item.get("nickname") or ""),
                avatar=str(item.get("headimgurl") or ""),
                tags=item.get("tagid_list") or [],
                subscribed=bool(int(item.get("subscribe") or 0)),
                source="sync",
            )
            added += 1
    return {"total": len(openids), "synced": added}


def _subscriber_base(db: Session, channel: str, account_id: int):
    statement = select(WechatSubscriber).where(
        WechatSubscriber.channel == channel,
        WechatSubscriber.subscribed.is_(True),
    )
    if channel == "official":
        statement = statement.where(WechatSubscriber.account_id == account_id)
    else:
        statement = statement.where(WechatSubscriber.account_id == 0)
    return statement


def _unlocked_hashes(db: Session, *, today: bool) -> tuple[set[str], set[str]]:
    statement = select(WechatMiniUnlock)
    if today:
        statement = statement.where(WechatMiniUnlock.day_key == link_service.day_key())
    unionids: set[str] = set()
    openids: set[str] = set()
    for row in db.scalars(statement).all():
        if row.unionid_hash:
            unionids.add(row.unionid_hash)
        if row.mini_openid_hash:
            openids.add(row.mini_openid_hash)
    return unionids, openids


def _segment_audiences() -> tuple[str, ...]:
    from backend.app.services.wechat import mini_segments

    return mini_segments.AUDIENCE_SEGMENTS


def _segment_openid_hashes(db: Session, segment: str) -> set[str]:
    from backend.app.services.wechat import mini_segments

    return mini_segments.openid_hashes(db, segment)


def resolve_audience(
    db: Session,
    *,
    channel: str,
    account_id: int,
    audience_type: str,
    audience: Optional[dict[str, Any]] = None,
    template_id: str = "",
) -> list[WechatSubscriber]:
    audience = audience or {}
    statement = _subscriber_base(db, channel, account_id)
    rows = list(db.scalars(statement.order_by(WechatSubscriber.id.desc())).all())

    if audience_type == "selected":
        ids = {int(item) for item in (audience.get("subscriber_ids") or []) if str(item).isdigit()}
        rows = [row for row in rows if row.id in ids]
    elif audience_type == "tag":
        tag = audience.get("tag_id")
        if tag is not None:
            rows = [row for row in rows if tag in (row.tags or []) or str(tag) in [str(item) for item in (row.tags or [])]]
    elif audience_type in ("unlocked_today", "unlocked_ever"):
        unionids, openids = _unlocked_hashes(db, today=audience_type == "unlocked_today")
        rows = [row for row in rows if (row.unionid_hash and row.unionid_hash in unionids) or row.openid_hash in openids]
    elif audience_type in _segment_audiences():
        hashes = _segment_openid_hashes(db, audience_type)
        rows = [row for row in rows if row.openid_hash in hashes]
    elif audience_type != "all":
        raise WechatError(-1, "不支持的用户分组")

    if template_id:
        consent_ids = set(
            db.scalars(
                select(WechatSubscribeConsent.subscriber_id).where(
                    WechatSubscribeConsent.channel == channel,
                    WechatSubscribeConsent.template_id == template_id,
                    WechatSubscribeConsent.status == "accept",
                )
            ).all()
        )
        rows = [row for row in rows if row.id in consent_ids]
    return rows


def subscriber_tags(db: Session, *, channel: str, account_id: int) -> list[str]:
    rows = db.scalars(_subscriber_base(db, channel, account_id)).all()
    tags: set[str] = set()
    for row in rows:
        for tag in row.tags or []:
            tags.add(str(tag))
    return sorted(tags)


def _normalize_data(
    data: dict[str, Any],
    labels: Optional[dict[str, str]] = None,
) -> dict[str, dict[str, str]]:
    normalized: dict[str, dict[str, str]] = {}
    for key, raw in (data or {}).items():
        value = str(raw if raw is not None else "").strip()
        field_type = _field_type(str(key))
        label = (labels or {}).get(str(key)) or str(key)
        if not value:
            raise WechatError(-1, f"请填写「{label}」")
        if field_type in _NUMERIC_FIELDS:
            pattern = r"^[¥￥]?\d+(\.\d+)?$" if field_type == "amount" else r"^\d+(\.\d+)?$"
            if not re.match(pattern, value):
                raise WechatError(-1, f"「{label}」需要填写数字")
        limit = _VALUE_LIMITS.get(field_type)
        if limit:
            value = value[:limit]
        normalized[str(key)] = {"value": value}
    return normalized


def _consume_consent(db: Session, subscriber_id: int, template_id: str) -> None:
    row = db.scalar(
        select(WechatSubscribeConsent).where(
            WechatSubscribeConsent.subscriber_id == subscriber_id,
            WechatSubscribeConsent.template_id == template_id,
            WechatSubscribeConsent.status == "accept",
        )
    )
    if row is not None:
        if row.channel != "mini":
            row.status = "consumed"
            return
        if int(row.quota or 0) <= 0:
            row.status = "consumed"
            return
        if int(row.quota or 0) > 1:
            row.quota = int(row.quota or 0) - 1
        else:
            row.quota = 0
            row.status = "consumed"


def _send_one(
    db: Session,
    *,
    channel: str,
    account: Optional[WechatAccount],
    template_id: str,
    openid: str,
    data: dict[str, dict[str, str]],
    page: str,
) -> str:
    formatted = data
    if channel == "official":
        if account is None:
            raise WechatError(-1, "请选择公众号")
        body: dict[str, Any] = {
            "touser": openid,
            "template_id": template_id,
            "data": formatted,
        }
        if page:
            body["page"] = page
        payload = WechatClient(db, account).post("/cgi-bin/message/subscribe/bizsend", body)
    else:
        body = {
            "touser": openid,
            "template_id": template_id,
            "page": page or "pages/index/index",
            "data": formatted,
            "miniprogram_state": "formal",
            "lang": "zh_CN",
        }
        payload = mini_client.post(
            "/cgi-bin/message/subscribe/send",
            body,
            account=mini_service.runtime_account(db),
        )
    return str(payload.get("msgid") or "")


def send_notification(
    db: Session,
    user: User,
    *,
    channel: str,
    account: Optional[WechatAccount],
    template_id: str,
    title: str = "",
    audience_type: str = "all",
    audience: Optional[dict[str, Any]] = None,
    data: Optional[dict[str, Any]] = None,
    page: str = "",
) -> dict[str, Any]:
    if channel not in CHANNELS:
        raise WechatError(-1, "不支持的通知渠道")
    account_id = account.id if channel == "official" and account is not None else 0
    template = db.scalar(
        select(WechatSubscribeTemplate).where(
            WechatSubscribeTemplate.channel == channel,
            WechatSubscribeTemplate.account_id == account_id,
            WechatSubscribeTemplate.template_id == template_id,
        )
    )
    if template is None:
        raise WechatError(-1, "模板不存在，请先同步模板")

    recipients = resolve_audience(
        db,
        channel=channel,
        account_id=account_id,
        audience_type=audience_type,
        audience=audience,
        template_id=template_id,
    )
    if not recipients:
        raise WechatError(-1, "没有符合条件的订阅用户")
    if len(recipients) > MAX_RECIPIENTS:
        raise WechatError(-1, f"一次最多发送 {MAX_RECIPIENTS} 人，请缩小用户范围")

    template_keys = _fields(template.content)
    labels = field_label_map(template.content)
    raw_data = data or {}
    normalized = _normalize_data(
        {key: raw_data.get(key, "") for key in template_keys},
        labels,
    )
    row = WechatNotification(
        channel=channel,
        account_id=account_id,
        template_id=template_id,
        title=(title or template.title)[:128],
        audience_type=audience_type,
        audience_json=audience or {},
        data_json=normalized,
        page=(page or "")[:255],
        status="sending",
        total=len(recipients),
        created_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    sent = 0
    failed = 0
    for subscriber in recipients:
        msgid = ""
        try:
            msgid = _send_one(
                db,
                channel=channel,
                account=account,
                template_id=template_id,
                openid=subscriber.openid,
                data=normalized,
                page=row.page,
            )
            status = "sent"
            errcode = 0
            errmsg = ""
            sent += 1
            _consume_consent(db, subscriber.id, template_id)
            if channel == "official":
                subscriber.last_seen_at = shanghai_now()
        except WechatError as exc:
            status = "failed"
            errcode = exc.code
            errmsg = exc.message
            failed += 1
        except Exception as exc:
            status = "failed"
            errcode = -1
            errmsg = str(exc)
            failed += 1
        db.add(
            WechatNotificationDelivery(
                notification_id=row.id,
                subscriber_id=subscriber.id,
                openid_masked=f"{subscriber.openid[:6]}****{subscriber.openid[-4:]}" if subscriber.openid else "",
                status=status,
                errcode=errcode,
                errmsg=errmsg[:500],
                msgid=msgid if status == "sent" else "",
            )
        )
        db.commit()

    row.sent = sent
    row.failed = failed
    row.status = "done" if failed == 0 else ("failed" if sent == 0 else "partial")
    row.sent_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return notification_detail(db, row)


def _review_field_value(label: str, *, content: str, result: str, remark: str) -> str:
    if "内容" in label:
        return content
    if "结果" in label:
        return result
    if "备注" in label:
        return remark
    return ""


def _review_payload(
    template: WechatSubscribeTemplate,
    *,
    album_name: str,
    image_name: str,
    status: str,
    reason: str = "",
) -> dict[str, str]:
    approved = (status or "").strip().lower() == "approved"
    content = "·".join(part for part in ((album_name or "").strip(), (image_name or "").strip()) if part)
    result = "已通过" if approved else "已拒绝"
    remark = (reason or "").strip() if not approved else "审核通过，可在相册查看"
    if not remark:
        remark = "审核未通过" if not approved else "审核通过，可在相册查看"
    defs = _field_defs(template.content)
    values: dict[str, str] = {}
    fallback_values = (content, result, remark)
    if defs:
        for index, item in enumerate(defs):
            label = str(item.get("label") or "")
            value = _review_field_value(label, content=content, result=result, remark=remark)
            if not value:
                value = fallback_values[min(index, len(fallback_values) - 1)]
            values[item["key"]] = value[:20]
    else:
        fallbacks = ("thing2", "phrase1", "thing5")
        for key, value in zip(fallbacks, fallback_values):
            values[key] = value[:20]
    return values


def send_mini_review_result(
    db: Session,
    *,
    subscriber: WechatSubscriber,
    binding: WechatAlbumBinding,
    template_id: str,
    status: str,
    image_name: str,
    reason: str = "",
) -> dict[str, Any]:
    """发送小程序审核结果订阅消息；任何异常都只返回 sent:false，不向回调外层抛出。"""
    from urllib.parse import quote

    template = db.scalar(
        select(WechatSubscribeTemplate).where(
            WechatSubscribeTemplate.channel == "mini",
            WechatSubscribeTemplate.account_id == 0,
            WechatSubscribeTemplate.template_id == template_id,
        )
    )
    if template is None:
        return {"sent": False, "reason": "template_missing"}
    labels = field_label_map(template.content)
    data = _review_payload(
        template,
        album_name=binding.album_name or "",
        image_name=image_name,
        status=status,
        reason=reason,
    )
    try:
        normalized = _normalize_data(data, labels)
    except WechatError as exc:
        return {"sent": False, "reason": exc.message}

    page = f"pages/album/album?bindingId={binding.id}&name={quote(binding.album_name or '', safe='')}"
    row = WechatNotification(
        channel="mini",
        account_id=0,
        template_id=template_id,
        title=(template.title or "审核结果通知")[:128],
        audience_type="selected",
        audience_json={"subscriber_id": subscriber.id, "binding_id": binding.id},
        data_json=normalized,
        page=page[:255],
        status="sending",
        source="auto",
        total=1,
        created_by=None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    msgid = ""
    errcode = 0
    errmsg = ""
    try:
        msgid = _send_one(
            db,
            channel="mini",
            account=None,
            template_id=template_id,
            openid=subscriber.openid,
            data=normalized,
            page=row.page,
        )
        _consume_consent(db, subscriber.id, template_id)
        row.sent = 1
        row.failed = 0
        row.status = "done"
        delivery_status = "sent"
    except WechatError as exc:
        row.sent = 0
        row.failed = 1
        row.status = "failed"
        row.error = exc.message[:500]
        errcode = exc.code
        errmsg = exc.message
        delivery_status = "failed"
        logger.warning(f"mini review notification failed subscriber={subscriber.id}: {exc.message}")
    except Exception as exc:  # noqa: BLE001 - 微信链路异常不应影响审核回调
        row.sent = 0
        row.failed = 1
        row.status = "failed"
        row.error = str(exc)[:500]
        errcode = -1
        errmsg = str(exc)
        delivery_status = "failed"
        logger.warning(f"mini review notification error subscriber={subscriber.id}: {exc}")
    row.sent_at = shanghai_now()
    db.add(
        WechatNotificationDelivery(
            notification_id=row.id,
            subscriber_id=subscriber.id,
            openid_masked=f"{subscriber.openid[:6]}****{subscriber.openid[-4:]}" if subscriber.openid else "",
            status=delivery_status,
            errcode=errcode,
            errmsg=errmsg[:500],
            msgid=msgid if delivery_status == "sent" else "",
        )
    )
    db.commit()
    if delivery_status == "sent":
        return {"sent": True, "notification_id": row.id}
    return {"sent": False, "reason": errmsg or "send_failed", "notification_id": row.id}


def notify_mini_review_result_for_user(
    db: Session,
    *,
    user: Any,
    binding: WechatAlbumBinding,
    status: str,
    image_name: str,
    reason: str = "",
) -> dict[str, Any]:
    """按小程序登录用户 openid 投递审核结果订阅消息（本地直传审核使用）。"""
    openid_hash = str(getattr(user, "mini_openid_hash", "") or "")
    if not openid_hash:
        return {"sent": False, "reason": "openid_missing"}
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == openid_hash,
        )
    )
    if subscriber is None:
        return {"sent": False, "reason": "subscriber_missing"}
    template_id = mini_review_template_id(db)
    if not template_id:
        return {"sent": False, "reason": "template_missing"}
    consent = db.scalar(
        select(WechatSubscribeConsent).where(
            WechatSubscribeConsent.subscriber_id == subscriber.id,
            WechatSubscribeConsent.channel == "mini",
            WechatSubscribeConsent.template_id == template_id,
            WechatSubscribeConsent.status == "accept",
            WechatSubscribeConsent.quota > 0,
        )
    )
    if consent is None:
        return {"sent": False, "reason": "not_consented"}
    return send_mini_review_result(
        db,
        subscriber=subscriber,
        binding=binding,
        template_id=template_id,
        status=status,
        image_name=image_name,
        reason=reason,
    )


def _notification_detail(row: WechatNotification) -> dict[str, Any]:
    source = row.source or ("auto" if row.created_by is None else "manual")
    return {
        "id": row.id,
        "channel": row.channel,
        "source": source,
        "source_label": "自动通知" if source == "auto" else "手动通知",
        "account_id": row.account_id,
        "template_id": row.template_id,
        "title": row.title,
        "audience_type": row.audience_type,
        "audience": row.audience_json or {},
        "data": row.data_json or {},
        "page": row.page,
        "status": row.status,
        "total": row.total,
        "sent": row.sent,
        "failed": row.failed,
        "error": row.error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "sent_at": row.sent_at.isoformat() if row.sent_at else None,
    }


def notification_detail(db: Session, row: WechatNotification, *, delivery_limit: int = 300) -> dict[str, Any]:
    deliveries = db.scalars(
        select(WechatNotificationDelivery)
        .where(WechatNotificationDelivery.notification_id == row.id)
        .order_by(WechatNotificationDelivery.id.desc())
        .limit(delivery_limit)
    ).all()
    detail = _notification_detail(row)
    detail["deliveries"] = [
        {
            "id": item.id,
            "subscriber_id": item.subscriber_id,
            "openid_masked": item.openid_masked,
            "status": item.status,
            "errcode": item.errcode,
            "errmsg": item.errmsg,
            "msgid": item.msgid,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in deliveries
    ]
    return detail


def list_notifications(
    db: Session,
    *,
    channel: str = "",
    source: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    statement = select(WechatNotification)
    if channel:
        statement = statement.where(WechatNotification.channel == channel)
    if source in ("manual", "auto"):
        statement = statement.where(WechatNotification.source == source)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatNotification.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_notification_detail(row) for row in rows],
    }


def list_subscribers(
    db: Session,
    *,
    channel: str,
    account_id: int = 0,
    keyword: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    statement = select(WechatSubscriber).where(WechatSubscriber.channel == channel)
    if channel == "official":
        statement = statement.where(WechatSubscriber.account_id == account_id)
    else:
        statement = statement.where(WechatSubscriber.account_id == 0)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(
            WechatSubscriber.nickname.ilike(pattern) | WechatSubscriber.openid.ilike(pattern)
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatSubscriber.last_seen_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_subscriber_detail(row) for row in rows],
    }


def mini_overview(db: Session) -> dict[str, Any]:
    from backend.app.models import WechatMiniUser

    today = link_service.day_key()
    now = shanghai_now()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return_cutoff = now - timedelta(days=7)
    return {
        "users": db.scalar(select(func.count()).select_from(WechatMiniUser)) or 0,
        "today_new_users": db.scalar(
            select(func.count())
            .select_from(WechatMiniUser)
            .where(WechatMiniUser.created_at >= day_start)
        )
        or 0,
        "today_returning_users": db.scalar(
            select(func.count())
            .select_from(WechatMiniUser)
            .where(
                WechatMiniUser.last_login_at >= day_start,
                WechatMiniUser.prev_login_at.is_not(None),
                WechatMiniUser.prev_login_at <= return_cutoff,
            )
        )
        or 0,
        "today_active_users": db.scalar(
            select(func.count())
            .select_from(WechatMiniUser)
            .where(
                WechatMiniUser.last_login_at >= day_start,
                WechatMiniUser.created_at < day_start,
                or_(
                    WechatMiniUser.prev_login_at.is_(None),
                    WechatMiniUser.prev_login_at > return_cutoff,
                ),
            )
        )
        or 0,
        "subscribers": db.scalar(
            select(func.count())
            .select_from(WechatSubscriber)
            .where(WechatSubscriber.channel == "mini")
        )
        or 0,
        "unlocks_total": db.scalar(select(func.count()).select_from(WechatMiniUnlock)) or 0,
        "unlocks_today": db.scalar(
            select(func.count())
            .select_from(WechatMiniUnlock)
            .where(WechatMiniUnlock.day_key == today)
        )
        or 0,
        "templates": len(mini_template_ids(db)),
        "enabled": mini_service.enabled(db),
    }


def mini_unlocks(
    db: Session,
    *,
    day: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    statement = select(WechatMiniUnlock)
    if day:
        statement = statement.where(WechatMiniUnlock.day_key == day)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatMiniUnlock.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    bindings = {
        row.id: row
        for row in db.scalars(
            select(WechatAlbumBinding).where(
                WechatAlbumBinding.id.in_({item.binding_id for item in rows} or {0})
            )
        ).all()
    }
    accounts = {
        row.id: row
        for row in db.scalars(
            select(WechatAccount).where(
                WechatAccount.id.in_({item.account_id for item in bindings.values()} or {0})
            )
        ).all()
    }
    items = []
    for row in rows:
        binding = bindings.get(row.binding_id)
        items.append(
            {
                "id": row.id,
                "subject": row.subject_hash[:10],
                "unionid_bound": bool(row.unionid_hash),
                "binding_id": row.binding_id,
                "album_name": binding.album_name if binding else "",
                "account_name": accounts[binding.account_id].name if binding and binding.account_id in accounts else "",
                "day_key": row.day_key,
                "ad_unit_id": row.ad_unit_id,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def mini_users(
    db: Session,
    *,
    keyword: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    from backend.app.models import WechatMiniUser

    statement = select(WechatMiniUser)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(WechatMiniUser.unionid_hash.ilike(pattern) | WechatMiniUser.mini_openid_hash.ilike(pattern))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatMiniUser.last_login_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    accounts = {
        row.id: row
        for row in db.scalars(
            select(WechatAccount).where(WechatAccount.id.in_({item.account_id for item in rows if item.account_id} or {0}))
        ).all()
    }
    unlock_counts = dict(
        db.execute(
            select(WechatMiniUnlock.subject_hash, func.count())
            .where(WechatMiniUnlock.subject_hash.in_({item.unionid_hash or item.mini_openid_hash for item in rows} or {""}))
            .group_by(WechatMiniUnlock.subject_hash)
        ).all()
    )
    ad_unlock_counts = dict(
        db.execute(
            select(WechatMiniUnlock.subject_hash, func.count())
            .where(
                WechatMiniUnlock.subject_hash.in_({item.unionid_hash or item.mini_openid_hash for item in rows} or {""}),
                WechatMiniUnlock.ad_unit_id.notin_(("privilege", "bonus", "direct", "app")),
            )
            .group_by(WechatMiniUnlock.subject_hash)
        ).all()
    )
    remark_map: dict[str, str] = {}
    uid_map: dict[str, str] = {}
    if rows:
        external_map = {
            identity.channel_external(identity.SOURCE_MINI, 0, row.mini_openid_hash): row.mini_openid_hash
            for row in rows
            if row.mini_openid_hash
        }
        link_rows = db.execute(
            select(UnifiedUserLink.external_id, UnifiedUser.uid, UnifiedUser.display_name)
            .join(UnifiedUser, UnifiedUser.id == UnifiedUserLink.unified_id)
            .where(UnifiedUserLink.external_id.in_(list(external_map.keys()) or [""]))
        ).all()
        uid_by_hash = {
            external_map[external_id]: uid
            for external_id, uid, _name in link_rows
            if external_id in external_map
        }
        uid_map = uid_by_hash
        renamed = set(
            db.scalars(
                select(UnifiedUserAction.source_uid).where(
                    UnifiedUserAction.action == "rename",
                    UnifiedUserAction.source_uid.in_(list(uid_by_hash.values()) or [""]),
                )
            ).all()
        )
        remark_map = {
            external_map[external_id]: display_name
            for external_id, uid, display_name in link_rows
            if external_id in external_map and display_name and uid in renamed
        }
    items = [
        {
            "id": row.id,
            "subject": (row.unionid_hash or row.mini_openid_hash)[:10],
            "unionid_bound": bool(row.unionid_hash),
            "account_name": accounts[row.account_id].name if row.account_id in accounts else "",
            "nickname": row.nickname or "",
            "avatar": row.avatar_url or "",
            "openid_masked": mask_openid(row.mini_openid_hash),
            "remark": remark_map.get(row.mini_openid_hash, ""),
            "uid": uid_map.get(row.mini_openid_hash, ""),
            "login_count": row.login_count,
            "unlock_count": int(unlock_counts.get(row.unionid_hash or row.mini_openid_hash, 0)),
            "ad_unlock_count": int(ad_unlock_counts.get(row.unionid_hash or row.mini_openid_hash, 0)),
            "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
    return {"total": total, "page": page, "page_size": page_size, "items": items}
