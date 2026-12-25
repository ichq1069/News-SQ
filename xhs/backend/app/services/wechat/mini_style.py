from __future__ import annotations

import re
import secrets
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.services.wechat.mini_frame_geometry import frame_image_geometry
from backend.app.models import (
    WechatMiniCheckin,
    WechatMiniFrame,
    WechatMiniGrowthConfig,
    WechatMiniInvite,
    WechatMiniMedal,
    WechatMiniPointAccount,
    WechatMiniPointLog,
    WechatMiniTaskProgress,
    WechatMiniUser,
    WechatMiniUserFrame,
    WechatMiniUserMedal,
)

RULE_LABELS = {
    "manual": "手动/任务/商城获得",
    "birth_days": "注册天数达到",
    "checkin_streak": "连续签到达到",
    "checkin_total": "累计签到达到",
    "points_earned": "累计获得积分达到",
    "invite_count": "邀请好友达到",
    "task_count": "完成任务达到",
}
RULE_TYPES = set(RULE_LABELS)
UNLOCK_LABELS = {
    "free": "免费领取",
    "points": "积分兑换",
    "medal": "勋章解锁",
}
FRAME_KINDS = {"css", "image"}
CSS_CLASS_PATTERN = re.compile(r"^[a-z0-9-]{1,32}$")
FRAME_STYLE_MODES = {"solid", "gradient"}
FRAME_STYLE_ANIMS = {"none", "spin", "pulse", "spin_pulse"}
FRAME_EMBLEM_POSITIONS = {
    "top",
    "top-right",
    "right",
    "bottom-right",
    "bottom",
    "bottom-left",
    "left",
    "top-left",
    "all",
}
HEX_COLOR_PATTERN = re.compile(r"^#[0-9a-f]{6}$")

DEFAULT_MEDALS = [
    {
        "code": "newcomer",
        "name": "初来乍到",
        "description": "首次打开小程序即可获得",
        "icon": "medalfill",
        "color": "#1878f3",
        "rule_type": "birth_days",
        "rule_value": 0,
        "sort_order": 10,
    },
    {
        "code": "checkin7",
        "name": "签到新星",
        "description": "连续签到 7 天",
        "icon": "calendarfill",
        "color": "#2bb673",
        "rule_type": "checkin_streak",
        "rule_value": 7,
        "sort_order": 20,
    },
    {
        "code": "checkin30",
        "name": "签到达人",
        "description": "连续签到 30 天",
        "icon": "crownfill",
        "color": "#f6a623",
        "rule_type": "checkin_streak",
        "rule_value": 30,
        "sort_order": 30,
    },
    {
        "code": "points500",
        "name": "积分能手",
        "description": "累计获得 500 积分",
        "icon": "presentfill",
        "color": "#7c5cff",
        "rule_type": "points_earned",
        "rule_value": 500,
        "sort_order": 40,
    },
    {
        "code": "points2000",
        "name": "积分大亨",
        "description": "累计获得 2000 积分",
        "icon": "vipcard",
        "color": "#e8478b",
        "rule_type": "points_earned",
        "rule_value": 2000,
        "sort_order": 50,
    },
    {
        "code": "invite3",
        "name": "邀请达人",
        "description": "成功邀请 3 位好友",
        "icon": "communityfill",
        "color": "#12b7f5",
        "rule_type": "invite_count",
        "rule_value": 3,
        "sort_order": 60,
    },
]

DEFAULT_FRAMES = [
    {
        "code": "classic",
        "name": "经典白",
        "kind": "css",
        "css_class": "frame-classic",
        "price_points": 0,
        "unlock_type": "free",
        "sort_order": 10,
    },
    {
        "code": "gold",
        "name": "鎏金",
        "kind": "css",
        "css_class": "frame-gold",
        "price_points": 200,
        "unlock_type": "points",
        "sort_order": 20,
    },
    {
        "code": "neon",
        "name": "霓虹",
        "kind": "css",
        "css_class": "frame-neon",
        "price_points": 300,
        "unlock_type": "points",
        "sort_order": 30,
    },
    {
        "code": "sakura",
        "name": "樱花",
        "kind": "css",
        "css_class": "frame-sakura",
        "price_points": 400,
        "unlock_type": "points",
        "sort_order": 40,
    },
    {
        "code": "ocean",
        "name": "海洋",
        "kind": "css",
        "css_class": "frame-ocean",
        "price_points": 500,
        "unlock_type": "points",
        "sort_order": 50,
    },
    {
        "code": "star",
        "name": "星耀",
        "kind": "css",
        "css_class": "frame-star",
        "price_points": 0,
        "unlock_type": "medal",
        "unlock_medal_code": "checkin7",
        "sort_order": 60,
    },
]


def _fail(message: str) -> None:
    raise ValueError(message)


def _clean_text(value: Any, limit: int, default: str = "") -> str:
    return str(value or default).strip()[:limit]


def _clean_color(value: Any, default: str = "#1878f3") -> str:
    raw = str(value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3,8}", raw):
        return raw.lower()
    return default


def _clean_code(value: Any, prefix: str) -> str:
    raw = str(value or "").strip().lower()
    raw = re.sub(r"[^a-z0-9_-]", "", raw)[:32]
    if not raw:
        raw = prefix + secrets.token_hex(3)
    return raw


def _clean_css_class(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return ""
    if not raw.startswith("frame-"):
        raw = "frame-" + raw
    if not CSS_CLASS_PATTERN.fullmatch(raw):
        _fail("样式类名只能包含小写字母、数字和连字符")
    return raw


def _clean_hex_color(value: Any, default: str = "") -> str:
    text = str(value or "").strip().lower()
    if len(text) == 4 and text.startswith("#"):
        text = "#" + "".join(ch * 2 for ch in text[1:])
    if HEX_COLOR_PATTERN.fullmatch(text):
        return text
    return default


def _clean_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _normalize_frame_style(raw: Any, *, strict: bool = True) -> Optional[dict[str, Any]]:
    """规范化头像框 CSS 参数：纯色/渐变环 + 光晕，全部由小程序内联样式渲染。"""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        if strict:
            _fail("样式参数格式不正确")
        return None
    raw_colors = raw.get("colors")
    if not isinstance(raw_colors, list):
        raw_colors = [raw.get("color")] if raw.get("color") else []
    colors: list[str] = []
    for item in raw_colors:
        color = _clean_hex_color(item)
        if color and color not in colors:
            colors.append(color)
        if len(colors) >= 3:
            break
    if not colors:
        if strict:
            _fail("请设置有效的头像框颜色（#RRGGBB）")
        colors = ["#f6b23f"]
    mode = str(raw.get("mode") or "solid").strip().lower()
    if mode not in FRAME_STYLE_MODES:
        mode = "solid"
    if mode == "gradient" and len(colors) < 2:
        mode = "solid"
    glow_input = raw.get("glow")
    glow = _clean_hex_color(glow_input)
    if strict and str(glow_input or "").strip() and not glow:
        _fail("光晕颜色格式应为 #RRGGBB 或留空")
    anim = str(raw.get("anim") or "none").strip().lower()
    if anim not in FRAME_STYLE_ANIMS:
        anim = "none"
    emblem = _clean_text(raw.get("emblem"), 12)
    emblem_pos = str(raw.get("emblem_pos") or "bottom-right").strip().lower()
    if emblem_pos not in FRAME_EMBLEM_POSITIONS:
        emblem_pos = "bottom-right"
    emblem_color = _clean_hex_color(raw.get("emblem_color"), "#ffffff")
    emblem_bg_input = raw.get("emblem_bg")
    emblem_bg = _clean_hex_color(emblem_bg_input)
    if strict and str(emblem_bg_input or "").strip() and not emblem_bg:
        _fail("徽章底色格式应为 #RRGGBB 或留空")
    return {
        "mode": mode,
        "colors": colors[:3],
        "angle": _clean_int(raw.get("angle"), 135, 0, 360),
        "width": _clean_int(raw.get("width"), 6, 2, 20),
        "glow": glow,
        "glow_blur": _clean_int(raw.get("glow_blur"), 24, 0, 80),
        "glow_alpha": _clean_int(raw.get("glow_alpha"), 55, 0, 100),
        "dashed": bool(raw.get("dashed")) and mode == "solid",
        "anim": anim,
        "anim_speed": _clean_int(raw.get("anim_speed"), 6, 1, 20),
        "emblem": emblem,
        "emblem_pos": emblem_pos,
        "emblem_size": _clean_int(raw.get("emblem_size"), 36, 20, 60),
        "emblem_color": emblem_color,
        "emblem_bg": emblem_bg,
    }


def _account_id_for_user(db: Session, user: WechatMiniUser) -> int:
    from backend.app.services.wechat.mini_growth import _mini_account_id

    return int(_mini_account_id(db, user.account_id or 0))


def _get_growth_config_row(db: Session, account_id: int) -> WechatMiniGrowthConfig:
    row = db.scalar(
        select(WechatMiniGrowthConfig).where(WechatMiniGrowthConfig.account_id == account_id)
    )
    if row is None:
        row = WechatMiniGrowthConfig(account_id=account_id, config={})
        db.add(row)
        db.flush()
    return row


def ensure_defaults(db: Session, account_id: int) -> None:
    account_id = int(account_id or 0)
    row = _get_growth_config_row(db, account_id)
    config = dict(row.config or {})
    if config.get("style_seeded"):
        return
    for item in DEFAULT_MEDALS:
        db.add(WechatMiniMedal(account_id=account_id, enabled=True, **item))
    db.flush()
    medal_ids = {
        medal.code: medal.id
        for medal in db.scalars(
            select(WechatMiniMedal).where(WechatMiniMedal.account_id == account_id)
        ).all()
    }
    for item in DEFAULT_FRAMES:
        payload = dict(item)
        medal_code = payload.pop("unlock_medal_code", "")
        payload["unlock_medal_id"] = medal_ids.get(medal_code, 0)
        db.add(WechatMiniFrame(account_id=account_id, enabled=True, **payload))
    config["style_seeded"] = True
    row.config = config
    db.commit()


def _stats(db: Session, user: WechatMiniUser) -> dict[str, int]:
    created_at = user.created_at
    birth_days = 0
    if created_at is not None:
        try:
            birth_days = max(0, (shanghai_now() - created_at).days)
        except TypeError:
            birth_days = 0
    account = db.scalar(
        select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user.id)
    )
    streak = 0
    checkin_total = 0
    try:
        from backend.app.services.wechat.mini_growth import _streak

        streak = int(_streak(db, user.id))
    except Exception:
        streak = 0
    checkin_total = int(
        db.scalar(
            select(func.count(WechatMiniCheckin.id)).where(WechatMiniCheckin.user_id == user.id)
        )
        or 0
    )
    invite_count = int(
        db.scalar(
            select(func.count(WechatMiniInvite.id)).where(WechatMiniInvite.inviter_id == user.id)
        )
        or 0
    )
    task_count = int(
        db.scalar(
            select(func.count(WechatMiniTaskProgress.id)).where(
                WechatMiniTaskProgress.user_id == user.id,
                WechatMiniTaskProgress.claimed.is_(True),
            )
        )
        or 0
    )
    return {
        "birth_days": birth_days,
        "checkin_streak": streak,
        "checkin_total": checkin_total,
        "points_earned": int(account.total_earned or 0) if account else 0,
        "invite_count": invite_count,
        "task_count": task_count,
    }


def _grant(db: Session, user_id: int, medal_id: int, source: str) -> Optional[WechatMiniUserMedal]:
    if medal_id <= 0:
        return None
    exists = db.scalar(
        select(WechatMiniUserMedal).where(
            WechatMiniUserMedal.user_id == user_id,
            WechatMiniUserMedal.medal_id == medal_id,
        )
    )
    if exists is not None:
        return exists
    row = WechatMiniUserMedal(user_id=user_id, medal_id=medal_id, source=source[:16] or "manual")
    db.add(row)
    db.flush()
    return row


def grant_medal(db: Session, user_id: int, medal_id: int, source: str = "manual") -> bool:
    user = db.get(WechatMiniUser, user_id)
    medal = db.get(WechatMiniMedal, medal_id)
    if user is None or medal is None:
        return False
    if int(medal.account_id or 0) != _account_id_for_user(db, user):
        return False
    row = _grant(db, user_id, medal_id, source)
    return row is not None


def evaluate_medals(db: Session, user: WechatMiniUser) -> dict[int, WechatMiniUserMedal]:
    account_id = _account_id_for_user(db, user)
    ensure_defaults(db, account_id)
    stats = _stats(db, user)
    medals = db.scalars(
        select(WechatMiniMedal).where(
            WechatMiniMedal.account_id == account_id,
            WechatMiniMedal.enabled.is_(True),
        )
    ).all()
    granted = {
        row.medal_id: row
        for row in db.scalars(
            select(WechatMiniUserMedal).where(WechatMiniUserMedal.user_id == user.id)
        ).all()
    }
    changed = False
    for medal in medals:
        rule = medal.rule_type if medal.rule_type in RULE_TYPES else "manual"
        if rule == "manual":
            continue
        current = int(stats.get(rule, 0))
        if current >= int(medal.rule_value or 0) and medal.id not in granted:
            row = _grant(db, user.id, medal.id, "auto")
            if row is not None:
                granted[medal.id] = row
                changed = True
    if changed:
        db.commit()
    return granted


def _granted_medal_ids(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(
            select(WechatMiniUserMedal.medal_id).where(WechatMiniUserMedal.user_id == user_id)
        ).all()
    )


def _owned_frame_ids(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(
            select(WechatMiniUserFrame.frame_id).where(WechatMiniUserFrame.user_id == user_id)
        ).all()
    )


def _frame_owned(
    frame: WechatMiniFrame,
    owned_ids: set[int],
    medal_ids: set[int],
) -> bool:
    if frame.unlock_type == "free":
        return True
    if frame.unlock_type == "points":
        return frame.id in owned_ids or int(frame.price_points or 0) <= 0
    if frame.unlock_type == "medal":
        return int(frame.unlock_medal_id or 0) in medal_ids
    return False


def _medal_payload(
    medal: WechatMiniMedal,
    granted: Optional[WechatMiniUserMedal],
    stats: dict[str, int],
) -> dict[str, Any]:
    rule = medal.rule_type if medal.rule_type in RULE_TYPES else "manual"
    target = int(medal.rule_value or 0)
    progress = int(stats.get(rule, 0)) if rule in stats else 0
    return {
        "id": medal.id,
        "code": medal.code,
        "name": medal.name,
        "description": medal.description or "",
        "icon": medal.icon or "medalfill",
        "image_url": medal.image_url or "",
        "color": medal.color or "#1878f3",
        "rule_type": rule,
        "rule_value": target,
        "rule_label": RULE_LABELS.get(rule, RULE_LABELS["manual"]),
        "progress": min(progress, target) if target > 0 else progress,
        "percent": int(round(min(progress, target) * 100 / target)) if target > 0 else (100 if granted else 0),
        "unlocked": granted is not None,
        "granted_at": granted.created_at.strftime("%Y-%m-%d %H:%M") if granted and granted.created_at else "",
    }


def _frame_payload(
    frame: WechatMiniFrame,
    owned: bool,
    equipped: bool,
    medal_name: str = "",
) -> dict[str, Any]:
    return {
        "id": frame.id,
        "code": frame.code,
        "name": frame.name,
        "kind": frame.kind or "css",
        "css_class": frame.css_class or "",
        "image_url": frame.image_url or "",
        "style": frame.style_params or None,
        "image_geometry": (
            frame_image_geometry(frame.image_url)
            if (frame.kind or "") == "image" and frame.image_url
            else None
        ),
        "price_points": int(frame.price_points or 0),
        "unlock_type": frame.unlock_type or "free",
        "unlock_label": UNLOCK_LABELS.get(frame.unlock_type or "free", "免费领取"),
        "unlock_medal_id": int(frame.unlock_medal_id or 0),
        "unlock_medal_name": medal_name,
        "owned": owned,
        "equipped": equipped,
    }


def style_payload(db: Session, user: WechatMiniUser) -> dict[str, Any]:
    account_id = _account_id_for_user(db, user)
    ensure_defaults(db, account_id)
    granted = evaluate_medals(db, user)
    stats = _stats(db, user)
    medals = db.scalars(
        select(WechatMiniMedal)
        .where(
            WechatMiniMedal.account_id == account_id,
            WechatMiniMedal.enabled.is_(True),
        )
        .order_by(WechatMiniMedal.sort_order, WechatMiniMedal.id)
    ).all()
    medal_map = {medal.id: medal for medal in medals}
    frames = db.scalars(
        select(WechatMiniFrame)
        .where(
            WechatMiniFrame.account_id == account_id,
            WechatMiniFrame.enabled.is_(True),
        )
        .order_by(WechatMiniFrame.sort_order, WechatMiniFrame.id)
    ).all()
    medal_ids = _granted_medal_ids(db, user.id)
    owned_ids = _owned_frame_ids(db, user.id)
    equipped_id = int(user.avatar_frame_id or 0)
    frame_rows = []
    for frame in frames:
        medal_name = ""
        if frame.unlock_medal_id:
            medal = medal_map.get(int(frame.unlock_medal_id))
            medal_name = medal.name if medal else ""
        frame_rows.append(
            _frame_payload(
                frame,
                _frame_owned(frame, owned_ids, medal_ids),
                frame.id == equipped_id,
                medal_name,
            )
        )
    equipped = next((row for row in frame_rows if row["equipped"]), None)
    account = db.scalar(
        select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user.id)
    )
    unlocked_medals = sum(1 for row in medals if row.id in granted)
    return {
        "balance": int(account.balance or 0) if account else 0,
        "medals": [_medal_payload(medal, granted.get(medal.id), stats) for medal in medals],
        "medal_total": len(medals),
        "medal_unlocked": unlocked_medals,
        "frames": frame_rows,
        "equipped_frame": equipped,
    }


def equip_frame(db: Session, user: WechatMiniUser, frame_id: int) -> dict[str, Any]:
    account_id = _account_id_for_user(db, user)
    ensure_defaults(db, account_id)
    frame = db.scalar(
        select(WechatMiniFrame).where(
            WechatMiniFrame.id == int(frame_id or 0),
            WechatMiniFrame.account_id == account_id,
            WechatMiniFrame.enabled.is_(True),
        )
    )
    if frame is None:
        _fail("头像框不存在或已下架")
    if not _frame_owned(frame, _owned_frame_ids(db, user.id), _granted_medal_ids(db, user.id)):
        _fail("尚未解锁该头像框")
    user.avatar_frame_id = frame.id
    db.commit()
    return style_payload(db, user)


def buy_frame(db: Session, user: WechatMiniUser, frame_id: int) -> dict[str, Any]:
    account_id = _account_id_for_user(db, user)
    ensure_defaults(db, account_id)
    frame = db.scalar(
        select(WechatMiniFrame).where(
            WechatMiniFrame.id == int(frame_id or 0),
            WechatMiniFrame.account_id == account_id,
            WechatMiniFrame.enabled.is_(True),
        )
    )
    if frame is None:
        _fail("头像框不存在或已下架")
    if frame.unlock_type != "points":
        _fail("该头像框不支持积分兑换")
    if _frame_owned(frame, _owned_frame_ids(db, user.id), _granted_medal_ids(db, user.id)):
        _fail("你已拥有该头像框")
    price = max(0, int(frame.price_points or 0))
    account = db.scalar(
        select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user.id)
    )
    if account is None:
        account = WechatMiniPointAccount(user_id=user.id)
        db.add(account)
        db.flush()
    if int(account.balance or 0) < price:
        _fail(f"积分不足，需要 {price} 积分，当前 {int(account.balance or 0)}")
    account.balance = int(account.balance or 0) - price
    db.add(
        WechatMiniPointLog(
            user_id=user.id,
            delta=-price,
            balance_after=account.balance,
            reason=f"兑换头像框「{frame.name}」"[:64],
        )
    )
    db.add(WechatMiniUserFrame(user_id=user.id, frame_id=frame.id, source="points"))
    user.avatar_frame_id = frame.id
    db.commit()
    return style_payload(db, user)


def frame_for_profile(db: Session, user: WechatMiniUser) -> Optional[dict[str, Any]]:
    if not user.avatar_frame_id:
        return None
    frame = db.get(WechatMiniFrame, int(user.avatar_frame_id))
    if frame is None or not frame.enabled:
        return None
    medal_name = ""
    if frame.unlock_medal_id:
        medal = db.get(WechatMiniMedal, int(frame.unlock_medal_id))
        medal_name = medal.name if medal else ""
    return _frame_payload(frame, True, True, medal_name)


def _medal_row(db: Session, account_id: int, medal_id: int) -> WechatMiniMedal:
    row = db.scalar(
        select(WechatMiniMedal).where(
            WechatMiniMedal.id == int(medal_id or 0),
            WechatMiniMedal.account_id == int(account_id or 0),
        )
    )
    if row is None:
        _fail("勋章不存在")
    return row


def list_medals(db: Session, account_id: int) -> dict[str, Any]:
    ensure_defaults(db, account_id)
    rows = db.scalars(
        select(WechatMiniMedal)
        .where(WechatMiniMedal.account_id == int(account_id or 0))
        .order_by(WechatMiniMedal.sort_order, WechatMiniMedal.id)
    ).all()
    grant_counts = {
        medal_id: count
        for medal_id, count in db.execute(
            select(WechatMiniUserMedal.medal_id, func.count(WechatMiniUserMedal.id))
            .where(WechatMiniUserMedal.medal_id.in_([row.id for row in rows] or [0]))
            .group_by(WechatMiniUserMedal.medal_id)
        ).all()
    }
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "description": row.description or "",
                "icon": row.icon or "medalfill",
                "image_url": row.image_url or "",
                "color": row.color or "#1878f3",
                "rule_type": row.rule_type,
                "rule_value": int(row.rule_value or 0),
                "enabled": bool(row.enabled),
                "sort_order": int(row.sort_order or 0),
                "granted_count": int(grant_counts.get(row.id, 0)),
            }
            for row in rows
        ]
    }


def create_medal(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_defaults(db, account_id)
    name = _clean_text(payload.get("name"), 32)
    if not name:
        _fail("请填写勋章名称")
    code = _clean_code(payload.get("code"), "m_")
    if db.scalar(
        select(WechatMiniMedal.id).where(
            WechatMiniMedal.account_id == int(account_id or 0),
            WechatMiniMedal.code == code,
        )
    ):
        _fail("勋章标识已存在")
    rule_type = str(payload.get("rule_type") or "manual")
    if rule_type not in RULE_TYPES:
        _fail("解锁规则不合法")
    row = WechatMiniMedal(
        account_id=int(account_id or 0),
        code=code,
        name=name,
        description=_clean_text(payload.get("description"), 128),
        icon=_clean_text(payload.get("icon"), 32, "medalfill") or "medalfill",
        image_url=_clean_text(payload.get("image_url"), 512),
        color=_clean_color(payload.get("color")),
        rule_type=rule_type,
        rule_value=max(0, int(payload.get("rule_value") or 0)),
        enabled=bool(payload.get("enabled", True)),
        sort_order=int(payload.get("sort_order") or 0),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return list_medals(db, account_id)


def update_medal(db: Session, account_id: int, medal_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = _medal_row(db, account_id, medal_id)
    if "name" in payload:
        name = _clean_text(payload.get("name"), 32)
        if not name:
            _fail("请填写勋章名称")
        row.name = name
    if "description" in payload:
        row.description = _clean_text(payload.get("description"), 128)
    if "icon" in payload:
        row.icon = _clean_text(payload.get("icon"), 32, "medalfill") or "medalfill"
    if "image_url" in payload:
        row.image_url = _clean_text(payload.get("image_url"), 512)
    if "color" in payload:
        row.color = _clean_color(payload.get("color"))
    if "rule_type" in payload:
        rule_type = str(payload.get("rule_type") or "manual")
        if rule_type not in RULE_TYPES:
            _fail("解锁规则不合法")
        row.rule_type = rule_type
    if "rule_value" in payload:
        row.rule_value = max(0, int(payload.get("rule_value") or 0))
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
    if "sort_order" in payload:
        row.sort_order = int(payload.get("sort_order") or 0)
    db.commit()
    return list_medals(db, account_id)


def delete_medal(db: Session, account_id: int, medal_id: int) -> None:
    row = _medal_row(db, account_id, medal_id)
    frames = db.scalars(
        select(WechatMiniFrame).where(WechatMiniFrame.unlock_medal_id == row.id)
    ).all()
    for frame in frames:
        frame.unlock_medal_id = 0
        if frame.unlock_type == "medal":
            frame.unlock_type = "free"
    for grant in db.scalars(
        select(WechatMiniUserMedal).where(WechatMiniUserMedal.medal_id == row.id)
    ).all():
        db.delete(grant)
    db.delete(row)
    db.commit()


def list_frames(db: Session, account_id: int) -> dict[str, Any]:
    ensure_defaults(db, account_id)
    rows = db.scalars(
        select(WechatMiniFrame)
        .where(WechatMiniFrame.account_id == int(account_id or 0))
        .order_by(WechatMiniFrame.sort_order, WechatMiniFrame.id)
    ).all()
    medals = {
        medal.id: medal.name
        for medal in db.scalars(
            select(WechatMiniMedal).where(WechatMiniMedal.account_id == int(account_id or 0))
        ).all()
    }
    owned_counts = {
        frame_id: count
        for frame_id, count in db.execute(
            select(WechatMiniUserFrame.frame_id, func.count(WechatMiniUserFrame.id))
            .where(WechatMiniUserFrame.frame_id.in_([row.id for row in rows] or [0]))
            .group_by(WechatMiniUserFrame.frame_id)
        ).all()
    }
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "kind": row.kind,
                "css_class": row.css_class or "",
                "image_url": row.image_url or "",
                "style": row.style_params or None,
                "image_geometry": (
                    frame_image_geometry(row.image_url)
                    if (row.kind or "") == "image" and row.image_url
                    else None
                ),
                "price_points": int(row.price_points or 0),
                "unlock_type": row.unlock_type,
                "unlock_medal_id": int(row.unlock_medal_id or 0),
                "unlock_medal_name": medals.get(int(row.unlock_medal_id or 0), ""),
                "enabled": bool(row.enabled),
                "sort_order": int(row.sort_order or 0),
                "owned_count": int(owned_counts.get(row.id, 0)),
            }
            for row in rows
        ]
    }


def _validate_frame_payload(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    kind = str(payload.get("kind") or "css")
    if kind not in FRAME_KINDS:
        _fail("头像框类型不合法")
    unlock_type = str(payload.get("unlock_type") or "free")
    if unlock_type not in UNLOCK_LABELS:
        _fail("解锁方式不合法")
    unlock_medal_id = int(payload.get("unlock_medal_id") or 0)
    if unlock_type == "medal":
        if unlock_medal_id <= 0:
            _fail("请选择解锁所需勋章")
        medal = db.scalar(
            select(WechatMiniMedal).where(
                WechatMiniMedal.id == unlock_medal_id,
                WechatMiniMedal.account_id == int(account_id or 0),
            )
        )
        if medal is None:
            _fail("解锁勋章不存在")
    else:
        unlock_medal_id = 0
    css_class = _clean_css_class(payload.get("css_class")) if kind == "css" else ""
    image_url = _clean_text(payload.get("image_url"), 512) if kind == "image" else ""
    style_params = _normalize_frame_style(payload.get("style")) if kind == "css" else None
    if style_params is not None:
        css_class = ""
    if kind == "css" and not css_class and style_params is None:
        _fail("请填写 CSS 样式类名或设置样式参数")
    if kind == "image" and not image_url:
        _fail("请上传头像框图片")
    return {
        "kind": kind,
        "css_class": css_class,
        "image_url": image_url,
        "style_params": style_params,
        "unlock_type": unlock_type,
        "unlock_medal_id": unlock_medal_id,
        "price_points": max(0, int(payload.get("price_points") or 0)),
    }


def create_frame(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_defaults(db, account_id)
    name = _clean_text(payload.get("name"), 32)
    if not name:
        _fail("请填写头像框名称")
    code = _clean_code(payload.get("code"), "f_")
    if db.scalar(
        select(WechatMiniFrame.id).where(
            WechatMiniFrame.account_id == int(account_id or 0),
            WechatMiniFrame.code == code,
        )
    ):
        _fail("头像框标识已存在")
    data = _validate_frame_payload(db, account_id, payload)
    row = WechatMiniFrame(
        account_id=int(account_id or 0),
        code=code,
        name=name,
        enabled=bool(payload.get("enabled", True)),
        sort_order=int(payload.get("sort_order") or 0),
        **data,
    )
    db.add(row)
    db.commit()
    return list_frames(db, account_id)


def update_frame(db: Session, account_id: int, frame_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.scalar(
        select(WechatMiniFrame).where(
            WechatMiniFrame.id == int(frame_id or 0),
            WechatMiniFrame.account_id == int(account_id or 0),
        )
    )
    if row is None:
        _fail("头像框不存在")
    data = _validate_frame_payload(
        db,
        account_id,
        {
            "kind": payload.get("kind", row.kind),
            "css_class": payload.get("css_class", row.css_class),
            "image_url": payload.get("image_url", row.image_url),
            "style": payload.get("style", row.style_params),
            "unlock_type": payload.get("unlock_type", row.unlock_type),
            "unlock_medal_id": payload.get("unlock_medal_id", row.unlock_medal_id),
            "price_points": payload.get("price_points", row.price_points),
        },
    )
    if "name" in payload:
        name = _clean_text(payload.get("name"), 32)
        if not name:
            _fail("请填写头像框名称")
        row.name = name
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
    if "sort_order" in payload:
        row.sort_order = int(payload.get("sort_order") or 0)
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    return list_frames(db, account_id)


def delete_frame(db: Session, account_id: int, frame_id: int) -> None:
    row = db.scalar(
        select(WechatMiniFrame).where(
            WechatMiniFrame.id == int(frame_id or 0),
            WechatMiniFrame.account_id == int(account_id or 0),
        )
    )
    if row is None:
        _fail("头像框不存在")
    for grant in db.scalars(
        select(WechatMiniUserFrame).where(WechatMiniUserFrame.frame_id == row.id)
    ).all():
        db.delete(grant)
    for user in db.scalars(
        select(WechatMiniUser).where(WechatMiniUser.avatar_frame_id == row.id)
    ).all():
        user.avatar_frame_id = 0
    db.delete(row)
    db.commit()


def generate_ai_frame_style(
    db: Session,
    account_id: int,
    *,
    name: str,
    hint: str = "",
) -> dict[str, Any]:
    """用默认文本模型按名称/描述生成头像框 CSS 参数（不生成图片）。"""
    from backend.app.models import User, WechatAccount
    from backend.app.services.wechat import drafts

    label = _clean_text(name, 32)
    if not label:
        _fail("请先填写头像框名称")
    account = db.get(WechatAccount, int(account_id or 0))
    user = db.get(User, account.user_id) if account is not None else None
    if user is None:
        _fail("小程序账号不存在")
    config, api_key = drafts._get_default_text_model(db, user)
    if config is None:
        _fail("未配置默认文本模型，无法 AI 生成")
    prompt = (
        "你是小程序头像框视觉设计师。请根据头像框名称和补充描述，生成一组圆形头像框的 CSS 参数，"
        "只输出一个 JSON 对象，不要代码块或解释，格式："
        '{"mode":"solid|gradient","colors":["#RRGGBB"],"angle":135,"width":9,'
        '"glow":"#RRGGBB","glow_blur":24,"glow_alpha":42,"dashed":false,'
        '"anim":"none|spin|pulse|spin_pulse","anim_speed":6,'
        '"emblem":"","emblem_pos":"top|top-right|right|bottom-right|bottom|bottom-left|left|top-left|all",'
        '"emblem_size":40,"emblem_color":"#ffffff","emblem_bg":""}\n'
        "要求：\n"
        "1. 优先 mode=gradient，colors 给 2-3 个同色系、有明显明暗层次的 #RRGGBB 颜色（例如鎏金 #b8860b、#ffd700、#fff1a8；星夜 #4c1d95、#7c3aed、#a5b4fc；青蓝 #0e7490、#22d3ee、#cffafe），避免两种颜色过于接近；mode=solid 时只给 1 个主色；\n"
        "2. angle 为渐变角度 0-360（常用 120-150）；width 为环宽 2-20，推荐 7-11；\n"
        "3. glow 为光晕颜色（#RRGGBB，可为空字符串表示不要光晕）；glow_blur 0-80，推荐 18-28；glow_alpha 0-100，推荐 32-48，不要做刺眼的大红大橙光晕；\n"
        "4. dashed 仅纯色模式可为 true；anim 为动效（none/spin/pulse/spin_pulse），anim_speed 1-20 秒，推荐 4-8；\n"
        "5. emblem 为可选徽章文字（推荐单个汉字或简洁符号，如 龙、凤、星、月、花、墨、冠、王、✦、❀、⚔、✧，不要用 ☀ 之类天气 emoji，留空表示不加徽章）；emblem_pos 推荐 top 或 bottom-right（all 为四向环绕，通常过于花哨）；emblem_size 20-60，推荐 34-42；emblem_color 推荐 #ffffff 或 #fff8dc；emblem_bg 保持空字符串（前端会用主色生成深色金属徽章底，保证白字清晰）；\n"
        "6. 整体风格要精致、有质感、高级：避免平涂纯色加刺眼光晕；可按名称气质选择合适动效与徽章。\n"
        f"头像框名称：{label}；补充描述：{_clean_text(hint, 80) or '无'}。"
    )
    try:
        raw = drafts._ai_chat_raw(config, api_key, prompt, max_tokens=240, temperature=0.6, timeout=45)
    except Exception as exc:  # noqa: BLE001
        _fail(f"AI 生成失败：{exc}")
    data = drafts._parse_ai_json_object(str(raw or ""))
    if not isinstance(data, dict) or not data:
        _fail("AI 返回内容无法解析，请重试")
    style = _normalize_frame_style(data, strict=False)
    return {"style": style, "raw": str(raw or "").strip()[:300]}


def _process_ai_frame_image(content: bytes) -> bytes:
    """把 AI 生成的洋红底圆环图处理成透明 PNG，并裁成居中的正方形 512px 素材。"""
    import io

    from PIL import Image, ImageChops, ImageDraw

    image = Image.open(io.BytesIO(content))
    image.load()
    rgba = image.convert("RGBA")
    r, g, b, a = rgba.split()
    min_rb = ImageChops.darker(r, b)
    magenta = ImageChops.subtract(min_rb, g)
    lut = [
        255 if i <= 55 else (0 if i > 85 else int(round((85 - i) / 30 * 255)))
        for i in range(256)
    ]
    alpha = ImageChops.multiply(a, magenta.point(lut))
    width, height = rgba.size
    center_x, center_y = width // 2, height // 2
    if alpha.getpixel((center_x, center_y)) > 32:
        radius = int(round(min(width, height) * 0.30))
        ImageDraw.Draw(alpha).ellipse(
            (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
            fill=0,
        )
    bbox = alpha.getbbox()
    if not bbox:
        raise ValueError("未识别到有效的头像框图案")
    content_w, content_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad = max(8, int(round(max(content_w, content_h) * 0.02)))
    side = max(content_w, content_h) + pad * 2
    cleaned = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    cropped_rgba = Image.merge("RGBA", (r.crop(bbox), g.crop(bbox), b.crop(bbox), alpha.crop(bbox)))
    cleaned.paste(cropped_rgba, ((side - content_w) // 2, (side - content_h) // 2))
    max_side = 512
    if max(cleaned.size) > max_side:
        cleaned = cleaned.resize((max_side, max_side), Image.LANCZOS)
    out = io.BytesIO()
    cleaned.save(out, format="PNG", optimize=True)
    data = out.getvalue()
    if len(data) > 2 * 1024 * 1024:
        cleaned = cleaned.resize((384, 384), Image.LANCZOS)
        out = io.BytesIO()
        cleaned.save(out, format="PNG", optimize=True)
        data = out.getvalue()
    return data


def generate_ai_frame_image(
    db: Session,
    account_id: int,
    *,
    name: str,
    hint: str = "",
) -> dict[str, Any]:
    """用默认图片模型按名称/描述生成圆形头像框 PNG（自动抠图 + 透明中心圆）。"""
    import base64
    import os

    import requests
    from backend.app.core.security import decrypt_text
    from backend.app.models import ModelConfig, User, WechatAccount
    from backend.app.services.ai_service import OpenAICompatibleImageClient
    from backend.app.services.wechat import mini_assets

    label = _clean_text(name, 32)
    if not label:
        _fail("请先填写头像框名称")
    account = db.get(WechatAccount, int(account_id or 0))
    user = db.get(User, account.user_id) if account is not None else None
    if user is None:
        _fail("小程序账号不存在")
    config = db.scalars(
        select(ModelConfig)
        .where(ModelConfig.user_id == user.id, ModelConfig.model_type == "image")
        .order_by(ModelConfig.is_default.desc(), ModelConfig.id.asc())
    ).first()
    if config is None:
        _fail("未配置图片模型，无法 AI 生成图片框")
    api_key = decrypt_text(config.encrypted_api_key) if config.encrypted_api_key else ""
    hint_text = _clean_text(hint, 200)
    prompt = (
        "设计一枚圆形头像框装饰素材，正面平视：整体是占满正方形画面的完整环形边框，"
        "圆环外缘接近画面边缘，内缘留出一个大的圆形镂空（内圆直径约为画面直径的 70%，环宽适中偏细，避免过厚显笨重）。"
    )
    if hint_text:
        prompt += (
            f"圆环的画面设计要求：{hint_text}。请把这些元素沿圆环自然排布成完整闭环"
            "（提到上方/下方时对应圆环顶部/底部），左右两侧用同风格纹样衔接。"
        )
    else:
        prompt += f"圆环装饰主题：{label}，请把主题元素沿圆环排布成完整闭环。"
    prompt += (
        "镂空内部完全空白，环外空白，背景为纯洋红色 #FF00FF 便于抠图；高清插画，质感细腻，"
        "配色与浅色页面背景协调，无文字、无水印、无人物，构图严格居中对称。"
    )
    try:
        result = OpenAICompatibleImageClient().generate_image(
            model_config=config,
            api_key=api_key,
            prompt=prompt,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(f"AI 生成图片失败：{exc}")
    image_ref = str((result or {}).get("url") or "")
    if not image_ref:
        _fail("AI 未返回有效图片")
    try:
        if image_ref.startswith("data:"):
            raw = base64.b64decode(image_ref.split(",", 1)[1])
        else:
            response = requests.get(image_ref, timeout=90)
            response.raise_for_status()
            raw = response.content
    except Exception as exc:  # noqa: BLE001
        _fail(f"下载 AI 图片失败：{exc}")
    if not raw:
        _fail("AI 返回图片为空")
    if len(raw) > 20 * 1024 * 1024:
        _fail("AI 返回图片过大")
    try:
        png = _process_ai_frame_image(raw)
        saved = mini_assets.save_style_image(account_id, png)
    except mini_assets.AssetError as exc:
        _fail(str(exc))
    except Exception as exc:  # noqa: BLE001
        _fail(f"头像框图片处理失败：{exc}")
    base = (os.getenv("SQ_PUBLIC_BASE") or "https://xhs-down.wo58.cn").strip().rstrip("/")
    url = f"{base}/api/wechat/mini/assets/{account_id}/{saved['file_name']}"
    return {
        "image_url": url,
        "width": int(saved.get("width") or 0),
        "height": int(saved.get("height") or 0),
        "geometry": frame_image_geometry(url),
    }


def grant_medal_to_user(
    db: Session,
    account_id: int,
    medal_id: int,
    user_id: int,
) -> dict[str, Any]:
    medal = _medal_row(db, account_id, medal_id)
    user = db.get(WechatMiniUser, int(user_id or 0))
    if user is None:
        _fail("用户不存在")
    row = _grant(db, user.id, medal.id, "manual")
    db.commit()
    return {"ok": True, "medal_id": medal.id, "granted": row is not None}
