from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.models import (
    UnifiedUser,
    UnifiedUserAction,
    UnifiedUserLink,
    WechatMiniUser,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.services.unified.uid import generate_uid
from backend.app.services.wechat import album_links as link_service

SOURCE_OFFICIAL = "wechat_official"
SOURCE_MINI = "wechat_mini"
SOURCES = (SOURCE_OFFICIAL, SOURCE_MINI)
ACTIVE_STATUS = "active"
MERGED_STATUS = "merged"
ARCHIVED_STATUS = "archived"

_UID_RETRY = 20
_OPENID_PURPOSE = {SOURCE_OFFICIAL: "openid", SOURCE_MINI: "mini_openid"}
_MASK_RE = re.compile(r"^[0-9a-f]{64}$")


def _normalize_source(source: str) -> str:
    value = (source or "").strip()
    if value not in SOURCES:
        raise ValueError(f"不支持的观众来源: {source}")
    return value


def openid_hash_for(source: str, openid: str) -> str:
    source = _normalize_source(source)
    if not openid:
        return ""
    return link_service.hmac_hex(openid, _OPENID_PURPOSE[source])


def unionid_external(unionid_hash: str) -> str:
    return f"unionid:{unionid_hash}"


def channel_external(source: str, account_id: int, openid_hash: str) -> str:
    return f"{_normalize_source(source)}:{int(account_id or 0)}:{openid_hash}"


def mask_identity(value: str) -> str:
    if not value:
        return ""
    if _MASK_RE.match(value):
        return link_service.mask_openid(value)
    return f"{value[:6]}****{value[-4:]}" if len(value) > 10 else f"{value[:3]}***"


def _channel_key(source: str) -> str:
    return "mini" if source == SOURCE_MINI else "official"


def _merge_meta(existing: Optional[dict], **updates: Any) -> dict:
    meta = dict(existing or {})
    channels = set(meta.get("channels") or [])
    channels.update(updates.pop("channels", None) or [])
    if updates.get("channel"):
        channels.add(updates.pop("channel"))
    for key, value in updates.items():
        if value not in (None, ""):
            meta[key] = value
    if channels:
        meta["channels"] = sorted(channels)
    return meta


def _user_by_uid(db: Session, uid: str) -> Optional[UnifiedUser]:
    if not uid:
        return None
    return db.scalar(select(UnifiedUser).where(UnifiedUser.uid == uid))


def resolve_user(db: Session, uid: str) -> tuple[Optional[UnifiedUser], Optional[str]]:
    """按 uid 查档案；若已被合并，返回最终目标与来源 uid。"""
    user = _user_by_uid(db, uid)
    merged_from = None
    for _ in range(10):
        if user is None:
            return None, merged_from
        if user.status == MERGED_STATUS and user.merged_into_id:
            # 保留调用方最初查询的 uid，多级合并后也能说明来源。
            if merged_from is None:
                merged_from = user.uid
            user = db.get(UnifiedUser, user.merged_into_id)
            continue
        break
    return user, merged_from


def _active_user(db: Session, user: Optional[UnifiedUser]) -> Optional[UnifiedUser]:
    if user is None:
        return None
    return resolve_user(db, user.uid)[0]


def _create_user(db: Session, *, last_seen_at: Optional[datetime], source: str = "") -> UnifiedUser:
    for _ in range(_UID_RETRY):
        uid = generate_uid(source)
        if db.scalar(select(UnifiedUser.id).where(UnifiedUser.uid == uid)) is None:
            break
    else:
        raise RuntimeError("无法生成唯一的统一用户 ID")
    user = UnifiedUser(uid=uid, status=ACTIVE_STATUS, last_seen_at=last_seen_at)
    db.add(user)
    db.flush()
    return user


def _find_channel_link(db: Session, source: str, external_id: str) -> Optional[UnifiedUserLink]:
    return db.scalar(
        select(UnifiedUserLink).where(
            UnifiedUserLink.source == source,
            UnifiedUserLink.external_id == external_id,
        )
    )


def _find_union_link(db: Session, external_id: str) -> Optional[UnifiedUserLink]:
    # UnionID 链接跨渠道共用，按 external_id 查而不按 source 查，避免重复建档。
    return db.scalar(
        select(UnifiedUserLink)
        .where(UnifiedUserLink.external_id == external_id)
        .order_by(UnifiedUserLink.id)
    )


def _apply_link(
    db: Session,
    user: UnifiedUser,
    *,
    source: str,
    external_id: str,
    username: str = "",
    meta: Optional[dict] = None,
) -> UnifiedUserLink:
    link = _find_channel_link(db, source, external_id)
    if link is None:
        link = UnifiedUserLink(
            unified_id=user.id,
            source=source,
            external_id=external_id,
            username=(username or "")[:128],
            meta=meta or {},
        )
        db.add(link)
    else:
        if link.unified_id != user.id:
            link.unified_id = user.id
        if username:
            link.username = username[:128]
        if meta:
            link.meta = _merge_meta(link.meta, **meta)
    db.flush()
    return link


def _apply_union_link(
    db: Session,
    user: UnifiedUser,
    *,
    source: str,
    external_id: str,
    username: str = "",
    meta: Optional[dict] = None,
) -> UnifiedUserLink:
    link = _find_union_link(db, external_id)
    if link is None:
        link = UnifiedUserLink(
            unified_id=user.id,
            source=source,
            external_id=external_id,
            username=(username or "")[:128],
            meta=meta or {},
        )
        db.add(link)
    else:
        if link.unified_id != user.id:
            link.unified_id = user.id
        if username:
            link.username = username[:128]
        if meta:
            link.meta = _merge_meta(link.meta, **meta)
    db.flush()
    return link


def _touch_user(
    db: Session,
    user: UnifiedUser,
    *,
    username: str = "",
    last_seen_at: Optional[datetime] = None,
) -> None:
    if user.status == ARCHIVED_STATUS:
        user.status = ACTIVE_STATUS
    if not user.display_name and username:
        user.display_name = username[:128]
    if last_seen_at and (user.last_seen_at is None or last_seen_at > user.last_seen_at):
        user.last_seen_at = last_seen_at


def _audit(
    db: Session,
    *,
    action: str,
    source_uid: str = "",
    target_uid: str = "",
    actor_user_id: Optional[int] = None,
    payload: Optional[dict] = None,
) -> None:
    db.add(
        UnifiedUserAction(
            actor_user_id=actor_user_id,
            action=action,
            source_uid=source_uid,
            target_uid=target_uid,
            payload=payload or {},
        )
    )


def ensure_identity(
    db: Session,
    *,
    source: str,
    account_id: int = 0,
    openid_hash: str,
    unionid_hash: str = "",
    username: str = "",
    meta: Optional[dict] = None,
    last_seen_at: Optional[datetime] = None,
    commit: bool = True,
) -> tuple[UnifiedUser, UnifiedUserLink]:
    """解析并落库一条微信观众身份；有 UnionID 时自动合并同一微信用户的渠道身份。"""
    source = _normalize_source(source)
    if not openid_hash:
        raise ValueError("openid_hash 不能为空")
    if source == SOURCE_MINI:
        # 小程序只有一个 OpenID 空间，账号 ID 不参与身份键，避免同一用户因登录来源不同被拆档。
        account_id = 0
    channel_ext = channel_external(source, account_id, openid_hash)
    union_ext = unionid_external(unionid_hash) if unionid_hash else ""

    channel_link = _find_channel_link(db, source, channel_ext)
    union_link = _find_union_link(db, union_ext) if union_ext else None
    union_user = _active_user(db, db.get(UnifiedUser, union_link.unified_id)) if union_link else None
    channel_user = _active_user(db, db.get(UnifiedUser, channel_link.unified_id)) if channel_link else None

    if union_user is not None:
        user = union_user
    elif channel_user is not None:
        user = channel_user
    else:
        user = _create_user(db, last_seen_at=last_seen_at, source=source)

    if channel_user is not None and channel_user.id != user.id:
        merge_users(
            db,
            source_uid=channel_user.uid,
            target_uid=user.uid,
            commit=commit,
        )

    if union_ext:
        link = _apply_union_link(
            db,
            user,
            source=source,
            external_id=union_ext,
            username=username,
            meta=_merge_meta(
                meta,
                channel=_channel_key(source),
                unionid_masked=mask_identity(unionid_hash),
            ),
        )
        if channel_link is not None:
            _apply_link(
                db,
                user,
                source=source,
                external_id=channel_ext,
                username=username,
                meta=_merge_meta(
                    meta,
                    channel=_channel_key(source),
                    unionid_masked=mask_identity(unionid_hash),
                ),
            )
    else:
        link = _apply_link(
            db,
            user,
            source=source,
            external_id=channel_ext,
            username=username,
            meta=_merge_meta(meta, channel=_channel_key(source)),
        )

    _touch_user(db, user, username=username, last_seen_at=last_seen_at)
    if commit:
        db.commit()
        db.refresh(user)
        db.refresh(link)
    else:
        db.flush()
    return user, link


def ensure_subscriber_identity(
    db: Session,
    subscriber: WechatSubscriber,
    *,
    commit: bool = True,
) -> tuple[UnifiedUser, UnifiedUserLink]:
    source = SOURCE_MINI if subscriber.channel == "mini" else SOURCE_OFFICIAL
    account_id = 0 if source == SOURCE_MINI else int(subscriber.account_id or 0)
    return ensure_identity(
        db,
        source=source,
        account_id=account_id,
        openid_hash=subscriber.openid_hash,
        unionid_hash=subscriber.unionid_hash or "",
        username=subscriber.nickname or "",
        meta={"account_id": account_id, "openid_masked": mask_identity(subscriber.openid_hash)},
        last_seen_at=subscriber.last_seen_at,
        commit=commit,
    )


def ensure_mini_user_identity(
    db: Session,
    mini_user: WechatMiniUser,
    *,
    commit: bool = True,
) -> tuple[UnifiedUser, UnifiedUserLink]:
    return ensure_identity(
        db,
        source=SOURCE_MINI,
        account_id=0,
        openid_hash=mini_user.mini_openid_hash,
        unionid_hash=mini_user.unionid_hash or "",
        meta={
            "account_id": 0,
            "openid_masked": mask_identity(mini_user.mini_openid_hash),
            "login_count": int(mini_user.login_count or 0),
        },
        last_seen_at=mini_user.last_login_at or mini_user.created_at,
        commit=commit,
    )


def ensure_official_openid(
    db: Session,
    *,
    account_id: int,
    openid: str,
    unionid_hash: str = "",
    username: str = "",
    last_seen_at: Optional[datetime] = None,
    commit: bool = True,
) -> tuple[UnifiedUser, UnifiedUserLink]:
    openid_hash = openid_hash_for(SOURCE_OFFICIAL, openid)
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "official",
            WechatSubscriber.account_id == account_id,
            WechatSubscriber.openid_hash == openid_hash,
        )
    )
    if subscriber is not None:
        unionid_hash = unionid_hash or (subscriber.unionid_hash or "")
        username = username or (subscriber.nickname or "")
        last_seen_at = last_seen_at or subscriber.last_seen_at
    if not unionid_hash and account_id:
        binding = db.scalar(
            select(WechatUnionidBinding).where(
                WechatUnionidBinding.account_id == account_id,
                WechatUnionidBinding.openid_hash == openid_hash,
            )
        )
        if binding is not None:
            unionid_hash = binding.unionid_hash or ""
    return ensure_identity(
        db,
        source=SOURCE_OFFICIAL,
        account_id=account_id,
        openid_hash=openid_hash,
        unionid_hash=unionid_hash,
        username=username,
        meta={"account_id": int(account_id or 0), "openid_masked": mask_identity(openid_hash)},
        last_seen_at=last_seen_at,
        commit=commit,
    )


def ensure_mini_openid(
    db: Session,
    *,
    openid: str = "",
    openid_hash: str = "",
    unionid_hash: str = "",
    last_seen_at: Optional[datetime] = None,
    commit: bool = True,
) -> tuple[UnifiedUser, UnifiedUserLink]:
    if not openid_hash:
        openid_hash = openid_hash_for(SOURCE_MINI, openid)
    return ensure_identity(
        db,
        source=SOURCE_MINI,
        account_id=0,
        openid_hash=openid_hash,
        unionid_hash=unionid_hash,
        meta={"account_id": 0, "openid_masked": mask_identity(openid_hash)},
        last_seen_at=last_seen_at,
        commit=commit,
    )


def set_display_name(
    db: Session,
    *,
    uid: str,
    display_name: str,
    actor_user_id: Optional[int] = None,
) -> Optional[UnifiedUser]:
    user, _ = resolve_user(db, uid)
    if user is None:
        return None
    old_name = user.display_name
    user.display_name = (display_name or "").strip()[:128]
    _audit(
        db,
        action="rename",
        source_uid=user.uid,
        target_uid=user.uid,
        actor_user_id=actor_user_id,
        payload={"from": old_name, "to": user.display_name},
    )
    db.commit()
    db.refresh(user)
    return user


def merge_users(
    db: Session,
    *,
    source_uid: str,
    target_uid: str,
    actor_user_id: Optional[int] = None,
    commit: bool = True,
) -> Optional[UnifiedUser]:
    """把 source_uid 的链接与审计迁到 target_uid，source 标记 merged。"""
    source = _user_by_uid(db, source_uid)
    target = _user_by_uid(db, target_uid)
    if source is None or target is None:
        return None
    source = _active_user(db, source)
    target = _active_user(db, target)
    if source is None or target is None or source.id == target.id:
        return target
    # 目标若曾因解绑被归档，合并后重新拥有身份，需要恢复为活跃档案。
    if target.status != ACTIVE_STATUS:
        target.status = ACTIVE_STATUS

    links = list(db.scalars(select(UnifiedUserLink).where(UnifiedUserLink.unified_id == source.id)).all())
    for link in links:
        link.unified_id = target.id

    actions = list(
        db.scalars(
            select(UnifiedUserAction).where(
                or_(
                    UnifiedUserAction.source_uid == source.uid,
                    UnifiedUserAction.target_uid == source.uid,
                )
            )
        ).all()
    )
    for action in actions:
        payload = dict(action.payload or {})
        payload.setdefault("merged_from", source.uid)
        if action.source_uid == source.uid:
            action.source_uid = target.uid
        if action.target_uid == source.uid:
            action.target_uid = target.uid
        action.payload = payload

    source.status = MERGED_STATUS
    source.merged_into_id = target.id
    if source.last_seen_at and (
        target.last_seen_at is None or source.last_seen_at > target.last_seen_at
    ):
        target.last_seen_at = source.last_seen_at
    _audit(
        db,
        action="merge",
        source_uid=source.uid,
        target_uid=target.uid,
        actor_user_id=actor_user_id,
        payload={"links": len(links), "actions": len(actions)},
    )
    if commit:
        db.commit()
        db.refresh(target)
    else:
        db.flush()
    return target


def attach_link(
    db: Session,
    *,
    uid: str,
    external_id: str,
    actor_user_id: Optional[int] = None,
) -> Optional[UnifiedUserLink]:
    """把一条已存在的身份链接挂到目标 uid 下（管理员手动操作）。"""
    user, _ = resolve_user(db, uid)
    if user is None:
        return None
    link = db.scalar(select(UnifiedUserLink).where(UnifiedUserLink.external_id == external_id))
    if link is None:
        return None
    previous_uid = ""
    previous = db.get(UnifiedUser, link.unified_id)
    if previous is not None:
        previous_uid = previous.uid
    link.unified_id = user.id
    if user.status == ARCHIVED_STATUS:
        user.status = ACTIVE_STATUS
    db.flush()
    if previous is not None and previous.id != user.id:
        remaining = int(
            db.scalar(
                select(func.count())
                .select_from(UnifiedUserLink)
                .where(UnifiedUserLink.unified_id == previous.id)
            )
            or 0
        )
        if remaining == 0 and previous.status == ACTIVE_STATUS:
            previous.status = ARCHIVED_STATUS
    _audit(
        db,
        action="link",
        source_uid=previous_uid,
        target_uid=user.uid,
        actor_user_id=actor_user_id,
        payload={"link_id": link.id, "external_id": external_id, "source": link.source},
    )
    db.commit()
    db.refresh(link)
    return link


def unlink_identity(
    db: Session,
    *,
    link_id: int,
    actor_user_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    link = db.get(UnifiedUserLink, link_id)
    if link is None:
        return None
    unified_id = link.unified_id
    user = db.get(UnifiedUser, unified_id)
    uid = user.uid if user else ""
    payload = {
        "link_id": link.id,
        "source": link.source,
        "external_id": link.external_id,
        "username": link.username,
    }
    db.delete(link)
    db.flush()
    remaining = db.scalar(
        select(func.count()).select_from(UnifiedUserLink).where(UnifiedUserLink.unified_id == unified_id)
    ) or 0
    if remaining == 0 and user is not None and user.status == ACTIVE_STATUS:
        user.status = ARCHIVED_STATUS
    _audit(
        db,
        action="unlink",
        source_uid=uid,
        target_uid=uid,
        actor_user_id=actor_user_id,
        payload=payload,
    )
    db.commit()
    return {"uid": uid, "link_id": link_id, "remaining_links": int(remaining)}
