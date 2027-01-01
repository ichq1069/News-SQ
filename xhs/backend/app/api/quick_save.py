from __future__ import annotations

import queue
import re
import threading
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import requests
from loguru import logger
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal, get_db
from backend.app.core.deps import get_current_user
from backend.app.core.security import decrypt_text
from backend.app.core.time import shanghai_now
from backend.app.models import AccountCookieVersion, Note, NoteAsset, PlatformAccount, Task, User
from backend.app.services.note_exclusions import clear_note_exclusion

router = APIRouter(prefix="/quick-save", tags=["quick-save"])

MAX_LINKS = 5
_URL_STOP = "\\s<>\"'，。；！？、）】》\\u3000-\\u303f\\u4e00-\\u9fff\\uff00-\\uffef"
URL_RE = re.compile(rf"https?://[^{_URL_STOP}]+", re.IGNORECASE)
BARE_URL_RE = re.compile(
    rf"(?<![\w.])((?:xhslink\.(?:cn|com)|v\.douyin\.com|t\.cn|t\.co|(?:www\.)?(?:xiaohongshu|douyin|weibo)\.com|(?:www\.)?(?:x|twitter|instagram)\.com|mp\.weixin\.qq\.com)/[^{_URL_STOP}]+)",
    re.IGNORECASE,
)

PLATFORM_LABELS = {
    "xhs": "小红书",
    "douyin": "抖音",
    "weibo": "微博",
    "x": "X",
    "ins": "Instagram",
    "wx": "公众号",
}

PLATFORM_DOMAINS = {
    "xhs": ("xiaohongshu.com", "xhslink.com", "xhslink.cn"),
    "douyin": ("douyin.com", "iesdouyin.com"),
    "weibo": ("weibo.com", "weibo.cn", "t.cn"),
    "x": ("x.com", "twitter.com", "t.co"),
    "ins": ("instagram.com", "instagr.am"),
    "wx": ("mp.weixin.qq.com", "weixin.qq.com"),
}

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)


class QuickSaveRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    save: bool = True
    account_ids: dict[str, int] = Field(default_factory=dict)


def _host_matches(host: str, domain: str) -> bool:
    host = (host or "").lower().strip(".")
    return host == domain or host.endswith("." + domain)


def _detect_platform(url: str) -> Optional[str]:
    host = (urlparse(url).hostname or "").lower()
    for platform, domains in PLATFORM_DOMAINS.items():
        if any(_host_matches(host, domain) for domain in domains):
            return platform
    return None


def _is_known_url(url: str) -> bool:
    return _detect_platform(url) is not None


def _extract_links(text: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    # 多个链接可能直接相连（中间没有空格/换行），在每个 http(s):// 前断开
    chunks = re.split(r"(?=https?://)", text or "", flags=re.IGNORECASE)
    for chunk in chunks:
        found = URL_RE.findall(chunk)
        found.extend(match.group(1) for match in BARE_URL_RE.finditer(chunk))
        for raw in found:
            link = raw.strip().rstrip(".,;:!?)]}>\"'，。；：！？、）】》")
            if not link:
                continue
            if not link.startswith(("http://", "https://")):
                link = "https://" + link
            if not _is_known_url(link):
                continue
            key = link.lower()
            if key in seen:
                continue
            seen.add(key)
            links.append(link)
            if len(links) >= MAX_LINKS:
                return links
    return links


SHORT_LINK_HOSTS = (
    "xhslink.cn",
    "xhslink.com",
    "v.douyin.com",
    "t.cn",
    "t.co",
    "instagr.am",
)


def _is_login_wall(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    if "passport" in host or "login" in host:
        return True
    return any(marker in path for marker in ("/visitor/", "/visitor", "/login", "/signin"))


def _needs_resolution(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(_host_matches(host, domain) for domain in SHORT_LINK_HOSTS)


def _resolve_link(url: str) -> tuple[str, Optional[str]]:
    """只跟随平台短链跳转，避免长链被反爬页替换。"""
    platform = _detect_platform(url)
    if platform is None or not _needs_resolution(url):
        return url, platform
    try:
        response = requests.get(
            url,
            headers={"User-Agent": MOBILE_UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            timeout=(5, 15),
            allow_redirects=True,
            stream=True,
        )
        final_url = str(response.url or url)
        history = [str(item.url) for item in response.history]
        response.close()
    except Exception:
        return url, platform

    candidates = [final_url] + list(reversed(history))
    for candidate in candidates:
        if not _is_known_url(candidate) or _is_login_wall(candidate):
            continue
        return candidate, _detect_platform(candidate)
    return url, platform


def _normalize_xhs_url(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    match = re.search(r"/(?:explore|discovery/item)/([0-9a-zA-Z]+)", parsed.path or "")
    note_id = match.group(1) if match else ""
    if not note_id:
        return url, ""
    query = parse_qs(parsed.query or "")
    token = (query.get("xsec_token") or [""])[0]
    source = (query.get("xsec_source") or [""])[0] or "app_share"
    normalized = f"https://www.xiaohongshu.com/explore/{note_id}"
    if token:
        normalized += f"?xsec_token={token}&xsec_source={source}"
    return normalized, note_id


def _is_login_error(message: str) -> bool:
    text = str(message or "").lower()
    return any(
        key in text
        for key in ("登录已过期", "登录失效", "未登录", "expired", "login required", "not logged in", "请先登录")
    )


def _account_candidates(
    db: Session,
    user: User,
    platform: str,
    sub_type: Optional[str] = None,
    preferred_id: Optional[int] = None,
) -> list[PlatformAccount]:
    query = select(PlatformAccount).where(
        PlatformAccount.user_id == user.id,
        PlatformAccount.platform == platform,
        PlatformAccount.status != "deleted",
    )
    if sub_type:
        query = query.where(PlatformAccount.sub_type == sub_type)
    accounts = db.scalars(query.order_by(PlatformAccount.id.asc())).all()
    usable = [a for a in accounts if str(a.status or "") != "expired"]
    usable.sort(key=lambda a: 0 if str(a.status or "") == "active" else 1)
    if preferred_id:
        usable.sort(key=lambda a: 0 if a.id == preferred_id else 1)
    return usable


def _mark_expired(db: Session, account: PlatformAccount, message: str) -> None:
    account.status = "expired"
    account.status_message = f"链接速存检测到登录失效：{message}"[:500]
    db.commit()


def _existing_cover(db: Session, note: Note) -> str:
    try:
        from backend.app.api.notes import _serialize_note

        return str(_serialize_note(db, note).get("cover_url") or "")
    except Exception:
        return ""


def _saved_cover(
    db: Session,
    user_id: int,
    platform: str,
    note_id: str,
    fallback: str = "",
) -> str:
    note = db.scalars(
        select(Note).where(
            Note.user_id == user_id,
            Note.platform == platform,
            Note.note_id == note_id,
            Note.deleted_at.is_(None),
        )
    ).first()
    if note is None:
        return fallback
    return _existing_cover(db, note) or fallback


def _note_db_id(db: Session, user_id: int, platform: str, note_id: str) -> Optional[int]:
    if not note_id:
        return None
    value = db.scalar(
        select(Note.id).where(
            Note.user_id == user_id,
            Note.platform == platform,
            Note.note_id == note_id,
            Note.deleted_at.is_(None),
        )
    )
    return int(value) if value is not None else None


def _weibo_error_message(message: str) -> str:
    text = str(message or "")
    if "20101" in text or "该微博不存在" in text:
        return "微博不存在或已被删除，也可能是复制的链接 ID 不完整"
    if "login fetch failed" in text and "guest fetch failed" in text:
        return "微博详情抓取失败，请检查账号登录状态或稍后重试"
    return text


def _account_payload(account: Optional[PlatformAccount]) -> Optional[dict]:
    if account is None:
        return None
    return {
        "id": account.id,
        "nickname": account.nickname or "",
        "status": account.status or "",
    }


def _result(
    *,
    platform: Optional[str],
    original_url: str,
    resolved_url: str,
    status: str,
    error: str = "",
    note_id: str = "",
    title: str = "",
    author_name: str = "",
    cover_url: str = "",
    account: Optional[PlatformAccount] = None,
    created: int = 0,
    skipped: int = 0,
    job_id: Optional[int] = None,
    job_platform: str = "",
    note_db_id: Optional[int] = None,
    message: str = "",
    created_at: str = "",
) -> dict[str, Any]:
    return {
        "platform": platform or "",
        "platform_label": PLATFORM_LABELS.get(platform or "", "未知平台"),
        "original_url": original_url,
        "resolved_url": resolved_url,
        "status": status,
        "error": error,
        "note_id": note_id,
        "title": title,
        "author_name": author_name,
        "cover_url": cover_url,
        "account": _account_payload(account),
        "created": created,
        "skipped": skipped,
        "job_id": job_id,
        "job_platform": job_platform,
        "note_db_id": note_db_id,
        "message": message,
        "created_at": created_at or shanghai_now().isoformat(),
    }


def _first_line(value: str, limit: int = 80) -> str:
    for line in (value or "").splitlines():
        text = line.strip()
        if text:
            return text[:limit]
    return ""


def _first_line(value: str, limit: int = 80) -> str:
    for line in (value or "").splitlines():
        text = line.strip()
        if text:
            return text[:limit]
    return ""


def _auto_quick_direct(user_id: int, note_db_id: int) -> None:
    """新保存的笔记按图片/视频开关直接推送到对应 Telegram 群组。"""
    try:
        from backend.app.services.telegram_sync import get_setting_row, run_sync_background

        check = SessionLocal()
        try:
            row = get_setting_row(check, user_id=user_id, create=True)
            if row is None or not row.enabled:
                return
            from backend.app.models import Note

            note = check.get(Note, note_db_id)
            platform = note.platform if note is not None else ""
            asset_types = []
            if platform == "x":
                if row.x_auto_sync:
                    asset_types.extend(["image", "video"])
            elif platform == "ins":
                if row.ins_auto_sync:
                    asset_types.extend(["image", "video"])
            else:
                if row.auto_sync:
                    asset_types.append("image")
                if row.video_auto_sync:
                    asset_types.append("video")
        finally:
            check.close()
        if not asset_types:
            return
        run_sync_background(
            user_id,
            note_ids=[note_db_id],
            trigger="auto_direct",
            asset_types=tuple(asset_types),
            require_cloud_marked=False,
            delivery="direct",
        )
    except Exception as exc:
        logger.warning(f"quick save auto direct skipped: {exc}")
    try:
        from backend.app.services.yike_sync import maybe_auto_sync as yike_auto_sync

        yike_auto_sync(user_id, note_ids=[note_db_id])
    except Exception as exc:
        logger.debug(f"yike auto sync after quick save skipped: {exc}")


def _xhs_save(
    db: Session,
    user: User,
    url: str,
    note_id_hint: str,
    preferred_id: Optional[int] = None,
    source: str = "quick_save",
) -> dict[str, Any]:
    from backend.app.api.platforms.xhs.crawl import _save_normalized_notes
    from backend.app.api.platforms.xhs.pc import (
        _cookies_to_string,
        _normalize_detail_payload,
        get_xhs_pc_api_adapter_factory,
    )

    accounts = _account_candidates(db, user, "xhs", "pc", preferred_id=preferred_id)
    if not accounts:
        return _result(platform="xhs", original_url=url, resolved_url=url, status="error", error="没有可用的小红书 PC 账号，请先在账号矩阵登录或导入 Cookie")

    factory = get_xhs_pc_api_adapter_factory()
    last_error = ""
    for account in accounts:
        cookie_version = db.scalars(
            select(AccountCookieVersion)
            .where(AccountCookieVersion.platform_account_id == account.id)
            .order_by(AccountCookieVersion.created_at.desc())
        ).first()
        if cookie_version is None:
            last_error = "账号缺少 Cookie"
            continue
        try:
            cookies = _cookies_to_string(decrypt_text(cookie_version.encrypted_cookies))
            ok, message, raw = factory(cookies).get_note_info(url)
        except Exception as exc:
            last_error = str(exc)
            continue
        if not ok:
            last_error = str(message or "小红书详情抓取失败")
            if _is_login_error(last_error):
                _mark_expired(db, account, last_error)
                continue
            return _result(platform="xhs", original_url=url, resolved_url=url, status="error", error=last_error, account=account)
        normalized = _normalize_detail_payload(raw or {}, source_url=url)
        note_id = str(normalized.get("note_id") or note_id_hint or "")
        if not note_id:
            return _result(platform="xhs", original_url=url, resolved_url=url, status="error", error="笔记详情缺少 note_id", account=account)
        existing = db.scalars(
            select(Note).where(
                Note.user_id == user.id,
                Note.note_id == note_id,
                Note.deleted_at.is_(None),
            )
        ).first()
        if existing is not None:
            return _result(
                platform="xhs",
                original_url=url,
                resolved_url=url,
                status="exists",
                note_id=note_id,
                title=existing.title or _first_line(existing.content),
                author_name=existing.author_name or "",
                cover_url=_existing_cover(db, existing),
                account=account,
                skipped=1,
                note_db_id=existing.id,
                message="内容库已有该笔记",
            )
        clear_note_exclusion(db, user_id=user.id, note_id=note_id, platform="xhs")
        saved = _save_normalized_notes(
            db,
            account,
            [normalized],
            source=source,
            respect_exclusions=False,
        )
        if not saved:
            return _result(platform="xhs", original_url=url, resolved_url=url, status="error", error="入库失败", account=account)
        note = saved[0]
        return _result(
            platform="xhs",
            original_url=url,
            resolved_url=url,
            status="saved",
            note_id=note_id,
            title=note.title or normalized.get("title") or _first_line(note.content, 80),
            author_name=note.author_name or normalized.get("author_name") or "",
            cover_url=_existing_cover(db, note)
            or str((normalized.get("image_urls") or [normalized.get("cover_url") or ""])[0] or ""),
            account=account,
            created=1,
            note_db_id=note.id,
            message="已保存到内容库",
        )
    return _result(
        platform="xhs",
        original_url=url,
        resolved_url=url,
        status="error",
        error=last_error or "所有小红书账号均不可用",
    )


def _douyin_save(
    db: Session,
    user: User,
    url: str,
    preferred_id: Optional[int] = None,
    source: str = "quick_save",
) -> dict[str, Any]:
    from backend.app.api.platforms.douyin._common import account_auth
    from backend.app.platforms.douyin import adapter
    from backend.app.platforms.douyin.ingest import upsert_works
    from backend.app.platforms.douyin.normalize import work_info_to_row

    accounts = _account_candidates(db, user, "douyin", preferred_id=preferred_id)
    if not accounts:
        return _result(platform="douyin", original_url=url, resolved_url=url, status="error", error="没有可用的抖音账号，请先在账号矩阵登录")

    last_error = ""
    for account in accounts:
        try:
            aweme = adapter.fetch_work_detail(account_auth(db, account), url)
            row = work_info_to_row(aweme)
        except Exception as exc:
            last_error = str(exc)
            if _is_login_error(last_error):
                _mark_expired(db, account, last_error)
                continue
            return _result(platform="douyin", original_url=url, resolved_url=url, status="error", error=last_error, account=account)
        note_id = str(row.get("note_id") or "")
        if not note_id:
            return _result(platform="douyin", original_url=url, resolved_url=url, status="error", error="作品详情缺少 note_id", account=account)
        existing = db.scalars(
            select(Note).where(
                Note.user_id == user.id,
                Note.platform == "douyin",
                Note.note_id == note_id,
                Note.deleted_at.is_(None),
            )
        ).first()
        if existing is not None:
            return _result(
                platform="douyin",
                original_url=url,
                resolved_url=url,
                status="exists",
                note_id=note_id,
                title=existing.title or _first_line(existing.content),
                author_name=existing.author_name or "",
                cover_url=_existing_cover(db, existing),
                account=account,
                skipped=1,
                note_db_id=existing.id,
                message="内容库已有该作品",
            )
        clear_note_exclusion(db, user_id=user.id, note_id=note_id, platform="douyin")
        counts = upsert_works(
            db, user.id, account, [row], source=source, respect_exclusions=False
        )
        return _result(
            platform="douyin",
            original_url=url,
            resolved_url=url,
            status="saved" if counts.get("created") else "exists",
            note_id=note_id,
            title=str(row.get("title") or ""),
            author_name=str(row.get("author_name") or ""),
            cover_url=_saved_cover(
                db, user.id, "douyin", note_id, str(row.get("cover_url") or "")
            ),
            account=account,
            created=int(counts.get("created") or 0),
            skipped=int(counts.get("skipped") or 0),
            note_db_id=_note_db_id(db, user.id, "douyin", note_id),
            message="已保存到内容库" if counts.get("created") else "内容库已有该作品",
        )
    return _result(platform="douyin", original_url=url, resolved_url=url, status="error", error=last_error or "所有抖音账号均不可用")


def _weibo_save(
    db: Session,
    user: User,
    url: str,
    preferred_id: Optional[int] = None,
    source: str = "quick_save",
) -> dict[str, Any]:
    from backend.app.api.platforms.weibo._common import fetch_status_json, load_account_cookie, parse_status_id
    from backend.app.services.weibo_ingest import upsert_works
    from backend.app.services.weibo_normalize import normalize_status

    status_id = parse_status_id(url)
    if not status_id:
        return _result(platform="weibo", original_url=url, resolved_url=url, status="error", error="无法识别微博作品链接")
    accounts = _account_candidates(db, user, "weibo", preferred_id=preferred_id)
    if not accounts:
        return _result(platform="weibo", original_url=url, resolved_url=url, status="error", error="没有可用的微博账号，请先在账号矩阵登录")

    last_error = ""
    for account in accounts:
        try:
            status_json = fetch_status_json(status_id, load_account_cookie(db, account))
            row = normalize_status(status_json)
        except Exception as exc:
            last_error = _weibo_error_message(str(exc))
            if _is_login_error(last_error):
                _mark_expired(db, account, last_error)
                continue
            return _result(platform="weibo", original_url=url, resolved_url=url, status="error", error=last_error, account=account)
        note_id = str(row.get("note_id") or "")
        if not note_id:
            return _result(platform="weibo", original_url=url, resolved_url=url, status="error", error="微博详情缺少作品 ID，可能已删除", account=account)
        existing = db.scalars(
            select(Note).where(
                Note.user_id == user.id,
                Note.platform == "weibo",
                Note.note_id == note_id,
                Note.deleted_at.is_(None),
            )
        ).first()
        if existing is not None:
            return _result(
                platform="weibo",
                original_url=url,
                resolved_url=url,
                status="exists",
                note_id=note_id,
                title=existing.title or _first_line(existing.content),
                author_name=existing.author_name or "",
                cover_url=_existing_cover(db, existing),
                account=account,
                skipped=1,
                note_db_id=existing.id,
                message="内容库已有该微博",
            )
        clear_note_exclusion(db, user_id=user.id, note_id=note_id, platform="weibo")
        counts = upsert_works(
            db, user.id, account, [row], source=source, respect_exclusions=False
        )
        return _result(
            platform="weibo",
            original_url=url,
            resolved_url=url,
            status="saved" if counts.get("created") else "exists",
            note_id=note_id,
            title=str(row.get("title") or ""),
            author_name=str(row.get("author_name") or ""),
            cover_url=_saved_cover(
                db, user.id, "weibo", note_id, str(row.get("cover_url") or "")
            ),
            account=account,
            created=int(counts.get("created") or 0),
            skipped=int(counts.get("skipped") or 0),
            note_db_id=_note_db_id(db, user.id, "weibo", note_id),
            message="已保存到内容库" if counts.get("created") else "内容库已有该微博",
        )
    return _result(platform="weibo", original_url=url, resolved_url=url, status="error", error=last_error or "所有微博账号均不可用")


def _wx_sn(url: str) -> str:
    path = urlparse(url).path or ""
    match = re.search(r"/s/([0-9A-Za-z_-]{6,})", path)
    if match:
        return match.group(1)
    return (url.split("?")[0].rstrip("/").split("/")[-1] or "")[:128]


_WX_IMAGE_HOSTS = ("mmbiz.qpic.cn", "mmbiz.qpic.com")
_WX_HTML_MARKERS = ("环境异常", "完成验证", "请输入验证", "操作频繁")
_WX_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
_WX_REFERER = {"Referer": "https://mp.weixin.qq.com/", "User-Agent": _WX_UA}


def _wx_is_content_image(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not any(host == h or host.endswith("." + h) for h in _WX_IMAGE_HOSTS):
        return False
    path = (urlparse(url).path or "").lower()
    # 仅收正文图（mmbiz_jpg/sz_mmbiz_* 等），排除头像 mmbiz/ 与默认占位
    return any(key in path for key in ("mmbiz_jpg", "mmbiz_png", "mmbiz_gif", "mmbiz_webp", "sz_mmbiz_"))


def _wx_extract_images(html: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()

    def _push(raw: str) -> None:
        url = (raw or "").strip().replace("\\/", "/")
        if not url.startswith(("http://", "https://")):
            if url.startswith("//"):
                url = "https:" + url
            else:
                return
        if not _wx_is_content_image(url):
            return
        # 去掉转义实体残片
        url = url.split("\\x26")[0].split("&amp;")[0]
        if url in seen:
            return
        seen.add(url)
        urls.append(url)

    # 图集字段 picture_page_info_list / cdn_url
    for match in re.finditer(r"cdn_url:\s*'([^']+)'", html):
        _push(match.group(1))
    # og / twitter 封面
    for match in re.finditer(
        r'property="(?:og|twitter):image"\s+content="([^"]+)"',
        html,
        flags=re.IGNORECASE,
    ):
        _push(match.group(1))
    # 正文 img
    for match in re.finditer(
        r"<img\b[^>]*?\b(?:data-src|src)=[\"'](https?://[^\"']+)[\"']",
        html,
        flags=re.IGNORECASE,
    ):
        _push(match.group(1))
    # 裸 mmbiz 链接（脚本内）
    for match in re.finditer(r"https?://mmbiz\.qpic\.(?:cn|com)/[^'\"\s<>]+", html):
        _push(match.group(0))
    return urls


def _wx_extract_text(html: str) -> str:
    import html as html_lib

    block = ""
    start = re.search(r"id=[\"']js_content[\"'][^>]*>", html, flags=re.IGNORECASE)
    if start:
        rest = html[start.end():]
        end_pos = len(rest)
        for pattern in (
            r'<div class="function_mod_area',
            r"id=[\"']js_tags[\"']",
            r"</div>\s*<script",
            r'<div class="rich_media_tool',
        ):
            match = re.search(pattern, rest, flags=re.IGNORECASE)
            if match and match.start() < end_pos:
                end_pos = match.start()
        block = rest[:end_pos]
    else:
        match = re.search(
            r"class=[\"']rich_media_content[^\"']*[\"'][^>]*>([\s\S]*?)</div>",
            html,
        )
        if match:
            block = match.group(1)
    text = re.sub(r"<[^>]+>", " ", block or "")
    text = re.sub(r"\s+", " ", text)
    text = html_lib.unescape(text).strip()
    if text:
        return text
    # 图集文正文常为空，退回 content_noencode / og:description
    match = re.search(r"content_noencode:\s*'([^']*)'", html)
    if match and match.group(1).strip():
        return html_lib.unescape(match.group(1)).strip()
    match = re.search(r'property="og:description"\s+content="([^"]*)"', html, flags=re.IGNORECASE)
    if match and match.group(1).strip():
        return match.group(1).strip()
    return ""


def _wx_parse_article(html: str, url: str) -> dict[str, Any]:
    title = ""
    match = re.search(r'property="og:title"\s+content="([^"]*)"', html, flags=re.IGNORECASE)
    if match:
        title = match.group(1).strip()
    if not title:
        match = re.search(r"title:\s*'([^']*)'", html)
        if match:
            title = match.group(1).strip()
    if not title:
        match = re.search(r"window\.msg_title\s*=\s*window\.title\s*=\s*'([^']*)'", html)
        if match:
            title = match.group(1).strip()

    author = ""
    match = re.search(r'property="og:article:author"\s+content="([^"]*)"', html, flags=re.IGNORECASE)
    if match:
        author = match.group(1).strip()
    if not author:
        match = re.search(r"nick_name:\s*'([^']*)'", html)
        if match:
            author = match.group(1).strip()

    create_time = ""
    match = re.search(r"create_time:\s*'([^']*)'", html)
    if match:
        create_time = match.group(1).strip()

    content = _wx_extract_text(html)
    images = _wx_extract_images(html)
    note_id = _wx_sn(url)
    return {
        "note_id": note_id,
        "title": title[:512],
        "content": content,
        "author_name": author[:128],
        "image_urls": images,
        "create_time": create_time,
        "source_url": url,
    }


def _wx_fetch_article(url: str) -> tuple[Optional[dict[str, Any]], str]:
    try:
        response = requests.get(
            url,
            headers=_WX_REFERER,
            timeout=(8, 25),
            allow_redirects=True,
        )
    except Exception as exc:
        return None, f"公众号文章抓取失败：{exc}"
    if response.status_code >= 400:
        return None, f"公众号文章抓取失败：HTTP {response.status_code}"
    html = response.text or ""
    if any(marker in html for marker in _WX_HTML_MARKERS) and "og:title" not in html:
        return None, "公众号访问触发验证，请稍后重试或改用应用内分享"
    if "js_content" not in html and "picture_page_info_list" not in html and "og:title" not in html:
        return None, "无法解析公众号文章正文"
    parsed = _wx_parse_article(html, str(response.url or url))
    if not parsed.get("note_id"):
        parsed["note_id"] = _wx_sn(url)
    if not parsed.get("title") and not parsed.get("image_urls"):
        return None, "公众号文章缺少标题与图片"
    return parsed, ""


def _wx_system_account(db: Session, user: User) -> PlatformAccount:
    account = db.scalars(
        select(PlatformAccount).where(
            PlatformAccount.user_id == user.id,
            PlatformAccount.platform == "wx",
            PlatformAccount.status != "deleted",
        ).order_by(PlatformAccount.id.asc())
    ).first()
    if account is not None:
        if str(account.status or "") == "expired":
            account.status = "active"
            account.status_message = ""
            db.commit()
        return account
    account = PlatformAccount(
        user_id=user.id,
        platform="wx",
        sub_type="system",
        nickname="公众号速存",
        status="active",
        status_message="",
        profile_json="{}",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def _wx_save(
    db: Session,
    user: User,
    url: str,
    preferred_id: Optional[int] = None,
    source: str = "quick_save",
) -> dict[str, Any]:
    article, error = _wx_fetch_article(url)
    if article is None:
        return _result(platform="wx", original_url=url, resolved_url=url, status="error", error=error)
    note_id = str(article.get("note_id") or _wx_sn(url))
    if not note_id:
        return _result(platform="wx", original_url=url, resolved_url=url, status="error", error="无法解析文章 ID")

    account = _wx_system_account(db, user)
    existing = db.scalars(
        select(Note).where(
            Note.user_id == user.id,
            Note.platform == "wx",
            Note.note_id == note_id,
            Note.deleted_at.is_(None),
        )
    ).first()
    cover = str((article.get("image_urls") or [""])[0] or "")
    if existing is not None:
        return _result(
            platform="wx",
            original_url=url,
            resolved_url=url,
            status="exists",
            note_id=note_id,
            title=existing.title or str(article.get("title") or ""),
            author_name=existing.author_name or str(article.get("author_name") or ""),
            cover_url=_existing_cover(db, existing) or cover,
            account=account,
            skipped=1,
            note_db_id=existing.id,
            message="内容库已有该公众号文章",
        )

    clear_note_exclusion(db, user_id=user.id, note_id=note_id, platform="wx")
    note = Note(
        user_id=user.id,
        platform_account_id=account.id,
        platform="wx",
        note_id=note_id,
        title=str(article.get("title") or "")[:512],
        content=str(article.get("content") or ""),
        author_name=str(article.get("author_name") or "")[:128],
        source=source,
        raw_json={
            "note_url": url,
            "create_time": str(article.get("create_time") or ""),
            "image_urls": article.get("image_urls") or [],
        },
    )
    db.add(note)
    db.flush()

    from backend.app.services.asset_downloader import download_asset_to_local

    image_urls = list(article.get("image_urls") or [])
    assets_failed = 0
    for index, image_url in enumerate(image_urls):
        local_path = download_asset_to_local(
            image_url,
            user.id,
            "image",
            extra_headers=_WX_REFERER,
            platform="wx",
        ) or ""
        if not local_path:
            assets_failed += 1
        db.add(
            NoteAsset(
                note_id=note.id,
                asset_type="image",
                url=image_url,
                local_path=local_path,
                sort_order=index,
            )
        )
    db.commit()

    return _result(
        platform="wx",
        original_url=url,
        resolved_url=url,
        status="saved",
        note_id=note_id,
        title=note.title,
        author_name=note.author_name,
        cover_url=_existing_cover(db, note) or cover,
        account=account,
        created=1,
        note_db_id=note.id,
        message=(
            "已保存到内容库"
            if not assets_failed
            else f"已保存到内容库，{assets_failed} 张图片下载失败"
        ),
    )


def _queued_save(
    db: Session,
    user: User,
    platform: str,
    url: str,
    preferred_id: Optional[int] = None,
) -> dict[str, Any]:
    accounts = _account_candidates(db, user, platform, preferred_id=preferred_id)
    if not accounts:
        label = PLATFORM_LABELS.get(platform, platform)
        return _result(platform=platform, original_url=url, resolved_url=url, status="error", error=f"没有可用的{label}账号，请先在账号矩阵登录")

    if platform == "x":
        from backend.app.services import x_crawl_service as service
    else:
        from backend.app.services import ins_crawl_service as service

    last_error = ""
    for account in accounts:
        try:
            job = service.create_job(db, user, account_id=account.id, username="", urls=[url])
        except HTTPException as exc:
            last_error = str(exc.detail)
            if "没有需要采集的新作品" in last_error:
                return _result(platform=platform, original_url=url, resolved_url=url, status="exists", account=account, skipped=1, message="内容库已有该作品")
            if _is_login_error(last_error):
                _mark_expired(db, account, last_error)
                continue
            return _result(platform=platform, original_url=url, resolved_url=url, status="error", error=last_error, account=account)
        except Exception as exc:
            last_error = str(exc)
            continue
        job_id = job.get("id") if isinstance(job, dict) else None
        return _result(
            platform=platform,
            original_url=url,
            resolved_url=url,
            status="queued",
            account=account,
            job_id=job_id,
            message="已加入抓取队列，完成后自动保存到内容库",
        )
    return _result(platform=platform, original_url=url, resolved_url=url, status="error", error=last_error or "账号不可用")


_QUICK_PLATFORM_ORDER = ("xhs", "douyin", "weibo", "x", "ins", "wx")
_QUICK_QUEUE: "queue.Queue[Optional[int]]" = queue.Queue()
_WORKER_LOCK = threading.Lock()
_WORKER: Optional[threading.Thread] = None
_STOP = threading.Event()


def _task_status(result: Optional[dict[str, Any]]) -> str:
    if not result:
        return "pending"
    return str(result.get("status") or "error")


def _quick_item_status(task_status: str, result: Optional[dict[str, Any]]) -> str:
    if task_status in ("pending", "running"):
        return task_status
    status = _task_status(result)
    if status == "saved":
        return "success"
    if status == "exists":
        return "skipped"
    return "failed"


def _serialize_quick_job(task: Task, *, detail: bool = False) -> dict[str, Any]:
    payload = task.payload if isinstance(task.payload, dict) else {}
    result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    result = result or {}
    status = str(task.status or "pending")
    item_status = _quick_item_status(status, result)
    result_status = _task_status(result)
    failed = 1 if item_status == "failed" else 0
    succeeded = 1 if item_status == "success" else 0
    skipped = 1 if item_status == "skipped" else 0
    account = result.get("account") if isinstance(result.get("account"), dict) else {}
    original_url = str(result.get("original_url") or payload.get("original_url") or "")
    resolved_url = str(result.get("resolved_url") or payload.get("resolved_url") or original_url)
    note_id = str(result.get("note_id") or "")
    title = str(result.get("title") or "")
    error = str(result.get("error") or "")
    job = {
        "id": task.id,
        "account_id": int(account.get("id") or payload.get("account_id") or 0),
        "platform": "quick",
        "display_platform": str(result.get("platform") or payload.get("platform") or ""),
        "username": title or original_url or f"速存任务 #{task.id}",
        "note_db_id": result.get("note_db_id"),
        "title": title,
        "status": status,
        "total": 1,
        "progress": int(task.progress or 0),
        "succeeded": succeeded,
        "failed": failed,
        "skipped": skipped,
        "error": error if status == "failed" else "",
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }
    if detail:
        job["items"] = [
            {
                "id": task.id,
                "shortcode": note_id,
                "url": resolved_url,
                "status": item_status,
                "note_id": result.get("note_db_id"),
                "error": error,
            }
        ]
        job["result_status"] = result_status
        job["message"] = str(result.get("message") or "")
        job["cover_url"] = str(result.get("cover_url") or "")
        job["author_name"] = str(result.get("author_name") or "")
        job["account_nickname"] = str(account.get("nickname") or "")
    return job


def list_quick_jobs(
    db: Session,
    current_user: User,
    page: int = 1,
    page_size: int = 30,
    platform: Optional[str] = None,
) -> dict[str, Any]:
    conditions = [Task.user_id == current_user.id, Task.task_type == "quick_save"]
    if platform:
        conditions.append(Task.platform == platform)
    total = int(
        db.scalar(select(func.count()).select_from(Task).where(*conditions)) or 0
    )
    rows = db.scalars(
        select(Task)
        .where(*conditions)
        .order_by(Task.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    from backend.app.services.note_media import attach_note_media

    items = [_serialize_quick_job(task) for task in rows]
    attach_note_media(db, items)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
    }


def get_quick_job(db: Session, current_user: User, job_id: int) -> dict[str, Any]:
    task = db.get(Task, job_id)
    if task is None or task.user_id != current_user.id or task.task_type != "quick_save":
        raise HTTPException(status_code=404, detail="任务不存在")
    return _serialize_quick_job(task, detail=True)


@router.get("/accounts")
def quick_save_accounts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PlatformAccount).where(
            PlatformAccount.user_id == current_user.id,
            PlatformAccount.platform.in_(_QUICK_PLATFORM_ORDER),
            PlatformAccount.status != "deleted",
        )
    ).all()
    items = []
    for account in rows:
        if account.platform == "xhs" and (account.sub_type or "") != "pc":
            continue
        status = str(account.status or "unknown")
        items.append(
            {
                "id": account.id,
                "platform": account.platform,
                "sub_type": account.sub_type or "",
                "nickname": account.nickname or "",
                "avatar_url": account.avatar_url or "",
                "status": status,
                "status_message": account.status_message or "",
                "usable": status != "expired",
            }
        )
    order = {platform: index for index, platform in enumerate(_QUICK_PLATFORM_ORDER)}
    items.sort(key=lambda row: (order.get(row["platform"], 99), row["status"] != "active", row["id"]))
    return {"items": items}


@router.get("/jobs")
def get_quick_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    platform: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_quick_jobs(db, current_user, page=page, page_size=page_size, platform=platform)


@router.get("/jobs/failed/summary")
def failed_jobs_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """速存失败任务汇总：按错误类型聚类，供管理端一键重试决策。"""
    rows = db.scalars(
        select(Task)
        .where(
            Task.user_id == current_user.id,
            Task.task_type == "quick_save",
            Task.status.in_(["failed", "exhausted"]),
        )
        .order_by(Task.id.desc())
        .limit(1000)
    ).all()
    by_error: dict[str, dict[str, Any]] = {}
    for task in rows:
        payload = task.payload if isinstance(task.payload, dict) else {}
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        error = str(result.get("error") or "").strip() or "未知错误"
        bucket = by_error.setdefault(
            error,
            {"error": error, "count": 0, "job_ids": [], "latest_created_at": ""},
        )
        bucket["count"] += 1
        if len(bucket["job_ids"]) < 200:
            bucket["job_ids"].append(task.id)
        created = task.created_at.isoformat() if task.created_at else ""
        if created > bucket["latest_created_at"]:
            bucket["latest_created_at"] = created
    groups = sorted(by_error.values(), key=lambda item: item["count"], reverse=True)
    return {
        "total": len(rows),
        "retryable": sum(item["count"] for item in groups),
        "groups": groups,
    }


class RetryFailedRequest(BaseModel):
    max_count: int = Field(default=50, ge=1, le=500)
    error_keyword: str = ""


@router.post("/jobs/failed/retry")
def retry_failed_jobs(
    payload: RetryFailedRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量重试失败的速存任务（可按错误关键词过滤）。"""
    body = payload or RetryFailedRequest()
    keyword = str(body.error_keyword or "").strip().lower()
    rows = db.scalars(
        select(Task)
        .where(
            Task.user_id == current_user.id,
            Task.task_type == "quick_save",
            Task.status.in_(["failed", "exhausted"]),
        )
        .order_by(Task.id.asc())
        .limit(1000)
    ).all()
    retried: list[int] = []
    skipped = 0
    for task in rows:
        if len(retried) >= int(body.max_count):
            break
        payload_data = task.payload if isinstance(task.payload, dict) else {}
        result = payload_data.get("result") if isinstance(payload_data.get("result"), dict) else {}
        error = str(result.get("error") or "").strip()
        if keyword and keyword not in error.lower():
            skipped += 1
            continue
        task.status = "pending"
        task.progress = 0
        task.retry_count = (task.retry_count or 0) + 1
        task.error_type = None
        task.started_at = None
        task.finished_at = None
        task_data = dict(task.payload or {})
        if isinstance(task_data.get("result"), dict):
            task_data["result"] = {}
        task.payload = task_data
        retried.append(task.id)
    if retried:
        db.commit()
        _ensure_worker()
        for task_id in retried:
            _QUICK_QUEUE.put(task_id)
    return {"retried": len(retried), "skipped": skipped}


@router.get("/jobs/{job_id}")
def get_quick_job_detail(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_quick_job(db, current_user, job_id)


@router.post("/jobs/{job_id}/retry")
def retry_quick_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.get(Task, job_id)
    if (
        task is None
        or task.user_id != current_user.id
        or task.task_type != "quick_save"
    ):
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status in ("pending", "running"):
        return _serialize_quick_job(task, detail=True)
    if task.status not in ("failed", "exhausted", "cancelled"):
        raise HTTPException(status_code=400, detail="该任务当前不可重试")
    task.status = "pending"
    task.progress = 0
    task.retry_count = (task.retry_count or 0) + 1
    task.error_type = None
    task.started_at = None
    task.finished_at = None
    payload = dict(task.payload or {})
    if isinstance(payload.get("result"), dict):
        payload["result"] = {}
    task.payload = payload
    db.commit()
    db.refresh(task)
    _ensure_worker()
    _QUICK_QUEUE.put(task.id)
    return _serialize_quick_job(task, detail=True)


def _create_quick_task(
    db: Session,
    user: User,
    *,
    platform: str,
    original_url: str,
    account: PlatformAccount,
    source: str = "quick_save",
) -> Task:
    task = Task(
        user_id=user.id,
        platform=platform,
        task_type="quick_save",
        status="pending",
        progress=0,
        payload={
            "platform": platform,
            "original_url": original_url,
            "resolved_url": original_url,
            "account_id": account.id,
            "account_nickname": account.nickname or "",
            "source": source,
        },
        created_at=shanghai_now(),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    _ensure_worker()
    _QUICK_QUEUE.put(task.id)
    return task


def _recover_pending_tasks() -> None:
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(Task)
            .where(Task.task_type == "quick_save", Task.status.in_(("pending", "running")))
            .order_by(Task.id.asc())
        ).all()
        recovered = []
        for task in rows:
            if task.status == "running":
                # 卡死兜底：running 超过 15 分钟视为失败，避免永久转圈
                started = task.started_at
                stuck = False
                if started is not None:
                    try:
                        from backend.app.core.time import shanghai_now

                        stuck = (shanghai_now() - started).total_seconds() > 15 * 60
                    except Exception:
                        stuck = True
                else:
                    stuck = True
                if stuck:
                    payload = dict(task.payload or {})
                    result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
                    result = dict(result or {})
                    result.setdefault("status", "error")
                    result.setdefault("error", "保存超时，请重试")
                    payload["result"] = result
                    task.payload = payload
                    task.status = "failed"
                    task.error_type = "quick_save_timeout"
                    task.progress = 100
                    task.finished_at = shanghai_now()
                    continue
                task.status = "pending"
                task.started_at = None
                task.progress = 0
            recovered.append(task)
        db.commit()
        for task in recovered:
            _QUICK_QUEUE.put(task.id)
    finally:
        db.close()


def _worker_loop() -> None:
    while not _STOP.is_set():
        task_id = _QUICK_QUEUE.get()
        try:
            if task_id is None:
                break
            _process_quick_task(task_id)
        except Exception:
            pass
        finally:
            _QUICK_QUEUE.task_done()


def _process_quick_task(task_id: int) -> None:
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None or task.task_type != "quick_save":
            return
        if task.status not in ("pending", "running"):
            return
        task.status = "running"
        task.started_at = shanghai_now()
        task.progress = 15
        db.commit()
        payload = dict(task.payload or {})
        user = db.get(User, task.user_id)
        if user is None:
            raise RuntimeError("用户不存在")
        link = str(payload.get("original_url") or "")
        preferred_id = int(payload.get("account_id") or 0) or None
        save_source = str(payload.get("source") or "quick_save")
        resolved_url, platform = _resolve_link(link)
        task.progress = 35
        db.commit()
        note_id_hint = ""
        if platform == "xhs":
            resolved_url, note_id_hint = _normalize_xhs_url(resolved_url)
        if not platform:
            result = _result(
                platform=None,
                original_url=link,
                resolved_url=resolved_url,
                status="unsupported",
                error="无法识别链接所属平台",
            )
        elif platform == "xhs":
            result = _xhs_save(db, user, resolved_url, note_id_hint, preferred_id=preferred_id, source=save_source)
            task.progress = 70
            db.commit()
        elif platform == "douyin":
            result = _douyin_save(db, user, resolved_url, preferred_id=preferred_id, source=save_source)
            task.progress = 70
            db.commit()
        elif platform == "weibo":
            result = _weibo_save(db, user, resolved_url, preferred_id=preferred_id, source=save_source)
            task.progress = 70
            db.commit()
        elif platform == "wx":
            result = _wx_save(db, user, resolved_url, preferred_id=preferred_id, source=save_source)
            task.progress = 70
            db.commit()
        else:
            result = _queued_save(db, user, platform, resolved_url, preferred_id=preferred_id)
            task.progress = 70
            db.commit()
        result["original_url"] = link
        result["resolved_url"] = resolved_url
        payload["resolved_url"] = resolved_url
        payload["result"] = result
        task.payload = payload
        task.status = "completed" if result.get("status") in ("saved", "exists") else "failed"
        task.error_type = None if task.status == "completed" else "quick_save_failed"
        task.progress = 100
        task.finished_at = shanghai_now()
        db.commit()
        if result.get("status") == "saved" and result.get("note_db_id"):
            _auto_quick_direct(user.id, int(result["note_db_id"]))
    except Exception as exc:
        db.rollback()
        try:
            task = db.get(Task, task_id)
            if task is not None and task.task_type == "quick_save":
                payload = dict(task.payload or {})
                payload["result"] = {
                    "platform": payload.get("platform") or "",
                    "original_url": payload.get("original_url") or "",
                    "resolved_url": payload.get("resolved_url") or "",
                    "status": "error",
                    "error": f"后台保存异常：{str(exc)[:300]}",
                }
                task.payload = payload
                task.status = "failed"
                task.error_type = "quick_save_exception"
                task.progress = 100
                task.finished_at = shanghai_now()
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def _ensure_worker() -> None:
    global _WORKER
    with _WORKER_LOCK:
        if _WORKER is not None and _WORKER.is_alive():
            return
        _STOP.clear()
        _WORKER = threading.Thread(target=_worker_loop, name="quick-save-worker", daemon=True)
        _WORKER.start()


def start_quick_save_worker() -> None:
    global _WORKER
    with _WORKER_LOCK:
        if _WORKER is not None and _WORKER.is_alive():
            return
        _STOP.clear()
        _recover_pending_tasks()
        _WORKER = threading.Thread(target=_worker_loop, name="quick-save-worker", daemon=True)
        _WORKER.start()


def shutdown_quick_save_worker() -> None:
    _STOP.set()
    _QUICK_QUEUE.put(None)


@router.post("")
def quick_save(
    payload: QuickSaveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    links = _extract_links(payload.text)
    if not links:
        return {
            "results": [],
            "total": 0,
            "saved": 0,
            "skipped": 0,
            "failed": 0,
            "message": "没有识别到支持平台的链接。支持小红书、抖音、微博、X、Instagram、公众号的分享文本或短链。",
        }

    results: list[dict[str, Any]] = []
    seen_resolved: set[str] = set()
    account_map = {
        str(key).lower(): int(value)
        for key, value in (payload.account_ids or {}).items()
        if str(key).strip() and value
    }
    for link in links:
        platform = _detect_platform(link)
        note_id_hint = ""
        if platform == "xhs":
            _, note_id_hint = _normalize_xhs_url(link)
        dedupe_key = f"{platform}:{note_id_hint or link.lower()}"
        if dedupe_key in seen_resolved:
            continue
        seen_resolved.add(dedupe_key)
        if not platform:
            result = _result(platform=None, original_url=link, resolved_url=link, status="unsupported", error="无法识别链接所属平台")
        elif not payload.save:
            resolved_url, platform = _resolve_link(link)
            if platform == "xhs":
                resolved_url, _ = _normalize_xhs_url(resolved_url)
            result = _result(platform=platform, original_url=link, resolved_url=resolved_url, status="resolved", message="链接已解析")
        else:
            preferred_id = account_map.get(platform)
            sub_type = "pc" if platform == "xhs" else None
            accounts = _account_candidates(
                db, current_user, platform, sub_type=sub_type, preferred_id=preferred_id
            )
            if platform == "wx":
                # 公众号文章无需账号矩阵，走后台任务直存
                account = _wx_system_account(db, current_user)
                task = _create_quick_task(
                    db,
                    current_user,
                    platform=platform,
                    original_url=link,
                    account=account,
                )
                result = _result(
                    platform=platform,
                    original_url=link,
                    resolved_url=link,
                    status="queued",
                    account=account,
                    job_id=task.id,
                    job_platform="quick",
                    message="已提交，后台抓取公众号文章并保存到内容库",
                )
            elif not accounts:
                label = PLATFORM_LABELS.get(platform, platform)
                result = _result(
                    platform=platform,
                    original_url=link,
                    resolved_url=link,
                    status="error",
                    error=f"没有可用的{label}账号，请先在账号矩阵登录或导入 Cookie",
                )
            elif platform in ("xhs", "douyin", "weibo"):
                task = _create_quick_task(
                    db,
                    current_user,
                    platform=platform,
                    original_url=link,
                    account=accounts[0],
                )
                result = _result(
                    platform=platform,
                    original_url=link,
                    resolved_url=link,
                    status="queued",
                    account=accounts[0],
                    job_id=task.id,
                    job_platform="quick",
                    message="已提交，后台按顺序保存到内容库",
                )
            else:
                resolved_url, resolved_platform = _resolve_link(link)
                result = _queued_save(
                    db,
                    current_user,
                    resolved_platform or platform,
                    resolved_url,
                    preferred_id=preferred_id,
                )
                result["original_url"] = link
        results.append(result)

    saved = sum(1 for r in results if r.get("status") in ("saved", "queued"))
    skipped = sum(1 for r in results if r.get("status") == "exists")
    failed = sum(1 for r in results if r.get("status") in ("error", "unsupported"))
    return {
        "results": results,
        "total": len(results),
        "saved": saved,
        "skipped": skipped,
        "failed": failed,
        "message": "",
    }
