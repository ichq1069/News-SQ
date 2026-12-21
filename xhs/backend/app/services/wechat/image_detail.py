from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import WechatMiniAlbumDetailOverride, WechatMiniImageDetailConfig

# 字段键 -> 标签；顺序即小程序详情面板展示顺序
FIELD_DEFS: list[tuple[str, str]] = [
    ("name", "图片名称"),
    ("image_id", "图片ID"),
    ("size", "图片大小"),
    ("uploaded_at", "上传时间"),
    ("dimensions", "图片尺寸"),
    ("source_platform", "来源社群"),
    ("source_url", "来源链接"),
    ("author_name", "用户名称"),
]
FIELD_LABELS = dict(FIELD_DEFS)
FIELD_KEYS = [key for key, _ in FIELD_DEFS]
COPY_DEFAULT_KEYS = {"name", "image_id", "source_url"}
MAX_UIDS = 200

PLATFORM_LABELS = {
    "xhs": "小红书",
    "xiaohongshu": "小红书",
    "weibo": "微博",
    "douyin": "抖音",
    "kuaishou": "快手",
    "bilibili": "B站",
    "wechat": "微信",
    "web_import": "网页导入",
    "upload": "本地上传",
    "parse": "采集导入",
    "telegram": "Telegram",
}

_CST = timezone(timedelta(hours=8))


def mini_account_id(db: Session, account_id: int = 0) -> int:
    """把绑定/后台传入的账号归一到启用的小程序账号，配置与统计共用同一份数据。"""
    from backend.app.models import WechatAccount

    account = db.get(WechatAccount, int(account_id)) if account_id else None
    if account is not None and getattr(account, "account_type", "") == "mini":
        return int(account.id)
    row = db.scalar(
        select(WechatAccount.id)
        .where(WechatAccount.account_type == "mini", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )
    return int(row or account_id or 0)


def account_scope(db: Session, account_id: int = 0) -> tuple[int, list[int]]:
    """返回小程序账号及其同属主账号集合，用于兼容历史按绑定账号写入的统计数据。"""
    from backend.app.models import WechatAccount

    key = mini_account_id(db, account_id)
    ids = {key} if key else set()
    owner_id = 0
    if key:
        mini = db.get(WechatAccount, key)
        owner_id = int(getattr(mini, "user_id", 0) or 0) if mini is not None else 0
    if owner_id:
        rows = db.scalars(
            select(WechatAccount.id).where(
                WechatAccount.user_id == owner_id,
                WechatAccount.account_type != "mini",
            )
        ).all()
        ids.update(int(row) for row in rows)
    return key, sorted(number for number in ids if number)


def default_fields() -> dict[str, dict[str, Any]]:
    return {
        key: {
            "enabled": True,
            "copyable": key in COPY_DEFAULT_KEYS,
            "groups": [],
            "uids": [],
        }
        for key in FIELD_KEYS
    }


def _as_bool(value: Any, fallback: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value or "").strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return fallback


def _clean_groups(raw: Any) -> list[int]:
    result: list[int] = []
    for value in raw or []:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0 and number not in result:
            result.append(number)
    return sorted(result)


def _clean_uids(raw: Any) -> list[str]:
    result: list[str] = []
    for value in raw or []:
        text = str(value or "").strip()
        if not text or len(text) > 32 or text in result:
            continue
        result.append(text)
        if len(result) >= MAX_UIDS:
            break
    return result


def _clean_field(raw: Any, base: dict[str, Any]) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    return {
        "enabled": _as_bool(data.get("enabled"), bool(base.get("enabled", True))),
        "copyable": _as_bool(data.get("copyable"), bool(base.get("copyable", False))),
        "groups": _clean_groups(data.get("groups")),
        "uids": _clean_uids(data.get("uids")),
    }


def clean_fields(raw: Any, base: Optional[dict[str, dict[str, Any]]] = None) -> dict[str, dict[str, Any]]:
    """把任意输入清洗成完整的字段配置，缺失字段用 base 补齐。"""
    base_fields = base or default_fields()
    data = raw if isinstance(raw, dict) else {}
    result: dict[str, dict[str, Any]] = {}
    for key in FIELD_KEYS:
        fallback = base_fields.get(key) or default_fields()[key]
        result[key] = _clean_field(data.get(key), fallback)
    return result


def _partial_fields(raw: Any) -> dict[str, dict[str, Any]]:
    """相册覆盖只保留显式传入的字段。"""
    data = raw if isinstance(raw, dict) else {}
    result: dict[str, dict[str, Any]] = {}
    for key in FIELD_KEYS:
        if key in data:
            result[key] = _clean_field(data.get(key), default_fields()[key])
    return result


def get_account_config(db: Session, account_id: int) -> dict[str, Any]:
    account_id = mini_account_id(db, account_id)
    row = db.scalar(
        select(WechatMiniImageDetailConfig).where(WechatMiniImageDetailConfig.account_id == account_id)
    )
    if row is None:
        return {"enabled": True, "fields": default_fields()}
    return {"enabled": bool(row.enabled), "fields": clean_fields(row.fields)}


def set_account_config(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    account_id = mini_account_id(db, account_id)
    enabled = _as_bool(payload.get("enabled"), True)
    fields = clean_fields(payload.get("fields"))
    row = db.scalar(
        select(WechatMiniImageDetailConfig).where(WechatMiniImageDetailConfig.account_id == account_id)
    )
    if row is None:
        row = WechatMiniImageDetailConfig(account_id=account_id, enabled=enabled, fields=fields)
        db.add(row)
    else:
        row.enabled = enabled
        row.fields = fields
    db.commit()
    db.refresh(row)
    return {"enabled": bool(row.enabled), "fields": clean_fields(row.fields)}


def get_album_override(db: Session, account_id: int, binding_id: int) -> dict[str, dict[str, Any]]:
    account_id = mini_account_id(db, account_id)
    row = db.scalar(
        select(WechatMiniAlbumDetailOverride).where(
            WechatMiniAlbumDetailOverride.account_id == account_id,
            WechatMiniAlbumDetailOverride.binding_id == binding_id,
        )
    )
    if row is None:
        return {}
    return _partial_fields(row.fields)


def set_album_override(
    db: Session, account_id: int, binding_id: int, fields: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    account_id = mini_account_id(db, account_id)
    partial = _partial_fields(fields)
    row = db.scalar(
        select(WechatMiniAlbumDetailOverride).where(
            WechatMiniAlbumDetailOverride.account_id == account_id,
            WechatMiniAlbumDetailOverride.binding_id == binding_id,
        )
    )
    if not partial:
        if row is not None:
            db.delete(row)
            db.commit()
        return {}
    if row is None:
        row = WechatMiniAlbumDetailOverride(
            account_id=account_id, binding_id=binding_id, fields=partial
        )
        db.add(row)
    else:
        row.fields = partial
    db.commit()
    db.refresh(row)
    return _partial_fields(row.fields)


def clear_album_override(db: Session, account_id: int, binding_id: int) -> None:
    account_id = mini_account_id(db, account_id)
    row = db.scalar(
        select(WechatMiniAlbumDetailOverride).where(
            WechatMiniAlbumDetailOverride.account_id == account_id,
            WechatMiniAlbumDetailOverride.binding_id == binding_id,
        )
    )
    if row is not None:
        db.delete(row)
        db.commit()


def effective_fields(
    db: Session, account_id: int, binding_id: int
) -> tuple[bool, dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """返回 (账号总开关, 合并后的字段配置, 相册覆盖的部分)。"""
    account = get_account_config(db, account_id)
    override = get_album_override(db, account_id, binding_id)
    fields = dict(account["fields"])
    for key, value in override.items():
        fields[key] = value
    return account["enabled"], fields, override


def _fmt_bytes(size: Any) -> str:
    try:
        value = float(size or 0)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    units = ["B", "KB", "MB", "GB"]
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    if index == 0:
        return f"{int(value)} {units[index]}"
    return f"{value:.1f} {units[index]}"


def _fmt_time(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        moment = value
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=_CST)
        return moment.astimezone(_CST).strftime("%Y-%m-%d %H:%M")
    text = str(value).strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text[:16].replace("T", " ")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_CST)
    return parsed.astimezone(_CST).strftime("%Y-%m-%d %H:%M")


def _platform_label(item: dict[str, Any]) -> str:
    code = str(item.get("platform") or item.get("source") or "").strip().lower()
    if not code:
        return ""
    return PLATFORM_LABELS.get(code, code)


def _field_value(key: str, item: dict[str, Any]) -> str:
    if key == "name":
        return str(item.get("name") or item.get("filename") or item.get("title") or "").strip()
    if key == "image_id":
        return str(item.get("id") or "").strip()
    if key == "size":
        preview = _fmt_bytes(item.get("size"))
        if preview:
            return f"预览 {preview}"
        return ""
    if key == "uploaded_at":
        return _fmt_time(item.get("created_at"))
    if key == "dimensions":
        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        if width > 0 and height > 0:
            return f"{width} × {height}"
        return ""
    if key == "source_platform":
        return _platform_label(item)
    if key == "source_url":
        return str(item.get("source_page_url") or item.get("origin_url") or "").strip()
    if key == "author_name":
        return str(item.get("author_name") or "").strip()
    return ""


def _visible(cfg: dict[str, Any], group_ids: set[int], uid_texts: set[str]) -> bool:
    if not cfg.get("enabled", True):
        return False
    groups = set(cfg.get("groups") or [])
    uids = set(cfg.get("uids") or [])
    if not groups and not uids:
        return True
    if groups and groups & group_ids:
        return True
    if uids and uids & uid_texts:
        return True
    return False


def build_detail(
    item: dict[str, Any],
    fields: dict[str, dict[str, Any]],
    *,
    group_ids: set[int],
    uid_texts: set[str],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key, label in FIELD_DEFS:
        cfg = fields.get(key) or {}
        if not _visible(cfg, group_ids, uid_texts):
            continue
        try:
            value = _field_value(key, item)
        except Exception:  # noqa: BLE001
            value = ""
        if not value:
            continue
        rows.append(
            {
                "key": key,
                "label": label,
                "value": value,
                "copyable": bool(cfg.get("copyable")) and key in COPY_DEFAULT_KEYS,
            }
        )
    return rows


def attach_detail_fields(
    db: Session,
    items: list[dict[str, Any]],
    *,
    account_id: int,
    binding_id: int,
    user_id: int,
    user_uid: str = "",
    group_ids: list[int] | None = None,
) -> bool:
    """给图片列表逐项附加按当前用户过滤后的详情字段，返回详情总开关。"""
    enabled, fields, _override = effective_fields(db, account_id, binding_id)
    if not enabled:
        for item in items:
            item["detail_fields"] = []
        return False
    uid_texts = {text for text in (str(user_id or ""), user_uid or "") if text}
    group_set = set(group_ids or [])
    for item in items:
        try:
            item["detail_fields"] = build_detail(
                item, fields, group_ids=group_set, uid_texts=uid_texts
            )
        except Exception:  # noqa: BLE001
            item["detail_fields"] = []
    return True


def group_snapshot(db: Session, user_id: int) -> tuple[list[int], str]:
    """返回当前生效的用户组 id 列表与小程序用户 uid 文本。"""
    from backend.app.services.wechat import mini_growth

    groups: list[int] = []
    if user_id:
        try:
            groups = [int(group.id) for group, _member in mini_growth.active_memberships(db, user_id)]
        except Exception:  # noqa: BLE001
            groups = []
    user_uid = ""
    if user_id:
        try:
            from backend.app.models import WechatMiniUser

            user = db.get(WechatMiniUser, user_id)
            user_uid = str(getattr(user, "uid", "") or "") if user else ""
        except Exception:  # noqa: BLE001
            user_uid = ""
    return groups, user_uid


def record_download(
    db: Session,
    *,
    account_id: int,
    binding_id: int,
    album_id: str,
    image_id: str,
    user_id: int,
    album_name: str = "",
    image_url: str = "",
    thumb: str = "",
    filename: str = "",
) -> dict[str, Any]:
    from backend.app.models import WechatMiniImageDownload

    groups, _uid = group_snapshot(db, user_id)
    row = WechatMiniImageDownload(
        account_id=mini_account_id(db, account_id),
        binding_id=int(binding_id or 0),
        album_id=str(album_id or "")[:64],
        album_name=str(album_name or "")[:128],
        image_id=str(image_id or "")[:64],
        image_url=str(image_url or "")[:1024],
        thumb=str(thumb or "")[:1024],
        filename=str(filename or "")[:255],
        uid=int(user_id or 0),
        group_ids=groups,
    )
    db.add(row)
    db.commit()
    # 首次下载后后台转存 Telegram 冷备，不阻塞下载响应；已转存过会直接跳过
    try:
        from backend.app.services import telegram_archive

        telegram_archive.schedule_archive_stb_download(
            album_id=str(album_id or ""),
            image_id=str(image_id or ""),
            image_url=str(image_url or ""),
            thumb=str(thumb or ""),
            filename=str(filename or ""),
        )
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "id": row.id}


def _parse_cst_day(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=_CST)
    except ValueError:
        return None


def download_stats(
    db: Session,
    account_id: int,
    *,
    binding_id: int = 0,
    days: int = 30,
    start: str = "",
    end: str = "",
) -> dict[str, Any]:
    from sqlalchemy import func, and_

    from backend.app.models import WechatMiniImageDownload

    _key, scope_ids = account_scope(db, account_id)
    if not scope_ids:
        scope_ids = [int(account_id or 0)]
    since = datetime.now(_CST) - timedelta(days=max(1, min(365, int(days or 30))))
    start_dt = _parse_cst_day(start)
    end_dt = _parse_cst_day(end)
    lower = start_dt if start_dt is not None else since
    filters = [
        WechatMiniImageDownload.account_id.in_(scope_ids),
        WechatMiniImageDownload.created_at >= lower.replace(tzinfo=None),
    ]
    if end_dt is not None:
        upper = end_dt + timedelta(days=1)
        filters.append(WechatMiniImageDownload.created_at < upper.replace(tzinfo=None))
    if binding_id:
        filters.append(WechatMiniImageDownload.binding_id == int(binding_id))

    total = db.scalar(
        select(func.count(WechatMiniImageDownload.id)).where(and_(*filters))
    ) or 0

    by_image_rows = db.execute(
        select(
            WechatMiniImageDownload.image_id,
            func.count(WechatMiniImageDownload.id).label("count"),
        )
        .where(and_(*filters))
        .group_by(WechatMiniImageDownload.image_id)
        .order_by(func.count(WechatMiniImageDownload.id).desc())
        .limit(20)
    ).all()
    by_image = [{"image_id": row[0], "count": int(row[1])} for row in by_image_rows]
    image_total = db.scalar(
        select(func.count(func.distinct(WechatMiniImageDownload.image_id))).where(and_(*filters))
    ) or 0

    group_counts: dict[int, int] = {}
    rows = db.execute(
        select(WechatMiniImageDownload.group_ids).where(and_(*filters))
    ).scalars()
    for groups in rows:
        if not groups:
            group_counts[0] = group_counts.get(0, 0) + 1
            continue
        for gid in groups:
            try:
                number = int(gid)
            except (TypeError, ValueError):
                continue
            group_counts[number] = group_counts.get(number, 0) + 1

    names: dict[int, str] = {}
    if group_counts:
        try:
            from backend.app.models import WechatMiniUserGroup

            for group in db.scalars(
                select(WechatMiniUserGroup).where(
                    WechatMiniUserGroup.id.in_(list(group_counts.keys()))
                )
            ).all():
                names[int(group.id)] = group.name
        except Exception:  # noqa: BLE001
            names = {}
    by_group = [
        {"group_id": gid, "name": names.get(gid, "未分组" if gid == 0 else f"#{gid}"), "count": count}
        for gid, count in sorted(group_counts.items(), key=lambda kv: kv[1], reverse=True)
    ]

    user_total = db.scalar(
        select(func.count(func.distinct(WechatMiniImageDownload.uid))).where(and_(*filters))
    ) or 0

    by_day_rows = db.execute(
        select(
            func.date(WechatMiniImageDownload.created_at).label("day"),
            func.count(WechatMiniImageDownload.id).label("count"),
        )
        .where(and_(*filters))
        .group_by(func.date(WechatMiniImageDownload.created_at))
        .order_by(func.date(WechatMiniImageDownload.created_at).desc())
        .limit(60)
    ).all()
    by_day = [{"day": str(row[0]), "count": int(row[1])} for row in by_day_rows]

    record_rows = db.execute(
        select(WechatMiniImageDownload)
        .where(and_(*filters))
        .order_by(WechatMiniImageDownload.id.desc())
        .limit(100)
    ).scalars().all()
    uid_map: dict[int, str] = {}
    nickname_map: dict[int, str] = {}
    record_uids = {int(row.uid or 0) for row in record_rows if row.uid}
    if record_uids:
        try:
            from backend.app.models import WechatMiniUser

            for mini_user in db.scalars(
                select(WechatMiniUser).where(WechatMiniUser.id.in_(list(record_uids)))
            ).all():
                uid_map[int(mini_user.id)] = str(getattr(mini_user, "uid", "") or "")
                nickname_map[int(mini_user.id)] = str(getattr(mini_user, "nickname", "") or "")
        except Exception:  # noqa: BLE001
            uid_map = {}
            nickname_map = {}

    now_cst = datetime.now(_CST)
    trend_start = lower.date()
    trend_end = end_dt.date() if end_dt is not None else now_cst.date()
    if trend_end < trend_start:
        trend_start, trend_end = trend_end, trend_start
    if (trend_end - trend_start).days > 366:
        trend_start = trend_end - timedelta(days=366)
    day_counts: dict[str, int] = {}
    for day_row in db.execute(
        select(
            func.date(WechatMiniImageDownload.created_at).label("day"),
            func.count(WechatMiniImageDownload.id).label("count"),
        )
        .where(and_(*filters))
        .group_by(func.date(WechatMiniImageDownload.created_at))
    ).all():
        day_counts[str(day_row[0])[:10]] = int(day_row[1] or 0)
    trend: list[dict[str, Any]] = []
    cursor_day = trend_start
    while cursor_day <= trend_end:
        day_key = cursor_day.isoformat()
        trend.append({"day": day_key, "count": day_counts.get(day_key, 0)})
        cursor_day += timedelta(days=1)
    binding_ids = {int(row.binding_id or 0) for row in record_rows if row.binding_id}
    binding_names: dict[int, str] = {}
    if binding_ids:
        try:
            from backend.app.models import WechatAlbumBinding

            for binding in db.scalars(
                select(WechatAlbumBinding).where(WechatAlbumBinding.id.in_(list(binding_ids)))
            ).all():
                binding_names[int(binding.id)] = str(binding.album_name or "")
        except Exception:  # noqa: BLE001
            binding_names = {}

    records = [
        {
            "id": int(row.id),
            "binding_id": int(row.binding_id or 0),
            "album_id": str(row.album_id or ""),
            "album_name": str(row.album_name or "") or binding_names.get(int(row.binding_id or 0), ""),
            "image_id": str(row.image_id or ""),
            "image_url": str(row.image_url or ""),
            "thumb": str(row.thumb or ""),
            "is_thumb": (not str(row.thumb or "")) or str(row.image_url or "") == str(row.thumb or ""),
            "storage": ("R2" if "wo58.cn" in str(row.image_url or "") else ""),
            "filename": str(row.filename or ""),
            "uid": int(row.uid or 0),
            "user_uid": uid_map.get(int(row.uid or 0), ""),
            "user_nickname": nickname_map.get(int(row.uid or 0), ""),
            "groups": [
                names.get(int(gid), f"#{gid}")
                for gid in (row.group_ids or [])
                if str(gid).strip()
            ],
            "created_at": _fmt_time(row.created_at),
        }
        for row in record_rows
    ]

    return {
        "total": int(total),
        "user_total": int(user_total),
        "image_total": int(image_total),
        "by_image": by_image,
        "by_group": by_group,
        "by_day": by_day,
        "trend": trend,
        "records": records,
    }
