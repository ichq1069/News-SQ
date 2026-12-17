from __future__ import annotations

import hashlib
import hmac
import json
import re
from copy import deepcopy
from typing import Any, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatMiniPage,
    WechatMiniPageGrant,
    WechatMiniNotice,
    WechatMiniPageVersion,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatMiniUserGroupMember,
)
from backend.app.services.wechat import mini as mini_service

PAGE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
RESERVED_PAGE_KEYS: set[str] = set()
ACCESS_MODES = ("public", "login", "grant", "key", "group", "group_key")
PERMISSION_MODES = ("login", "group")
PERMISSION_DENY = ("hide", "notice")
MAX_PAGES_PER_ACCOUNT = 20
COMPONENT_TYPES = {
    "banner",
    "image",
    "text",
    "notice",
    "button",
    "albums",
    "grid",
    "divider",
    "spacer",
    "video",
    "ad",
    "rich_text",
    "subscribe",
    "services",
    "card",
    "nav",
    "search",
    "profile",
    "tabs",
    "columns",
    "reader",
}
CONTAINER_TYPES = {"tabs", "columns"}
MAX_TABS = 6
MAX_PANES = 4
MAX_COMPONENTS = 80
MAX_CONFIG_BYTES = 512 * 1024

DEFAULT_THEME = {
    "background": "#f8f8f8",
    "card": "#ffffff",
    "text": "#141414",
    "muted": "#9c9c9c",
    "primary": "#1878f3",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "title": "相册",
    "share_enabled": True,
    "theme": dict(DEFAULT_THEME),
    "components": [
        {
            "id": "albums-default",
            "type": "albums",
            "props": {"title": "我的相册"},
        }
    ],
}


def default_config(page_key: str = "home") -> dict[str, Any]:
    config = deepcopy(DEFAULT_CONFIG)
    if page_key == "mine":
        config["title"] = "我的"
        config["components"] = []
    elif page_key == "review":
        config["title"] = "爱特控+"
        config["components"] = [
            {
                "type": "text",
                "props": {
                    "content": "欢迎使用爱特控+",
                    "size": 36,
                    "align": "center",
                    "weight": "500",
                    "color": "#141414",
                    "padding": 40,
                },
            },
            {
                "type": "text",
                "props": {
                    "content": "爱特控+是一款相册管理小程序，支持在线浏览相册内容、上传照片与审核进度查询。\n\n功能特点：\n- 授权访问专属相册\n- 在线浏览高清照片\n- 上传照片并跟踪审核\n\n感谢您的使用！",
                    "size": 28,
                    "align": "left",
                    "weight": "400",
                    "color": "#666666",
                    "padding": 32,
                },
            },
        ]
    elif page_key != "home":
        config["title"] = "页面"
        config["components"] = []
    return config


def _fail(message: str) -> None:
    raise ValueError(message)


def _page_key(page_key: str) -> str:
    key = (page_key or "home").strip().lower()
    if not PAGE_KEY_PATTERN.match(key) or key in RESERVED_PAGE_KEYS:
        _fail("页面标识只能使用 2-31 位小写字母、数字和下划线，且以字母开头")
    return key


def _clean_permission(raw: Any) -> Optional[dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    mode = str(raw.get("mode") or "").strip().lower()
    if mode not in PERMISSION_MODES:
        return None
    group_ids: list[int] = []
    for value in raw.get("group_ids") or []:
        try:
            group_id = int(value)
        except (TypeError, ValueError):
            continue
        if group_id > 0 and group_id not in group_ids:
            group_ids.append(group_id)
    if mode == "group" and not group_ids:
        _fail("请选择可访问的用户组")
    deny = str(raw.get("deny") or "notice").strip().lower()
    if deny not in PERMISSION_DENY:
        deny = "notice"
    return {
        "mode": mode,
        "group_ids": group_ids[:50],
        "deny": deny,
        "reason": str(raw.get("reason") or "").strip()[:120],
        "action_text": str(raw.get("action_text") or "").strip()[:16],
        "action_link": str(raw.get("action_link") or "").strip()[:512],
    }


def _validate_components(
    components: list[Any],
    depth: int,
    counter: list[int],
) -> list[dict[str, Any]]:
    if not isinstance(components, list):
        _fail("页面组件必须为数组")
    clean_components: list[dict[str, Any]] = []
    for index, item in enumerate(components):
        if not isinstance(item, dict):
            _fail("组件格式错误")
        component_type = str(item.get("type") or "").strip()
        if component_type not in COMPONENT_TYPES:
            _fail(f"不支持的组件类型: {component_type or '空'}")
        if component_type in CONTAINER_TYPES and depth > 0:
            _fail("容器组件不能嵌套使用")
        counter[0] += 1
        if counter[0] > MAX_COMPONENTS:
            _fail(f"页面组件不能超过 {MAX_COMPONENTS} 个")
        raw_props = item.get("props")
        if raw_props is None:
            raw_props = {}
        if not isinstance(raw_props, dict):
            _fail("组件属性格式错误")
        props = dict(raw_props)
        permission = _clean_permission(raw_props.get("permission"))
        if permission is None:
            props.pop("permission", None)
        else:
            props["permission"] = permission
        if component_type == "tabs":
            tabs = raw_props.get("tabs")
            if not isinstance(tabs, list) or not 1 <= len(tabs) <= MAX_TABS:
                _fail(f"标签页需要 1-{MAX_TABS} 个标签")
            clean_tabs = []
            for tab_index, tab in enumerate(tabs):
                if not isinstance(tab, dict):
                    _fail("标签页配置格式错误")
                label = str(tab.get("label") or "").strip()[:16] or f"标签{tab_index + 1}"
                tab_components = tab.get("components")
                if tab_components is None:
                    tab_components = []
                clean_tabs.append(
                    {
                        "label": label,
                        "components": _validate_components(
                            tab_components, depth=depth + 1, counter=counter
                        ),
                    }
                )
            props["tabs"] = clean_tabs
        if component_type == "columns":
            panes = raw_props.get("panes")
            if not isinstance(panes, list) or not 2 <= len(panes) <= MAX_PANES:
                _fail(f"分栏需要 2-{MAX_PANES} 栏")
            clean_panes = []
            for pane_index, pane in enumerate(panes):
                if not isinstance(pane, dict):
                    _fail("分栏配置格式错误")
                try:
                    width = float(pane.get("width", 100 / len(panes)))
                except (TypeError, ValueError):
                    width = 100 / len(panes)
                width = max(15.0, min(85.0, width))
                pane_components = pane.get("components")
                if pane_components is None:
                    pane_components = []
                clean_panes.append(
                    {
                        "width": round(width, 2),
                        "components": _validate_components(
                            pane_components, depth=depth + 1, counter=counter
                        ),
                    }
                )
            props["panes"] = clean_panes
        component_id = str(item.get("id") or f"block-{index + 1}")[:64]
        clean_components.append(
            {"id": component_id, "type": component_type, "props": props}
        )
    return clean_components


def validate_config(config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        _fail("页面配置格式错误")
    title = str(config.get("title") or "首页").strip()[:64]
    theme = config.get("theme")
    if theme is None:
        theme = {}
    if not isinstance(theme, dict):
        _fail("主题配置格式错误")
    clean_theme = {}
    for key, value in theme.items():
        if not isinstance(key, str) or len(key) > 32:
            _fail("主题字段名过长")
        clean_theme[key] = str(value)[:64]
    components = config.get("components")
    if not isinstance(components, list):
        _fail("页面组件必须为数组")
    if len(components) > MAX_COMPONENTS:
        _fail(f"页面组件不能超过 {MAX_COMPONENTS} 个")
    counter = [0]
    clean_components = _validate_components(components, depth=0, counter=counter)
    clean: dict[str, Any] = {"title": title, "theme": clean_theme, "components": clean_components}
    sections = config.get("sections")
    if sections is not None:
        if not isinstance(sections, dict):
            _fail("区块配置格式错误")
        clean_sections = {}
        for key, value in sections.items():
            if not isinstance(key, str) or len(key) > 32:
                _fail("区块字段名过长")
            clean_sections[key] = bool(value)
        clean["sections"] = clean_sections
    is_home = config.get("is_home")
    if is_home is not None:
        clean["is_home"] = bool(is_home)
    single_page = config.get("single_page")
    if single_page is not None:
        clean["single_page"] = bool(single_page)
    share_enabled = config.get("share_enabled")
    if share_enabled is not None:
        clean["share_enabled"] = bool(share_enabled)
    try:
        encoded = json.dumps(clean, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("页面配置包含无法保存的内容") from exc
    if len(encoded) > MAX_CONFIG_BYTES:
        _fail("页面配置过大，请精简图片或文字")
    return clean


def _get(db: Session, account_id: int, page_key: str) -> Optional[WechatMiniPage]:
    return db.scalar(
        select(WechatMiniPage).where(
            WechatMiniPage.account_id == account_id,
            WechatMiniPage.page_key == page_key,
        )
    )


def ensure_page(db: Session, account_id: int, page_key: str = "home") -> WechatMiniPage:
    key = _page_key(page_key)
    page = _get(db, account_id, key)
    if page is not None:
        return page
    total = db.scalar(
        select(func.count())
        .select_from(WechatMiniPage)
        .where(WechatMiniPage.account_id == account_id)
    )
    if int(total or 0) >= MAX_PAGES_PER_ACCOUNT:
        _fail(f"每个小程序最多创建 {MAX_PAGES_PER_ACCOUNT} 个页面")
    now = shanghai_now()
    config = default_config(key)
    page = WechatMiniPage(
        account_id=account_id,
        page_key=key,
        title=config["title"],
        draft_config=config,
        draft_updated_at=now,
    )
    db.add(page)
    db.commit()
    db.refresh(page)
    return page


def serialize_page(page: WechatMiniPage) -> dict[str, Any]:
    draft = page.draft_config or default_config(page.page_key)
    published = page.published_config or default_config(page.page_key)
    return {
        "id": page.id,
        "account_id": page.account_id,
        "page_key": page.page_key,
        "title": page.title,
        "draft_config": draft,
        "published_config": published,
        "published_version": page.published_version,
        "access_mode": page.access_mode or "public",
        "has_access_code": bool(page.access_code_hash),
        "access_groups": list(page.access_groups or []),
        "draft_updated_at": page.draft_updated_at,
        "published_at": page.published_at,
        "created_at": page.created_at,
        "updated_at": page.updated_at,
    }


def list_pages(db: Session, account_id: int) -> list[dict[str, Any]]:
    ensure_page(db, account_id, "home")
    ensure_page(db, account_id, "review")
    rows = db.scalars(
        select(WechatMiniPage)
        .where(WechatMiniPage.account_id == account_id)
        .order_by(WechatMiniPage.id)
    ).all()
    return [serialize_page(row) for row in rows]


def get_page(db: Session, account_id: int, page_key: str) -> dict[str, Any]:
    return serialize_page(ensure_page(db, account_id, page_key))


def save_draft(
    db: Session,
    account_id: int,
    page_key: str,
    config: Any,
    user_id: int = 0,
) -> dict[str, Any]:
    page = ensure_page(db, account_id, page_key)
    clean = validate_config(config)
    page.draft_config = clean
    page.title = clean["title"]
    page.draft_updated_at = shanghai_now()
    page.updated_at = shanghai_now()
    db.commit()
    db.refresh(page)
    return serialize_page(page)


def publish(
    db: Session,
    account_id: int,
    page_key: str,
    user_id: int = 0,
    note: str = "",
) -> dict[str, Any]:
    page = ensure_page(db, account_id, page_key)
    config = validate_config(page.draft_config or default_config(page.page_key))
    next_version = max(page.published_version or 0, 0) + 1
    now = shanghai_now()
    page.published_config = config
    page.published_version = next_version
    page.published_at = now
    page.title = config["title"]
    page.updated_at = now
    db.add(
        WechatMiniPageVersion(
            page_id=page.id,
            account_id=account_id,
            page_key=page.page_key,
            version=next_version,
            config=config,
            note=(note or "")[:255],
            created_by=user_id,
        )
    )
    db.commit()
    db.refresh(page)
    return serialize_page(page)


def list_versions(db: Session, account_id: int, page_key: str) -> list[dict[str, Any]]:
    page = ensure_page(db, account_id, page_key)
    rows = db.scalars(
        select(WechatMiniPageVersion)
        .where(WechatMiniPageVersion.page_id == page.id)
        .order_by(WechatMiniPageVersion.version.desc())
    ).all()
    return [
        {
            "id": row.id,
            "version": row.version,
            "note": row.note,
            "created_by": row.created_by,
            "created_at": row.created_at,
        }
        for row in rows
    ]


def restore_version(
    db: Session,
    account_id: int,
    page_key: str,
    version_id: int,
    user_id: int = 0,
) -> dict[str, Any]:
    page = ensure_page(db, account_id, page_key)
    row = db.get(WechatMiniPageVersion, version_id)
    if row is None or row.page_id != page.id:
        raise ValueError("版本不存在")
    config = validate_config(row.config)
    page.draft_config = config
    page.title = config["title"]
    page.draft_updated_at = shanghai_now()
    page.updated_at = shanghai_now()
    db.commit()
    db.refresh(page)
    return serialize_page(page)


PROTECTED_PAGE_KEYS: set[str] = {"home", "mine", "review"}


def delete_page(db: Session, account_id: int, page_key: str) -> dict[str, Any]:
    key = _page_key(page_key)
    if key in PROTECTED_PAGE_KEYS:
        _fail("该页面为系统固定页面，无法删除")
    page = _get(db, account_id, key)
    if page is None:
        _fail("页面不存在")
    db.execute(
        delete(WechatMiniPageVersion).where(WechatMiniPageVersion.page_id == page.id)
    )
    db.execute(
        delete(WechatMiniPageGrant).where(
            WechatMiniPageGrant.account_id == account_id,
            WechatMiniPageGrant.page_key == key,
        )
    )
    db.delete(page)
    db.commit()
    from backend.app.services.wechat import mini_tabbar

    mini_tabbar.cleanup_page_key(db, account_id, key)
    return {"ok": True, "page_key": key}


class PageAccessDenied(Exception):
    def __init__(self, mode: str, message: str) -> None:
        super().__init__(message)
        self.mode = mode
        self.message = message


def access_state(
    db: Session,
    account_id: int,
    page_key: str,
    session: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    key = _page_key(page_key)
    if key == "mine":
        return {"allowed": True, "mode": "public", "reason": ""}
    page = _get(db, account_id, key)
    mode = (page.access_mode if page is not None else "public") or "public"
    if mode not in ACCESS_MODES:
        mode = "public"
    user_id = int(session.get("uid") or 0) if session else 0
    groups = set(page.access_groups or []) if page is not None else set()
    in_group = False
    if user_id and groups:
        from backend.app.services.wechat import mini_growth

        current = mini_growth.active_group(db, user_id)
        in_group = bool(current and int(current[0].id) in groups)
    granted = bool(user_id) and (
        db.scalar(
            select(WechatMiniPageGrant.id).where(
                WechatMiniPageGrant.account_id == account_id,
                WechatMiniPageGrant.page_key == key,
                WechatMiniPageGrant.user_id == user_id,
            )
        )
        is not None
    )
    allowed = mode == "public"
    if mode == "login":
        allowed = bool(user_id)
    elif mode == "grant":
        allowed = granted
    elif mode == "key":
        allowed = granted
    elif mode == "group":
        allowed = in_group
    elif mode == "group_key":
        allowed = in_group or granted
    reason = {
        "public": "",
        "login": "登录后即可访问该页面",
        "grant": "该页面需要授权访问",
        "key": "请输入访问密钥",
        "group": "该页面仅限指定用户组访问",
        "group_key": "请输入访问密钥或加入指定用户组",
    }.get(mode, "")
    return {"allowed": allowed, "mode": mode, "reason": reason}


def list_access(
    db: Session,
    account_id: int,
    page_key: str,
    *,
    keyword: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    key = _page_key(page_key)
    page_row = ensure_page(db, account_id, key)
    statement = select(WechatMiniUser)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(
            WechatMiniUser.unionid_hash.ilike(pattern)
            | WechatMiniUser.mini_openid_hash.ilike(pattern)
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatMiniUser.last_login_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    granted = set(
        db.scalars(
            select(WechatMiniPageGrant.user_id).where(
                WechatMiniPageGrant.account_id == account_id,
                WechatMiniPageGrant.page_key == key,
            )
        ).all()
    )
    return {
        "page_key": key,
        "mode": page_row.access_mode or "public",
        "total": total,
        "page": page,
        "page_size": page_size,
        "granted_user_ids": sorted(granted),
        "items": [
            {
                "id": row.id,
                "subject": (row.unionid_hash or row.mini_openid_hash)[:10],
                "nickname": row.nickname or "",
                "avatar_url": row.avatar_url or "",
                "unionid_bound": bool(row.unionid_hash),
                "login_count": row.login_count,
                "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
                "granted": row.id in granted,
            }
            for row in rows
        ],
    }


def set_access(
    db: Session,
    account_id: int,
    page_key: str,
    mode: str,
    user_ids: Optional[list[int]] = None,
    access_code: Optional[str] = None,
    group_ids: Optional[list[int]] = None,
) -> dict[str, Any]:
    if mode not in ACCESS_MODES:
        _fail("不支持的访问模式")
    page = ensure_page(db, account_id, page_key)
    code = (access_code or "").strip()
    if code:
        page.access_code_hash = _hash_access_code(code)
    if mode in ("key", "group_key") and not page.access_code_hash:
        _fail("请设置访问密钥")
    if group_ids is not None:
        page.access_groups = sorted({int(value) for value in group_ids if int(value) > 0})
    if mode == "group" and not (page.access_groups or []):
        _fail("请选择可访问的用户组")
    page.access_mode = mode
    page.updated_at = shanghai_now()
    # 仅在显式提交授权名单时同步，切换模式时保留历史授权记录
    if mode == "grant" and user_ids is not None:
        valid_ids = set(
            db.scalars(
                select(WechatMiniUser.id).where(WechatMiniUser.id.in_(set(user_ids)))
            ).all()
        )
        existing = set(
            db.scalars(
                select(WechatMiniPageGrant.user_id).where(
                    WechatMiniPageGrant.account_id == account_id,
                    WechatMiniPageGrant.page_key == page.page_key,
                )
            ).all()
        )
        stale = existing - valid_ids
        if stale:
            db.execute(
                delete(WechatMiniPageGrant).where(
                    WechatMiniPageGrant.account_id == account_id,
                    WechatMiniPageGrant.page_key == page.page_key,
                    WechatMiniPageGrant.user_id.in_(stale),
                )
            )
        for user_id in sorted(valid_ids - existing):
            db.add(
                WechatMiniPageGrant(
                    account_id=account_id,
                    page_key=page.page_key,
                    user_id=user_id,
                )
            )
    db.commit()
    db.refresh(page)
    return serialize_page(page)


def _hash_access_code(code: str) -> str:
    return hashlib.sha256(("mini-page:" + code).encode("utf-8")).hexdigest()


def unlock_with_code(
    db: Session,
    account_id: int,
    page_key: str,
    code: str,
    session: Optional[dict[str, Any]],
) -> dict[str, Any]:
    key = _page_key(page_key)
    page = _get(db, account_id, key)
    if page is None or (page.access_mode or "public") not in ("key", "group_key") or not page.access_code_hash:
        _fail("该页面未开启密钥访问")
    user_id = int(session.get("uid") or 0) if session else 0
    if not user_id:
        _fail("请先登录后再输入密钥")
    if not hmac.compare_digest(page.access_code_hash, _hash_access_code((code or "").strip())):
        _fail("访问密钥不正确")
    exists = db.scalar(
        select(WechatMiniPageGrant.id).where(
            WechatMiniPageGrant.account_id == account_id,
            WechatMiniPageGrant.page_key == key,
            WechatMiniPageGrant.user_id == user_id,
        )
    )
    if exists is None:
        db.add(WechatMiniPageGrant(account_id=account_id, page_key=key, user_id=user_id))
        db.commit()
    return {"allowed": True, "mode": "key", "reason": ""}


def published_version(
    db: Session,
    app_id: str = "",
    page_key: str = "home",
    client_version: str = "",
    session: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    try:
        key = _page_key(page_key)
    except ValueError:
        key = "home"
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        return {"page_key": key, "version": 0}
    # When requesting home page, resolve if a custom page has is_home flag or review version
    requested_key = key
    if key == "home":
        resolved_key = _resolve_home_page_key(db, account.id, client_version, session)
        if resolved_key != "home":
            key = resolved_key
    page = _get(db, account.id, key)
    version = int(page.published_version or 0) if page and page.published_config else 0
    return {"page_key": requested_key, "version": version}


def _is_review_version(db: Session, account_id: int, client_version: str = "") -> bool:
    """Check if client version matches review version."""
    if not client_version:
        return False
    account = db.get(WechatAccount, account_id)
    return bool(account and account.review_version and account.review_version == client_version)


def session_is_admin(db: Session, session: Optional[dict[str, Any]]) -> bool:
    """小程序端管理员（审核员）判定；无 session 按普通用户处理。"""
    if not session:
        return False
    if session.get("app_admin"):
        return True
    try:
        uid = int(session.get("uid") or 0)
    except (TypeError, ValueError):
        return False
    if uid <= 0:
        return False
    user = db.get(WechatMiniUser, uid)
    return bool(user and user.is_reviewer)


def effective_is_review(
    db: Session,
    account_id: int,
    client_version: str = "",
    session: Optional[dict[str, Any]] = None,
) -> bool:
    """审核模式判定：版本匹配且当前登录者不是小程序管理员。"""
    if not _is_review_version(db, account_id, client_version):
        return False
    return not session_is_admin(db, session)


def review_popup_payload(db: Session, account_id: int) -> dict[str, str]:
    """审核模式弹窗：向微信审核员展示小程序名称与简介。

    优先使用「站内通知」中启用、面向全体用户的最新弹窗通知，
    让运营可在后台直接自定义进入时的介绍文案。
    """
    import os

    account = db.get(WechatAccount, account_id)
    notice = db.scalar(
        select(WechatMiniNotice)
        .where(
            WechatMiniNotice.enabled.is_(True),
            WechatMiniNotice.show_popup.is_(True),
            WechatMiniNotice.scope == "all",
        )
        .order_by(WechatMiniNotice.id.desc())
    )
    if notice is not None and (notice.title or notice.body):
        return {
            "title": (notice.title or "通知").strip() or "通知",
            "content": (notice.body or "").strip(),
        }
    title = (os.getenv("MINI_REVIEW_POPUP_TITLE") or "").strip()
    content = (os.getenv("MINI_REVIEW_POPUP_CONTENT") or "").strip()
    if not title:
        title = (account.name if account else "").strip() or "小程序介绍"
    if not content:
        content = (
            "本小程序提供相册浏览与图片收藏、每日签到与任务积分、"
            "勋章成就与个人主页装扮等内容，欢迎体验。"
        )
    return {"title": title, "content": content}


def _resolve_home_page_key(
    db: Session,
    account_id: int,
    client_version: str = "",
    session: Optional[dict[str, Any]] = None,
) -> str:
    """Resolve which page should be shown as home, based on review version and is_home flag."""
    # Review version: show review page
    if effective_is_review(db, account_id, client_version, session):
        return "review"
    rows = db.scalars(
        select(WechatMiniPage)
        .where(WechatMiniPage.account_id == account_id)
        .order_by(WechatMiniPage.id)
    ).all()
    for row in rows:
        config = row.published_config or row.draft_config or {}
        if isinstance(config, dict) and config.get("is_home") is True:
            return row.page_key
    return "home"


def _review_placeholder_config(page_key: str) -> dict[str, Any]:
    """审核模式下非审核/我的页面的占位配置，隐藏真实内容。"""
    return {
        "page_key": page_key,
        "title": "相册",
        "blocks": [
            {
                "type": "text",
                "id": "review-placeholder",
                "title": "内容加载中",
                "content": "请稍候...",
                "align": "center",
            }
        ],
    }


_REVIEW_MINE_SECTIONS = {
    "hero": True,
    "stats": False,
    "points": False,
    "diy": False,
    "functions": False,
    "notify": False,
    "settings": True,
}


def _review_mine_config(config: dict[str, Any]) -> dict[str, Any]:
    """审核模式下「我的」页面只保留资料卡与设置入口。"""
    clean = deepcopy(config)
    sections = dict(clean.get("sections") or {})
    sections.update(_REVIEW_MINE_SECTIONS)
    clean["sections"] = sections
    clean["components"] = []
    return clean


def _user_group_ids(db: Session, account_id: int, user_id: int) -> set[int]:
    if not user_id:
        return set()
    from backend.app.services.wechat.mini_growth import active_member_clause

    rows = db.scalars(
        select(WechatMiniUserGroupMember.group_id)
        .join(
            WechatMiniUserGroup,
            WechatMiniUserGroup.id == WechatMiniUserGroupMember.group_id,
        )
        .where(
            WechatMiniUserGroupMember.user_id == user_id,
            WechatMiniUserGroup.account_id == account_id,
            active_member_clause(),
        )
    ).all()
    return {int(value) for value in rows if value}


def _permission_allowed(
    permission: dict[str, Any], user_id: int, group_ids: set[int]
) -> tuple[bool, str]:
    mode = str(permission.get("mode") or "")
    if mode == "login":
        return bool(user_id), "登录后即可查看该内容"
    if mode == "group":
        wanted = {int(value) for value in permission.get("group_ids") or [] if int(value) > 0}
        if not user_id:
            return False, "登录并加入指定用户组后即可查看该内容"
        return bool(wanted & group_ids), "该内容仅限指定用户组查看"
    return True, ""


def _apply_permissions(
    config: dict[str, Any],
    db: Session,
    account_id: int,
    session: Optional[dict[str, Any]],
) -> dict[str, Any]:
    user_id = int(session.get("uid") or 0) if session else 0
    group_ids = _user_group_ids(db, account_id, user_id) if user_id else set()

    def walk(components: Any, depth: int = 0) -> list[dict[str, Any]]:
        if not isinstance(components, list) or depth > 2:
            return []
        result: list[dict[str, Any]] = []
        for item in components:
            if not isinstance(item, dict):
                continue
            item = deepcopy(item)
            raw_props = item.get("props")
            props = dict(raw_props) if isinstance(raw_props, dict) else {}
            permission = props.pop("permission", None)
            if isinstance(permission, dict):
                allowed, default_reason = _permission_allowed(permission, user_id, group_ids)
                if not allowed:
                    if str(permission.get("deny") or "notice") == "hide":
                        continue
                    result.append(
                        {
                            "id": str(item.get("id") or ""),
                            "type": str(item.get("type") or "notice"),
                            "props": {
                                "locked": True,
                                "lockText": str(permission.get("reason") or default_reason),
                                "lockActionText": str(permission.get("action_text") or ""),
                                "lockLink": str(permission.get("action_link") or ""),
                            },
                        }
                    )
                    continue
            if item.get("type") == "tabs":
                tabs = props.get("tabs") if isinstance(props.get("tabs"), list) else []
                props["tabs"] = [
                    {
                        "label": str(tab.get("label") or ""),
                        "components": walk(tab.get("components"), depth + 1),
                    }
                    for tab in tabs
                    if isinstance(tab, dict)
                ]
            elif item.get("type") == "columns":
                panes = props.get("panes") if isinstance(props.get("panes"), list) else []
                props["panes"] = [
                    {
                        "width": pane.get("width"),
                        "components": walk(pane.get("components"), depth + 1),
                    }
                    for pane in panes
                    if isinstance(pane, dict)
                ]
            result.append(
                {
                    "id": str(item.get("id") or ""),
                    "type": str(item.get("type") or ""),
                    "props": props,
                }
            )
        return result

    clean = deepcopy(config)
    clean["components"] = walk(config.get("components"))
    return clean


def _config_hash(config: dict[str, Any]) -> str:
    encoded = json.dumps(config, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha1(encoded).hexdigest()[:12]


def _viewer_key(db: Session, session: Optional[dict[str, Any]]) -> str:
    """返回当前访问者标识，用于客户端按身份隔离页面缓存。"""
    user_id = int(session.get("uid") or 0) if session else 0
    if not user_id:
        return ""
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return ""
    return user.uid or f"id{user_id}"


def page_link(db: Session, app_id: str = "", page_key: str = "home") -> dict[str, Any]:
    """返回页面路径与可复制的小程序 URL Link（失败时 url_link 为空）。"""
    try:
        key = _page_key(page_key)
    except ValueError:
        key = "home"
    if key == "home":
        path = "pages/index/index"
        query = ""
    elif key == "mine":
        path = "pages/mine/mine"
        query = ""
    else:
        path = "pages/diy/diy"
        query = f"pageKey={key}"
    url_link = ""
    try:
        url_link = mini_service.page_url_link(db, path, query, app_id=app_id)
    except Exception:
        url_link = ""
    full_path = f"{path}?{query}" if query else path
    return {"page_key": key, "path": full_path, "url_link": url_link}


def public_config(
    db: Session,
    app_id: str = "",
    page_key: str = "home",
    session: Optional[dict[str, Any]] = None,
    client_version: str = "",
) -> dict[str, Any]:
    try:
        key = _page_key(page_key)
    except ValueError:
        key = "home"
    viewer = _viewer_key(db, session)
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        config = default_config(key)
        return {
            "page_key": key,
            "title": config["title"],
            "version": 0,
            "config": config,
            "config_hash": _config_hash(config),
            "viewer": viewer,
        }
    # When requesting home page, resolve if a custom page has is_home flag or review version
    requested_key = key
    is_review = effective_is_review(db, account.id, client_version, session)
    review_popup = review_popup_payload(db, account.id) if is_review else None
    if key == "home":
        resolved_key = _resolve_home_page_key(db, account.id, client_version, session)
        if resolved_key != "home":
            key = resolved_key
    # 审核模式：仅允许 review / mine 页面，其余返回占位配置
    if is_review and key not in ("review", "mine"):
        config = _review_placeholder_config(key)
        return {
            "page_key": requested_key,
            "title": "相册",
            "version": 0,
            "config": config,
            "is_review": True,
            "review_popup": review_popup,
            "config_hash": _config_hash(config),
            "viewer": viewer,
        }
    state = access_state(db, account.id, key, session)
    if not state["allowed"]:
        raise PageAccessDenied(str(state["mode"]), str(state["reason"]))
    page = _get(db, account.id, key)
    if page is None or not page.published_config:
        config = default_config(key if is_review else requested_key)
        if is_review and key == "mine":
            config = _review_mine_config(config)
        return {
            "page_key": requested_key,
            "title": config["title"],
            "version": 0,
            "config": config,
            "is_review": is_review,
            "review_popup": review_popup,
            "config_hash": _config_hash(config),
            "viewer": viewer,
        }
    try:
        config = validate_config(page.published_config)
    except ValueError:
        config = default_config(key if is_review else requested_key)
        if is_review and key == "mine":
            config = _review_mine_config(config)
        return {
            "page_key": requested_key,
            "title": config["title"],
            "version": 0,
            "config": config,
            "is_review": is_review,
            "review_popup": review_popup,
            "config_hash": _config_hash(config),
            "viewer": viewer,
        }
    config = _apply_permissions(config, db, account.id, session)
    if is_review and key == "mine":
        config = _review_mine_config(config)
    return {
        "page_key": requested_key,
        "title": page.title or config["title"],
        "version": page.published_version,
        "access_mode": page.access_mode or "public",
        "config": config,
        "is_review": is_review,
        "review_popup": review_popup,
        "config_hash": _config_hash(config),
        "viewer": viewer,
    }
