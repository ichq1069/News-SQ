from __future__ import annotations

import calendar as _calendar
import hashlib
import hmac
import json
import secrets
import time as _time
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.time import shanghai_day_start, shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniCheckin,
    WechatMiniGroupCode,
    WechatMiniGrowthConfig,
    WechatMiniInvite,
    WechatMiniPointAccount,
    WechatMiniPointLog,
    WechatMiniTaskProgress,
    WechatMiniAlbumStay,
    WechatMiniUnlock,
    WechatMiniUnlockBonus,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatMiniUserGroupMember,
    WechatQrcode,
    WechatQrcodeEvent,
    WechatSubscriber,
)

CHECKIN_POINTS = 1
PRIVILEGE_DEFAULTS = {
    "skip_ad": False,
    "daily_extra": 0,
    "point_multiplier": 1.0,
    "badge": "",
}
PRIVILEGE_DAILY_LIMIT = 3
UNLOCK_VALIDITY_DAY = "day"
UNLOCK_VALIDITY_PERMANENT = "permanent"
UNLOCK_VALIDITY_OPTIONS = {
    UNLOCK_VALIDITY_PERMANENT: "永久有效",
    UNLOCK_VALIDITY_DAY: "仅限当日",
}
UNLOCK_BONUS_PERMANENT_KEY = "permanent"


def normalize_unlock_validity(value: Any, default: str = UNLOCK_VALIDITY_PERMANENT) -> str:
    text = str(value or "").strip().lower()
    if text in ("day", "today", "daily", "same_day"):
        return UNLOCK_VALIDITY_DAY
    if text in ("permanent", "forever", "forever_effective"):
        return UNLOCK_VALIDITY_PERMANENT
    return default if default in UNLOCK_VALIDITY_OPTIONS else UNLOCK_VALIDITY_PERMANENT


DURATION_DAYS = {
    "hour": 1 / 24,
    "day": 1,
    "week": 7,
    "month": 30,
    "year": 365,
}
DURATION_LABELS = {
    "hour": "1 小时",
    "day": "1 天",
    "week": "1 周",
    "month": "1 个月",
    "year": "1 年",
    "permanent": "永久",
}
DEFAULT_GROWTH_CONFIG = {
    "checkin_points": 1,
    "streak_bonus": 1,
    "streak_bonus_max_days": 7,
    "upload_points": 2,
    "invite_points": 5,
    "browse_points": 5,
    "share_points": 3,
    "pickup_points": 5,
    "pickup_limit": 1,
    "ad_double": 1,
    "trial_group_id": 0,
    "browse_limit": 3,
    "share_limit": 1,
    "upload_limit": 1,
    "view_images_points": 1,
    "view_images_limit": 10,
    "album_seconds_points": 3,
    "album_seconds_target": 60,
    "app_duration_points": 5,
    "app_duration_target": 300,
    "makeup_days": 7,
}
STRING_GROWTH_CONFIG = ("ad_unit_id",)
ENTRY_SOURCE_TYPES = {
    "scene": "参数码/场景码",
    "launch": "微信启动场景",
    "any": "兜底",
}
DEFAULT_SPEND_ITEMS = [
    {"id": "extra_unlock", "name": "赠送解锁次数", "cost": 50, "unit": "次",
     "desc": "兑换后获得 1 次解锁次数，永久有效", "category": "unlock",
     "group_id": 0, "days": 0, "enabled": True, "unlock_validity": "permanent"},
    {"id": "makeup_card", "name": "补签卡", "cost": 80, "unit": "张",
     "desc": "补签最近漏签的一天，签到记录与连签同步恢复", "category": "checkin",
     "group_id": 0, "days": 0, "enabled": True},
    {"id": "mockup_hd", "name": "样机高清导出", "cost": 20, "unit": "次",
     "desc": "兑换后可导出无水印高清样机图", "category": "mockup",
     "group_id": 0, "days": 0, "enabled": True},
    {"id": "group_trial_7d", "name": "用户组体验 7 天", "cost": 200, "unit": "天",
     "desc": "体验指定用户组 7 天", "category": "group",
     "group_id": 0, "days": 7, "enabled": True},
]
SPEND_ITEM_IDS = {item["id"] for item in DEFAULT_SPEND_ITEMS}
SPEND_CATEGORIES = {"unlock", "checkin", "mockup", "group"}
SPEND_CATEGORY_UNITS = {"unlock": "次", "checkin": "张", "mockup": "次", "group": "天"}
LEGACY_SPEND_CATEGORY = {
    "extra_unlock": "unlock",
    "makeup_card": "checkin",
    "mockup_hd": "mockup",
    "group_trial_7d": "group",
}
DEFAULT_SPEND_BY_ID = {item["id"]: item for item in DEFAULT_SPEND_ITEMS}


def normalize_spend_items(raw: Any, default_group_id: int = 0) -> list[dict[str, Any]]:
    """后台可新增、编辑、下架商品；商品能力由 category 绑定到固定兑换逻辑。"""
    source = raw if isinstance(raw, list) else [dict(item) for item in DEFAULT_SPEND_ITEMS]
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in source[:50]:
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id") or "").strip()[:32]
        category = str(item.get("category") or LEGACY_SPEND_CATEGORY.get(item_id) or "").strip().lower()
        if category not in SPEND_CATEGORIES:
            continue
        if not item_id or item_id in seen:
            item_id = "custom_" + secrets.token_hex(4)
        if item_id in seen:
            continue
        default = DEFAULT_SPEND_BY_ID.get(item_id, {})
        name = str(item.get("name") or default.get("name") or "积分兑换").strip()[:32]
        desc = str(item.get("desc") or default.get("desc") or "").strip()[:80]
        unlock_validity = UNLOCK_VALIDITY_PERMANENT
        if category == "unlock":
            unlock_validity = normalize_unlock_validity(item.get("unlock_validity"), UNLOCK_VALIDITY_PERMANENT)
            raw_desc = str(item.get("desc") or "").strip()
            standard_descs = (
                "兑换后今日解锁上限增加 1 次，立即生效",
                "兑换后获得 1 次解锁次数，永久有效",
                "兑换后获得 1 次解锁次数，仅限当日有效",
            )
            if not raw_desc or desc in standard_descs:
                desc = (
                    "兑换后获得 1 次解锁次数，永久有效"
                    if unlock_validity == UNLOCK_VALIDITY_PERMANENT
                    else "兑换后获得 1 次解锁次数，仅限当日有效"
                )
        try:
            cost = int(item.get("cost", default.get("cost", 0)))
        except (TypeError, ValueError):
            cost = int(default.get("cost", 0))
        unit = str(item.get("unit") or SPEND_CATEGORY_UNITS.get(category) or "次").strip()[:8]
        group_id = 0
        days = 0
        if category == "group":
            try:
                group_id = int(item.get("group_id") or default_group_id or 0)
            except (TypeError, ValueError):
                group_id = 0
            try:
                days = int(item.get("days") or default.get("days") or 7)
            except (TypeError, ValueError):
                days = 7
            days = max(1, min(days, 365))
            unit = "天"
        seen.add(item_id)
        result.append(
            {
                "id": item_id,
                "name": name or "积分兑换",
                "desc": desc,
                "cost": max(0, min(cost, 100000)),
                "unit": unit,
                "category": category,
                "group_id": group_id,
                "days": days,
                "unlock_validity": unlock_validity if category == "unlock" else "",
                "enabled": bool(item.get("enabled", True)),
            }
        )
    return result
# 每日任务定义：kind=checkin 由签到驱动；progress 由客户端上报；passive 由系统发奖
DAILY_TASKS = [
    {"id": "checkin", "kind": "checkin", "title": "每日签到",
     "desc": "每天打开小程序签一次，连签有加成", "limit": 1, "points_key": "checkin_points",
     "route": "/pages/tasks/tasks", "cta": "去签到", "icon": "📅"},
    {"id": "browse", "kind": "progress", "title": "逛逛相册",
     "desc": "浏览不同相册", "limit_key": "browse_limit", "points_key": "browse_points",
     "route": "/pages/albums/albums", "cta": "去浏览", "icon": "🖼"},
    {"id": "share", "kind": "progress", "title": "分享给好友",
     "desc": "把小程序分享给好友", "limit_key": "share_limit", "points_key": "share_points",
     "route": "", "cta": "去分享", "icon": "🔗"},
    {"id": "upload", "kind": "passive", "title": "上传素材",
     "desc": "素材通过审核后自动到账", "limit_key": "upload_limit", "points_key": "upload_points",
     "route": "/pages/upload/upload", "cta": "去上传", "icon": "⬆"},
    {"id": "pickup", "kind": "passive", "title": "在线取件",
     "desc": "完成在线取件后自动到账", "limit_key": "pickup_limit", "points_key": "pickup_points",
     "route": "/pages/pickup/pickup", "cta": "去取件", "icon": "📦"},
    {"id": "view_images", "kind": "progress", "title": "浏览图片",
     "desc": "浏览图片", "limit_key": "view_images_limit", "points_key": "view_images_points",
     "route": "/pages/albums/albums", "cta": "去看看", "icon": "👀"},
    {"id": "album_seconds", "kind": "progress", "title": "相册停留",
     "desc": "在相册内停留", "limit_key": "album_seconds_target", "points_key": "album_seconds_points",
     "route": "/pages/albums/albums", "cta": "去浏览", "icon": "⏱"},
    {"id": "app_duration", "kind": "progress", "title": "使用小程序",
     "desc": "使用小程序", "limit_key": "app_duration_target", "points_key": "app_duration_points",
     "route": "", "cta": "去使用", "icon": "📱"},
]
# 相册停留任务：当天首次进入相册（参与）立即记入的基数秒数
ALBUM_PARTICIPATE_SECONDS = 5
TASK_REASON_PREFIX = {
    "browse": "浏览相册奖励",
    "share": "分享好友奖励",
    "upload": "上传通过奖励",
    "pickup": "在线取件奖励",
}
CUSTOM_TASK_BEHAVIORS = {
    "manual": "手动领取",
    "checkin": "每日签到",
    "browse": "浏览相册",
    "share": "分享好友",
    "upload": "上传素材",
    "invite": "邀请好友",
    "view_images": "浏览图片",
    "album_seconds": "相册停留时长",
    "app_duration": "使用小程序时长",
    "ad": "观看激励视频",
    "unlock": "解锁相册",
    "pickup": "在线取件",
    "profile_complete": "完善资料",
}
CUSTOM_TASK_TARGETS = {
    "manual": 1,
    "checkin": 1,
    "browse": 3,
    "share": 1,
    "upload": 1,
    "invite": 1,
    "view_images": 10,
    "album_seconds": 60,
    "app_duration": 300,
    "ad": 1,
    "unlock": 1,
    "pickup": 1,
    "profile_complete": 1,
}
CUSTOM_TASK_ROUTES = {
    "checkin": "/pages/tasks/tasks",
    "browse": "/pages/albums/albums",
    "upload": "/pages/upload/upload",
    "pickup": "/pages/pickup/pickup",
}


def _scope_account(db: Session, account_id: int) -> Optional[int]:
    account = db.get(WechatAccount, account_id)
    if account is not None and account.account_type == "mini":
        return None
    return account_id
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


def _fail(message: str) -> None:
    raise ValueError(message)


def normalize_privileges(raw: Any) -> dict[str, Any]:
    """把后台传入的特权配置收敛成固定字段，避免脏数据进入展示层。"""
    data = raw if isinstance(raw, dict) else {}
    try:
        daily_extra = int(data.get("daily_extra") or 0)
    except (TypeError, ValueError):
        daily_extra = 0
    try:
        multiplier = float(data.get("point_multiplier") or 1)
    except (TypeError, ValueError):
        multiplier = 1.0
    return {
        "skip_ad": bool(data.get("skip_ad")),
        "daily_extra": max(0, min(daily_extra, PRIVILEGE_DAILY_LIMIT)),
        "point_multiplier": round(max(1.0, min(multiplier, 5.0)), 1),
        "badge": str(data.get("badge") or "").strip()[:16],
    }


def normalize_duration(value: Any) -> str:
    key = str(value or "").strip().lower()
    return key if key in DURATION_LABELS else "permanent"


def normalize_custom_tasks(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw[:50]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()[:32]
        if not title:
            continue
        task_id = str(item.get("id") or "").strip()[:32]
        if not task_id or task_id in seen:
            task_id = "custom_" + secrets.token_hex(4)
        if task_id in seen:
            continue
        try:
            points = int(item.get("points") or 0)
        except (TypeError, ValueError):
            points = 0
        behavior = str(item.get("behavior") or "manual").strip().lower()
        if behavior not in CUSTOM_TASK_BEHAVIORS:
            behavior = "manual"
        try:
            target = int(item.get("target") or CUSTOM_TASK_TARGETS.get(behavior, 1))
        except (TypeError, ValueError):
            target = CUSTOM_TASK_TARGETS.get(behavior, 1)
        target = max(1, min(target, 86400))
        group_ids: list[int] = []
        for value in item.get("group_ids") or []:
            try:
                group_id = int(value)
            except (TypeError, ValueError):
                continue
            if group_id > 0 and group_id not in group_ids:
                group_ids.append(group_id)
        seen.add(task_id)
        tasks.append(
            {
                "id": task_id,
                "title": title,
                "desc": str(item.get("desc") or "").strip()[:64],
                "icon": str(item.get("icon") or "🎯").strip()[:4] or "🎯",
                "points": max(0, min(points, 1000)),
                "behavior": behavior,
                "target": target,
                "group_ids": group_ids,
                "enabled": bool(item.get("enabled", True)),
            }
        )
    return tasks


def normalize_entry_group_rules(raw: Any) -> list[dict[str, Any]]:
    """进入来源 → 用户组绑定规则。source=scene 匹配参数码，launch 匹配微信启动场景，any 兜底。"""
    if not isinstance(raw, list):
        return []
    rules: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw[:50]:
        if not isinstance(item, dict):
            continue
        source = str(item.get("source") or "scene").strip().lower()
        if source not in ENTRY_SOURCE_TYPES:
            source = "scene"
        try:
            group_id = int(item.get("group_id") or 0)
        except (TypeError, ValueError):
            group_id = 0
        if group_id <= 0:
            continue
        rule_id = str(item.get("id") or "").strip()[:32]
        if not rule_id or rule_id in seen:
            rule_id = "entry_" + secrets.token_hex(4)
        if rule_id in seen:
            continue
        seen.add(rule_id)
        rules.append(
            {
                "id": rule_id,
                "name": str(item.get("name") or "").strip()[:32] or ENTRY_SOURCE_TYPES[source],
                "source": source,
                "match": str(item.get("match") or "").strip()[:120],
                "group_id": group_id,
                "enabled": bool(item.get("enabled", True)),
            }
        )
    return rules


def _entry_rule_matches(rule: dict[str, Any], scene: str, launch_scene: str) -> bool:
    source = str(rule.get("source") or "scene")
    match = str(rule.get("match") or "").strip()
    if source == "any":
        return True
    if source == "launch":
        if not launch_scene:
            return False
        if not match:
            return True
        candidates = {
            part.strip()
            for part in match.replace("，", ",").split(",")
            if part.strip()
        }
        return launch_scene in candidates
    if not scene:
        return False
    if not match:
        return True
    prefixes = [
        part.strip() for part in match.replace("，", ",").split(",") if part.strip()
    ]
    return any(scene == prefix or scene.startswith(prefix) for prefix in prefixes)


def apply_entry_group(
    db: Session,
    account_id: int,
    user_id: int,
    *,
    scene: str = "",
    launch_scene: str = "",
) -> bool:
    """按进入来源匹配规则并加入对应用户组；命中返回 True，未命中返回 False。"""
    if not account_id or not user_id:
        return False
    config = get_config(db, account_id)
    rules = config.get("entry_group_rules") or []
    clean_scene = str(scene or "").strip()
    if clean_scene.lower().startswith("qrscene_"):
        clean_scene = clean_scene[8:]
    clean_launch = str(launch_scene or "").strip()
    matched: Optional[dict[str, Any]] = None
    for rule in rules:
        if not rule.get("enabled", True):
            continue
        if _entry_rule_matches(rule, clean_scene, clean_launch):
            matched = rule
            break
    if matched is None:
        return False
    group = db.scalar(
        select(WechatMiniUserGroup).where(
            WechatMiniUserGroup.id == int(matched.get("group_id") or 0),
            WechatMiniUserGroup.account_id == account_id,
        )
    )
    if group is None:
        return False
    exists = db.scalar(
        select(WechatMiniUserGroupMember.id).where(
            WechatMiniUserGroupMember.group_id == group.id,
            WechatMiniUserGroupMember.user_id == user_id,
        )
    )
    if not exists:
        db.add(
            WechatMiniUserGroupMember(
                group_id=group.id,
                user_id=user_id,
                expires_at=duration_expires_at(group.default_duration),
            )
        )
    user = db.get(WechatMiniUser, user_id)
    if user is not None and not user.active_group_id:
        user.active_group_id = int(group.id)
    db.commit()
    return True


def duration_expires_at(duration: Any, base: Optional[Any] = None):
    key = normalize_duration(duration)
    if key == "permanent":
        return None
    start = base or shanghai_now()
    return start + timedelta(days=DURATION_DAYS[key])


def active_member_clause(now=None):
    moment = now or shanghai_now()
    return (WechatMiniUserGroupMember.expires_at.is_(None)) | (
        WechatMiniUserGroupMember.expires_at > moment
    )


def active_memberships(db: Session, user_id: int) -> list[tuple[WechatMiniUserGroup, WechatMiniUserGroupMember]]:
    if not user_id:
        return []
    user = db.get(WechatMiniUser, user_id)
    account_id = _mini_account_id(db, user.account_id if user else 0)
    return list(
        db.execute(
            select(WechatMiniUserGroup, WechatMiniUserGroupMember)
            .join(
                WechatMiniUserGroupMember,
                WechatMiniUserGroupMember.group_id == WechatMiniUserGroup.id,
            )
            .where(
                WechatMiniUserGroupMember.user_id == user_id,
                WechatMiniUserGroup.account_id == account_id,
                active_member_clause(),
            )
            .order_by(WechatMiniUserGroup.id)
        ).all()
    )


def active_group(db: Session, user_id: int) -> Optional[tuple[WechatMiniUserGroup, WechatMiniUserGroupMember]]:
    """用户组互斥：只返回当前生效的一个组，未切换时取最早加入的生效组。"""
    memberships = active_memberships(db, user_id)
    if not memberships:
        return None
    user = db.get(WechatMiniUser, user_id)
    target = int(user.active_group_id) if user and user.active_group_id else 0
    for group, member in memberships:
        if group.id == target:
            return group, member
    return memberships[0]


def user_privileges(db: Session, user_id: int) -> dict[str, Any]:
    """合并用户当前生效用户组的特权；多个组互斥，只取当前选择的一个。"""
    merged = dict(PRIVILEGE_DEFAULTS)
    badges: list[str] = []
    groups: list[dict[str, Any]] = []
    current = active_group(db, user_id)
    user = db.get(WechatMiniUser, user_id)
    active_id = current[0].id if current else 0
    for group, member in active_memberships(db, user_id):
        privileges = normalize_privileges(group.privileges)
        groups.append(
            {
                "id": group.id,
                "name": group.name,
                "badge": privileges["badge"],
                "active": group.id == active_id,
                "skip_ad": privileges["skip_ad"],
                "daily_extra": privileges["daily_extra"],
                "point_multiplier": privileges["point_multiplier"],
                "expires_at": member.expires_at.strftime("%Y-%m-%d %H:%M")
                if member.expires_at
                else "",
                "permanent": member.expires_at is None,
            }
        )
    if current is not None:
        group, _member = current
        privileges = normalize_privileges(group.privileges)
        merged["skip_ad"] = privileges["skip_ad"]
        merged["daily_extra"] = privileges["daily_extra"]
        merged["point_multiplier"] = privileges["point_multiplier"]
        if privileges["badge"]:
            badges.append(privileges["badge"])
    merged["badge"] = badges[0] if badges else ""
    merged["badges"] = badges
    merged["groups"] = groups
    merged["active_group_id"] = active_id
    return merged


def grant_trial_group(db: Session, user_id: int, group_id: int, days: int = 7) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    group = db.scalar(
        select(WechatMiniUserGroup).where(
            WechatMiniUserGroup.id == int(group_id),
            WechatMiniUserGroup.account_id == _mini_account_id(db, user.account_id or 0),
        )
    )
    if group is None:
        _fail("体验用户组不存在或已下线")
    now = shanghai_now()
    row = db.scalar(
        select(WechatMiniUserGroupMember).where(
            WechatMiniUserGroupMember.user_id == user_id,
            WechatMiniUserGroupMember.group_id == group.id,
        )
    )
    base = now
    if row is not None and row.expires_at is not None and row.expires_at > now:
        base = row.expires_at
    expires_at = base + timedelta(days=max(1, int(days or 7)))
    if row is None:
        db.add(
            WechatMiniUserGroupMember(
                group_id=group.id,
                user_id=user_id,
                expires_at=expires_at,
            )
        )
    elif row.expires_at is None:
        expires_at = None
    else:
        row.expires_at = expires_at
    user.active_group_id = group.id
    db.flush()
    return {"group_id": group.id, "group_name": group.name, "expires_at": expires_at}


def switch_user_group(db: Session, user_id: int, group_id: int) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    row = db.scalar(
        select(WechatMiniUserGroupMember).where(
            WechatMiniUserGroupMember.user_id == user_id,
            WechatMiniUserGroupMember.group_id == group_id,
            active_member_clause(),
        )
    )
    if row is None:
        _fail("你不在该用户组中或已过期")
    user.active_group_id = int(group_id)
    db.commit()
    return user_privileges(db, user_id)


def privilege_unlock_limit(db: Session, user_id: int) -> int:
    if not user_id:
        return 0
    merged = user_privileges(db, user_id)
    if not merged["skip_ad"]:
        return 0
    return -1


def _today_key() -> str:
    return shanghai_now().strftime("%Y-%m-%d")


def _unlock_bonus_row(db: Session, user_id: int, day_key: str) -> Optional[WechatMiniUnlockBonus]:
    if not user_id:
        return None
    return db.scalar(
        select(WechatMiniUnlockBonus).where(
            WechatMiniUnlockBonus.user_id == user_id,
            WechatMiniUnlockBonus.day_key == day_key,
        )
    )


def unlock_bonus_today(db: Session, user_id: int) -> int:
    row = _unlock_bonus_row(db, user_id, _today_key())
    return max(0, int(row.count or 0)) if row is not None else 0


def unlock_bonus_permanent(db: Session, user_id: int) -> int:
    row = _unlock_bonus_row(db, user_id, UNLOCK_BONUS_PERMANENT_KEY)
    return max(0, int(row.count or 0)) if row is not None else 0


def unlock_bonus_balance(db: Session, user_id: int) -> dict[str, int]:
    day = unlock_bonus_today(db, user_id)
    permanent = unlock_bonus_permanent(db, user_id)
    return {"day": day, "permanent": permanent, "total": day + permanent}


def unlock_bonus_total(db: Session, user_id: int) -> int:
    return int(unlock_bonus_balance(db, user_id)["total"])


def grant_unlock_bonus(
    db: Session,
    user_id: int,
    count: int,
    *,
    validity: str = UNLOCK_VALIDITY_PERMANENT,
) -> int:
    amount = max(1, int(count or 1))
    mode = normalize_unlock_validity(validity, UNLOCK_VALIDITY_PERMANENT)
    day_key = _today_key() if mode == UNLOCK_VALIDITY_DAY else UNLOCK_BONUS_PERMANENT_KEY
    row = _unlock_bonus_row(db, user_id, day_key)
    if row is None:
        row = WechatMiniUnlockBonus(user_id=user_id, day_key=day_key, count=amount)
        db.add(row)
    else:
        row.count = int(row.count or 0) + amount
    db.flush()
    return int(row.count or 0)


def _debit_unlock_bonus_row(db: Session, row: WechatMiniUnlockBonus, amount: int) -> None:
    left = int(row.count or 0) - amount
    if left <= 0:
        db.delete(row)
    else:
        row.count = left


def consume_unlock_bonus(db: Session, user_id: int, count: int = 1) -> bool:
    """优先消耗当日有效的赠送次数，再消耗永久次数。"""
    amount = max(1, int(count or 1))
    day_row = _unlock_bonus_row(db, user_id, _today_key())
    perm_row = _unlock_bonus_row(db, user_id, UNLOCK_BONUS_PERMANENT_KEY)
    day_count = max(0, int(day_row.count or 0)) if day_row is not None else 0
    perm_count = max(0, int(perm_row.count or 0)) if perm_row is not None else 0
    if day_count + perm_count < amount:
        return False
    use_day = min(amount, day_count)
    if use_day and day_row is not None:
        _debit_unlock_bonus_row(db, day_row, use_day)
    use_perm = amount - use_day
    if use_perm and perm_row is not None:
        _debit_unlock_bonus_row(db, perm_row, use_perm)
    db.flush()
    return True


def point_multiplier(db: Session, user_id: int) -> float:
    if not user_id:
        return 1.0
    return float(user_privileges(db, user_id)["point_multiplier"] or 1.0)


def apply_point_multiplier(db: Session, user_id: int, points: int) -> int:
    multiplier = point_multiplier(db, user_id)
    if multiplier <= 1:
        return int(points)
    return max(0, int(round(int(points) * multiplier)))


def _mini_account_id(db: Session, account_id: int = 0) -> int:
    account = db.get(WechatAccount, account_id) if account_id else None
    if account is not None and account.account_type == "mini":
        return account.id
    row = db.scalar(
        select(WechatAccount.id)
        .where(WechatAccount.account_type == "mini", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )
    return int(row or account_id or 0)


def get_config(db: Session, account_id: int = 0) -> dict[str, Any]:
    key = _mini_account_id(db, account_id)
    row = db.scalar(select(WechatMiniGrowthConfig).where(WechatMiniGrowthConfig.account_id == key))
    saved = row.config if row is not None and isinstance(row.config, dict) else {}
    merged = dict(DEFAULT_GROWTH_CONFIG)
    for name in DEFAULT_GROWTH_CONFIG:
        if name in saved:
            try:
                merged[name] = max(0, int(saved[name]))
            except (TypeError, ValueError):
                continue
    for name in STRING_GROWTH_CONFIG:
        value = saved.get(name, "")
        merged[name] = str(value or "").strip()
    merged["custom_tasks"] = normalize_custom_tasks(saved.get("custom_tasks"))
    merged["spend_items"] = normalize_spend_items(
        saved.get("spend_items"), int(merged.get("trial_group_id") or 0)
    )
    merged["entry_group_rules"] = normalize_entry_group_rules(saved.get("entry_group_rules"))
    return merged


def update_config(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    key = _mini_account_id(db, account_id)
    row = db.scalar(select(WechatMiniGrowthConfig).where(WechatMiniGrowthConfig.account_id == key))
    if row is None:
        row = WechatMiniGrowthConfig(account_id=key, config={})
        db.add(row)
    current = dict(row.config or {})
    for name in DEFAULT_GROWTH_CONFIG:
        if name in payload:
            try:
                current[name] = max(0, int(payload[name]))
            except (TypeError, ValueError):
                continue
    for name in STRING_GROWTH_CONFIG:
        if name in payload:
            current[name] = str(payload[name] or "").strip()[:64]
    if "custom_tasks" in payload:
        current["custom_tasks"] = normalize_custom_tasks(payload.get("custom_tasks"))
    if "spend_items" in payload:
        current["spend_items"] = normalize_spend_items(
            payload.get("spend_items"), int(current.get("trial_group_id") or 0)
        )
    if "entry_group_rules" in payload:
        current["entry_group_rules"] = normalize_entry_group_rules(
            payload.get("entry_group_rules")
        )
    row.config = current
    db.commit()
    return get_config(db, key)


def add_points(db: Session, user_id: int, delta: int, reason: str) -> None:
    if user_id <= 0 or delta <= 0:
        return
    _apply_point_delta(db, user_id, delta, reason)


def _uid(session: Optional[dict[str, Any]]) -> int:
    return int(session.get("uid") or 0) if session else 0


def _group(db: Session, account_id: int, group_id: int) -> WechatMiniUserGroup:
    row = db.scalar(
        select(WechatMiniUserGroup).where(
            WechatMiniUserGroup.id == group_id,
            WechatMiniUserGroup.account_id == account_id,
        )
    )
    if row is None:
        _fail("用户组不存在")
    return row


def list_groups(db: Session, account_id: int, keyword: str = "") -> dict[str, Any]:
    statement = select(WechatMiniUserGroup).where(WechatMiniUserGroup.account_id == account_id)
    if keyword.strip():
        statement = statement.where(WechatMiniUserGroup.name.ilike(f"%{keyword.strip()}%"))
    groups = db.scalars(statement.order_by(WechatMiniUserGroup.id.desc())).all()
    counts = dict(
        db.execute(
            select(
                WechatMiniUserGroupMember.group_id,
                func.count(WechatMiniUserGroupMember.id),
            )
            .where(active_member_clause())
            .group_by(WechatMiniUserGroupMember.group_id)
        ).all()
    )
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "remark": row.remark or "",
                "privileges": normalize_privileges(row.privileges),
                "default_duration": normalize_duration(row.default_duration),
                "member_count": int(counts.get(row.id) or 0),
                "created_at": row.created_at,
            }
            for row in groups
        ]
    }


def _group_payload(row: WechatMiniUserGroup, member_count: int = 0) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "remark": row.remark or "",
        "privileges": normalize_privileges(row.privileges),
        "default_duration": normalize_duration(row.default_duration),
        "is_default": bool(row.is_default),
        "member_count": int(member_count or 0),
        "created_at": row.created_at,
    }


def create_group(
    db: Session,
    account_id: int,
    name: str,
    remark: str = "",
    privileges: Optional[dict[str, Any]] = None,
    default_duration: str = "permanent",
    is_default: bool = False,
) -> dict[str, Any]:
    value = (name or "").strip()[:64]
    if not value:
        _fail("请填写用户组名称")
    exists = db.scalar(
        select(WechatMiniUserGroup.id).where(
            WechatMiniUserGroup.account_id == account_id,
            WechatMiniUserGroup.name == value,
        )
    )
    if exists:
        _fail("同名用户组已存在")
    row = WechatMiniUserGroup(
        account_id=account_id,
        name=value,
        remark=(remark or "").strip()[:255],
        privileges=normalize_privileges(privileges),
        default_duration=normalize_duration(default_duration),
        is_default=bool(is_default),
    )
    if is_default:
        db.query(WechatMiniUserGroup).filter(
            WechatMiniUserGroup.account_id == account_id
        ).update({WechatMiniUserGroup.is_default: False})
    db.add(row)
    db.commit()
    db.refresh(row)
    if is_default:
        backfill_default_members(db, account_id)
    return _group_payload(row)


def update_group(
    db: Session,
    account_id: int,
    group_id: int,
    *,
    name: Optional[str] = None,
    remark: Optional[str] = None,
    privileges: Optional[dict[str, Any]] = None,
    default_duration: Optional[str] = None,
    is_default: Optional[bool] = None,
) -> dict[str, Any]:
    row = _group(db, account_id, group_id)
    if name is not None:
        value = str(name).strip()[:64]
        if not value:
            _fail("请填写用户组名称")
        exists = db.scalar(
            select(WechatMiniUserGroup.id).where(
                WechatMiniUserGroup.account_id == account_id,
                WechatMiniUserGroup.name == value,
                WechatMiniUserGroup.id != row.id,
            )
        )
        if exists:
            _fail("同名用户组已存在")
        row.name = value
    if remark is not None:
        row.remark = str(remark).strip()[:255]
    if privileges is not None:
        row.privileges = normalize_privileges(privileges)
    if default_duration is not None:
        row.default_duration = normalize_duration(default_duration)
    if is_default is not None:
        row.is_default = bool(is_default)
        if row.is_default:
            db.query(WechatMiniUserGroup).filter(
                WechatMiniUserGroup.account_id == account_id,
                WechatMiniUserGroup.id != row.id,
            ).update({WechatMiniUserGroup.is_default: False})
    db.commit()
    db.refresh(row)
    if is_default:
        backfill_default_members(db, account_id)
    backfill_active_groups(db, account_id)
    count = db.scalar(
        select(func.count(WechatMiniUserGroupMember.id)).where(
            WechatMiniUserGroupMember.group_id == row.id,
            active_member_clause(),
        )
    ) or 0
    return _group_payload(row, int(count))


def ensure_default_member(db: Session, account_id: int, user_id: int) -> None:
    """新用户自动加入默认用户组，已加入或不存在默认组时跳过。"""
    if not account_id or not user_id:
        return
    group = db.scalar(
        select(WechatMiniUserGroup)
        .where(
            WechatMiniUserGroup.account_id == account_id,
            WechatMiniUserGroup.is_default.is_(True),
        )
        .order_by(WechatMiniUserGroup.id)
    )
    if group is None:
        return
    exists = db.scalar(
        select(WechatMiniUserGroupMember.id).where(
            WechatMiniUserGroupMember.group_id == group.id,
            WechatMiniUserGroupMember.user_id == user_id,
        )
    )
    if exists:
        return
    db.add(
        WechatMiniUserGroupMember(
            group_id=group.id,
            user_id=user_id,
            expires_at=duration_expires_at(group.default_duration),
        )
    )
    user = db.get(WechatMiniUser, user_id)
    if user is not None and not user.active_group_id:
        user.active_group_id = int(group.id)
    db.commit()


def backfill_default_members(db: Session, account_id: int) -> dict[str, int]:
    """把所有尚未加入任何用户组的小程序用户补入默认组，并补齐生效组。"""
    group = db.scalar(
        select(WechatMiniUserGroup)
        .where(
            WechatMiniUserGroup.account_id == account_id,
            WechatMiniUserGroup.is_default.is_(True),
        )
        .order_by(WechatMiniUserGroup.id)
    )
    if group is None:
        _fail("请先设置默认用户组")
    now = shanghai_now()
    expires_at = duration_expires_at(group.default_duration)
    joined_ids = set(
        db.scalars(
            select(WechatMiniUserGroupMember.user_id)
            .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniUserGroupMember.group_id)
            .where(
                WechatMiniUserGroup.account_id == account_id,
                active_member_clause(now),
            )
        ).all()
    )
    user_ids = db.scalars(select(WechatMiniUser.id)).all()
    added = 0
    for user_id in user_ids:
        if user_id in joined_ids:
            continue
        db.add(
            WechatMiniUserGroupMember(
                group_id=group.id, user_id=int(user_id), expires_at=expires_at
            )
        )
        user = db.get(WechatMiniUser, user_id)
        if user is not None and not user.active_group_id:
            user.active_group_id = int(group.id)
        added += 1
    db.commit()
    return {"added": added, "group_id": int(group.id)}


def backfill_active_groups(db: Session, account_id: int) -> int:
    """为已加入多个组的用户补齐生效组，避免互斥后无生效组。"""
    fixed = 0
    users = db.scalars(select(WechatMiniUser)).all()
    for user in users:
        if user.active_group_id:
            continue
        rows = db.execute(
            select(WechatMiniUserGroup, WechatMiniUserGroupMember)
            .join(
                WechatMiniUserGroupMember,
                WechatMiniUserGroupMember.group_id == WechatMiniUserGroup.id,
            )
            .where(
                WechatMiniUserGroup.account_id == account_id,
                WechatMiniUserGroupMember.user_id == user.id,
                active_member_clause(),
            )
        ).all()
        if not rows:
            continue
        best_group = max(
            rows,
            key=lambda item: (
                normalize_privileges(item[0].privileges)["skip_ad"],
                normalize_privileges(item[0].privileges)["daily_extra"],
                normalize_privileges(item[0].privileges)["point_multiplier"],
            ),
        )[0]
        user.active_group_id = int(best_group.id)
        fixed += 1
    db.commit()
    return fixed


def regroup_by_entry_source(db: Session, account_id: int, *, dry_run: bool = False) -> dict[str, int]:
    """按用户最近一次扫码渠道套用进入来源规则，重新绑定用户组。"""
    config = get_config(db, account_id)
    rules = [
        rule
        for rule in (config.get("entry_group_rules") or [])
        if rule.get("enabled", True)
    ]
    if not rules:
        _fail("请先在成长配置中设置进入来源绑组规则")
    groups = {
        int(row.id): row
        for row in db.scalars(
            select(WechatMiniUserGroup).where(
                WechatMiniUserGroup.account_id == account_id
            )
        ).all()
    }
    users = db.scalars(select(WechatMiniUser)).all()
    matched = switched = unchanged = skipped = 0
    for user in users:
        if not user.uid:
            skipped += 1
            continue
        event = db.scalar(
            select(WechatQrcodeEvent)
            .where(WechatQrcodeEvent.uid == user.uid)
            .order_by(
                WechatQrcodeEvent.created_at.desc(), WechatQrcodeEvent.id.desc()
            )
            .limit(1)
        )
        if event is None:
            skipped += 1
            continue
        qrcode = db.get(WechatQrcode, event.qrcode_id)
        scene = (qrcode.scene_str if qrcode else "").strip()
        if not scene:
            skipped += 1
            continue
        chosen: Optional[dict[str, Any]] = None
        for rule in rules:
            if rule.get("source") == "launch":
                continue
            if _entry_rule_matches(rule, scene, ""):
                chosen = rule
                break
        if chosen is None:
            skipped += 1
            continue
        group = groups.get(int(chosen.get("group_id") or 0))
        if group is None:
            skipped += 1
            continue
        matched += 1
        exists = db.scalar(
            select(WechatMiniUserGroupMember.id).where(
                WechatMiniUserGroupMember.group_id == group.id,
                WechatMiniUserGroupMember.user_id == user.id,
            )
        )
        if not exists:
            db.add(
                WechatMiniUserGroupMember(
                    group_id=group.id,
                    user_id=user.id,
                    expires_at=duration_expires_at(group.default_duration),
                )
            )
        if user.active_group_id == group.id:
            unchanged += 1
        else:
            user.active_group_id = int(group.id)
            switched += 1
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return {
        "total": len(users),
        "matched": matched,
        "switched": switched,
        "unchanged": unchanged,
        "skipped": skipped,
    }


def delete_group(db: Session, account_id: int, group_id: int) -> None:
    row = _group(db, account_id, group_id)
    db.query(WechatMiniUserGroupMember).filter(WechatMiniUserGroupMember.group_id == row.id).delete()
    db.query(WechatMiniGroupCode).filter(WechatMiniGroupCode.group_id == row.id).delete()
    db.delete(row)
    db.commit()


def list_members(db: Session, account_id: int, group_id: int) -> dict[str, Any]:
    _group(db, account_id, group_id)
    now = shanghai_now()
    rows = db.execute(
        select(
            WechatMiniUser,
            WechatMiniUserGroupMember.created_at,
            WechatMiniUserGroupMember.expires_at,
        )
        .join(WechatMiniUserGroupMember, WechatMiniUserGroupMember.user_id == WechatMiniUser.id)
        .where(WechatMiniUserGroupMember.group_id == group_id)
        .order_by(WechatMiniUserGroupMember.id.desc())
    ).all()
    return {
        "items": [
            {
                "id": user.id,
                "nickname": user.nickname or "",
                "avatar_url": user.avatar_url or "",
                "subject": (user.unionid_hash or user.mini_openid_hash)[:10],
                "joined_at": joined_at,
                "expires_at": expires_at.strftime("%Y-%m-%d %H:%M") if expires_at else "",
                "permanent": expires_at is None,
                "expired": bool(expires_at and expires_at <= now),
            }
            for user, joined_at, expires_at in rows
        ]
    }


def add_members(
    db: Session,
    account_id: int,
    group_id: int,
    user_ids: list[int],
    duration: str = "",
) -> dict[str, Any]:
    group = _group(db, account_id, group_id)
    key = normalize_duration(duration or group.default_duration)
    expires_at = duration_expires_at(key)
    valid = set(
        db.scalars(select(WechatMiniUser.id).where(WechatMiniUser.id.in_(set(user_ids or [])))).all()
    )
    rows = {
        row.user_id: row
        for row in db.scalars(
            select(WechatMiniUserGroupMember).where(
                WechatMiniUserGroupMember.group_id == group_id
            )
        ).all()
    }
    added = 0
    updated = 0
    for user_id in sorted(valid):
        row = rows.get(user_id)
        if row is None:
            db.add(
                WechatMiniUserGroupMember(
                    group_id=group_id, user_id=user_id, expires_at=expires_at
                )
            )
            user = db.get(WechatMiniUser, user_id)
            if user is not None and not user.active_group_id:
                user.active_group_id = int(group_id)
            added += 1
        elif row.expires_at is not None and row.expires_at <= shanghai_now():
            row.expires_at = expires_at
            updated += 1
    db.commit()
    return {"added": added, "renewed": updated, "duration": key, "expires_at": expires_at.strftime("%Y-%m-%d %H:%M") if expires_at else ""}


def update_member_duration(
    db: Session, account_id: int, group_id: int, user_id: int, duration: str
) -> dict[str, Any]:
    _group(db, account_id, group_id)
    row = db.scalar(
        select(WechatMiniUserGroupMember).where(
            WechatMiniUserGroupMember.group_id == group_id,
            WechatMiniUserGroupMember.user_id == user_id,
        )
    )
    if row is None:
        _fail("成员不存在")
    key = normalize_duration(duration)
    row.expires_at = duration_expires_at(key)
    db.commit()
    return {
        "duration": key,
        "expires_at": row.expires_at.strftime("%Y-%m-%d %H:%M") if row.expires_at else "",
        "permanent": row.expires_at is None,
    }


def remove_member(db: Session, account_id: int, group_id: int, user_id: int) -> None:
    _group(db, account_id, group_id)
    user = db.get(WechatMiniUser, user_id)
    if user is not None and int(user.active_group_id or 0) == int(group_id):
        user.active_group_id = None
    db.query(WechatMiniUserGroupMember).filter(
        WechatMiniUserGroupMember.group_id == group_id,
        WechatMiniUserGroupMember.user_id == user_id,
    ).delete()
    db.commit()


def _generate_code(db: Session) -> str:
    for _ in range(12):
        value = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not db.scalar(select(WechatMiniGroupCode.id).where(WechatMiniGroupCode.code == value)):
            return value
    _fail("生成兑换码失败，请重试")


def create_code(
    db: Session,
    account_id: int,
    group_id: int,
    *,
    max_uses: int = 1,
    expires_days: int = 0,
) -> dict[str, Any]:
    _group(db, account_id, group_id)
    code = _generate_code(db)
    days = max(0, int(expires_days or 0))
    row = WechatMiniGroupCode(
        group_id=group_id,
        code=code,
        max_uses=max(1, int(max_uses or 1)),
        expires_at=shanghai_now() + timedelta(days=days) if days else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _code_payload(row, group_id)


def _code_payload(row: WechatMiniGroupCode, group_id: int, group_name: str = "") -> dict[str, Any]:
    return {
        "id": row.id,
        "group_id": group_id,
        "group_name": group_name,
        "code": row.code,
        "max_uses": row.max_uses,
        "used_count": row.used_count,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_codes(db: Session, account_id: int, group_id: Optional[int] = None) -> dict[str, Any]:
    statement = (
        select(WechatMiniGroupCode, WechatMiniUserGroup.name)
        .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniGroupCode.group_id)
        .where(WechatMiniUserGroup.account_id == account_id)
    )
    if group_id:
        statement = statement.where(WechatMiniGroupCode.group_id == group_id)
    rows = db.execute(statement.order_by(WechatMiniGroupCode.id.desc()).limit(200)).all()
    return {"items": [_code_payload(code, code.group_id, name) for code, name in rows]}


def redeem(db: Session, account_id: int, session: Optional[dict[str, Any]], code: str) -> dict[str, Any]:
    user_id = _uid(session)
    if not user_id:
        _fail("请先登录后再兑换")
    value = (code or "").strip().upper()
    if not value:
        _fail("请输入兑换码")
    row = db.execute(
        select(WechatMiniGroupCode, WechatMiniUserGroup)
        .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniGroupCode.group_id)
        .where(
            WechatMiniGroupCode.code == value,
            WechatMiniUserGroup.account_id == account_id,
        )
    ).first()
    if row is None:
        _fail("兑换码不存在")
    code_row, group = row
    if code_row.expires_at is not None and code_row.expires_at < shanghai_now():
        _fail("兑换码已过期")
    existing = db.scalar(
        select(WechatMiniUserGroupMember.id).where(
            WechatMiniUserGroupMember.group_id == group.id,
            WechatMiniUserGroupMember.user_id == user_id,
        )
    )
    if existing:
        return {"group_id": group.id, "group_name": group.name, "already_member": True}
    if code_row.used_count >= code_row.max_uses:
        _fail("兑换码已被使用完")
    code_row.used_count = (code_row.used_count or 0) + 1
    db.add(
        WechatMiniUserGroupMember(
            group_id=group.id,
            user_id=user_id,
            expires_at=duration_expires_at(group.default_duration),
        )
    )
    db.commit()
    return {"group_id": group.id, "group_name": group.name, "already_member": False}


def _point_account(db: Session, user_id: int) -> WechatMiniPointAccount:
    row = db.scalar(select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user_id))
    if row is None:
        row = WechatMiniPointAccount(user_id=user_id, balance=0, total_earned=0)
        db.add(row)
        db.flush()
    return row


def _apply_point_delta(
    db: Session,
    user_id: int,
    delta: int,
    reason: str,
    *,
    require_non_negative: bool = False,
) -> int:
    """原子增减积分并写流水，返回变更后余额。

    使用 UPDATE ... SET balance = balance + :delta 条件更新，避免读-改-写竞态。
    require_non_negative=True 时仅在余额足够时扣减，否则抛错。
    """
    if user_id <= 0 or delta == 0:
        account = _point_account(db, user_id)
        return int(account.balance or 0)
    _point_account(db, user_id)
    db.flush()
    stmt = (
        update(WechatMiniPointAccount)
        .where(WechatMiniPointAccount.user_id == user_id)
        .values(updated_at=shanghai_now())
    )
    if delta > 0:
        stmt = stmt.values(
            balance=WechatMiniPointAccount.balance + delta,
            total_earned=WechatMiniPointAccount.total_earned + delta,
        )
    else:
        stmt = stmt.values(balance=WechatMiniPointAccount.balance + delta)
        if require_non_negative:
            stmt = stmt.where(WechatMiniPointAccount.balance >= -delta)
    result = db.execute(stmt)
    if result.rowcount != 1:
        account = _point_account(db, user_id)
        if delta < 0:
            _fail(f"积分余额不足，当前余额 {account.balance}")
        raise RuntimeError("积分账户更新失败")
    account = db.scalar(
        select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user_id)
    )
    balance = int(account.balance if account else 0)
    db.add(
        WechatMiniPointLog(
            user_id=user_id,
            delta=delta,
            balance_after=balance,
            reason=reason[:64],
        )
    )
    return balance


def _streak(db: Session, user_id: int) -> int:
    rows = db.scalars(
        select(WechatMiniCheckin.checkin_date)
        .where(WechatMiniCheckin.user_id == user_id)
        .order_by(WechatMiniCheckin.checkin_date.desc())
        .limit(60)
    ).all()
    if not rows:
        return 0
    from datetime import date, timedelta as td

    streak = 0
    cursor = date.fromisoformat(rows[0])
    if cursor < shanghai_now().date() - td(days=1):
        return 0
    dates = set(rows)
    while cursor.isoformat() in dates:
        streak += 1
        cursor -= td(days=1)
    return streak


def _makeup_dates(db: Session, user_id: int, days: int) -> list[dict[str, str]]:
    from datetime import date, timedelta as td

    today = shanghai_now().date()
    existing = set(
        db.scalars(
            select(WechatMiniCheckin.checkin_date).where(
                WechatMiniCheckin.user_id == user_id,
                WechatMiniCheckin.checkin_date >= (today - td(days=days)).isoformat(),
            )
        ).all()
    )
    items: list[dict[str, str]] = []
    for offset in range(1, max(1, days) + 1):
        day = today - td(days=offset)
        key = day.isoformat()
        if key in existing:
            continue
        items.append(
            {
                "date": key,
                "label": day.strftime("%m-%d"),
                "ad_nonce": _makeup_ad_token(user_id, key),
            }
        )
    return items


def point_calendar(db: Session, user_id: int, month: str = "") -> dict[str, Any]:
    state = point_state(db, user_id)
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    today = shanghai_now().date()
    selected = None
    text = str(month or "").strip()
    if len(text) == 7 and text[4] == "-":
        try:
            selected = date(int(text[:4]), int(text[5:]), 1)
        except ValueError:
            selected = None
    if selected is None:
        selected = today.replace(day=1)
    if selected > today.replace(day=1):
        selected = today.replace(day=1)
    first_weekday = (_calendar.monthrange(selected.year, selected.month)[0] + 1) % 7
    days_in_month = _calendar.monthrange(selected.year, selected.month)[1]
    start = selected.isoformat()
    end = selected.replace(day=days_in_month).isoformat()
    rows = db.scalars(
        select(WechatMiniCheckin)
        .where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date >= start,
            WechatMiniCheckin.checkin_date <= end,
        )
        .order_by(WechatMiniCheckin.checkin_date)
    ).all()
    makeup_days = int(config.get("makeup_days") or 7)
    state.update(
        {
            "month": selected.strftime("%Y-%m"),
            "year": selected.year,
            "month_number": selected.month,
            "today": today.isoformat(),
            "first_weekday": first_weekday,
            "days_in_month": days_in_month,
            "checkins": [
                {
                    "date": row.checkin_date,
                    "points": int(row.points or 0),
                    "makeup": bool(row.makeup),
                }
                for row in rows
            ],
            "makeup_dates": _makeup_dates(db, user_id, makeup_days),
        }
    )
    return state


def point_state(db: Session, user_id: int) -> dict[str, Any]:
    from backend.app.services.wechat import mini_ads

    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    streak = _streak(db, user_id)
    today_points = int(config["checkin_points"]) + int(config["streak_bonus"]) * max(
        0, min(streak + 1, int(config["streak_bonus_max_days"])) - 1
    )
    today_points = apply_point_multiplier(db, user_id, today_points)
    account = _point_account(db, user_id)
    db.commit()
    today = shanghai_now().strftime("%Y-%m-%d")
    checked = db.scalar(
        select(WechatMiniCheckin.id).where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date == today,
        )
    )
    logs = db.scalars(
        select(WechatMiniPointLog)
        .where(WechatMiniPointLog.user_id == user_id)
        .order_by(WechatMiniPointLog.id.desc())
        .limit(20)
    ).all()
    bonus_balance = unlock_bonus_balance(db, user_id)
    units = [
        str(item.get("ad_unit_id") or "").strip()
        for item in mini_ads.ad_units(db, "rewarded")
    ]
    units = [unit for unit in units if unit]
    ad_unit = str(config.get("ad_unit_id") or "").strip() or (units[0] if units else "")
    return {
        "balance": account.balance,
        "total_earned": account.total_earned,
        "today_checked": checked is not None,
        "streak": streak,
        "checkin_points": today_points,
        "ad_double": int(config.get("ad_double") or 0) > 0,
        "ad_unit_id": ad_unit,
        "ad_units": units,
        "ad_nonce": _ad_token(user_id),
        **mini_ads.ad_view_state(db, user_id),
        "makeup_cards": int(account.makeup_cards or 0),
        "makeup_days": int(config.get("makeup_days") or 7),
        # 兼容旧版小程序：extra_unlock_today 返回可用总数；新字段区分当日与永久
        "extra_unlock_today": int(bonus_balance["total"]),
        "extra_unlock_day": int(bonus_balance["day"]),
        "extra_unlock_permanent": int(bonus_balance["permanent"]),
        "extra_unlock_total": int(bonus_balance["total"]),
        "logs": [
            {
                "id": log.id,
                "delta": log.delta,
                "balance_after": log.balance_after,
                "reason": log.reason,
                "created_at": log.created_at,
            }
            for log in logs
        ],
    }


def checkin(db: Session, user_id: int, double: bool = False) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    current_streak = _streak(db, user_id)
    points = int(config["checkin_points"]) + int(config["streak_bonus"]) * max(
        0, min(current_streak + 1, int(config["streak_bonus_max_days"])) - 1
    )
    today = shanghai_now().strftime("%Y-%m-%d")
    exists = db.scalar(
        select(WechatMiniCheckin.id).where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date == today,
        )
    )
    if exists:
        _fail("今天已经签到过了")
    doubled = bool(double) and int(config.get("ad_double") or 0) > 0
    if doubled:
        from backend.app.services.wechat import mini_ads

        # 原子占用额度；失败则本次不双倍
        if not mini_ads.record_ad_view(db, user_id):
            doubled = False
    if doubled:
        points *= 2
    points = apply_point_multiplier(db, user_id, points)
    _apply_point_delta(
        db,
        user_id,
        points,
        ("每日签到(看视频双倍)" if doubled else "每日签到"),
    )
    db.add(WechatMiniCheckin(user_id=user_id, checkin_date=today, points=points))
    db.commit()
    state = point_state(db, user_id)
    state["checkin_awarded"] = points
    state["doubled"] = doubled
    return state


def makeup_checkin(
    db: Session,
    user_id: int,
    date_text: str,
    source: str = "card",
    ad_token: str = "",
) -> dict[str, Any]:
    from datetime import date

    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    config = get_config(db, user.account_id or 0)
    days = max(1, min(int(config.get("makeup_days") or 7), 31))
    try:
        target = date.fromisoformat(str(date_text or "").strip())
    except (TypeError, ValueError):
        _fail("补签日期无效")
    today = shanghai_now().date()
    if target >= today:
        _fail("只能补签今天之前的日期")
    if (today - target).days > days:
        _fail(f"只能补签最近 {days} 天")
    key = target.isoformat()
    exists = db.scalar(
        select(WechatMiniCheckin.id).where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date == key,
        )
    )
    if exists:
        _fail("该日期已经签到")
    mode = str(source or "card").strip().lower()
    if mode == "ad":
        verify_makeup_ad_token(user_id, key, ad_token)
        from backend.app.services.wechat import mini_ads

        # 原子占用额度，失败直接拒绝补签
        if not mini_ads.record_ad_view(db, user_id):
            _fail("今日看激励广告次数已达上限，请使用补签卡补签")
    else:
        mode = "card"
    base = int(config["checkin_points"] or 0)
    points = apply_point_multiplier(db, user_id, base)
    if mode == "card":
        # 补签卡原子扣减，避免并发双扣/双发
        card_result = db.execute(
            update(WechatMiniPointAccount)
            .where(
                WechatMiniPointAccount.user_id == user_id,
                WechatMiniPointAccount.makeup_cards >= 1,
            )
            .values(
                makeup_cards=WechatMiniPointAccount.makeup_cards - 1,
                updated_at=shanghai_now(),
            )
        )
        if card_result.rowcount != 1:
            _fail("补签卡不足，可看激励视频补签或到积分兑换购买")
    _apply_point_delta(
        db,
        user_id,
        points,
        ("补签(看视频)" if mode == "ad" else "补签"),
    )
    db.add(WechatMiniCheckin(user_id=user_id, checkin_date=key, points=points, makeup=True))
    db.commit()
    state = point_state(db, user_id)
    state["makeup_awarded"] = points
    return state


def _makeup_ad_token(user_id: int, date_key: str, ttl: int = 900) -> str:
    exp = int(_time.time()) + ttl
    message = f"{user_id}:makeup:{date_key}:{exp}".encode()
    secret = str(get_settings().secret_key or "").encode()
    signature = hmac.new(secret, message, hashlib.sha256).hexdigest()[:24]
    return f"{exp}.{signature}"


def verify_makeup_ad_token(user_id: int, date_key: str, token: str) -> None:
    try:
        exp_text, signature = str(token or "").split(".", 1)
        exp = int(exp_text)
    except (TypeError, ValueError):
        _fail("广告凭证无效，请重新观看")
    if exp < int(_time.time()):
        _fail("广告凭证已过期，请重新观看")
    message = f"{user_id}:makeup:{date_key}:{exp}".encode()
    secret = str(get_settings().secret_key or "").encode()
    expected = hmac.new(secret, message, hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(signature, expected):
        _fail("广告凭证校验失败，请重新观看")


def _ad_token(user_id: int, ttl: int = 900) -> str:
    exp = int(_time.time()) + ttl
    message = f"{user_id}:checkin-double:{exp}".encode()
    secret = str(get_settings().secret_key or "").encode()
    signature = hmac.new(secret, message, hashlib.sha256).hexdigest()[:24]
    return f"{exp}.{signature}"


def verify_ad_token(user_id: int, token: str) -> None:
    try:
        exp_text, signature = str(token or "").split(".", 1)
        exp = int(exp_text)
    except (TypeError, ValueError):
        _fail("广告凭证无效，请重新观看")
    if exp < int(_time.time()):
        _fail("广告凭证已过期，请重新观看")
    message = f"{user_id}:checkin-double:{exp}".encode()
    secret = str(get_settings().secret_key or "").encode()
    expected = hmac.new(secret, message, hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(signature, expected):
        _fail("广告凭证校验失败，请重新观看")


def _task_row(db: Session, user_id: int, task_id: str, today: str) -> WechatMiniTaskProgress:
    row = db.scalar(
        select(WechatMiniTaskProgress).where(
            WechatMiniTaskProgress.user_id == user_id,
            WechatMiniTaskProgress.task_date == today,
            WechatMiniTaskProgress.task_id == task_id,
        )
    )
    if row is None:
        row = WechatMiniTaskProgress(user_id=user_id, task_date=today, task_id=task_id)
        db.add(row)
        db.flush()
    return row


def _today_earned(db: Session, user_id: int, reason_prefix: str) -> int:
    start = shanghai_day_start()
    total = db.scalar(
        select(func.coalesce(func.sum(WechatMiniPointLog.delta), 0)).where(
            WechatMiniPointLog.user_id == user_id,
            WechatMiniPointLog.delta > 0,
            WechatMiniPointLog.reason.like(f"{reason_prefix}%"),
            WechatMiniPointLog.created_at >= start,
            WechatMiniPointLog.created_at < start + timedelta(days=1),
        )
    )
    return int(total or 0)


def list_tasks(db: Session, user_id: int) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    account = _point_account(db, user_id)
    streak = _streak(db, user_id)
    today = shanghai_now().strftime("%Y-%m-%d")
    checked = db.scalar(
        select(WechatMiniCheckin.id).where(
            WechatMiniCheckin.user_id == user_id,
            WechatMiniCheckin.checkin_date == today,
        )
    )
    rows = db.scalars(
        select(WechatMiniTaskProgress).where(
            WechatMiniTaskProgress.user_id == user_id,
            WechatMiniTaskProgress.task_date == today,
        )
    ).all()
    progress_map = {row.task_id: row for row in rows}
    ad_unit = str(config.get("ad_unit_id") or "")
    tasks: list[dict[str, Any]] = []
    for task in DAILY_TASKS:
        points = apply_point_multiplier(db, user_id, int(config.get(task["points_key"]) or 0))
        limit = int(config.get(task.get("limit_key") or "") or task.get("limit") or 1)
        desc = task["desc"]
        if task["id"] == "browse":
            desc = f"浏览 {limit} 个不同的相册"
        elif task["id"] == "share":
            desc = f"分享给 {limit} 位好友"
        elif task["id"] == "upload":
            desc = f"上传 {limit} 个素材并通过审核"
        elif task["id"] == "view_images":
            desc = f"浏览 {limit} 张图片"
        elif task["id"] == "album_seconds":
            desc = f"在相册内停留 {limit} 秒"
        elif task["id"] == "app_duration":
            desc = f"使用小程序满 {limit} 秒"
        elif task["id"] == "pickup":
            desc = f"完成 {limit} 次在线取件后自动到账" if limit > 1 else "完成在线取件后自动到账"
        progress = 0
        claimed = False
        done = False
        if task["kind"] == "checkin":
            done = checked is not None
            progress = 1 if done else 0
            streak_points = int(config["checkin_points"]) + int(config["streak_bonus"]) * max(
                0, min(streak + 1, int(config["streak_bonus_max_days"])) - 1
            )
            points = apply_point_multiplier(db, user_id, streak_points)
            limit = 1
        elif task["kind"] == "passive":
            if task["id"] == "pickup":
                row = progress_map.get("pickup")
                progress = min(limit, int(row.progress or 0) if row else 0)
                done = progress >= limit
                claimed = done
            else:
                earned = _today_earned(db, user_id, TASK_REASON_PREFIX.get(task["id"], task["title"]))
                progress = min(limit, 1 if earned > 0 else 0)
                done = earned > 0
                claimed = done
        else:
            row = progress_map.get(task["id"])
            progress = int(row.progress or 0) if row else 0
            claimed = bool(row.claimed) if row else False
            done = claimed
        shown_progress = min(progress, limit)
        tasks.append({
            "id": task["id"],
            "kind": task["kind"],
            "title": task["title"],
            "desc": desc,
            "icon": task["icon"],
            "cta": task["cta"],
            "route": task["route"],
            "points": points,
            "progress": shown_progress,
            "limit": limit,
            "percent": int(round(shown_progress * 100 / limit)) if limit else 0,
            "claimed": claimed,
            "done": done,
        })
    current_group = active_group(db, user_id)
    active_group_id = int(current_group[0].id) if current_group else 0
    for task in config.get("custom_tasks") or []:
        if not task.get("enabled", True):
            continue
        group_ids = [int(value) for value in task.get("group_ids") or []]
        if group_ids and active_group_id not in group_ids:
            continue
        row = progress_map.get(task["id"])
        claimed = bool(row.claimed) if row else False
        behavior = str(task.get("behavior") or "manual")
        target = int(task.get("target") or CUSTOM_TASK_TARGETS.get(behavior, 1))
        raw_progress = int(row.progress or 0) if row else 0
        reached = _custom_task_reached(db, user_id, behavior, config, task=task, row=row)
        shown_progress = min(target, max(raw_progress, 1 if reached else 0))
        tasks.append(
            {
                "id": task["id"],
                "kind": "manual",
                "title": task["title"],
                "desc": task.get("desc") or "",
                "icon": task.get("icon") or "🎯",
                "behavior": behavior,
                "behavior_label": CUSTOM_TASK_BEHAVIORS.get(behavior, "手动领取"),
                "cta": "已领取" if claimed else ("领取" if reached else "去完成"),
                "route": "" if claimed or reached else CUSTOM_TASK_ROUTES.get(behavior, ""),
                "points": apply_point_multiplier(db, user_id, int(task.get("points") or 0)),
                "progress": shown_progress,
                "limit": target,
                "percent": int(round(shown_progress * 100 / target)) if target else 0,
                "claimed": claimed,
                "done": claimed,
                "reached": reached,
            }
        )
    db.commit()
    makeup_days = int(config.get("makeup_days") or 7)
    from backend.app.services.wechat import mini_ads

    return {
        "balance": account.balance,
        "total_earned": account.total_earned,
        "streak": streak,
        "today_checked": checked is not None,
        "ad_double": int(config.get("ad_double") or 0) > 0,
        "ad_unit_id": ad_unit,
        "ad_nonce": _ad_token(user_id),
        **mini_ads.ad_view_state(db, user_id),
        "makeup_cards": int(account.makeup_cards or 0),
        "makeup_days": makeup_days,
        "makeup_dates": _makeup_dates(db, user_id, makeup_days),
        "tasks": tasks,
    }


def grant_pickup_reward(db: Session, user_id: int) -> int:
    """在线取件解锁成功后推进自定义任务，并发放每日在线取件奖励（自动到账）。"""
    if user_id <= 0:
        return 0
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return 0
    config = get_config(db, user.account_id if user else 0)
    today = shanghai_now().strftime("%Y-%m-%d")
    _advance_custom_tasks(db, user_id, "pickup", {})
    limit = max(1, int(config.get("pickup_limit") or 1))
    row = _task_row(db, user_id, "pickup", today)
    current = int(row.progress or 0)
    if row.claimed or current >= limit:
        return 0
    points = apply_point_multiplier(db, user_id, int(config.get("pickup_points") or 0))
    row.progress = min(limit, current + 1)
    if row.progress >= limit:
        row.claimed = True
    if points > 0:
        _apply_point_delta(
            db,
            user_id,
            points,
            (TASK_REASON_PREFIX["pickup"] + f" +{points}")[:64],
        )
    db.flush()
    return points


def report_task(db: Session, user_id: int, task_id: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    task = next((t for t in DAILY_TASKS if t["id"] == task_id), None)
    if task is None:
        return _claim_custom_task(db, user_id, task_id)
    if task["kind"] != "progress":
        _fail("该任务不支持上报")
    data = payload or {}
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    limit = int(config.get(task.get("limit_key") or "") or task.get("limit") or 1)
    today = shanghai_now().strftime("%Y-%m-%d")
    row = _task_row(db, user_id, task_id, today)
    if row.claimed:
        db.commit()
        return list_tasks(db, user_id)

    if task_id == "browse":
        binding_id = str(data.get("binding_id") or "").strip()
        if not binding_id:
            _fail("缺少相册标识")
        try:
            seen = json.loads(row.detail or "[]")
        except (TypeError, ValueError):
            seen = []
        if not isinstance(seen, list):
            seen = []
        if binding_id not in seen and len(seen) < limit:
            seen.append(binding_id)
            row.detail = json.dumps(seen[-20:])
            row.progress = len(seen)
    elif task_id in ("view_images", "album_seconds", "app_duration"):
        try:
            amount = max(1, min(int(data.get("value") or 1), 3600))
        except (TypeError, ValueError):
            amount = 1
        current = int(row.progress or 0)
        if task_id == "album_seconds" and data.get("participate"):
            # 参与事件：当天首次参与记入基数，已有进度后不再重复记
            amount = max(amount, ALBUM_PARTICIPATE_SECONDS) if current <= 0 else 0
        if amount > 0 and current < limit:
            row.progress = min(limit, current + amount)
    else:
        if int(row.progress or 0) < limit:
            row.progress = int(row.progress or 0) + 1

    if int(row.progress or 0) >= limit and not row.claimed:
        row.claimed = True
        points = apply_point_multiplier(db, user_id, int(config.get(task["points_key"]) or 0))
        if points > 0:
            _apply_point_delta(
                db,
                user_id,
                points,
                (TASK_REASON_PREFIX.get(task_id, task["title"]) + f" +{points}")[:64],
            )
    _advance_custom_tasks(db, user_id, task_id, data)
    db.commit()
    return list_tasks(db, user_id)


def _advance_custom_tasks(db: Session, user_id: int, event: str, data: dict[str, Any]) -> None:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return
    config = get_config(db, user.account_id or 0)
    current = active_group(db, user_id)
    active_group_id = int(current[0].id) if current else 0
    today = shanghai_now().strftime("%Y-%m-%d")
    for task in config.get("custom_tasks") or []:
        if not task.get("enabled", True) or str(task.get("behavior") or "manual") != event:
            continue
        group_ids = [int(value) for value in task.get("group_ids") or []]
        if group_ids and active_group_id not in group_ids:
            continue
        row = _task_row(db, user_id, str(task.get("id")), today)
        if row.claimed:
            continue
        target = int(task.get("target") or CUSTOM_TASK_TARGETS.get(event, 1))
        if event == "browse":
            binding_id = str(data.get("binding_id") or "").strip()
            if not binding_id:
                continue
            try:
                seen = json.loads(row.detail or "[]")
            except (TypeError, ValueError):
                seen = []
            if not isinstance(seen, list):
                seen = []
            if binding_id in seen:
                continue
            seen.append(binding_id)
            row.detail = json.dumps(seen[-50:])
            row.progress = min(target, len(seen))
        else:
            try:
                amount = max(1, min(int(data.get("value") or 1), 3600))
            except (TypeError, ValueError):
                amount = 1
            if event in ("view_images", "album_seconds", "app_duration"):
                row.progress = min(target, int(row.progress or 0) + amount)
            else:
                row.progress = min(target, int(row.progress or 0) + 1)
    db.flush()


def _custom_task_reached(
    db: Session,
    user_id: int,
    behavior: str,
    config: dict[str, Any],
    *,
    task: Optional[dict[str, Any]] = None,
    row: Optional[WechatMiniTaskProgress] = None,
) -> bool:
    today = shanghai_now().strftime("%Y-%m-%d")
    target = int((task or {}).get("target") or CUSTOM_TASK_TARGETS.get(behavior, 1))
    if row is not None and target > 0 and int(row.progress or 0) >= target:
        return True
    if behavior == "manual":
        return True
    if behavior == "pickup":
        from backend.app.models.wechat_content import WechatMiniPickupUnlock

        start = shanghai_day_start()
        count = db.scalar(
            select(func.count(WechatMiniPickupUnlock.id)).where(
                WechatMiniPickupUnlock.user_id == user_id,
                WechatMiniPickupUnlock.created_at >= start,
                WechatMiniPickupUnlock.created_at < start + timedelta(days=1),
            )
        )
        return int(count or 0) >= target
    if task is not None and target > int(CUSTOM_TASK_TARGETS.get(behavior, 1)):
        return False
    if behavior == "checkin":
        return db.scalar(
            select(WechatMiniCheckin.id).where(
                WechatMiniCheckin.user_id == user_id,
                WechatMiniCheckin.checkin_date == today,
            )
        ) is not None
    if behavior in ("browse", "share"):
        row = db.scalar(
            select(WechatMiniTaskProgress).where(
                WechatMiniTaskProgress.user_id == user_id,
                WechatMiniTaskProgress.task_date == today,
                WechatMiniTaskProgress.task_id == behavior,
            )
        )
        return bool(row and row.claimed)
    if behavior == "upload":
        return _today_earned(db, user_id, TASK_REASON_PREFIX["upload"]) > 0
    if behavior == "invite":
        start = shanghai_day_start()
        count = db.scalar(
            select(func.count(WechatMiniInvite.id)).where(
                WechatMiniInvite.inviter_id == user_id,
                WechatMiniInvite.created_at >= start,
            )
        )
        return int(count or 0) > 0
    if behavior in ("ad", "unlock"):
        user = db.get(WechatMiniUser, user_id)
        if user is None or not user.mini_openid_hash:
            return False
        statement = select(func.count(WechatMiniUnlock.id)).where(
            WechatMiniUnlock.mini_openid_hash == user.mini_openid_hash,
            WechatMiniUnlock.day_key == today,
        )
        if behavior == "ad":
            statement = statement.where(
                WechatMiniUnlock.ad_unit_id != "privilege",
                WechatMiniUnlock.ad_unit_id != "",
            )
        return int(db.scalar(statement) or 0) > 0
    if behavior == "profile_complete":
        from backend.app.services.wechat import mini_profile

        return mini_profile.profile_complete(db, user_id)
    return False


def _claim_custom_task(db: Session, user_id: int, task_id: str) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    task = next(
        (item for item in (config.get("custom_tasks") or []) if item.get("id") == task_id),
        None,
    )
    if task is None or not task.get("enabled", True):
        _fail("任务不存在或已下架")
    group_ids = [int(value) for value in task.get("group_ids") or []]
    current = active_group(db, user_id)
    active_group_id = int(current[0].id) if current else 0
    if group_ids and active_group_id not in group_ids:
        _fail("当前用户组不可领取该任务")
    if not _custom_task_reached(
        db,
        user_id,
        str(task.get("behavior") or "manual"),
        config,
        task=task,
        row=db.scalar(
            select(WechatMiniTaskProgress).where(
                WechatMiniTaskProgress.user_id == user_id,
                WechatMiniTaskProgress.task_date == shanghai_now().strftime("%Y-%m-%d"),
                WechatMiniTaskProgress.task_id == task_id,
            )
        ),
    ):
        _fail("完成对应任务后可领取奖励")
    today = shanghai_now().strftime("%Y-%m-%d")
    row = _task_row(db, user_id, task_id, today)
    if row.claimed:
        db.commit()
        return list_tasks(db, user_id)
    row.progress = max(int(row.progress or 0), int(task.get("target") or 1))
    row.claimed = True
    points = apply_point_multiplier(db, user_id, int(task.get("points") or 0))
    if points > 0:
        _apply_point_delta(
            db,
            user_id,
            points,
            (str(task.get("title") or "任务奖励") + f" +{points}"),
        )
    db.commit()
    return list_tasks(db, user_id)


def adjust_points(db: Session, user_id: int, delta: int, reason: str = "") -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    change = int(delta)
    if change == 0:
        _fail("调整数量不能为 0")
    _apply_point_delta(
        db,
        user_id,
        change,
        (reason or "后台调整"),
        require_non_negative=change < 0,
    )
    db.commit()
    return point_state(db, user_id)


def list_spend_items(db: Session, user_id: int) -> dict[str, Any]:
    account = _point_account(db, user_id)
    privileges = user_privileges(db, user_id)
    db.commit()
    user = db.get(WechatMiniUser, user_id)
    config = get_config(db, user.account_id if user else 0)
    account_id = _mini_account_id(db, user.account_id if user else 0)
    groups = {
        group.id: group
        for group in db.scalars(
            select(WechatMiniUserGroup).where(WechatMiniUserGroup.account_id == account_id)
        ).all()
    }
    items = []
    for item in config.get("spend_items") or []:
        if not item.get("enabled", True):
            continue
        category = str(item.get("category") or "")
        if category == "unlock" and privileges["skip_ad"]:
            continue
        row = dict(item, affordable=account.balance >= int(item["cost"]))
        if category == "unlock":
            row["owned"] = int(unlock_bonus_total(db, user_id))
        if category == "group":
            group = groups.get(int(item.get("group_id") or 0))
            if group is None:
                continue
            days = int(item.get("days") or 7)
            row["group_name"] = group.name
            row["days"] = days
            member = db.scalar(
                select(WechatMiniUserGroupMember).where(
                    WechatMiniUserGroupMember.user_id == user_id,
                    WechatMiniUserGroupMember.group_id == group.id,
                )
            )
            if member is not None and member.expires_at is None:
                row["owned"] = True
                row["affordable"] = False
                row["desc"] = f"你已永久拥有「{group.name}」，无需兑换"
            else:
                row["desc"] = f"消耗 {item['cost']} 积分体验「{group.name}」{days} 天"
        if category == "checkin":
            row["owned"] = int(account.makeup_cards or 0)
        items.append(row)
    return {
        "balance": account.balance,
        "makeup_cards": int(account.makeup_cards or 0),
        "items": items,
    }


def spend_points(db: Session, user_id: int, item_id: str, quantity: int = 1) -> dict[str, Any]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        _fail("用户不存在")
    config = get_config(db, user.account_id or 0)
    item = next(
        (s for s in (config.get("spend_items") or []) if s["id"] == item_id),
        None,
    )
    if item is None or not item.get("enabled", True):
        _fail("兑换项不存在或已下架")
    category = str(item.get("category") or "")
    if category == "unlock" and user_privileges(db, user_id)["skip_ad"]:
        _fail("当前用户组已支持不限次数解锁")
    trial = None
    if category == "group":
        group_id = int(item.get("group_id") or 0)
        if not group_id:
            _fail("该商品未绑定用户组，请联系管理员")
        group = db.scalar(
            select(WechatMiniUserGroup).where(
                WechatMiniUserGroup.id == group_id,
                WechatMiniUserGroup.account_id == _mini_account_id(db, user.account_id or 0),
            )
        )
        if group is None:
            _fail("绑定的用户组不存在或已下线")
        existing_member = db.scalar(
            select(WechatMiniUserGroupMember).where(
                WechatMiniUserGroupMember.user_id == user_id,
                WechatMiniUserGroupMember.group_id == group_id,
            )
        )
        if existing_member is not None and existing_member.expires_at is None:
            _fail("你已永久拥有该用户组，无需兑换")
    qty = max(1, min(int(quantity or 1), 10))
    cost = item["cost"] * qty
    _apply_point_delta(
        db,
        user_id,
        -cost,
        (f"兑换{item.get('name') or '积分商品'}" + f" x{qty}"),
        require_non_negative=True,
    )
    account = _point_account(db, user_id)
    if category == "unlock":
        grant_unlock_bonus(
            db,
            user_id,
            qty,
            validity=item.get("unlock_validity") or UNLOCK_VALIDITY_PERMANENT,
        )
    elif category == "checkin":
        card_result = db.execute(
            update(WechatMiniPointAccount)
            .where(WechatMiniPointAccount.user_id == user_id)
            .values(
                makeup_cards=WechatMiniPointAccount.makeup_cards + qty,
                updated_at=shanghai_now(),
            )
        )
        if card_result.rowcount != 1:
            _fail("补签卡发放失败")
    elif category == "group":
        trial = grant_trial_group(db, user_id, int(item.get("group_id") or 0), days=int(item.get("days") or 7))
    db.commit()
    result = point_state(db, user_id)
    result["redeemed"] = {"item_id": item_id, "quantity": qty, "cost": cost}
    if trial is not None:
        result["redeemed"]["trial"] = trial
    return result


def list_point_accounts(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = (
        select(WechatMiniUser, WechatMiniPointAccount)
        .outerjoin(WechatMiniPointAccount, WechatMiniPointAccount.user_id == WechatMiniUser.id)
    )
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    if keyword.strip():
        statement = statement.where(
            WechatMiniUser.nickname.ilike(f"%{keyword.strip()}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniUser.last_login_at.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "user_id": user.id,
                "nickname": user.nickname or "",
                "avatar_url": user.avatar_url or "",
                "subject": (user.unionid_hash or user.mini_openid_hash)[:10],
                "balance": account.balance if account else 0,
                "total_earned": account.total_earned if account else 0,
            }
            for user, account in rows
        ],
    }


def _mask_hash(value: str) -> str:
    if not value:
        return ""
    return f"{value[:6]}****{value[-4:]}"


def official_follows(db: Session, user: WechatMiniUser) -> list[dict[str, Any]]:
    if not user.unionid_hash:
        return []
    rows = list(
        db.scalars(
            select(WechatSubscriber).where(
                WechatSubscriber.channel == "official",
                WechatSubscriber.unionid_hash == user.unionid_hash,
            )
        ).all()
    )
    if not rows:
        return []
    account_ids = {int(row.account_id) for row in rows}
    accounts = {
        account.id: account
        for account in db.scalars(select(WechatAccount).where(WechatAccount.id.in_(account_ids))).all()
    }
    items = []
    for row in rows:
        account = accounts.get(int(row.account_id))
        if account is None:
            continue
        items.append(
            {
                "id": account.id,
                "name": account.name,
                "account_type": account.account_type,
                "subscribed": bool(row.subscribed),
                "openid_masked": _mask_hash(row.openid_hash),
                "last_seen_at": row.last_seen_at,
            }
        )
    return sorted(items, key=lambda item: item["id"])


def _mini_user_uid(user: WechatMiniUser) -> str:
    return user.uid or f"XM{int(user.id):05d}"


def _mini_user_channel(user: WechatMiniUser) -> str:
    return "GZ" if user.unionid_hash else "XM"


def list_users(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = select(WechatMiniUser)
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    keyword = keyword.strip()
    if keyword:
        statement = statement.where(
            func.coalesce(WechatMiniUser.nickname, "").ilike(f"%{keyword}%")
            | func.coalesce(WechatMiniUser.uid, "").ilike(f"%{keyword}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    users = db.scalars(
        statement.order_by(WechatMiniUser.last_login_at.desc(), WechatMiniUser.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    user_ids = [user.id for user in users]
    accounts = {
        row.user_id: row
        for row in db.scalars(
            select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id.in_(user_ids))
        ).all()
    } if user_ids else {}
    group_rows = db.execute(
        select(WechatMiniUserGroupMember.user_id, WechatMiniUserGroup.name)
        .join(WechatMiniUserGroup, WechatMiniUserGroup.id == WechatMiniUserGroupMember.group_id)
        .where(
            WechatMiniUserGroupMember.user_id.in_(user_ids),
            active_member_clause(),
        )
    ).all() if user_ids else []
    group_map: dict[int, list[str]] = {}
    for user_id, name in group_rows:
        group_map.setdefault(user_id, []).append(name)
    checkin_counts = dict(
        db.execute(
            select(WechatMiniCheckin.user_id, func.count(WechatMiniCheckin.id))
            .where(WechatMiniCheckin.user_id.in_(user_ids))
            .group_by(WechatMiniCheckin.user_id)
        ).all()
    ) if user_ids else {}
    items = []
    for user in users:
        account = accounts.get(user.id)
        items.append(
            {
                "id": user.id,
                "uid": _mini_user_uid(user),
                "channel": _mini_user_channel(user),
                "nickname": user.nickname or "",
                "avatar_url": user.avatar_url or "",
                "login_count": int(user.login_count or 0),
                "is_reviewer": bool(user.is_reviewer),
                "last_login_at": user.last_login_at,
                "created_at": user.created_at,
                "openid_masked": _mask_hash(user.mini_openid_hash),
                "unionid_masked": _mask_hash(user.unionid_hash),
                "profile_complete": _profile_ready(db, user),
                "balance": account.balance if account else 0,
                "total_earned": account.total_earned if account else 0,
                "streak": _streak(db, user.id),
                "checkin_count": int(checkin_counts.get(user.id) or 0),
                "groups": group_map.get(user.id, []),
                "official_follow": official_follows(db, user),
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def _profile_values(db: Session, user: WechatMiniUser) -> list[dict[str, Any]]:
    from backend.app.services.wechat import mini_profile

    return mini_profile.user_custom_fields(db, user)


def _profile_ready(db: Session, user: WechatMiniUser) -> bool:
    from backend.app.services.wechat import mini_profile

    return mini_profile.profile_complete(db, user.id)


def get_user_detail(db: Session, account_id: int, user_id: int) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = select(WechatMiniUser).where(WechatMiniUser.id == user_id)
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    user = db.scalar(statement)
    if user is None:
        _fail("小程序用户不存在")
    account = _point_account(db, user_id)
    db.commit()
    checkins = db.scalars(
        select(WechatMiniCheckin)
        .where(WechatMiniCheckin.user_id == user_id)
        .order_by(WechatMiniCheckin.checkin_date.desc())
        .limit(30)
    ).all()
    logs = db.scalars(
        select(WechatMiniPointLog)
        .where(WechatMiniPointLog.user_id == user_id)
        .order_by(WechatMiniPointLog.id.desc())
        .limit(50)
    ).all()
    groups = db.execute(
        select(WechatMiniUserGroup.id, WechatMiniUserGroup.name)
        .join(WechatMiniUserGroupMember, WechatMiniUserGroupMember.group_id == WechatMiniUserGroup.id)
        .where(
            WechatMiniUserGroupMember.user_id == user_id,
            active_member_clause(),
        )
        .order_by(WechatMiniUserGroup.id.desc())
    ).all()
    unlock_rows = db.execute(
        select(WechatMiniUnlock.day_key, WechatMiniUnlock.created_at, WechatAlbumBinding.album_name)
        .outerjoin(WechatAlbumBinding, WechatAlbumBinding.id == WechatMiniUnlock.binding_id)
        .where(WechatMiniUnlock.mini_openid_hash == user.mini_openid_hash)
        .order_by(WechatMiniUnlock.created_at.desc())
        .limit(30)
    ).all()
    stay_rows = db.execute(
        select(
            WechatMiniAlbumStay.day_key,
            WechatMiniAlbumStay.channel,
            WechatMiniAlbumStay.seconds,
            WechatMiniAlbumStay.visits,
        )
        .where(WechatMiniAlbumStay.user_id == user_id)
        .order_by(WechatMiniAlbumStay.day_key.desc())
        .limit(60)
    ).all()
    stay_summary = {"miniapp_seconds": 0, "web_seconds": 0, "days": []}
    stay_days: dict[str, dict[str, Any]] = {}
    for stay_day, stay_channel, stay_seconds, stay_visits in stay_rows:
        seconds_value = int(stay_seconds or 0)
        if stay_channel == "web":
            stay_summary["web_seconds"] += seconds_value
        else:
            stay_summary["miniapp_seconds"] += seconds_value
        bucket = stay_days.setdefault(
            stay_day, {"day_key": stay_day, "miniapp_seconds": 0, "web_seconds": 0, "visits": 0}
        )
        if stay_channel == "web":
            bucket["web_seconds"] += seconds_value
        else:
            bucket["miniapp_seconds"] += seconds_value
        bucket["visits"] += int(stay_visits or 0)
    stay_summary["days"] = list(stay_days.values())[:30]
    stay_summary["total_seconds"] = stay_summary["miniapp_seconds"] + stay_summary["web_seconds"]
    return {
        "id": user.id,
        "uid": _mini_user_uid(user),
        "channel": _mini_user_channel(user),
        "nickname": user.nickname or "",
        "avatar_url": user.avatar_url or "",
        "login_count": int(user.login_count or 0),
        "is_reviewer": bool(user.is_reviewer),
        "last_login_at": user.last_login_at,
        "created_at": user.created_at,
        "openid_masked": _mask_hash(user.mini_openid_hash),
        "unionid_masked": _mask_hash(user.unionid_hash),
        "points": {
            "balance": account.balance,
            "total_earned": account.total_earned,
            "streak": _streak(db, user_id),
            "today_checked": any(item.checkin_date == shanghai_now().strftime("%Y-%m-%d") for item in checkins),
        },
        "groups": [{"id": group_id, "name": name} for group_id, name in groups],
        "official_follow": official_follows(db, user),
        "active_group_id": user.active_group_id,
        "custom_fields": _profile_values(db, user),
        "profile_complete": _profile_ready(db, user),
        "checkins": [
            {"id": item.id, "date": item.checkin_date, "points": item.points, "makeup": bool(item.makeup), "created_at": item.created_at}
            for item in checkins
        ],
        "logs": [
            {"id": item.id, "delta": item.delta, "balance_after": item.balance_after, "reason": item.reason, "created_at": item.created_at}
            for item in logs
        ],
        "unlocks": [
            {"day_key": day_key, "created_at": created_at, "album_name": album_name or ""}
            for day_key, created_at, album_name in unlock_rows
        ],
        "stay": stay_summary,
    }


def list_checkins(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = (
        select(WechatMiniCheckin, WechatMiniUser)
        .join(WechatMiniUser, WechatMiniUser.id == WechatMiniCheckin.user_id)
    )
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    keyword = keyword.strip()
    if keyword:
        statement = statement.where(
            func.coalesce(WechatMiniUser.nickname, "").ilike(f"%{keyword}%")
            | func.coalesce(WechatMiniUser.uid, "").ilike(f"%{keyword}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniCheckin.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": checkin.id,
                "user_id": user.id,
                "uid": _mini_user_uid(user),
                "nickname": user.nickname or "",
                "date": checkin.checkin_date,
                "points": int(checkin.points or 0),
                "makeup": bool(checkin.makeup),
                "created_at": checkin.created_at,
            }
            for checkin, user in rows
        ],
    }


def list_point_logs(db: Session, account_id: int, keyword: str = "", page: int = 1, page_size: int = 20) -> dict[str, Any]:
    scope = _scope_account(db, account_id)
    statement = (
        select(WechatMiniPointLog, WechatMiniUser)
        .join(WechatMiniUser, WechatMiniUser.id == WechatMiniPointLog.user_id)
    )
    if scope is not None:
        statement = statement.where(WechatMiniUser.account_id == scope)
    keyword = keyword.strip()
    if keyword:
        statement = statement.where(
            func.coalesce(WechatMiniUser.nickname, "").ilike(f"%{keyword}%")
            | func.coalesce(WechatMiniUser.uid, "").ilike(f"%{keyword}%")
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatMiniPointLog.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": log.id,
                "user_id": user.id,
                "uid": _mini_user_uid(user),
                "nickname": user.nickname or "",
                "delta": int(log.delta or 0),
                "balance_after": int(log.balance_after or 0),
                "reason": log.reason or "",
                "created_at": log.created_at,
            }
            for log, user in rows
        ],
    }


def claim_invite(db: Session, user_id: int, inviter_uid: str) -> dict[str, Any]:
    value = (inviter_uid or "").strip()
    if not value or user_id <= 0:
        return {"ok": True, "awarded": 0}
    inviter = db.scalar(select(WechatMiniUser).where(WechatMiniUser.uid == value))
    if inviter is None:
        return {"ok": True, "awarded": 0}
    if inviter.id == user_id:
        return {"ok": True, "awarded": 0}
    exists = db.scalar(
        select(WechatMiniInvite.id).where(WechatMiniInvite.invitee_id == user_id)
    )
    if exists is not None:
        return {"ok": True, "awarded": 0}
    invitee = db.get(WechatMiniUser, user_id)
    config = get_config(db, invitee.account_id if invitee else 0)
    points = apply_point_multiplier(db, inviter.id, int(config["invite_points"]))
    db.add(
        WechatMiniInvite(
            inviter_id=inviter.id,
            invitee_id=user_id,
            points=points,
        )
    )
    add_points(db, inviter.id, points, "邀请好友奖励")
    db.commit()
    return {"ok": True, "awarded": points, "inviter_uid": inviter.uid}
