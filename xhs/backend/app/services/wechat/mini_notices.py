from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now, to_shanghai_iso
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniNotice,
    WechatMiniNoticeRead,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatMiniUserGroupMember,
)

SCOPES = ("all", "group", "users", "album", "segment")
LEVELS = ("info", "success", "warning")
POPUP_POLICIES = ("once", "until_read", "always")
ACTION_TYPES = ("none", "album", "url", "inbox", "pickup", "privileges")


class NoticeError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _ensure_user(db: Session, user_id: int) -> WechatMiniUser:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        raise NoticeError("用户不存在", status_code=404)
    return user


def _now() -> datetime:
    return shanghai_now()


def _active_clause(now: datetime):
    return (
        WechatMiniNotice.enabled.is_(True),
        or_(WechatMiniNotice.start_at.is_(None), WechatMiniNotice.start_at <= now),
        or_(WechatMiniNotice.end_at.is_(None), WechatMiniNotice.end_at >= now),
    )


def _group_ids(db: Session, user_id: int) -> set[int]:
    now = _now()
    rows = db.scalars(
        select(WechatMiniUserGroupMember.group_id).where(
            WechatMiniUserGroupMember.user_id == user_id,
            or_(WechatMiniUserGroupMember.expires_at.is_(None), WechatMiniUserGroupMember.expires_at > now),
        )
    ).all()
    return {int(value) for value in rows if value is not None}


def _segment_keys(notice: WechatMiniNotice) -> list[str]:
    return [str(value) for value in (notice.target_group_ids or []) if isinstance(value, str) and value]


def _matches_audience(
    db: Session,
    notice: WechatMiniNotice,
    user_id: int,
    group_ids: set[int],
    binding_id: Optional[int] = None,
    segment_cache: Optional[dict[str, bool]] = None,
) -> bool:
    if notice.scope == "all":
        return True
    if notice.scope == "group":
        targets = {int(value) for value in (notice.target_group_ids or []) if value is not None}
        return bool(targets & group_ids)
    if notice.scope == "users":
        targets = {int(value) for value in (notice.target_user_ids or []) if value is not None}
        return user_id in targets
    if notice.scope == "segment":
        keys = _segment_keys(notice)
        if not keys:
            return False
        from backend.app.services.wechat import mini_segments

        if segment_cache is not None:
            missing = [key for key in keys if key not in segment_cache]
            if missing:
                segment_cache.update(mini_segments.user_segment_map(db, user_id, missing))
            return any(segment_cache.get(key) for key in keys)
        return mini_segments.user_matches_segments(db, user_id, keys)
    if notice.scope == "album":
        return binding_id is not None and notice.binding_id == binding_id
    return False


def _read_map(db: Session, user_id: int, notice_ids: list[int]) -> dict[int, WechatMiniNoticeRead]:
    if not notice_ids:
        return {}
    rows = db.scalars(
        select(WechatMiniNoticeRead).where(
            WechatMiniNoticeRead.user_id == user_id,
            WechatMiniNoticeRead.notice_id.in_(notice_ids),
        )
    ).all()
    return {row.notice_id: row for row in rows}


def _serialize(notice: WechatMiniNotice, read: Optional[WechatMiniNoticeRead] = None) -> dict[str, Any]:
    return {
        "id": notice.id,
        "title": notice.title,
        "body": notice.body,
        "level": notice.level,
        "scope": notice.scope,
        "binding_id": notice.binding_id,
        "show_inbox": bool(notice.show_inbox),
        "show_popup": bool(notice.show_popup),
        "show_banner": bool(notice.show_banner),
        "popup_policy": notice.popup_policy,
        "action_type": notice.action_type,
        "action_value": notice.action_value,
        "enabled": bool(notice.enabled),
        "start_at": to_shanghai_iso(notice.start_at),
        "end_at": to_shanghai_iso(notice.end_at),
        "created_at": to_shanghai_iso(notice.created_at),
        "read": bool(read and read.read_at),
        "dismissed": bool(read and read.dismissed_at),
    }


def _admin_serialize(notice: WechatMiniNotice, album_name: str = "", account_name: str = "") -> dict[str, Any]:
    payload = _serialize(notice)
    if notice.scope == "segment":
        from backend.app.services.wechat import mini_segments

        target_segments = _segment_keys(notice)
        target_segment_labels = [
            mini_segments.SEGMENT_LABELS.get(key, key) for key in target_segments
        ]
        target_group_ids: list[int] = []
    else:
        target_segments = []
        target_segment_labels = []
        target_group_ids = [int(value) for value in (notice.target_group_ids or []) if value is not None]
    payload.update(
        {
            "target_group_ids": target_group_ids,
            "target_segments": target_segments,
            "target_segment_labels": target_segment_labels,
            "target_user_ids": [int(value) for value in (notice.target_user_ids or []) if value is not None],
            "binding_id": notice.binding_id,
            "album_name": album_name,
            "account_name": account_name,
        }
    )
    return payload


def list_inbox(db: Session, user_id: int, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    _ensure_user(db, user_id)
    now = _now()
    rows = db.scalars(
        select(WechatMiniNotice).where(
            *_active_clause(now),
            WechatMiniNotice.show_inbox.is_(True),
            WechatMiniNotice.scope.in_(("all", "group", "users", "segment")),
        )
    ).all()
    groups = _group_ids(db, user_id)
    segment_cache: dict[str, bool] = {}
    visible = [
        row for row in rows if _matches_audience(db, row, user_id, groups, segment_cache=segment_cache)
    ]
    visible.sort(key=lambda item: (item.created_at or now, item.id), reverse=True)
    page = max(int(page or 1), 1)
    page_size = min(max(int(page_size or 20), 1), 100)
    start = (page - 1) * page_size
    page_rows = visible[start : start + page_size]
    reads = _read_map(db, user_id, [row.id for row in page_rows])
    return {
        "total": len(visible),
        "page": page,
        "page_size": page_size,
        "items": [_serialize(row, reads.get(row.id)) for row in page_rows],
    }


def unread_count(db: Session, user_id: int) -> dict[str, Any]:
    _ensure_user(db, user_id)
    now = _now()
    rows = db.scalars(
        select(WechatMiniNotice).where(
            *_active_clause(now),
            WechatMiniNotice.show_inbox.is_(True),
            WechatMiniNotice.scope.in_(("all", "group", "users", "segment")),
        )
    ).all()
    groups = _group_ids(db, user_id)
    segment_cache: dict[str, bool] = {}
    visible = [
        row for row in rows if _matches_audience(db, row, user_id, groups, segment_cache=segment_cache)
    ]
    reads = _read_map(db, user_id, [row.id for row in visible])
    unread = sum(1 for row in visible if not (reads.get(row.id) and reads[row.id].read_at))
    return {"unread": unread, "total": len(visible)}


def list_popup(db: Session, user_id: int, *, binding_id: Optional[int] = None) -> dict[str, Any]:
    _ensure_user(db, user_id)
    now = _now()
    rows = db.scalars(
        select(WechatMiniNotice).where(
            *_active_clause(now),
            WechatMiniNotice.show_popup.is_(True),
        )
    ).all()
    groups = _group_ids(db, user_id)
    segment_cache: dict[str, bool] = {}
    visible = [
        row
        for row in rows
        if _matches_audience(db, row, user_id, groups, binding_id, segment_cache=segment_cache)
    ]
    reads = _read_map(db, user_id, [row.id for row in visible])
    picked: list[WechatMiniNotice] = []
    for row in sorted(visible, key=lambda item: (item.created_at or now, item.id), reverse=True):
        read = reads.get(row.id)
        read_at = read.read_at if read else None
        dismissed_at = read.dismissed_at if read else None
        if row.popup_policy == "once" and (read_at or dismissed_at):
            continue
        if row.popup_policy == "until_read" and read_at:
            continue
        picked.append(row)
        if len(picked) >= 3:
            break
    return {"items": [_serialize(row, reads.get(row.id)) for row in picked]}


def list_album_banner(db: Session, binding_id: int) -> dict[str, Any]:
    now = _now()
    rows = db.scalars(
        select(WechatMiniNotice).where(
            *_active_clause(now),
            WechatMiniNotice.scope == "album",
            WechatMiniNotice.binding_id == binding_id,
            WechatMiniNotice.show_banner.is_(True),
        )
    ).all()
    rows = sorted(rows, key=lambda item: (item.created_at or now, item.id), reverse=True)
    return {"items": [_serialize(row) for row in rows]}


def _get_read(db: Session, notice_id: int, user_id: int) -> Optional[WechatMiniNoticeRead]:
    return db.scalar(
        select(WechatMiniNoticeRead).where(
            WechatMiniNoticeRead.notice_id == notice_id,
            WechatMiniNoticeRead.user_id == user_id,
        )
    )


def _ensure_read(db: Session, notice_id: int, user_id: int) -> WechatMiniNoticeRead:
    read = _get_read(db, notice_id, user_id)
    if read is None:
        read = WechatMiniNoticeRead(notice_id=notice_id, user_id=user_id)
        db.add(read)
        db.flush()
    return read


def mark_read(db: Session, user_id: int, notice_id: int) -> dict[str, Any]:
    _ensure_user(db, user_id)
    notice = db.get(WechatMiniNotice, notice_id)
    if notice is None:
        raise NoticeError("通知不存在", status_code=404)
    read = _ensure_read(db, notice_id, user_id)
    if read.read_at is None:
        read.read_at = _now()
    db.commit()
    return {"id": notice_id, "read": True}


def dismiss(db: Session, user_id: int, notice_id: int) -> dict[str, Any]:
    _ensure_user(db, user_id)
    notice = db.get(WechatMiniNotice, notice_id)
    if notice is None:
        raise NoticeError("通知不存在", status_code=404)
    read = _ensure_read(db, notice_id, user_id)
    if read.dismissed_at is None:
        read.dismissed_at = _now()
    db.commit()
    return {"id": notice_id, "dismissed": True}


def mark_all_read(db: Session, user_id: int) -> dict[str, Any]:
    _ensure_user(db, user_id)
    now = _now()
    rows = db.scalars(
        select(WechatMiniNotice).where(
            *_active_clause(now),
            WechatMiniNotice.show_inbox.is_(True),
            WechatMiniNotice.scope.in_(("all", "group", "users", "segment")),
        )
    ).all()
    groups = _group_ids(db, user_id)
    segment_cache: dict[str, bool] = {}
    visible = [
        row for row in rows if _matches_audience(db, row, user_id, groups, segment_cache=segment_cache)
    ]
    reads = _read_map(db, user_id, [row.id for row in visible])
    count = 0
    for notice in visible:
        read = reads.get(notice.id)
        if read is None:
            read = WechatMiniNoticeRead(notice_id=notice.id, user_id=user_id)
            db.add(read)
            db.flush()
        if read.read_at is None:
            read.read_at = now
            count += 1
    db.commit()
    return {"updated": count}


# ---------------- admin ----------------


def list_admin(db: Session, *, page: int = 1, page_size: int = 20, scope: str = "", keyword: str = "", enabled: Optional[bool] = None) -> dict[str, Any]:
    statement = select(WechatMiniNotice)
    if scope in SCOPES:
        statement = statement.where(WechatMiniNotice.scope == scope)
    if keyword:
        like = f"%{keyword.strip()}%"
        statement = statement.where(or_(WechatMiniNotice.title.like(like), WechatMiniNotice.body.like(like)))
    if enabled is not None:
        statement = statement.where(WechatMiniNotice.enabled.is_(enabled))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    page = max(int(page or 1), 1)
    page_size = min(max(int(page_size or 20), 1), 100)
    rows = db.scalars(
        statement.order_by(WechatMiniNotice.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    album_ids = {row.binding_id for row in rows if row.binding_id}
    albums = {}
    if album_ids:
        albums = {item.id: item for item in db.scalars(select(WechatAlbumBinding).where(WechatAlbumBinding.id.in_(album_ids))).all()}
    account_ids = {item.account_id for item in albums.values()}
    accounts = {}
    if account_ids:
        accounts = {item.id: item for item in db.scalars(select(WechatAccount).where(WechatAccount.id.in_(account_ids))).all()}
    items = []
    for row in rows:
        album = albums.get(row.binding_id) if row.binding_id else None
        account = accounts.get(album.account_id) if album else None
        items.append(_admin_serialize(row, album.album_name if album else "", account.name if account else ""))
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def _sanitize_ids(values: Optional[list]) -> list[int]:
    result: list[int] = []
    for value in values or []:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0 and number not in result:
            result.append(number)
    return result


def _validate_payload(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    scope = str(payload.get("scope") or "all")
    if scope not in SCOPES:
        raise NoticeError("通知范围不合法")
    level = str(payload.get("level") or "info")
    if level not in LEVELS:
        raise NoticeError("通知级别不合法")
    policy = str(payload.get("popup_policy") or "once")
    if policy not in POPUP_POLICIES:
        raise NoticeError("弹窗策略不合法")
    action_type = str(payload.get("action_type") or "none")
    if action_type not in ACTION_TYPES:
        raise NoticeError("跳转类型不合法")
    title = str(payload.get("title") or "").strip()
    body = str(payload.get("body") or "").strip()
    if not title:
        raise NoticeError("请填写通知标题")
    if not body:
        raise NoticeError("请填写通知内容")
    data: dict[str, Any] = {
        "title": title[:128],
        "body": body,
        "level": level,
        "scope": scope,
        "popup_policy": policy,
        "action_type": action_type,
        "action_value": str(payload.get("action_value") or "")[:512],
        "show_inbox": bool(payload.get("show_inbox", True)),
        "show_popup": bool(payload.get("show_popup", False)),
        "show_banner": bool(payload.get("show_banner", False)),
        "enabled": bool(payload.get("enabled", True)),
        "start_at": payload.get("start_at"),
        "end_at": payload.get("end_at"),
    }
    if data["start_at"] and data["end_at"] and data["start_at"] > data["end_at"]:
        raise NoticeError("结束时间需晚于开始时间")
    if scope == "group":
        group_ids = _sanitize_ids(payload.get("target_group_ids"))
        if not group_ids:
            raise NoticeError("请选择用户组")
        data["target_group_ids"] = group_ids
        data["target_user_ids"] = None
        data["binding_id"] = None
    elif scope == "users":
        user_ids = _sanitize_ids(payload.get("target_user_ids"))
        if not user_ids:
            raise NoticeError("请选择指定用户")
        data["target_user_ids"] = user_ids
        data["target_group_ids"] = None
        data["binding_id"] = None
    elif scope == "segment":
        raw_segments = payload.get("target_segments")
        if raw_segments is None:
            raw_segments = payload.get("target_group_ids")
        from backend.app.services.wechat import mini_segments

        segments: list[str] = []
        for value in raw_segments or []:
            key = str(value or "").strip()
            if key in mini_segments.SEGMENT_KEYS and key not in segments:
                segments.append(key)
        if not segments:
            raise NoticeError("请选择用户分群")
        data["target_group_ids"] = segments
        data["target_user_ids"] = None
        data["binding_id"] = None
    elif scope == "album":
        binding_id = payload.get("binding_id")
        try:
            binding_id = int(binding_id or 0)
        except (TypeError, ValueError):
            binding_id = 0
        binding = db.get(WechatAlbumBinding, binding_id) if binding_id else None
        if binding is None:
            raise NoticeError("请选择有效的相册")
        data["binding_id"] = binding.id
        data["target_group_ids"] = None
        data["target_user_ids"] = None
        data["show_inbox"] = False
        data["show_banner"] = bool(payload.get("show_banner", True))
    else:
        data["target_group_ids"] = None
        data["target_user_ids"] = None
        data["binding_id"] = None
        data["show_banner"] = False
    if not data["show_inbox"] and not data["show_popup"] and not data["show_banner"]:
        raise NoticeError("请至少选择一种送达位置")
    if action_type == "album" and not data["action_value"].strip():
        raise NoticeError("请选择跳转相册")
    if action_type == "url" and not data["action_value"].strip():
        raise NoticeError("请填写跳转链接")
    return data


def create_notice(db: Session, payload: dict[str, Any], *, created_by: Optional[int] = None) -> dict[str, Any]:
    data = _validate_payload(db, payload)
    notice = WechatMiniNotice(**data, created_by=created_by)
    db.add(notice)
    db.commit()
    db.refresh(notice)
    return _admin_serialize(notice)


def update_notice(db: Session, notice_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    notice = db.get(WechatMiniNotice, notice_id)
    if notice is None:
        raise NoticeError("通知不存在", status_code=404)
    data = _validate_payload(db, payload)
    for key, value in data.items():
        setattr(notice, key, value)
    db.commit()
    db.refresh(notice)
    return _admin_serialize(notice)


def delete_notice(db: Session, notice_id: int) -> dict[str, Any]:
    notice = db.get(WechatMiniNotice, notice_id)
    if notice is None:
        raise NoticeError("通知不存在", status_code=404)
    db.query(WechatMiniNoticeRead).filter(WechatMiniNoticeRead.notice_id == notice_id).delete()
    db.delete(notice)
    db.commit()
    return {"id": notice_id, "deleted": True}


def admin_targets(db: Session) -> dict[str, Any]:
    groups = db.execute(
        select(WechatMiniUserGroup, WechatAccount)
        .join(WechatAccount, WechatAccount.id == WechatMiniUserGroup.account_id, isouter=True)
        .order_by(WechatMiniUserGroup.id.desc())
    ).all()
    albums = db.execute(
        select(WechatAlbumBinding, WechatAccount)
        .join(WechatAccount, WechatAccount.id == WechatAlbumBinding.account_id, isouter=True)
        .where(WechatAlbumBinding.enabled.is_(True))
        .order_by(WechatAlbumBinding.id.desc())
    ).all()
    from backend.app.services.wechat import mini_segments

    return {
        "segments": mini_segments.counts(db),
        "groups": [
            {
                "id": group.id,
                "name": group.name,
                "account_id": group.account_id,
                "account_name": account.name if account else "",
            }
            for group, account in groups
        ],
        "albums": [
            {
                "id": binding.id,
                "album_id": binding.album_id,
                "album_name": binding.album_name,
                "account_id": binding.account_id,
                "account_name": account.name if account else "",
            }
            for binding, account in albums
        ],
    }
