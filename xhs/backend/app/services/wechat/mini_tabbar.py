from __future__ import annotations

import re
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatMiniPage, WechatMiniTabConfig
from backend.app.services.wechat import mini as mini_service
from backend.app.services.wechat import mini_pages as mini_page_service

MAX_TABS = 5
MAX_PAGE_TABS = 3
TAB_TYPES = ("home", "mine", "page")
MAX_TEXT_LEN = 6

BUILTIN_ICONS = {
    "home",
    "user",
    "grid",
    "star",
    "heart",
    "bell",
    "gift",
    "search",
    "fire",
    "diamond",
    "bookmark",
    "camera",
    "photo",
    "shop",
    "chat",
}

PAGE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,30}$")

DEFAULT_TABS: list[dict[str, Any]] = [
    {"type": "home", "text": "首页", "icon": "home", "visible": True},
    {"type": "mine", "text": "我的", "icon": "user", "visible": True},
]


def _fail(message: str) -> None:
    raise ValueError(message)


def validate_tab_config(config: Any, page_keys: Optional[set[str]] = None) -> dict[str, Any]:
    if not isinstance(config, dict):
        _fail("导航配置格式错误")
    raw_tabs = config.get("tabs")
    if raw_tabs is None:
        raw_tabs = DEFAULT_TABS
    if not isinstance(raw_tabs, list):
        _fail("导航配置必须包含 tabs 数组")
    if not 2 <= len(raw_tabs) <= MAX_TABS:
        _fail(f"底部导航需要 {2}-{MAX_TABS} 个标签")
    seen_types: set[str] = set()
    seen_page_keys: set[str] = set()
    clean_tabs: list[dict[str, Any]] = []
    page_slot = 0
    for index, item in enumerate(raw_tabs):
        if not isinstance(item, dict):
            _fail("标签格式错误")
        tab_type = str(item.get("type") or "").strip()
        if tab_type not in TAB_TYPES:
            _fail(f"第 {index + 1} 个标签类型无效")
        if tab_type in ("home", "mine"):
            if tab_type in seen_types:
                _fail("首页/我的标签各只能出现一次")
            seen_types.add(tab_type)
        text = str(item.get("text") or "").strip()[:MAX_TEXT_LEN]
        if not text:
            _fail(f"第 {index + 1} 个标签缺少名称")
        icon = str(item.get("icon") or "").strip()[:32]
        icon_url = str(item.get("icon_url") or "").strip()[:512]
        icon_active_url = str(item.get("icon_active_url") or "").strip()[:512]
        if icon and icon not in BUILTIN_ICONS and not icon_url:
            _fail(f"第 {index + 1} 个标签图标无效")
        visible = bool(item.get("visible", True))
        clean: dict[str, Any] = {
            "type": tab_type,
            "text": text,
            "icon": icon if icon in BUILTIN_ICONS else "",
            "icon_url": icon_url,
            "icon_active_url": icon_active_url,
            "visible": visible,
        }
        if tab_type == "page":
            page_slot += 1
            if page_slot > MAX_PAGE_TABS:
                _fail(f"自定义页面标签最多 {MAX_PAGE_TABS} 个")
            page_key = str(item.get("page_key") or "").strip().lower()
            if not PAGE_KEY_PATTERN.match(page_key):
                _fail(f"第 {index + 1} 个标签的页面标识无效")
            if page_key in ("home", "mine", "review"):
                _fail("首页/我的/审核页请使用对应类型标签，或改用自定义页面装修")
            if page_key in seen_page_keys:
                _fail("同一页面不能重复添加到导航")
            seen_page_keys.add(page_key)
            if page_keys is not None and page_key not in page_keys:
                _fail(f"页面 {page_key} 不存在，请先创建并装修该页面")
            clean["page_key"] = page_key
            clean["slot"] = page_slot
        clean_tabs.append(clean)
    visible_count = sum(1 for tab in clean_tabs if tab["visible"])
    if visible_count < 2:
        _fail("至少保留 2 个可见标签")
    return {"tabs": clean_tabs}


def _get_row(db: Session, account_id: int) -> Optional[WechatMiniTabConfig]:
    return db.scalar(
        select(WechatMiniTabConfig).where(WechatMiniTabConfig.account_id == account_id)
    )


def get_tab_config(db: Session, account_id: int) -> dict[str, Any]:
    row = _get_row(db, account_id)
    if row is None or not isinstance(row.config, dict) or not row.config.get("tabs"):
        return validate_tab_config({"tabs": DEFAULT_TABS})
    try:
        return validate_tab_config(row.config)
    except ValueError:
        return validate_tab_config({"tabs": DEFAULT_TABS})


def set_tab_config(db: Session, account_id: int, config: Any) -> dict[str, Any]:
    page_keys = set(
        db.scalars(
            select(WechatMiniPage.page_key).where(WechatMiniPage.account_id == account_id)
        ).all()
    )
    clean = validate_tab_config(config, page_keys=page_keys)
    row = _get_row(db, account_id)
    if row is None:
        row = WechatMiniTabConfig(account_id=account_id, config=clean)
        db.add(row)
    else:
        row.config = clean
        row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return clean


def public_tab_config(
    db: Session,
    app_id: str = "",
    client_version: str = "",
    session: dict | None = None,
) -> dict[str, Any]:
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        tabs = _to_public_tabs(validate_tab_config({"tabs": DEFAULT_TABS}), db, 0)
        return {"tabs": tabs}
    if mini_page_service.effective_is_review(db, account.id, client_version, session):
        tabs = _to_public_tabs(validate_tab_config({"tabs": DEFAULT_TABS}), db, account.id)
        return {"tabs": tabs}
    config = get_tab_config(db, account.id)
    tabs = _to_public_tabs(config, db, account.id)
    return {"tabs": tabs}


def _to_public_tabs(config: dict[str, Any], db: Session, account_id: int) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for tab in config.get("tabs", []):
        if not tab.get("visible", True):
            continue
        item: dict[str, Any] = {
            "type": tab["type"],
            "text": tab["text"],
            "icon": tab.get("icon") or "",
            "icon_url": tab.get("icon_url") or "",
            "icon_active_url": tab.get("icon_active_url") or "",
        }
        if tab["type"] == "home":
            item["page_path"] = "pages/index/index"
        elif tab["type"] == "mine":
            item["page_path"] = "pages/mine/mine"
        else:
            slot = int(tab.get("slot") or 1)
            page_key = str(tab.get("page_key") or "")
            if account_id and page_key:
                page = mini_page_service._get(db, account_id, page_key)
                if page is None:
                    continue
            item["page_key"] = page_key
            item["slot"] = slot
            item["page_path"] = f"pages/tab-slot-{slot}/tab-slot-{slot}"
        result.append(item)
    return result


def cleanup_page_key(db: Session, account_id: int, page_key: str) -> bool:
    row = _get_row(db, account_id)
    if row is None or not isinstance(row.config, dict):
        return False
    tabs = row.config.get("tabs")
    if not isinstance(tabs, list):
        return False
    remaining = [
        tab
        for tab in tabs
        if not (isinstance(tab, dict) and tab.get("type") == "page" and tab.get("page_key") == page_key)
    ]
    if len(remaining) == len(tabs):
        return False
    if len(remaining) < 2:
        remaining = [dict(tab) for tab in DEFAULT_TABS]
    else:
        slot = 0
        cleaned: list[dict[str, Any]] = []
        for tab in remaining:
            tab = dict(tab)
            if tab.get("type") == "page":
                slot += 1
                tab["slot"] = slot
            cleaned.append(tab)
        remaining = cleaned
    row.config = {"tabs": remaining}
    row.updated_at = shanghai_now()
    db.commit()
    return True
