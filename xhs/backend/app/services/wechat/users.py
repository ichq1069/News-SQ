from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import (
    WechatAccount,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatSubscribeConsent,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.wechat.album_links import mask_openid


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _channel_label(channel: str) -> str:
    return "小程序" if channel == "mini" else "公众号"


def _group_key(source: dict[str, Any]) -> str:
    if source["unionid_hash"]:
        return f"unionid:{source['unionid_hash']}"
    return f"{source['channel']}:{source['account_id']}:{source['openid_hash']}"


def list_users(
    db: Session,
    *,
    keyword: str = "",
    channel: str = "",
    binding: str = "",
    page: int = 1,
    page_size: int = 20,
    sort: str = "last_seen",
    order: str = "desc",
) -> dict[str, Any]:
    accounts = {row.id: row for row in db.scalars(select(WechatAccount)).all()}
    subscribers = list(db.scalars(select(WechatSubscriber)).all())
    mini_users = list(db.scalars(select(WechatMiniUser)).all())

    mini_by_hash = {row.mini_openid_hash: row for row in mini_users}
    unionid_by_openid = {
        (row.account_id, row.openid_hash): row.unionid_hash
        for row in db.scalars(select(WechatUnionidBinding)).all()
        if row.openid_hash and row.unionid_hash
    }

    consents_by_subscriber: dict[int, list[WechatSubscribeConsent]] = defaultdict(list)
    for consent in db.scalars(select(WechatSubscribeConsent)).all():
        consents_by_subscriber[consent.subscriber_id].append(consent)

    unlock_counts: dict[str, int] = {}
    for subject_hash, count in db.execute(
        select(WechatMiniUnlock.subject_hash, func.count()).group_by(WechatMiniUnlock.subject_hash)
    ).all():
        unlock_counts[subject_hash] = int(count)

    sources: list[dict[str, Any]] = []
    seen_mini_hashes: set[str] = set()
    for row in subscribers:
        unionid_hash = row.unionid_hash or ""
        if not unionid_hash and row.channel == "official":
            unionid_hash = unionid_by_openid.get((row.account_id, row.openid_hash), "")
        mini_user = mini_by_hash.get(row.openid_hash) if row.channel == "mini" else None
        if row.channel == "mini":
            seen_mini_hashes.add(row.openid_hash)
        subject = unionid_hash or row.openid_hash
        account = accounts.get(row.account_id)
        consents = consents_by_subscriber.get(row.id, [])
        sources.append(
            {
                "subscriber_id": row.id,
                "channel": row.channel,
                "channel_label": _channel_label(row.channel),
                "account_id": row.account_id,
                "account_name": account.name if account else ("小程序" if row.channel == "mini" else ""),
                "openid_hash": row.openid_hash,
                "openid_masked": mask_openid(row.openid_hash),
                "unionid_hash": unionid_hash,
                "nickname": row.nickname or "",
                "avatar": row.avatar or "",
                "source": row.source or "",
                "subscribed": bool(row.subscribed),
                "consent_count": sum(1 for item in consents if item.status == "accept"),
                "consents": [
                    {
                        "template_id": item.template_id,
                        "status": item.status,
                        "updated_at": _iso(item.updated_at),
                    }
                    for item in sorted(consents, key=lambda entry: entry.id, reverse=True)
                ],
                "login_count": int(mini_user.login_count or 0) if mini_user else 0,
                "unlock_count": int(unlock_counts.get(subject, 0)) if row.channel == "mini" else 0,
                "first_seen_at": _iso(row.first_seen_at),
                "last_seen_at": _iso(row.last_seen_at),
            }
        )

    for mini_user in mini_users:
        if mini_user.mini_openid_hash in seen_mini_hashes:
            continue
        unionid_hash = mini_user.unionid_hash or ""
        subject = unionid_hash or mini_user.mini_openid_hash
        account = accounts.get(mini_user.account_id) if mini_user.account_id else None
        sources.append(
            {
                "subscriber_id": None,
                "channel": "mini",
                "channel_label": "小程序",
                "account_id": mini_user.account_id or 0,
                "account_name": account.name if account else "小程序",
                "openid_hash": mini_user.mini_openid_hash,
                "openid_masked": mask_openid(mini_user.mini_openid_hash),
                "unionid_hash": unionid_hash,
                "nickname": mini_user.nickname or "",
                "avatar": mini_user.avatar_url or "",
                "source": "mini_login",
                "subscribed": True,
                "consent_count": 0,
                "consents": [],
                "login_count": int(mini_user.login_count or 0),
                "unlock_count": int(unlock_counts.get(subject, 0)),
                "first_seen_at": _iso(mini_user.created_at),
                "last_seen_at": _iso(mini_user.last_login_at),
            }
        )

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for source in sources:
        groups[_group_key(source)].append(source)

    items: list[dict[str, Any]] = []
    for key, group in groups.items():
        group.sort(key=lambda item: item["last_seen_at"] or "", reverse=True)
        channels = sorted({item["channel"] for item in group})
        last_seen = max((item["last_seen_at"] or "" for item in group), default="")
        first_seen = min((item["first_seen_at"] or "" for item in group), default="")
        nickname = next((item["nickname"] for item in group if item["nickname"]), "")
        unionid_hash = next((item["unionid_hash"] for item in group if item["unionid_hash"]), "")
        items.append(
            {
                "key": key,
                "unionid_masked": mask_openid(unionid_hash) if unionid_hash else "",
                "shared": len(channels) > 1,
                "channels": channels,
                "channel_labels": [_channel_label(item) for item in channels],
                "display_name": nickname or group[0]["openid_masked"],
                "account_names": sorted({item["account_name"] for item in group if item["account_name"]}),
                "sources": group,
                "login_count": sum(item["login_count"] for item in group),
                "unlock_count": max((item["unlock_count"] for item in group), default=0),
                "consent_count": sum(item["consent_count"] for item in group),
                "first_seen_at": first_seen or None,
                "last_seen_at": last_seen or None,
            }
        )

    summary = {
        "total": len(items),
        "mini": sum(1 for item in items if "mini" in item["channels"]),
        "official": sum(1 for item in items if "official" in item["channels"]),
        "shared": sum(1 for item in items if item["shared"]),
    }

    needle = keyword.strip().lower()
    filtered: list[dict[str, Any]] = []
    for item in items:
        if channel in ("mini", "official") and channel not in item["channels"]:
            continue
        if binding == "shared" and not item["shared"]:
            continue
        if binding == "single" and item["shared"]:
            continue
        if needle:
            haystack = " ".join(
                [
                    item["display_name"],
                    item["unionid_masked"],
                    *item["account_names"],
                    *(source["openid_masked"] for source in item["sources"]),
                    *(source["nickname"] for source in item["sources"]),
                ]
            ).lower()
            if needle not in haystack:
                continue
        filtered.append(item)

    sort_key = "first_seen_at" if sort == "first_seen" else "last_seen_at"
    reverse = order != "asc"
    filtered.sort(key=lambda item: item.get(sort_key) or "", reverse=reverse)
    total = len(filtered)
    start = max(0, (page - 1) * page_size)
    return {
        "summary": summary,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": filtered[start : start + page_size],
    }
