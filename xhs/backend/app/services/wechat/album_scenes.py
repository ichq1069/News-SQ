from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from backend.app.core.time import shanghai_now

# 微信小程序场景值中文名，供管理后台选择；link 表示公众号专属链接/H5 跳转
SCENE_OPTIONS: list[dict[str, str]] = [
    {"value": "link", "label": "专属链接 / 网页跳转（含 URL Link）"},
    {"value": "1065", "label": "小程序 URL Link"},
    {"value": "1011", "label": "扫描二维码"},
    {"value": "1012", "label": "长按识别二维码"},
    {"value": "1013", "label": "手机相册选取二维码"},
    {"value": "1014", "label": "手机相册选取二维码（旧）"},
    {"value": "1047", "label": "扫描小程序码"},
    {"value": "1048", "label": "长按识别小程序码"},
    {"value": "1049", "label": "手机相册选取小程序码"},
    {"value": "1001", "label": "发现栏小程序主入口"},
    {"value": "1005", "label": "朋友圈"},
    {"value": "1006", "label": "好友分享卡片"},
    {"value": "1007", "label": "单聊会话"},
    {"value": "1008", "label": "群聊会话"},
    {"value": "1017", "label": "小程序搜索"},
    {"value": "1019", "label": "公众号会话"},
    {"value": "1020", "label": "公众号菜单"},
    {"value": "1022", "label": "聊天记录"},
    {"value": "1023", "label": "聊天记录（旧）"},
    {"value": "1024", "label": "公众号会话（旧）"},
    {"value": "1035", "label": "公众号自定义菜单"},
    {"value": "1036", "label": "App 分享"},
    {"value": "1037", "label": "小程序打开小程序"},
    {"value": "1053", "label": "搜一搜"},
    {"value": "1089", "label": "微信聊天主界面下拉"},
    {"value": "1090", "label": "长按小程序"},
    {"value": "1096", "label": "聊天素材"},
    {"value": "1104", "label": "微信聊天主界面下拉（旧）"},
    {"value": "1106", "label": "扫一扫"},
]

_ALLOWED = {item["value"] for item in SCENE_OPTIONS}


def normalize_scenes(raw: Any) -> str:
    """把场景列表规范为逗号分隔字符串；空值表示不限制场景。"""
    if isinstance(raw, str):
        values = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, (list, tuple, set)):
        values = [str(part).strip() for part in raw]
    else:
        values = []
    cleaned: list[str] = []
    for value in values:
        if not value or value in cleaned:
            continue
        if value not in _ALLOWED:
            raise ValueError(f"不支持的场景值：{value}")
        cleaned.append(value)
    return ",".join(cleaned)


def scene_allowed(entry_scenes: str, scene: str) -> bool:
    """entry_scenes 为空表示全部场景可进入；未上报场景时按 unknown 处理，避免被当成链接入口放行。"""
    allowed = [part for part in str(entry_scenes or "").split(",") if part]
    if not allowed:
        return True
    value = str(scene or "").strip() or "unknown"
    if value in allowed:
        return True
    # URL Link 与「专属链接」是同一入口，互相兼容
    if value == "1065" and "link" in allowed:
        return True
    if value == "link" and "1065" in allowed:
        return True
    return False


def scene_labels(raw: str) -> list[str]:
    mapping = {item["value"]: item["label"] for item in SCENE_OPTIONS}
    return [mapping.get(part, part) for part in str(raw or "").split(",") if part]


_DATED_BINDING = re.compile(r"^\d{1,10}\.(\d{8})$")
_DATED_BINDING_TOKEN = re.compile(r"^\d{1,10}\.(\d{8})\.[A-Za-z0-9]{1,12}$")
_DATED_CHANNEL = re.compile(r"^[A-Za-z0-9_-]{1,16}_(\d{8})$")
_DATED_CHANNEL_TOKEN = re.compile(r"^[A-Za-z0-9_-]{1,16}_(\d{8})_[A-Za-z0-9]{1,12}$")
_PLAIN_DAY = re.compile(r"^(\d{8})$")


def parse_scene_day(scene: str) -> date | None:
    """从文章小程序码 scene 解析业务日；格式不符或日期非法时返回 None。"""
    text = str(scene or "").strip()
    if not text:
        return None
    matched = (
        _DATED_BINDING.match(text)
        or _DATED_BINDING_TOKEN.match(text)
        or _DATED_CHANNEL.match(text)
        or _DATED_CHANNEL_TOKEN.match(text)
        or _PLAIN_DAY.match(text)
    )
    if matched is None:
        return None
    raw = matched.group(1)
    try:
        return date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8]))
    except ValueError:
        return None


def issue_day_cutoff(
    day: date, *, now: datetime | None = None
) -> tuple[datetime, None, None]:
    """把业务日换算成可见截止点：该业务日次日 00:00（当日全天可见）。

    今天及以前的业务日按次日零点截止；未来业务日不超过当前时刻，避免出现未来可见窗口。
    """
    moment = now or shanghai_now()
    end = datetime(day.year, day.month, day.day) + timedelta(days=1)
    if day > moment.date():
        return moment, None, None
    return end, None, None
