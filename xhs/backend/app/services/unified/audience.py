from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now, to_shanghai_iso
from backend.app.models import (
    UnifiedUser,
    UnifiedUserAction,
    UnifiedUserLink,
    WechatAccount,
    WechatAlbumBinding,
    WechatAlbumLink,
    WechatBindCode,
    WechatMessage,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatQrcode,
    WechatQrcodeEvent,
    WechatSubscribeConsent,
    WechatSubscriber,
)
from backend.app.services.unified import links as identity
from backend.app.services.unified import stb as stb_client
from backend.app.services.wechat.album_links import hmac_hex, mask_openid

RECORD_TYPES = ("messages", "scans", "consents", "unlocks", "bindcodes", "albums")
_CHANNEL_LABEL = {"official": "公众号", "mini": "小程序"}
_SOURCE_LABEL = {identity.SOURCE_OFFICIAL: "公众号", identity.SOURCE_MINI: "小程序"}


def _iso(value: datetime | None) -> str | None:
    return to_shanghai_iso(value)


def _max_time(values: Iterable[datetime | None]) -> datetime | None:
    items = [value for value in values if value is not None]
    return max(items) if items else None


def _min_time(values: Iterable[datetime | None]) -> datetime | None:
    items = [value for value in values if value is not None]
    return min(items) if items else None


def _link_keys(rows: Iterable[UnifiedUserLink]) -> tuple[set[str], set[str]]:
    unionids: set[str] = set()
    openids: set[str] = set()
    for row in rows:
        external_id = row.external_id or ""
        if external_id.startswith("unionid:"):
            value = external_id.split(":", 1)[1]
            if value:
                unionids.add(value)
            continue
        parts = external_id.split(":")
        if len(parts) >= 3 and parts[2]:
            openids.add(parts[2])
    return unionids, openids


def _load_subscribers(db: Session, unionids: set[str], openids: set[str]) -> list[WechatSubscriber]:
    conditions: list[Any] = []
    if unionids:
        conditions.append(WechatSubscriber.unionid_hash.in_(unionids))
    if openids:
        conditions.append(WechatSubscriber.openid_hash.in_(openids))
    if not conditions:
        return []
    rows = db.scalars(select(WechatSubscriber).where(or_(*conditions))).all()
    return list({row.id: row for row in rows}.values())


def _load_mini_users(db: Session, unionids: set[str], openids: set[str]) -> list[WechatMiniUser]:
    conditions: list[Any] = []
    if unionids:
        conditions.append(WechatMiniUser.unionid_hash.in_(unionids))
    if openids:
        conditions.append(WechatMiniUser.mini_openid_hash.in_(openids))
    if not conditions:
        return []
    rows = db.scalars(select(WechatMiniUser).where(or_(*conditions))).all()
    return list({row.id: row for row in rows}.values())


def _renamed_uids(db: Session, uids: Iterable[str]) -> set[str]:
    values = [value for value in uids if value]
    if not values:
        return set()
    rows = db.scalars(
        select(UnifiedUserAction.source_uid).where(
            UnifiedUserAction.action == "rename",
            UnifiedUserAction.source_uid.in_(values),
        )
    ).all()
    return {value for value in rows if value}


def _account_map(db: Session, account_ids: Iterable[int]) -> dict[int, WechatAccount]:
    values = sorted({int(value) for value in account_ids if value})
    if not values:
        return {}
    return {row.id: row for row in db.scalars(select(WechatAccount).where(WechatAccount.id.in_(values))).all()}


def _album_hashes(
    subscribers: Iterable[WechatSubscriber],
    mini_users: Iterable[WechatMiniUser],
    openids: set[str],
) -> tuple[set[str], set[str]]:
    """还原相册链接上的 openid_hash / subject_hash；微信侧不落明文 OpenID 到档案。"""
    album_openids = set(openids)
    album_subjects: set[str] = set()
    for subscriber in subscribers:
        subject = subscriber.unionid_hash or subscriber.openid_hash
        if subscriber.channel == "mini":
            if subject:
                album_openids.add(hmac_hex(f"mini:{subject}", "openid"))
                album_subjects.add(hmac_hex(f"mini:{subject}", "subject"))
        elif subscriber.openid:
            album_subjects.add(hmac_hex(subscriber.openid, "subject"))
    for mini_user in mini_users:
        subject = mini_user.unionid_hash or mini_user.mini_openid_hash
        if subject:
            album_openids.add(hmac_hex(f"mini:{subject}", "openid"))
            album_subjects.add(hmac_hex(f"mini:{subject}", "subject"))
    return album_openids, album_subjects


def _context(db: Session, user: UnifiedUser) -> dict[str, Any]:
    links = list(
        db.scalars(select(UnifiedUserLink).where(UnifiedUserLink.unified_id == user.id)).all()
    )
    unionids, openids = _link_keys(links)
    subscribers = _load_subscribers(db, unionids, openids)
    unionids |= {row.unionid_hash for row in subscribers if row.unionid_hash}
    openids |= {row.openid_hash for row in subscribers if row.openid_hash}
    mini_users = _load_mini_users(db, unionids, openids)
    unionids |= {row.unionid_hash for row in mini_users if row.unionid_hash}
    openids |= {row.mini_openid_hash for row in mini_users if row.mini_openid_hash}
    album_openids, album_subjects = _album_hashes(subscribers, mini_users, openids)
    account_ids = {row.account_id for row in subscribers if int(row.account_id or 0)}
    account_ids |= {row.account_id for row in mini_users if int(row.account_id or 0)}
    return {
        "links": links,
        "subscribers": subscribers,
        "mini_users": mini_users,
        "unionids": unionids,
        "openids": openids,
        "subject_hashes": unionids | openids,
        "album_openids": album_openids,
        "album_subjects": album_subjects,
        "accounts": _account_map(db, account_ids),
        "renamed": bool(_renamed_uids(db, [user.uid])),
    }


def _remark(user: UnifiedUser, context: dict[str, Any]) -> str:
    if context["renamed"] and user.display_name:
        return user.display_name
    return ""


def _unified_name(user: UnifiedUser, context: dict[str, Any]) -> str:
    remark = _remark(user, context)
    if remark:
        return remark
    subscribers: list[WechatSubscriber] = context["subscribers"]
    for channel in ("official", "mini"):
        named = [row for row in subscribers if row.channel == channel and row.nickname]
        if named:
            return max(named, key=lambda row: row.last_seen_at or datetime.min).nickname
    if user.display_name and not context["renamed"]:
        return user.display_name
    for row in context["links"]:
        masked = (row.meta or {}).get("openid_masked")
        if masked:
            return str(masked)
    for row in subscribers:
        if row.openid_hash:
            return mask_openid(row.openid_hash)
    return ""


def _identity_cards(context: dict[str, Any]) -> list[dict[str, Any]]:
    accounts: dict[int, WechatAccount] = context["accounts"]
    subscribers: list[WechatSubscriber] = context["subscribers"]
    mini_by_hash = {row.mini_openid_hash: row for row in context["mini_users"]}
    cards: list[dict[str, Any]] = []
    mini_hashes: set[str] = set()

    for row in sorted(subscribers, key=lambda item: item.id):
        account = accounts.get(int(row.account_id or 0))
        mini_user = mini_by_hash.get(row.openid_hash) if row.channel == "mini" else None
        if row.channel == "mini":
            mini_hashes.add(row.openid_hash)
        cards.append(
            {
                "id": row.id,
                "source": identity.SOURCE_MINI if row.channel == "mini" else identity.SOURCE_OFFICIAL,
                "source_label": _CHANNEL_LABEL.get(row.channel, row.channel),
                "account_id": int(row.account_id or 0),
                "account_name": account.name if account else ("小程序" if row.channel == "mini" else ""),
                "openid_masked": mask_openid(row.openid_hash),
                "unionid_merged": bool(row.unionid_hash),
                "nickname": row.nickname or "",
                "subscribed": bool(row.subscribed),
                "first_seen_at": _iso(row.first_seen_at),
                "last_seen_at": _iso(row.last_seen_at),
                "login_count": int(mini_user.login_count or 0) if mini_user else 0,
            }
        )

    for row in sorted(context["mini_users"], key=lambda item: item.id):
        if row.mini_openid_hash in mini_hashes:
            continue
        account = accounts.get(int(row.account_id or 0))
        cards.append(
            {
                "id": row.id,
                "source": identity.SOURCE_MINI,
                "source_label": "小程序",
                "account_id": int(row.account_id or 0),
                "account_name": account.name if account else "小程序",
                "openid_masked": mask_openid(row.mini_openid_hash),
                "unionid_merged": bool(row.unionid_hash),
                "nickname": "",
                "subscribed": True,
                "first_seen_at": _iso(row.created_at),
                "last_seen_at": _iso(row.last_login_at),
                "login_count": int(row.login_count or 0),
            }
        )
    return cards


def _channels_of(context: dict[str, Any]) -> list[str]:
    channels: set[str] = set()
    for row in context["links"]:
        channels.add("mini" if row.source == identity.SOURCE_MINI else "official")
        for channel in (row.meta or {}).get("channels") or []:
            if channel in ("mini", "official"):
                channels.add(channel)
    for card in _identity_cards(context):
        channels.add("mini" if card["source"] == identity.SOURCE_MINI else "official")
    return sorted(channels)


def _unlock_count(db: Session, context: dict[str, Any]) -> int:
    subject_hashes: set[str] = context["subject_hashes"]
    if not subject_hashes:
        return 0
    return int(
        db.scalar(
            select(func.count())
            .select_from(WechatMiniUnlock)
            .where(WechatMiniUnlock.subject_hash.in_(subject_hashes))
        )
        or 0
    )


def _unlock_counts(db: Session, subject_hashes: set[str]) -> dict[str, int]:
    if not subject_hashes:
        return {}
    rows = db.execute(
        select(WechatMiniUnlock.subject_hash, func.count())
        .where(WechatMiniUnlock.subject_hash.in_(subject_hashes))
        .group_by(WechatMiniUnlock.subject_hash)
    ).all()
    return {row[0]: int(row[1] or 0) for row in rows}


_NON_AD_UNLOCK_UNITS = ("privilege", "bonus", "direct", "app")


def _ad_unlock_counts(db: Session, subject_hashes: set[str]) -> dict[str, int]:
    if not subject_hashes:
        return {}
    rows = db.execute(
        select(WechatMiniUnlock.subject_hash, func.count())
        .where(
            WechatMiniUnlock.subject_hash.in_(subject_hashes),
            WechatMiniUnlock.ad_unit_id.notin_(_NON_AD_UNLOCK_UNITS),
        )
        .group_by(WechatMiniUnlock.subject_hash)
    ).all()
    return {row[0]: int(row[1] or 0) for row in rows}


def _ad_unlock_count(db: Session, context: dict[str, Any]) -> int:
    subject_hashes: set[str] = context["subject_hashes"]
    if not subject_hashes:
        return 0
    return int(
        db.scalar(
            select(func.count())
            .select_from(WechatMiniUnlock)
            .where(
                WechatMiniUnlock.subject_hash.in_(subject_hashes),
                WechatMiniUnlock.ad_unit_id.notin_(_NON_AD_UNLOCK_UNITS),
            )
        )
        or 0
    )


def _binding_status(db: Session, context: dict[str, Any]) -> dict[str, Any]:
    openids: set[str] = context["openids"]
    used = 0
    if openids:
        used = int(
            db.scalar(
                select(func.count())
                .select_from(WechatBindCode)
                .where(
                    WechatBindCode.openid_hash.in_(openids),
                    WechatBindCode.used_at.is_not(None),
                )
            )
            or 0
        )
    return {
        "merged": bool(context["unionids"]),
        "channels": _channels_of(context),
        "bind_code_used": used > 0,
    }


def _link_cards(context: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": row.id,
            "source": row.source,
            "source_label": _SOURCE_LABEL.get(row.source, row.source),
            "username": row.username or "",
            "openid_masked": (row.meta or {}).get("openid_masked", ""),
        }
        for row in context["links"]
    ]


def _matches_mask_query(needle: str) -> bool:
    if len(needle) < 4:
        return False
    return all(char in "0123456789abcdef*" for char in needle)


def list_audience(
    db: Session,
    *,
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    sort: str = "last_seen",
    order: str = "desc",
) -> dict[str, Any]:
    statement = select(UnifiedUser).where(UnifiedUser.status == identity.ACTIVE_STATUS)
    needle = (q or "").strip().lower()
    if needle:
        pattern = f"%{needle}%"
        username_ids = select(UnifiedUserLink.unified_id).where(
            func.lower(UnifiedUserLink.username).like(pattern)
        )
        conditions = [
            func.lower(UnifiedUser.uid).like(pattern),
            func.lower(UnifiedUser.display_name).like(pattern),
            UnifiedUser.id.in_(username_ids),
        ]
        if _matches_mask_query(needle):
            masked = UnifiedUserLink.meta["openid_masked"].as_string()
            masked_ids = select(UnifiedUserLink.unified_id).where(func.lower(masked).like(pattern))
            conditions.append(UnifiedUser.id.in_(masked_ids))
        statement = statement.where(or_(*conditions))

    total = int(db.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    if sort == "first_seen":
        time_col = UnifiedUser.created_at
    else:
        time_col = UnifiedUser.last_seen_at
    desc = order != "asc"
    order_clauses = [
        time_col.desc() if desc else time_col.asc(),
        UnifiedUser.id.desc() if desc else UnifiedUser.id.asc(),
    ]
    users = list(
        db.scalars(
            statement.order_by(*order_clauses)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    if not users:
        return {"items": [], "total": total, "page": page, "page_size": page_size}

    links_by_user: dict[int, list[UnifiedUserLink]] = defaultdict(list)
    for row in db.scalars(
        select(UnifiedUserLink).where(UnifiedUserLink.unified_id.in_([user.id for user in users]))
    ).all():
        links_by_user[row.unified_id].append(row)

    unionids: set[str] = set()
    openids: set[str] = set()
    for rows in links_by_user.values():
        current_unionids, current_openids = _link_keys(rows)
        unionids |= current_unionids
        openids |= current_openids
    subscribers = _load_subscribers(db, unionids, openids)
    unionids |= {row.unionid_hash for row in subscribers if row.unionid_hash}
    openids |= {row.openid_hash for row in subscribers if row.openid_hash}
    mini_users = _load_mini_users(db, unionids, openids)
    unionids |= {row.unionid_hash for row in mini_users if row.unionid_hash}
    openids |= {row.mini_openid_hash for row in mini_users if row.mini_openid_hash}

    subs_by_union: dict[str, list[WechatSubscriber]] = defaultdict(list)
    subs_by_openid: dict[str, list[WechatSubscriber]] = defaultdict(list)
    for row in subscribers:
        if row.unionid_hash:
            subs_by_union[row.unionid_hash].append(row)
        if row.openid_hash:
            subs_by_openid[row.openid_hash].append(row)
    mini_by_union: dict[str, list[WechatMiniUser]] = defaultdict(list)
    mini_by_openid: dict[str, list[WechatMiniUser]] = defaultdict(list)
    for row in mini_users:
        if row.unionid_hash:
            mini_by_union[row.unionid_hash].append(row)
        if row.mini_openid_hash:
            mini_by_openid[row.mini_openid_hash].append(row)

    account_ids = {row.account_id for row in subscribers} | {row.account_id for row in mini_users}
    accounts = _account_map(db, account_ids)
    renamed = _renamed_uids(db, [user.uid for user in users])

    contexts: dict[int, dict[str, Any]] = {}
    for user in users:
        rows = links_by_user.get(user.id, [])
        user_unionids, user_openids = _link_keys(rows)
        user_subs = {row.id: row for row in subscribers if row.unionid_hash in user_unionids or row.openid_hash in user_openids}
        expanded_unionids = user_unionids | {row.unionid_hash for row in user_subs.values() if row.unionid_hash}
        expanded_openids = user_openids | {row.openid_hash for row in user_subs.values() if row.openid_hash}
        for unionid in expanded_unionids:
            for row in subs_by_union.get(unionid, []):
                user_subs[row.id] = row
        for openid in expanded_openids:
            for row in subs_by_openid.get(openid, []):
                user_subs[row.id] = row

        user_minis = {
            row.id: row
            for row in mini_users
            if row.unionid_hash in expanded_unionids or row.mini_openid_hash in expanded_openids
        }
        for unionid in list(expanded_unionids):
            for row in mini_by_union.get(unionid, []):
                user_minis[row.id] = row
        for openid in list(expanded_openids):
            for row in mini_by_openid.get(openid, []):
                user_minis[row.id] = row

        expanded_unionids |= {row.unionid_hash for row in user_subs.values() if row.unionid_hash}
        expanded_unionids |= {row.unionid_hash for row in user_minis.values() if row.unionid_hash}
        expanded_openids |= {row.openid_hash for row in user_subs.values() if row.openid_hash}
        expanded_openids |= {row.mini_openid_hash for row in user_minis.values() if row.mini_openid_hash}
        album_openids, album_subjects = _album_hashes(user_subs.values(), user_minis.values(), expanded_openids)
        contexts[user.id] = {
            "links": rows,
            "subscribers": list(user_subs.values()),
            "mini_users": list(user_minis.values()),
            "unionids": expanded_unionids,
            "openids": expanded_openids,
            "subject_hashes": expanded_unionids | expanded_openids,
            "album_openids": album_openids,
            "album_subjects": album_subjects,
            "accounts": accounts,
            "renamed": user.uid in renamed,
        }

    all_hashes: set[str] = set()
    for context in contexts.values():
        all_hashes |= context["subject_hashes"]
    unlock_counts = _unlock_counts(db, all_hashes)
    ad_unlock_counts = _ad_unlock_counts(db, all_hashes)

    items: list[dict[str, Any]] = []
    for user in users:
        context = contexts[user.id]
        cards = _identity_cards(context)
        channels = _channels_of(context)
        last_seen = _max_time(
            [user.last_seen_at]
            + [row.last_seen_at for row in context["subscribers"]]
            + [row.last_login_at for row in context["mini_users"]]
        )
        items.append(
            {
                "uid": user.uid,
                "display_name": _remark(user, context),
                "nickname": _unified_name(user, context),
                "channels": channels,
                "channel_labels": [_CHANNEL_LABEL[channel] for channel in channels],
                "subscribed": any(card["subscribed"] for card in cards),
                "first_seen_at": _iso(user.created_at),
                "last_seen_at": _iso(last_seen),
                "unlock_count": sum(unlock_counts.get(value, 0) for value in context["subject_hashes"]),
                "ad_unlock_count": sum(ad_unlock_counts.get(value, 0) for value in context["subject_hashes"]),
                "identities": cards,
            }
        )

    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_audience(db: Session, uid: str) -> dict[str, Any] | None:
    user, merged_from = identity.resolve_user(db, uid)
    if user is None:
        return None
    context = _context(db, user)
    cards = _identity_cards(context)
    channels = _channels_of(context)
    first_seen = _min_time(
        [row.first_seen_at for row in context["subscribers"]]
        + [row.created_at for row in context["mini_users"]]
    )
    last_seen = _max_time(
        [user.last_seen_at]
        + [row.last_seen_at for row in context["subscribers"]]
        + [row.last_login_at for row in context["mini_users"]]
    )
    return {
        "uid": user.uid,
        "merged_from": merged_from,
        "status": user.status,
        "display_name": _remark(user, context),
        "nickname": _unified_name(user, context),
        "channels": channels,
        "channel_labels": [_CHANNEL_LABEL[channel] for channel in channels],
        "unionid_merged": bool(context["unionids"]),
        "subscribed": any(card["subscribed"] for card in cards),
        "first_seen_at": _iso(first_seen),
        "last_seen_at": _iso(last_seen),
        "login_count": sum(card["login_count"] for card in cards),
        "unlock_count": _unlock_count(db, context),
        "ad_unlock_count": _ad_unlock_count(db, context),
        "binding": _binding_status(db, context),
        "identities": cards,
        "links": _link_cards(context),
    }


def _paged_items(statement: Any, db: Session, page: int, page_size: int) -> tuple[int, list[Any]]:
    total = int(db.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    rows = list(
        db.scalars(statement.offset((page - 1) * page_size).limit(page_size)).all()
    )
    return total, rows


def _message_records(db: Session, context: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
    pairs = [
        (int(row.account_id or 0), row.openid)
        for row in context["subscribers"]
        if row.channel == "official" and row.openid
    ]
    if not pairs:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}
    condition = or_(
        *[and_(WechatMessage.account_id == account_id, WechatMessage.openid == openid) for account_id, openid in pairs]
    )
    statement = (
        select(WechatMessage)
        .where(condition)
        .order_by(WechatMessage.created_at.desc(), WechatMessage.id.desc())
    )
    total, rows = _paged_items(statement, db, page, page_size)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": row.id,
                "time": _iso(row.created_at),
                "account_id": row.account_id,
                "direction": row.direction,
                "msg_type": row.msg_type,
                "event": row.event,
                "status": row.status,
                "content": (row.content or "")[:200],
            }
            for row in rows
        ],
    }


def _scan_event_hashes(context: dict[str, Any]) -> set[str]:
    """二维码事件的 openid_hash 是 sha256(app_id:openid)，与订阅者的 hmac 哈希口径不同。

    这里用订阅者保存的明文 openid 与公众号 app_id 还原事件哈希，避免用订阅者哈希
    直接匹配导致扫码记录永远为空。
    """
    hashes: set[str] = set()
    accounts: dict[int, WechatAccount] = context.get("accounts") or {}
    for row in context["subscribers"]:
        if row.channel != "official" or not row.openid:
            continue
        account = accounts.get(int(row.account_id or 0))
        app_id = (account.app_id or "").strip() if account else ""
        if not app_id:
            continue
        hashes.add(hashlib.sha256(f"{app_id}:{row.openid}".encode("utf-8")).hexdigest())
    return hashes


def _scan_records(db: Session, context: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
    openids = _scan_event_hashes(context)
    if not openids:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}
    condition = WechatQrcodeEvent.openid_hash.in_(openids)
    statement = (
        select(WechatQrcodeEvent, WechatQrcode)
        .outerjoin(WechatQrcode, WechatQrcode.id == WechatQrcodeEvent.qrcode_id)
        .where(condition)
        .order_by(WechatQrcodeEvent.created_at.desc(), WechatQrcodeEvent.id.desc())
    )
    total = int(
        db.scalar(select(func.count()).select_from(WechatQrcodeEvent).where(condition)) or 0
    )
    rows = db.execute(statement.offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": event.id,
                "time": _iso(event.created_at),
                "account_id": event.account_id,
                "event_type": event.event_type,
                "channel": qrcode.channel if qrcode else "",
                "qrcode_name": qrcode.name if qrcode else "",
                "openid_masked": event.openid_masked or mask_openid(event.openid_hash),
            }
            for event, qrcode in rows
        ],
    }


def _consent_records(db: Session, context: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
    subscriber_ids = [row.id for row in context["subscribers"]]
    if not subscriber_ids:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}
    statement = (
        select(WechatSubscribeConsent)
        .where(WechatSubscribeConsent.subscriber_id.in_(subscriber_ids))
        .order_by(WechatSubscribeConsent.updated_at.desc(), WechatSubscribeConsent.id.desc())
    )
    total, rows = _paged_items(statement, db, page, page_size)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": row.id,
                "time": _iso(row.updated_at),
                "channel": row.channel,
                "account_id": row.account_id,
                "template_id": row.template_id,
                "status": row.status,
                "page": row.page,
            }
            for row in rows
        ],
    }


def _unlock_records(db: Session, context: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
    subject_hashes: set[str] = context["subject_hashes"]
    if not subject_hashes:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}
    statement = (
        select(WechatMiniUnlock)
        .where(WechatMiniUnlock.subject_hash.in_(subject_hashes))
        .order_by(WechatMiniUnlock.created_at.desc(), WechatMiniUnlock.id.desc())
    )
    total, rows = _paged_items(statement, db, page, page_size)
    binding_ids = {row.binding_id for row in rows if row.binding_id}
    bindings = (
        {row.id: row for row in db.scalars(select(WechatAlbumBinding).where(WechatAlbumBinding.id.in_(binding_ids))).all()}
        if binding_ids
        else {}
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": row.id,
                "time": _iso(row.created_at),
                "day_key": row.day_key,
                "binding_id": row.binding_id,
                "link_id": row.link_id,
                "album_name": bindings[row.binding_id].album_name if row.binding_id in bindings else "",
                "ad_unit_id": row.ad_unit_id,
            }
            for row in rows
        ],
    }


def _bindcode_records(db: Session, context: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
    openids: set[str] = context["openids"]
    if not openids:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}
    statement = (
        select(WechatBindCode)
        .where(WechatBindCode.openid_hash.in_(openids))
        .order_by(WechatBindCode.created_at.desc(), WechatBindCode.id.desc())
    )
    total, rows = _paged_items(statement, db, page, page_size)
    now = shanghai_now()
    items = []
    for row in rows:
        if row.used_at is not None:
            status = "used"
        elif row.expires_at and row.expires_at < now:
            status = "expired"
        else:
            status = "pending"
        items.append(
            {
                "id": row.id,
                "time": _iso(row.created_at),
                "account_id": row.account_id,
                "service_account_id": row.service_account_id,
                "status": status,
                "unionid_bound": bool(row.unionid_hash),
                "expires_at": _iso(row.expires_at),
                "used_at": _iso(row.used_at),
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


_ALBUM_STATUS_RANK = {
    "issued": 1,
    "authorized": 2,
    "consumed": 3,
}


def _status_rank(status: str) -> int:
    return _ALBUM_STATUS_RANK.get(status or "", 0)


def _album_records(db: Session, context: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
    conditions: list[Any] = []
    if context["album_openids"]:
        conditions.append(WechatAlbumLink.openid_hash.in_(context["album_openids"]))
    if context["album_subjects"]:
        conditions.append(WechatAlbumLink.subject_hash.in_(context["album_subjects"]))
    if not conditions:
        return {
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
            "stb": {"available": True},
        }

    links = list(
        db.scalars(
            select(WechatAlbumLink)
            .where(or_(*conditions))
            .order_by(WechatAlbumLink.created_at.desc(), WechatAlbumLink.id.desc())
        ).all()
    )
    if not links:
        return {
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
            "stb": {"available": True},
        }

    binding_ids = {row.binding_id for row in links if row.binding_id}
    bindings = (
        {row.id: row for row in db.scalars(select(WechatAlbumBinding).where(WechatAlbumBinding.id.in_(binding_ids))).all()}
        if binding_ids
        else {}
    )

    grouped: dict[tuple[int, str], dict[str, Any]] = {}
    for row in links:
        key = (int(row.binding_id or 0), row.album_id or "")
        bucket = grouped.setdefault(
            key,
            {
                "binding_id": int(row.binding_id or 0),
                "album_id": row.album_id or "",
                "link_ids": [],
                "open_count": 0,
                "authorized_at": None,
                "first_open_at": None,
                "last_open_at": None,
                "status": "",
                "created_at": None,
            },
        )
        bucket["link_ids"].append(row.id)
        bucket["open_count"] += int(row.open_count or 0)
        for field in ("authorized_at", "first_open_at", "last_open_at", "created_at"):
            value = getattr(row, field)
            if value is None:
                continue
            current = bucket[field]
            if current is None:
                bucket[field] = value
            elif field in ("first_open_at", "created_at"):
                bucket[field] = min(current, value)
            else:
                bucket[field] = max(current, value)
        if row.status and _status_rank(row.status) >= _status_rank(bucket["status"]):
            bucket["status"] = row.status

    ordered = sorted(
        grouped.values(),
        key=lambda item: item["last_open_at"] or item["authorized_at"] or item["created_at"] or datetime.min,
        reverse=True,
    )
    total = len(ordered)
    page_rows = ordered[(page - 1) * page_size : (page - 1) * page_size + page_size]

    stb_status: dict[str, Any] = {"available": True}
    views: dict[int, dict[str, Any]] = {}
    album_totals: dict[str, dict[str, Any]] = {}
    if page_rows:
        link_ids = [link_id for row in page_rows for link_id in row["link_ids"]]
        album_ids = [row["album_id"] for row in page_rows if row["album_id"]]
        try:
            views = stb_client.album_views(link_ids)
            album_totals = stb_client.albums(album_ids)
        except stb_client.StbUnavailable as exc:
            views = {}
            album_totals = {}
            stb_status = {"available": False, "error": str(exc)}
        except Exception as exc:  # 兜底，STB 异常不能拖垮档案页
            views = {}
            album_totals = {}
            stb_status = {"available": False, "error": f"STB 查询失败: {exc.__class__.__name__}"}

    items: list[dict[str, Any]] = []
    for row in page_rows:
        binding = bindings.get(row["binding_id"])
        view_total = 0
        read_day_keys: set[str] = set()
        first_at = None
        last_at = None
        for link_id in row["link_ids"]:
            payload = views.get(link_id)
            if not payload:
                continue
            view_total += int(payload.get("count") or 0)
            # 同一相册的多条链接按自然日去重，避免同一天重复计数
            read_day_keys.update(payload.get("date_keys") or [])
            if payload.get("first_at"):
                first_at = payload["first_at"] if first_at is None else min(first_at, payload["first_at"])
            if payload.get("last_at"):
                last_at = payload["last_at"] if last_at is None else max(last_at, payload["last_at"])
        read_days = len(read_day_keys)
        album_total = album_totals.get(row["album_id"], {})
        available = bool(stb_status.get("available"))
        items.append(
            {
                "time": _iso(row["last_open_at"] or row["authorized_at"] or row["created_at"]),
                "binding_id": row["binding_id"],
                "album_id": row["album_id"],
                "album_name": binding.album_name if binding else "",
                "status": row["status"],
                "authorized_at": _iso(row["authorized_at"]),
                "first_open_at": _iso(row["first_open_at"]),
                "last_open_at": _iso(row["last_open_at"]),
                "open_count": int(row["open_count"]),
                "reads": read_days if available else None,
                "views": view_total if available else None,
                "album_view_count": album_total.get("view_count") if available else None,
                "album_follower_count": album_total.get("follower_count") if available else None,
                "album_image_count": album_total.get("image_count") if available else None,
                "stb_first_at": first_at,
                "stb_last_at": last_at,
                "link_ids": row["link_ids"],
            }
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "stb": stb_status,
    }


def get_records(
    db: Session,
    uid: str,
    record_type: str,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any] | None:
    if record_type not in RECORD_TYPES:
        raise ValueError(f"不支持的记录类型: {record_type}")
    user, _ = identity.resolve_user(db, uid)
    if user is None:
        return None
    context = _context(db, user)
    handlers = {
        "messages": _message_records,
        "scans": _scan_records,
        "consents": _consent_records,
        "unlocks": _unlock_records,
        "bindcodes": _bindcode_records,
        "albums": _album_records,
    }
    result = handlers[record_type](db, context, page, page_size)
    result.setdefault("uid", user.uid)
    result.setdefault("type", record_type)
    return result


def _uids_for_externals(db: Session, external_ids: Iterable[str]) -> dict[str, str]:
    wanted = {value for value in external_ids if value}
    if not wanted:
        return {}
    rows = db.execute(
        select(UnifiedUserLink.external_id, UnifiedUser.uid)
        .join(UnifiedUser, UnifiedUser.id == UnifiedUserLink.unified_id)
        .where(UnifiedUserLink.external_id.in_(list(wanted)))
    ).all()
    return {row[0]: row[1] for row in rows if row[0] in wanted}


def uids_for_official_openids(
    db: Session, pairs: Iterable[tuple[int, str]]
) -> dict[tuple[int, str], str]:
    """把公众号 (account_id, openid_hash) 批量映射到统一 uid，用于列表补档案入口。

    先按渠道身份键命中；未命中的再回退到 UnionID 链接，兼容只落了 unionid 链接的档案。
    全程两次批量查询，不逐条访问数据库。
    """
    wanted = {
        (int(account_id or 0), openid_hash)
        for account_id, openid_hash in pairs
        if openid_hash
    }
    if not wanted:
        return {}
    channel_externals = {
        identity.channel_external(identity.SOURCE_OFFICIAL, account_id, openid_hash): (
            account_id,
            openid_hash,
        )
        for account_id, openid_hash in wanted
    }
    channel_uids = _uids_for_externals(db, channel_externals)
    result = {channel_externals[external]: uid for external, uid in channel_uids.items()}

    missing = wanted - set(result)
    if not missing:
        return result
    account_ids = {account_id for account_id, _ in missing}
    openid_hashes = {openid_hash for _, openid_hash in missing}
    subscribers = db.execute(
        select(
            WechatSubscriber.account_id,
            WechatSubscriber.openid_hash,
            WechatSubscriber.unionid_hash,
        ).where(
            WechatSubscriber.account_id.in_(account_ids),
            WechatSubscriber.openid_hash.in_(openid_hashes),
        )
    ).all()
    union_externals: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for account_id, openid_hash, unionid_hash in subscribers:
        pair = (int(account_id or 0), openid_hash)
        if unionid_hash and pair in missing:
            union_externals[identity.unionid_external(unionid_hash)].append(pair)
    union_uids = _uids_for_externals(db, union_externals)
    for external, uid in union_uids.items():
        for pair in union_externals.get(external, []):
            result.setdefault(pair, uid)
    return result


def uids_for_scan_hashes(
    db: Session,
    *,
    account_id: int,
    app_id: str,
    hashes: Iterable[str],
) -> dict[str, str]:
    """把二维码事件的 sha256(app_id:openid) 批量映射到统一 uid。

    事件只存 sha256 哈希，订阅者存明文 openid 与 hmac 哈希；这里一次性还原事件哈希，
    再用渠道键与 UnionID 键批量匹配统一档案，避免逐条查询或回表。
    """
    wanted = {value for value in hashes if value}
    if not wanted or not app_id:
        return {}
    account_value = int(account_id or 0)
    subscribers = db.execute(
        select(
            WechatSubscriber.openid,
            WechatSubscriber.openid_hash,
            WechatSubscriber.unionid_hash,
        ).where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.account_id == account_value,
            WechatSubscriber.openid != "",
        )
    ).all()
    hash_externals: dict[str, list[str]] = {}
    all_externals: set[str] = set()
    for openid, openid_hash, unionid_hash in subscribers:
        scan_hash = hashlib.sha256(f"{app_id}:{openid}".encode("utf-8")).hexdigest()
        if scan_hash not in wanted:
            continue
        candidates = [identity.channel_external(identity.SOURCE_OFFICIAL, account_value, openid_hash)]
        if unionid_hash:
            candidates.append(identity.unionid_external(unionid_hash))
        hash_externals[scan_hash] = candidates
        all_externals.update(candidates)
    link_uids = _uids_for_externals(db, all_externals)
    result: dict[str, str] = {}
    for scan_hash, candidates in hash_externals.items():
        uid = next((link_uids[value] for value in candidates if link_uids.get(value)), "")
        if uid:
            result[scan_hash] = uid
    return result


def uids_for_mini_subjects(db: Session, subjects: Iterable[str]) -> dict[str, str]:
    """把小程序会话 subject（unionid_hash 或 mini_openid_hash）映射到统一 uid。"""
    wanted = {str(value or "").strip() for value in subjects}
    wanted.discard("")
    if not wanted:
        return {}
    external_subject: dict[str, str] = {}
    for subject in wanted:
        external_subject[identity.unionid_external(subject)] = subject
        external_subject[identity.channel_external(identity.SOURCE_MINI, 0, subject)] = subject
    link_uids = _uids_for_externals(db, external_subject.keys())
    result: dict[str, str] = {}
    for external, subject in external_subject.items():
        uid = link_uids.get(external)
        if uid:
            result[subject] = uid
    return result


def existing_uids(db: Session, uids: Iterable[str]) -> set[str]:
    """过滤出仍存在的统一 uid（含已合并但仍可解析的来源 uid）。"""
    wanted = {str(value or "").strip() for value in uids}
    wanted.discard("")
    if not wanted:
        return set()
    rows = db.scalars(select(UnifiedUser.uid).where(UnifiedUser.uid.in_(list(wanted)))).all()
    return set(rows)


def attach_uids_to_users(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """给 /wechat/users 当前页的每条来源补 uid；缺失链接时 best-effort 补齐后一次提交。"""
    items = payload.get("items") or []
    sources = [source for item in items for source in item.get("sources") or []]
    if not sources:
        return payload

    def external_id_of(source: dict[str, Any]) -> str:
        unionid_hash = source.get("unionid_hash") or ""
        if unionid_hash:
            return identity.unionid_external(unionid_hash)
        channel = source.get("channel") or "official"
        if channel == "mini":
            return identity.channel_external(identity.SOURCE_MINI, 0, source.get("openid_hash") or "")
        return identity.channel_external(
            identity.SOURCE_OFFICIAL,
            int(source.get("account_id") or 0),
            source.get("openid_hash") or "",
        )

    external_ids = {}
    for source in sources:
        external_ids[id(source)] = external_id_of(source)

    wanted = {value for value in external_ids.values() if value}
    link_map: dict[str, str] = {}
    if wanted:
        rows = db.execute(
            select(UnifiedUserLink.external_id, UnifiedUser.uid)
            .join(UnifiedUser, UnifiedUser.id == UnifiedUserLink.unified_id)
            .where(UnifiedUserLink.external_id.in_(wanted))
        ).all()
        link_map = {row[0]: row[1] for row in rows}

    missing = [
        source
        for source in sources
        if external_ids[id(source)] and external_ids[id(source)] not in link_map
    ]
    if missing:
        baseline = dict(link_map)
        created = False
        try:
            for source in missing:
                channel = source.get("channel") or "official"
                source_kind = identity.SOURCE_MINI if channel == "mini" else identity.SOURCE_OFFICIAL
                account_id = 0 if source_kind == identity.SOURCE_MINI else int(source.get("account_id") or 0)
                user, _link = identity.ensure_identity(
                    db,
                    source=source_kind,
                    account_id=account_id,
                    openid_hash=source.get("openid_hash") or "",
                    unionid_hash=source.get("unionid_hash") or "",
                    username=source.get("nickname") or "",
                    meta={"account_id": account_id, "openid_masked": source.get("openid_masked") or ""},
                    commit=False,
                )
                link_map[external_ids[id(source)]] = user.uid
                created = True
        except Exception:
            db.rollback()
            link_map = baseline
            created = False
        if created:
            db.commit()

    all_uids = sorted({value for value in link_map.values() if value})
    remark_map: dict[str, str] = {}
    if all_uids:
        renamed = _renamed_uids(db, all_uids)
        if renamed:
            rows = db.execute(
                select(UnifiedUser.uid, UnifiedUser.display_name).where(UnifiedUser.uid.in_(renamed))
            ).all()
            remark_map = {row[0]: row[1] for row in rows if row[1]}

    for item in items:
        item_sources = item.get("sources") or []
        uids = [link_map.get(external_ids[id(source)], "") for source in item_sources]
        for source, uid in zip(item_sources, uids):
            source["uid"] = uid
        uid = next((value for value in uids if value), "")
        item["uid"] = uid
        remark = remark_map.get(uid, "")
        item["remark"] = remark
        if remark:
            item["display_name"] = remark
    return payload
