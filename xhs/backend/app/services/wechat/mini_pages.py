from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    WechatMiniPage,
    WechatMiniPageGrant,
    WechatMiniPageVersion,
    WechatMiniUser,
)
from backend.app.services.wechat import mini as mini_service

PAGE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
RESERVED_PAGE_KEYS: set[str] = set()
ACCESS_MODES = ("public", "login", "grant")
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
    "rich_text",
    "subscribe",
}
MAX_COMPONENTS = 80
MAX_CONFIG_BYTES = 512 * 1024

DEFAULT_THEME = {
    "background": "#111111",
    "card": "#1c1c1e",
    "text": "#f5f5f5",
    "muted": "#8e8e93",
    "primary": "#ff2d55",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "title": "相册",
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
    if page_key != "home":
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
    clean_components = []
    for index, item in enumerate(components):
        if not isinstance(item, dict):
            _fail("组件格式错误")
        component_type = str(item.get("type") or "").strip()
        if component_type not in COMPONENT_TYPES:
            _fail(f"不支持的组件类型: {component_type or '空'}")
        props = item.get("props")
        if props is None:
            props = {}
        if not isinstance(props, dict):
            _fail("组件属性格式错误")
        component_id = str(item.get("id") or f"block-{index + 1}")[:64]
        clean_components.append(
            {"id": component_id, "type": component_type, "props": props}
        )
    clean = {"title": title, "theme": clean_theme, "components": clean_components}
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
        "draft_updated_at": page.draft_updated_at,
        "published_at": page.published_at,
        "created_at": page.created_at,
        "updated_at": page.updated_at,
    }


def list_pages(db: Session, account_id: int) -> list[dict[str, Any]]:
    ensure_page(db, account_id, "home")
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
    page = _get(db, account_id, key)
    mode = (page.access_mode if page is not None else "public") or "public"
    if mode not in ACCESS_MODES:
        mode = "public"
    user_id = int(session.get("uid") or 0) if session else 0
    allowed = mode == "public"
    if mode == "login":
        allowed = bool(user_id)
    elif mode == "grant":
        allowed = bool(user_id) and (
            db.scalar(
                select(WechatMiniPageGrant.id).where(
                    WechatMiniPageGrant.account_id == account_id,
                    WechatMiniPageGrant.page_key == key,
                    WechatMiniPageGrant.user_id == user_id,
                )
            )
            is not None
        )
    reason = {
        "public": "",
        "login": "登录后即可访问该页面",
        "grant": "该页面需要授权访问",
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
) -> dict[str, Any]:
    if mode not in ACCESS_MODES:
        _fail("不支持的访问模式")
    page = ensure_page(db, account_id, page_key)
    page.access_mode = mode
    page.updated_at = shanghai_now()
    db.execute(
        delete(WechatMiniPageGrant).where(
            WechatMiniPageGrant.account_id == account_id,
            WechatMiniPageGrant.page_key == page.page_key,
        )
    )
    if mode == "grant" and user_ids:
        valid_ids = set(
            db.scalars(
                select(WechatMiniUser.id).where(WechatMiniUser.id.in_(set(user_ids)))
            ).all()
        )
        for user_id in sorted(valid_ids):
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


def public_config(
    db: Session,
    app_id: str = "",
    page_key: str = "home",
    session: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    try:
        key = _page_key(page_key)
    except ValueError:
        key = "home"
    account = mini_service.resolve_account(db, app_id)
    if account is None:
        config = default_config(key)
        return {"page_key": key, "title": config["title"], "version": 0, "config": config}
    state = access_state(db, account.id, key, session)
    if not state["allowed"]:
        raise PageAccessDenied(str(state["mode"]), str(state["reason"]))
    page = _get(db, account.id, key)
    if page is None or not page.published_config:
        config = default_config(key)
        return {"page_key": key, "title": config["title"], "version": 0, "config": config}
    try:
        config = validate_config(page.published_config)
    except ValueError:
        config = default_config(key)
        return {"page_key": key, "title": config["title"], "version": 0, "config": config}
    return {
        "page_key": key,
        "title": page.title or config["title"],
        "version": page.published_version,
        "access_mode": page.access_mode or "public",
        "config": config,
    }
