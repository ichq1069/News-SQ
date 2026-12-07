from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import MatrixAccount, MatrixBinding, MatrixEvent, PlatformAccount, User, WechatAccount

PLATFORM_CHOICES = (
    "wechat",
    "mini",
    "xhs",
    "douyin",
    "weibo",
    "ins",
    "x",
    "bilibili",
    "zhihu",
    "toutiao",
    "other",
)

_SOURCE_PLATFORM_MAP = {
    "xhs": "xhs",
    "xiaohongshu": "xhs",
    "douyin": "douyin",
    "weibo": "weibo",
    "ins": "ins",
    "instagram": "ins",
    "x": "x",
    "twitter": "x",
    "bilibili": "bilibili",
    "zhihu": "zhihu",
    "toutiao": "toutiao",
    "wechat": "wechat",
    "weixin": "wechat",
    "mini": "mini",
}

_URL_PLATFORM_RULES: tuple[tuple[str, str], ...] = (
    ("mp.weixin.qq.com", "wechat"),
    ("weixin.qq.com", "wechat"),
    ("xiaohongshu.com", "xhs"),
    ("xhslink.com", "xhs"),
    ("douyin.com", "douyin"),
    ("iesdouyin.com", "douyin"),
    ("weibo.com", "weibo"),
    ("m.weibo.cn", "weibo"),
    ("bilibili.com", "bilibili"),
    ("zhihu.com", "zhihu"),
    ("toutiao.com", "toutiao"),
    ("instagram.com", "ins"),
    ("twitter.com", "x"),
    ("x.com", "x"),
)


def _visitor_key(request: Any, explicit: str = "") -> str:
    if explicit:
        return explicit[:64]
    try:
        ip = request.client.host if request is not None and request.client else ""
    except Exception:
        ip = ""
    ua = ""
    try:
        ua = str(request.headers.get("user-agent") or "") if request is not None else ""
    except Exception:
        ua = ""
    raw = f"{ip}|{ua}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def serialize_account(row: MatrixAccount, *, public: bool = False) -> dict[str, Any]:
    payload = {
        "id": row.id,
        "platform": row.platform,
        "name": row.name,
        "bio": row.bio,
        "avatar_url": row.avatar_url,
        "home_url": row.home_url,
        "qr_url": row.qr_url,
        "sort_order": row.sort_order,
        "enabled": row.enabled,
        "external_id": row.external_id if not public else (row.external_id or ""),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    return payload


def _existing_external_keys(db: Session) -> set[tuple[str, str]]:
    rows = db.scalars(select(MatrixAccount)).all()
    out: set[tuple[str, str]] = set()
    for row in rows:
        if row.external_id:
            out.add((row.platform, str(row.external_id)))
        out.add((row.platform, f"name:{row.name}"))
    return out


def _source_key(platform: str, external_id: str) -> str:
    return f"{platform}:{external_id}"


def list_sources(db: Session) -> list[dict[str, Any]]:
    """Collect extractable accounts from existing platform stores."""
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    existing = _existing_external_keys(db)

    def push(item: dict[str, Any]) -> None:
        platform = str(item.get("platform") or "")
        external_id = str(item.get("external_id") or "")
        if not platform or not external_id:
            return
        key = (platform, external_id)
        if key in seen:
            return
        seen.add(key)
        item["key"] = _source_key(platform, external_id)
        item["exists"] = (platform, external_id) in existing or (platform, f"name:{item.get('name') or ''}") in existing
        items.append(item)

    wechat_rows = db.scalars(select(WechatAccount).order_by(WechatAccount.id.asc())).all()
    for row in wechat_rows:
        platform = "mini" if (row.account_type or "").lower() == "mini" else "wechat"
        push(
            {
                "source_type": "wechat_account",
                "platform": platform,
                "external_id": str(row.id),
                "name": row.name or row.original_id or row.app_id or f"公众号{row.id}",
                "bio": "",
                "avatar_url": "",
                "home_url": "",
                "qr_url": row.follow_qr_url or "",
                "ref": {"wechat_account_id": row.id, "app_id": row.app_id, "original_id": row.original_id},
            }
        )

    mini_appid = (os.getenv("WECHAT_MINI_APPID") or "").strip()
    if mini_appid:
        already = any(i["platform"] == "mini" and (i.get("ref") or {}).get("app_id") == mini_appid for i in items)
        if not already:
            has_db = any((i.get("ref") or {}).get("app_id") == mini_appid for i in items)
            if not has_db:
                push(
                    {
                        "source_type": "env_mini",
                        "platform": "mini",
                        "external_id": mini_appid,
                        "name": "微信小程序",
                        "bio": "",
                        "avatar_url": "",
                        "home_url": "",
                        "qr_url": "",
                        "ref": {"app_id": mini_appid},
                    }
                )

    platform_rows = db.scalars(
        select(PlatformAccount)
        .where(PlatformAccount.status != "deleted")
        .order_by(PlatformAccount.id.asc())
    ).all()
    for row in platform_rows:
        mapped = _SOURCE_PLATFORM_MAP.get((row.platform or "").lower())
        if not mapped or mapped not in PLATFORM_CHOICES:
            continue
        try:
            profile = json.loads(row.profile_json or "{}")
        except Exception:
            profile = {}
        if not isinstance(profile, dict):
            profile = {}
        bio = str(profile.get("description") or profile.get("desc") or profile.get("bio") or "")[:1000]
        home_url = str(profile.get("home_url") or profile.get("profile_url") or profile.get("url") or "")
        push(
            {
                "source_type": "platform_account",
                "platform": mapped,
                "external_id": str(row.id),
                "name": row.nickname or row.external_user_id or f"{mapped}-{row.id}",
                "bio": bio,
                "avatar_url": row.avatar_url or "",
                "home_url": home_url,
                "qr_url": "",
                "ref": {"platform_account_id": row.id, "platform": row.platform, "external_user_id": row.external_user_id},
            }
        )

    items.sort(key=lambda x: (x["platform"], x["name"] or "", x["external_id"]))
    return items


def extract_sources(db: Session, source_keys: list[str]) -> dict[str, Any]:
    """Create matrix accounts from selected source keys (idempotent)."""
    wanted = {str(k).strip() for k in source_keys if str(k).strip()}
    if not wanted:
        raise ValueError("请选择要提取的来源")
    sources = {item["key"]: item for item in list_sources(db)}
    created: list[dict[str, Any]] = []
    skipped: list[str] = []
    missing: list[str] = []
    for key in sorted(wanted):
        item = sources.get(key)
        if item is None:
            missing.append(key)
            continue
        platform = str(item["platform"])
        if platform not in PLATFORM_CHOICES:
            skipped.append(key)
            continue
        external_id = str(item["external_id"])
        exists = db.scalar(
            select(MatrixAccount).where(
                MatrixAccount.platform == platform,
                MatrixAccount.external_id == external_id,
            )
        )
        if exists is not None:
            skipped.append(key)
            continue
        row = create_account(
            db,
            {
                "platform": platform,
                "name": str(item.get("name") or "")[:128],
                "bio": str(item.get("bio") or ""),
                "avatar_url": str(item.get("avatar_url") or ""),
                "home_url": str(item.get("home_url") or ""),
                "qr_url": str(item.get("qr_url") or ""),
                "sort_order": 0,
                "enabled": True,
                "external_id": external_id,
                "meta": {"source_type": item.get("source_type"), "source_key": key, "ref": item.get("ref") or {}},
            },
        )
        created.append({"id": row.id, "key": key, "platform": platform, "name": row.name})
    return {"created": created, "skipped": skipped, "missing": missing}


def detect_platform_from_url(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        host = ""
    if not host:
        return "other"
    for needle, platform in _URL_PLATFORM_RULES:
        if host == needle or host.endswith("." + needle):
            return platform
    return "other"


_META_RE = {
    "og:title": re.compile(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']*)["\']', re.I),
    "og:description": re.compile(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']*)["\']', re.I),
    "og:image": re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']*)["\']', re.I),
    "og:url": re.compile(r'<meta[^>]+property=["\']og:url["\'][^>]+content=["\']([^"\']*)["\']', re.I),
    "twitter:title": re.compile(r'<meta[^>]+name=["\']twitter:title["\'][^>]+content=["\']([^"\']*)["\']', re.I),
    "twitter:description": re.compile(r'<meta[^>]+name=["\']twitter:description["\'][^>]+content=["\']([^"\']*)["\']', re.I),
    "title": re.compile(r"<title[^>]*>([^<]+)</title>", re.I),
}


def _meta_content(html: str, key: str) -> str:
    pattern = _META_RE.get(key)
    if not pattern:
        return ""
    match = pattern.search(html or "")
    if not match:
        return ""
    value = match.group(1).strip()
    value = (
        value.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&nbsp;", " ")
    )
    return value


def parse_home_page(html: str, url: str) -> dict[str, str]:
    title = _meta_content(html, "og:title") or _meta_content(html, "twitter:title") or _meta_content(html, "title")
    description = _meta_content(html, "og:description") or _meta_content(html, "twitter:description")
    image = _meta_content(html, "og:image")
    canonical = _meta_content(html, "og:url") or url
    title = re.sub(r"\s+", " ", title).strip()[:128]
    description = re.sub(r"\s+", " ", description).strip()[:1000]
    return {
        "name": title,
        "bio": description,
        "avatar_url": image,
        "home_url": canonical or url,
    }


def import_from_home_url(db: Session, url: str, *, platform: str = "", name: str = "", enabled: bool = True) -> dict[str, Any]:
    raw = (url or "").strip()
    if not raw:
        raise ValueError("主页链接不能为空")
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    parsed = urlparse(raw)
    if not parsed.hostname:
        raise ValueError("主页链接无效")
    detected = detect_platform_from_url(raw)
    final_platform = platform if platform in PLATFORM_CHOICES else detected
    if final_platform not in PLATFORM_CHOICES:
        final_platform = "other"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    meta: dict[str, str] = {}
    html = ""
    try:
        with httpx.Client(follow_redirects=True, timeout=12.0, headers=headers, verify=True) as client:
            resp = client.get(raw)
            resp.raise_for_status()
            html = resp.text[:400_000]
            final_url = str(resp.url or raw)
            meta = parse_home_page(html, final_url)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"matrix import url fetch failed url={raw}: {exc}")
        meta = parse_home_page("", raw)
        if not meta.get("name"):
            host = parsed.hostname or ""
            meta["name"] = name.strip() or host or raw

    final_name = (name or "").strip() or meta.get("name") or parsed.hostname or raw
    external_id = hashlib.sha256(f"{final_platform}|{raw}".encode("utf-8")).hexdigest()[:32]
    exists = db.scalar(
        select(MatrixAccount).where(
            MatrixAccount.platform == final_platform,
            MatrixAccount.external_id == external_id,
        )
    )
    if exists is not None:
        return {"id": exists.id, "created": False, "platform": exists.platform, "name": exists.name}

    row = create_account(
        db,
        {
            "platform": final_platform,
            "name": final_name[:128],
            "bio": meta.get("bio") or "",
            "avatar_url": meta.get("avatar_url") or "",
            "home_url": meta.get("home_url") or raw,
            "qr_url": "",
            "sort_order": 0,
            "enabled": bool(enabled),
            "external_id": external_id,
            "meta": {"source_type": "home_url", "home_url": raw, "detected_platform": detected},
        },
    )
    return {"id": row.id, "created": True, "platform": row.platform, "name": row.name}


def list_admin_accounts(db: Session, platform: str = "") -> list[MatrixAccount]:
    stmt = select(MatrixAccount)
    if platform:
        stmt = stmt.where(MatrixAccount.platform == platform)
    return list(db.scalars(stmt.order_by(MatrixAccount.sort_order.asc(), MatrixAccount.id.asc())).all())


def list_public_accounts(db: Session) -> list[MatrixAccount]:
    stmt = select(MatrixAccount).where(MatrixAccount.enabled.is_(True))
    return list(db.scalars(stmt.order_by(MatrixAccount.sort_order.asc(), MatrixAccount.id.asc())).all())


def create_account(db: Session, payload: dict[str, Any]) -> MatrixAccount:
    row = MatrixAccount(
        platform=str(payload.get("platform") or "other"),
        name=str(payload.get("name") or ""),
        bio=str(payload.get("bio") or ""),
        avatar_url=str(payload.get("avatar_url") or ""),
        home_url=str(payload.get("home_url") or ""),
        qr_url=str(payload.get("qr_url") or ""),
        sort_order=int(payload.get("sort_order") or 0),
        enabled=bool(payload.get("enabled", True)),
        external_id=str(payload.get("external_id") or ""),
        meta=payload.get("meta") or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_account(db: Session, row: MatrixAccount, payload: dict[str, Any]) -> MatrixAccount:
    for key in ("platform", "name", "bio", "avatar_url", "home_url", "qr_url", "external_id"):
        if key in payload and payload[key] is not None:
            setattr(row, key, str(payload[key]))
    if "sort_order" in payload and payload["sort_order"] is not None:
        row.sort_order = int(payload["sort_order"])
    if "enabled" in payload and payload["enabled"] is not None:
        row.enabled = bool(payload["enabled"])
    if "meta" in payload:
        row.meta = payload.get("meta") or None
    db.commit()
    db.refresh(row)
    return row


def delete_account(db: Session, row: MatrixAccount) -> None:
    db.execute(MatrixEvent.__table__.delete().where(MatrixEvent.account_id == row.id))
    # bindings that reference this matrix account
    db.execute(
        MatrixBinding.__table__.delete().where(
            (MatrixBinding.a_platform == "matrix") & (MatrixBinding.a_ref_id == str(row.id))
            | ((MatrixBinding.b_platform == "matrix") & (MatrixBinding.b_ref_id == str(row.id)))
        )
    )
    db.delete(row)
    db.commit()


def record_event(
    db: Session,
    *,
    event_type: str,
    account_id: Optional[int] = None,
    visitor_key: str = "",
    qrcode_id: Optional[int] = None,
) -> None:
    if event_type not in ("page_view", "card_click", "qr_expose", "scan"):
        return
    try:
        db.add(
            MatrixEvent(
                account_id=account_id,
                event_type=event_type,
                visitor_key=visitor_key[:64],
                qrcode_id=qrcode_id,
            )
        )
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning(f"matrix event write failed: {type(exc).__name__}: {exc}")


def stats_overview(db: Session, days: int = 30) -> dict[str, Any]:
    from datetime import timedelta

    from backend.app.core.time import shanghai_now

    since = shanghai_now() - timedelta(days=max(1, min(days, 365)))
    rows = db.execute(
        select(
            MatrixEvent.account_id,
            MatrixEvent.event_type,
            func.count(MatrixEvent.id),
        )
        .where(MatrixEvent.created_at >= since)
        .group_by(MatrixEvent.account_id, MatrixEvent.event_type)
    ).all()
    by_account: dict[int, dict[str, int]] = {}
    totals = {"page_view": 0, "card_click": 0, "qr_expose": 0, "scan": 0}
    for account_id, event_type, count in rows:
        key = int(account_id or 0)
        by_account.setdefault(key, {"page_view": 0, "card_click": 0, "qr_expose": 0, "scan": 0})
        if event_type in by_account[key]:
            by_account[key][event_type] = int(count)
            totals[event_type] = totals.get(event_type, 0) + int(count)
    accounts = list_admin_accounts(db)
    items = []
    for row in accounts:
        metrics = by_account.get(row.id, {"page_view": 0, "card_click": 0, "qr_expose": 0, "scan": 0})
        items.append(
            {
                "id": row.id,
                "platform": row.platform,
                "name": row.name,
                "enabled": row.enabled,
                **metrics,
            }
        )
    # orphan events (account deleted)
    orphan = by_account.get(0)
    return {"range_days": days, "totals": totals, "items": items, "orphan": orphan}


def related_for_public(db: Session, row: MatrixAccount) -> list[dict[str, Any]]:
    bindings = db.scalars(
        select(MatrixBinding).where(
            MatrixBinding.enabled.is_(True),
            (
                ((MatrixBinding.a_platform == "matrix") & (MatrixBinding.a_ref_id == str(row.id)))
                | ((MatrixBinding.b_platform == "matrix") & (MatrixBinding.b_ref_id == str(row.id)))
            ),
        )
    ).all()
    out: list[dict[str, Any]] = []
    for bind in bindings:
        other_platform = bind.b_platform if bind.a_platform == "matrix" and bind.a_ref_id == str(row.id) else bind.a_platform
        other_ref = bind.b_ref_id if bind.a_platform == "matrix" and bind.a_ref_id == str(row.id) else bind.a_ref_id
        other_label = bind.b_label if bind.a_platform == "matrix" and bind.a_ref_id == str(row.id) else bind.a_label
        if other_platform == "matrix":
            target = db.get(MatrixAccount, int(other_ref or 0))
            if target is None or not target.enabled:
                continue
            out.append(
                {
                    "platform": target.platform,
                    "name": target.name,
                    "home_url": target.home_url,
                    "qr_url": target.qr_url,
                    "label": other_label or target.name,
                    "binding_id": bind.id,
                }
            )
        else:
            out.append(
                {
                    "platform": other_platform,
                    "name": other_label,
                    "home_url": "",
                    "qr_url": "",
                    "label": other_label,
                    "binding_id": bind.id,
                }
            )
    return out


def create_binding(db: Session, payload: dict[str, Any]) -> MatrixBinding:
    row = MatrixBinding(
        a_platform=str(payload.get("a_platform") or ""),
        a_ref_id=str(payload.get("a_ref_id") or ""),
        a_label=str(payload.get("a_label") or ""),
        b_platform=str(payload.get("b_platform") or ""),
        b_ref_id=str(payload.get("b_ref_id") or ""),
        b_label=str(payload.get("b_label") or ""),
        enabled=bool(payload.get("enabled", True)),
    )
    if not row.a_platform or not row.a_ref_id or not row.b_platform or not row.b_ref_id:
        raise ValueError("绑定双方 platform 与 ref 必填")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def delete_binding(db: Session, row: MatrixBinding) -> None:
    db.delete(row)
    db.commit()


def list_bindings(db: Session) -> list[MatrixBinding]:
    return list(db.scalars(select(MatrixBinding).order_by(MatrixBinding.id.desc())).all())


def serialize_binding(row: MatrixBinding) -> dict[str, Any]:
    return {
        "id": row.id,
        "a_platform": row.a_platform,
        "a_ref_id": row.a_ref_id,
        "a_label": row.a_label,
        "b_platform": row.b_platform,
        "b_ref_id": row.b_ref_id,
        "b_label": row.b_label,
        "enabled": row.enabled,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
