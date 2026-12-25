from __future__ import annotations

import os
import re
import time
from typing import Any
from urllib.parse import quote, urlparse, urlsplit

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.signed_url import sign_media_url, sign_remote_image_url
from backend.app.models import Note, NoteAsset, User

_HOTLINK_SUFFIXES = (".sinaimg.cn", ".sinaimg.com", ".weibo.com", ".weibocdn.com", ".mwfb.cn")


def _display_url(asset: NoteAsset) -> str:
    if asset.local_path:
        return sign_media_url(asset.local_path)
    host = (urlparse(asset.url or "").hostname or "").lower()
    if asset.url and any(host.endswith(suffix) for suffix in _HOTLINK_SUFFIXES):
        return sign_remote_image_url(asset.url)
    return asset.url or ""


def list_platforms(
    db: Session, user: User, *, media_type: str = "image"
) -> list[dict[str, Any]]:
    asset_type = "video" if media_type == "video" else "image"
    statement = (
        select(Note.platform, func.count(NoteAsset.id))
        .join(NoteAsset, NoteAsset.note_id == Note.id)
        .where(
            NoteAsset.asset_type == asset_type,
            NoteAsset.deleted_at.is_(None),
            NoteAsset.private_at.is_(None),
            Note.deleted_at.is_(None),
        )
        .group_by(Note.platform)
        .order_by(Note.platform.asc())
    )
    if user.role != "admin":
        statement = statement.where(Note.user_id == user.id)
    return [
        {
            "platform": platform or "unknown",
            "image_count": int(count or 0) if asset_type == "image" else 0,
            "video_count": int(count or 0) if asset_type == "video" else 0,
        }
        for platform, count in db.execute(statement).all()
    ]


def list_platform_images(
    db: Session,
    user: User,
    *,
    platform: str = "",
    keyword: str = "",
    page: int = 1,
    page_size: int = 40,
    exclude_used: bool = False,
) -> dict[str, Any]:
    return list_platform_media(
        db,
        user,
        media_type="image",
        platform=platform,
        keyword=keyword,
        page=page,
        page_size=page_size,
        exclude_used=exclude_used,
    )


def list_platform_media(
    db: Session,
    user: User,
    *,
    media_type: str = "image",
    platform: str = "",
    keyword: str = "",
    page: int = 1,
    page_size: int = 40,
    exclude_used: bool = False,
    day: str = "",
) -> dict[str, Any]:
    asset_type = "video" if media_type == "video" else "image"
    statement = (
        select(NoteAsset, Note)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            NoteAsset.asset_type == asset_type,
            NoteAsset.deleted_at.is_(None),
            NoteAsset.private_at.is_(None),
            Note.deleted_at.is_(None),
        )
    )
    if user.role != "admin":
        statement = statement.where(Note.user_id == user.id)
    if platform:
        statement = statement.where(Note.platform == platform)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where((Note.title.ilike(pattern)) | (Note.author_name.ilike(pattern)))
    if str(day or "").strip():
        statement = statement.where(func.date(Note.created_at) == day.strip())
    if exclude_used:
        from backend.app.models import WechatDraftImage

        used_ids = select(WechatDraftImage.asset_id).where(WechatDraftImage.asset_id.isnot(None))
        statement = statement.where(NoteAsset.id.not_in(used_ids))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(NoteAsset.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": asset.id,
                "note_id": note.id,
                "platform": note.platform,
                "note_title": note.title,
                "author_name": note.author_name,
                "url": _display_url(asset),
                "media_type": asset_type,
                "filename": asset.local_path.rsplit("/", 1)[-1] if asset.local_path else "",
                "created_at": asset.id,
            }
            for asset, note in rows
        ],
    }


def list_stb_albums() -> list[dict[str, Any]]:
    from backend.app.api.stb_admin import _call

    data = _call("POST", "/api/admin/albums", json={"page": 1, "limit": 500})
    albums = data.get("albums") if isinstance(data, dict) else []
    return [
        {"id": str(item.get("_id") or ""), "name": str(item.get("name") or "未命名相册")}
        for item in (albums or [])
        if item.get("_id")
    ]


def list_stb_images(
    *,
    album_id: str = "",
    page: int = 1,
    page_size: int = 40,
    media_type: str = "image",
    access_token: str = "",
    sort: str = "desc",
    sort_field: str = "capturedAt",
    day: str = "",
) -> dict[str, Any]:
    return list_stb_media(
        album_id=album_id,
        media_type=media_type,
        page=page,
        page_size=page_size,
        access_token=access_token,
        sort=sort,
        sort_field=sort_field,
        day=day,
    )


def stb_public_album(
    album_id: str,
    *,
    path: str = "images",
    page: int = 1,
    page_size: int = 20,
    access_token: str = "",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """读取 STB 公开相册接口（含 stats）。传入 access_token 时按相册会话限制日期范围。"""
    from backend.app.api.stb_admin import _call

    if not album_id:
        return {}
    body: dict[str, Any] = {"page": page, "limit": page_size}
    body.update(extra or {})
    headers = {"X-Album-Access-Token": access_token} if access_token else None
    try:
        data = _call(
            "POST",
            f"/api/public/albums/{album_id}/{path}",
            json=body,
            headers=headers,
            service_token=not bool(access_token),
        )
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def stb_daily_counts(
    album_id: str,
    *,
    access_token: str = "",
    sort_field: str = "capturedAt",
    media_type: str = "all",
) -> dict[str, Any]:
    """按自然日统计相册可见内容数量，用于日期视图的日历。"""
    from backend.app.api.stb_admin import _call

    if not album_id:
        return {}
    headers = {"X-Album-Access-Token": access_token} if access_token else None
    try:
        data = _call(
            "POST",
            f"/api/public/albums/{album_id}/daily-counts",
            json={"sortField": sort_field, "mediaType": media_type},
            headers=headers,
            service_token=not bool(access_token),
        )
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def stb_album_session(album_id: str, entry_token: str) -> dict[str, Any]:
    """用入口令牌换取 STB 相册短期会话，返回 token 与 cutoff 信息。"""
    from backend.app.api.stb_admin import _call

    if not album_id or not entry_token:
        return {}
    try:
        data = _call(
            "POST",
            f"/api/public/albums/{album_id}/session",
            json={"token": entry_token},
            service_token=False,
        )
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def mark_stb_image_broken(
    album_id: str, image_id: str, *, access_token: str = "", reason: str = "preview"
) -> dict[str, Any]:
    """把加载失败的原图标记为失效，相册列表与统计随即隐藏。"""
    from backend.app.api.stb_admin import _call

    if not album_id or not image_id:
        return {}
    headers = {"X-Album-Access-Token": access_token} if access_token else None
    try:
        data = _call(
            "POST",
            f"/api/public/albums/{album_id}/images/{image_id}/broken",
            json={"reason": reason},
            headers=headers,
            service_token=not bool(access_token),
        )
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def stb_broken_images(
    album_id: str,
    *,
    access_token: str = "",
    page: int = 1,
    limit: int = 50,
    raise_on_error: bool = False,
) -> dict[str, Any]:
    """读取相册内失效图片清单，供管理员重新拉取或删除。"""
    from backend.app.api.stb_admin import _call

    if not album_id:
        return {}
    headers = {"X-Album-Access-Token": access_token} if access_token else None
    try:
        data = _call(
            "POST",
            f"/api/public/albums/{album_id}/broken-images",
            json={"page": page, "limit": limit},
            headers=headers,
            service_token=not bool(access_token),
        )
    except Exception:
        if raise_on_error:
            raise
        return {}
    return data if isinstance(data, dict) else {}


def resolve_share_link(url: str) -> dict[str, Any]:
    """调用 STB 解析服务，返回平台、标题与媒体地址。"""
    from backend.app.api.stb_admin import _call

    target = str(url or "").strip()
    if not target:
        return {}
    data = _call("POST", "/api/parse/admin/resolve", json={"url": target})
    return data if isinstance(data, dict) else {}


def refresh_stb_image(album_id: str, image_id: str) -> dict[str, Any]:
    """按来源链接重新解析并写回可用的原图地址。"""
    from backend.app.api.stb_admin import _call

    data = _call(
        "POST", f"/api/admin/albums/{album_id}/images/{image_id}/refresh-source", json={}
    )
    return data if isinstance(data, dict) else {}


def set_stb_source_meta(album_id: str, image_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """回填解析来源位置与图片唯一标识，供后续按 id 精确找回。"""
    from backend.app.api.stb_admin import _call

    if not album_id or not image_id:
        return {}
    data = _call(
        "POST",
        f"/api/admin/albums/{album_id}/images/{image_id}/source-meta",
        json=payload,
    )
    return data if isinstance(data, dict) else {}


def get_stb_image_original(album_id: str, image_id: str) -> dict[str, Any]:
    """读取 STB 图片的原图与 Telegram 冷备元数据。"""
    from backend.app.api.stb_admin import _call

    if not album_id or not image_id:
        return {}
    try:
        data = _call(
            "GET",
            f"/api/admin/albums/{album_id}/images/{image_id}/telegram-original",
        )
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    original = data.get("original")
    return original if isinstance(original, dict) else {}


def set_stb_telegram_original(
    album_id: str, image_id: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """记录原图在 Telegram 的 document file_id，供按需拉取。"""
    from backend.app.api.stb_admin import _call

    if not album_id or not image_id:
        return {}
    data = _call(
        "POST",
        f"/api/admin/albums/{album_id}/images/{image_id}/telegram-original",
        json=payload,
    )
    return data if isinstance(data, dict) else {}


_THUMB_PROXY_SUFFIXES = ("wo58.cn", "dhso.top")


def _xhs_original_url(value: Any, api_base: str = "") -> str:
    """从小红书图片地址提取 token，交给服务端挑选可用的最大原图。

    小红书不同批次的 token 落在不同 CDN（ci / sns-img / sns-avatar），固定拼
    ci.xiaohongshu.com 会让 `1040g2sg`、`1040g008` 等 token 返回 404。这里只负责
    提取 token，由 /api/media/xhs-original 逐个候选探测后返回最大可用图片。
    """
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not (host == "xhscdn.com" or host.endswith(".xhscdn.com") or host.endswith("xiaohongshu.com")):
        return ""
    match = re.search(r"/(?:notes_pre_post|note_pre_post_uhdr)/([A-Za-z0-9]+)", parsed.path)
    if match:
        token = match.group(1)
    else:
        # 部分 CDN 地址是裸 token：/{token}?imageView2/...
        segment = parsed.path.rstrip("/").rsplit("/", 1)[-1].split("!")[0]
        if not (segment.startswith("1040g") and len(segment) >= 16 and segment.isalnum()):
            return ""
        token = segment
    if len(token) < 16:
        return ""
    if api_base:
        return f"{api_base}/api/media/xhs-original?token={quote(token, safe='')}&fmt=jpg&v=2"
    return f"https://ci.xiaohongshu.com/notes_pre_post/{token}?imageView2/2/w/0/format/jpg"


_WEIBO_HOSTS = ("sinaimg.cn", "sinaimg.com", "weibocdn.com")
_WEIBO_SIZE_SEGMENT_RE = re.compile(
    r"/(?:orj\d+|mw\d+|bmiddle|small|thumbnail|thumb\d+|square)(?=/)"
)
_GOOGLE_HOSTS = ("googleusercontent.com", "gstatic.com")
_GOOGLE_SIZE_SUFFIX_RE = re.compile(r"=[whs]\d+(?:-[a-z0-9]+)*$", re.IGNORECASE)
_ORIGINAL_PROXY_SUFFIXES = (
    "xhscdn.com",
    "xiaohongshu.com",
    # STB 已入库的原图常放在 R2（stbfile.wo58.cn）。该域名走 Cloudflare 直连时
    # cf-cache-status 为 DYNAMIC、不缓存，大图从国内拉要几十秒；改走 /api/media/proxy
    # 由 EdgeOne 边缘缓存后回源，TTFB 从 60s+ 降到 1s 级。
    "stbfile.wo58.cn",
    "b2.gcore.dhso.top",
    "xhs-b2.wo58.cn",
    "b2.wo58.cn",
    "sinaimg.cn",
    "sinaimg.com",
    "weibocdn.com",
    "douyinpic.com",
    "douyincdn.com",
    "byteimg.com",
    "hdslb.com",
    "mmbiz.qpic.cn",
    "mmbiz.qpic.com",
    "postimg.cc",
    "googleusercontent.com",
    "twimg.com",
    "cdninstagram.com",
    "fbcdn.net",
    "tiktokcdn.com",
    "tiktokcdn-us.com",
)


def _weibo_original_url(value: Any) -> str:
    """微博缩略图路径换成 large，取平台允许的最大尺寸。"""
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not any(host == suffix or host.endswith("." + suffix) for suffix in _WEIBO_HOSTS):
        return ""
    if re.search(r"/(?:large|original)/", parsed.path):
        return raw
    if not _WEIBO_SIZE_SEGMENT_RE.search(parsed.path):
        return raw
    return _WEIBO_SIZE_SEGMENT_RE.sub("/large", raw, count=1)


def _google_original_url(value: Any) -> str:
    """Google 图片的 =w/-h 缩放后缀换成 =s0，取原始尺寸。"""
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not any(host == suffix or host.endswith("." + suffix) for suffix in _GOOGLE_HOSTS):
        return ""
    if not _GOOGLE_SIZE_SUFFIX_RE.search(raw):
        return raw
    return _GOOGLE_SIZE_SUFFIX_RE.sub("=s0", raw, count=1)


def _external_original_url(value: Any) -> str:
    raw = str(value or "").strip()
    parsed = urlsplit(raw)
    return raw if parsed.scheme in ("http", "https") else ""


_OWN_STORAGE_SUFFIXES = ("wo58.cn", "dhso.top")


def _is_own_storage_url(raw: str) -> bool:
    value = (raw or "").strip()
    if not value:
        return False
    if value.startswith("/"):
        return True
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in _OWN_STORAGE_SUFFIXES)


def _pick_original_by_priority(record: dict[str, Any], base: str) -> str:
    """原图取体积最大的可用存档：telegram 原始文件 > r2/b2 副本 > telegram 转发图。

    解析出来的平台母版在 _enrich_xhs_original_urls 里覆盖到这里的结果，因为
    平台母版体积最大；一刻备份只有 fsid，由 /api/media/proxy 按需回读兜底。
    """
    stored, stored_raw = _stb_display_url(record.get("r2Url") or record.get("url"), base)
    if stored and not _is_own_storage_url(stored_raw):
        stored = ""
    telegram_original = str(record.get("telegramOriginalUrl") or "").strip()
    if telegram_original.startswith(("http://", "https://")):
        return telegram_original
    telegram = str(record.get("telegramUrl") or "").strip()
    telegram_size = int(record.get("telegramOriginalSize") or 0)
    stored_size = int(record.get("size") or 0)
    if telegram.startswith(("http://", "https://")) and telegram_size > stored_size:
        return telegram
    if stored:
        return stored
    if telegram.startswith(("http://", "https://")):
        return telegram
    return ""


def _proxy_original_url(url: str, api_base: str, platform: str) -> str:
    """防盗链 CDN 的原图统一走服务端代理，补齐 Referer 并缓存。"""
    if not url or not api_base:
        return url
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        return url
    host = (parsed.hostname or "").lower()
    if not any(host == suffix or host.endswith("." + suffix) for suffix in _ORIGINAL_PROXY_SUFFIXES):
        return url
    target = f"{api_base}/api/media/proxy?url={quote(url, safe='')}"
    if platform:
        target += f"&platform={quote(platform, safe='')}"
    return target


def _preview_hd_url(source_url: str, api_base: str, width: Any) -> str:
    """宽 >1600px 的原图返回 1600 宽压缩预览地址；否则返回空串保留原图预览。"""
    try:
        raw_width = int(width or 0)
    except (TypeError, ValueError):
        raw_width = 0
    if raw_width <= 1600 or not api_base or not source_url:
        return ""
    parsed = urlsplit(source_url)
    if parsed.scheme not in ("http", "https") or _looks_like_video_url(source_url):
        return ""
    path = parsed.path or ""
    if (
        path.startswith("/api/notes/assets/thumb")
        or path.startswith("/api/notes/assets/video-thumb")
        or path.startswith("/api/media/proxy")
        or path.startswith("/api/files/remote-image")
    ):
        return ""
    host = (parsed.hostname or "").lower()
    allowed = _THUMB_PROXY_SUFFIXES + _ORIGINAL_PROXY_SUFFIXES
    if not any(host == suffix or host.endswith("." + suffix) for suffix in allowed):
        return ""
    return f"{api_base}/api/notes/assets/thumb?url={quote(source_url, safe='')}&w=1600"


def _thumb_proxy_url(url: str, api_base: str) -> str:
    """把原图地址换成按展示宽度压缩并缓存的缩略图地址。

    STB 的 thumb 字段常常就是原图，直接下发会让列表页按原图体积下载；
    这里统一改走 /api/notes/assets/thumb，宽度取后台配置的 listWidth。
    """
    if not api_base or not url:
        return ""
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        return ""
    path = parsed.path or ""
    # 已是 SQ 缩略图/代理地址时不再二次包装（例如下载记录里存的 thumb 已经是缩略图接口）
    if (
        path.startswith("/api/notes/assets/thumb")
        or path.startswith("/api/notes/assets/video-thumb")
        or path.startswith("/api/media/proxy")
        or path.startswith("/api/files/remote-image")
    ):
        return ""
    host = (parsed.hostname or "").lower()
    if not any(host == suffix or host.endswith("." + suffix) for suffix in _THUMB_PROXY_SUFFIXES):
        return ""
    if _looks_like_video_url(url):
        return ""
    return f"{api_base}/api/notes/assets/thumb?url={quote(url, safe='')}"


_B2_THUMB_HOST = "xhs-b2.wo58.cn"


def _direct_thumb_url(url: str) -> str:
    """B2 桶里 /thumbnails/ 已是 320px 小图，直接走公开域名（Cloudflare），
    不再绕 EdgeOne 缩略图接口回源，避免冷缓存时整屏转圈。"""
    parsed = urlsplit(str(url or ""))
    if parsed.scheme not in ("http", "https"):
        return ""
    host = (parsed.hostname or "").lower()
    if host != _B2_THUMB_HOST and not host.endswith("." + _B2_THUMB_HOST):
        return ""
    if "/thumbnails/" not in (parsed.path or ""):
        return ""
    return str(url or "").strip()


_XHS_ASSET_TOKEN_RE = re.compile(r"/notes_pre_post/([^/!?]+)")
_SOURCE_PAGE_TTL = 1800.0
_source_page_cache: dict[str, Any] = {"at": 0.0, "map": {}}


def _xhs_asset_token(url: str) -> str:
    match = _XHS_ASSET_TOKEN_RE.search(url or "")
    return match.group(1) if match else ""


def _note_page_url(platform: str, note_id: str, raw: Any) -> str:
    if isinstance(raw, dict):
        for key in ("note_url", "share_url", "url"):
            value = raw.get(key)
            if isinstance(value, str) and value.startswith("http"):
                return value
    if platform in ("xhs", "xiaohongshu") and note_id:
        base = f"https://www.xiaohongshu.com/explore/{note_id}"
        token = ""
        if isinstance(raw, dict):
            token = str(raw.get("xsec_token") or (raw.get("user") or {}).get("xsec_token") or "").strip()
        if token:
            return f"{base}?xsec_token={quote(token, safe='')}&xsec_source=pc_feed"
        return base
    return ""


def _source_page_map(db: Session) -> dict[str, str]:
    now = time.monotonic()
    if now - float(_source_page_cache.get("at") or 0) < _SOURCE_PAGE_TTL:
        return _source_page_cache.get("map") or {}
    rows = db.execute(
        select(NoteAsset.url, Note.platform, Note.note_id, Note.raw_json)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(Note.deleted_at.is_(None), NoteAsset.url.like("%notes_pre_post/%"))
    ).all()
    mapping: dict[str, str] = {}
    for url, platform, note_id, raw in rows:
        token = _xhs_asset_token(url)
        if not token:
            continue
        page_url = _note_page_url(str(platform or ""), str(note_id or ""), raw)
        if page_url:
            mapping.setdefault(token, page_url)
    _source_page_cache["at"] = now
    _source_page_cache["map"] = mapping
    return mapping


def enrich_source_page_urls(db: Session, items: list[dict[str, Any]]) -> int:
    """用原图 token 反查本地笔记，把来源链接补成博文/笔记页链接。"""
    pending = [
        item
        for item in items
        if not str(item.get("source_page_url") or "").strip()
    ]
    if not pending:
        return 0
    candidates: set[str] = set()
    for item in pending:
        for key in ("origin_url", "raw_url", "original_url", "url"):
            token = _xhs_asset_token(str(item.get(key) or ""))
            if token:
                candidates.add(token)
    if not candidates:
        return 0
    mapping = _source_page_map(db)
    if not mapping:
        return 0
    changed = 0
    for item in pending:
        for candidate in (
            item.get("origin_url"),
            item.get("raw_url"),
            item.get("original_url"),
            item.get("url"),
        ):
            token = _xhs_asset_token(str(candidate or ""))
            if token and token in mapping:
                item["source_page_url"] = mapping[token]
                changed += 1
                break
    return changed


_XHS_MEDIA_TOKEN_RE = re.compile(r"/([A-Za-z0-9]{16,})(?:!|\?|$)")


def _xhs_image_list_tokens(raw: Any) -> list[str]:
    """按 image_list 顺序返回每张图的 xhs 媒体 token（如 1040g2sg...）。"""
    if not isinstance(raw, dict):
        return []
    tokens: list[str] = []
    for img in raw.get("image_list") or []:
        tok = ""
        if isinstance(img, dict):
            candidates: list[str] = []
            for info in img.get("info_list") or []:
                if isinstance(info, dict):
                    candidates.append(str(info.get("url") or ""))
            for key in ("url_default", "url_pre", "url", "master_url"):
                candidates.append(str(img.get(key) or ""))
            for cand in candidates:
                match = _XHS_MEDIA_TOKEN_RE.search(cand)
                if match:
                    tok = match.group(1)
                    break
        tokens.append(tok)
    return tokens


_STB_B2_FILE_MARKER = "/file/xhs-stb/"
_B2_MEDIA_HOSTS = ("b2.gcore.dhso.top", "xhs-b2.wo58.cn", "b2.wo58.cn")


def _legacy_stb_r2_url(value: Any) -> str:
    """把 B2 迁移后的 STB 资源地址还原成旧 R2 地址，用于查笔记原图映射。"""
    raw = str(value or "").strip()
    if not raw:
        return ""
    if "stbfile.wo58.cn/xhs/" in raw:
        return raw.split("?", 1)[0]
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if host not in _B2_MEDIA_HOSTS:
        return ""
    path = parsed.path or ""
    index = path.find(_STB_B2_FILE_MARKER)
    if index < 0:
        return ""
    key = path[index + len(_STB_B2_FILE_MARKER):].lstrip("/")
    if not key:
        return ""
    return f"https://stbfile.wo58.cn/{key}"


def _enrich_xhs_original_urls(items: list[dict[str, Any]], api_base: str) -> None:
    """把 STB 已入库 R2 图片的 original_url 指回小红书原图（按需直取，不落库）。

    STB 条目只存了压缩后的 R2 webp，这里用 R2 url 反查 SQ 的 NoteAsset.sort_order
    对应笔记 raw_json.image_list 的 token，拼 /api/media/xhs-original 取高清原图。
    仅在「该笔记图片数与 image_list 长度一致」时生效，避免错位取到别的图。
    """
    if not api_base:
        return
    raws: set[str] = set()
    for item in items:
        for key in ("raw_url", "url", "origin_url", "original_url"):
            legacy = _legacy_stb_r2_url(item.get(key))
            if legacy:
                raws.add(legacy)
    if not raws:
        return
    from backend.app.core.database import SessionLocal

    db = SessionLocal()
    try:
        rows = db.execute(
            select(
                NoteAsset.url,
                NoteAsset.sort_order,
                NoteAsset.note_id,
                NoteAsset.xhs_token,
                Note.raw_json,
            )
            .join(Note, Note.id == NoteAsset.note_id)
            .where(
                NoteAsset.url.in_(raws),
                NoteAsset.asset_type == "image",
                Note.platform.in_(("xhs", "xiaohongshu")),
            )
        ).all()
        note_ids = {row[2] for row in rows}
        counts: dict[int, int] = {}
        if note_ids:
            counts = dict(
                db.execute(
                    select(NoteAsset.note_id, func.count())
                    .where(
                        NoteAsset.note_id.in_(note_ids),
                        NoteAsset.asset_type == "image",
                    )
                    .group_by(NoteAsset.note_id)
                ).all()
            )
    finally:
        db.close()
    token_by_url: dict[str, str] = {}
    for url, sort_order, note_id, xhs_token, raw in rows:
        if (xhs_token or "").strip():
            token_by_url[str(url)] = xhs_token.strip()
            continue
        tokens = _xhs_image_list_tokens(raw)
        if len(tokens) != counts.get(note_id):
            continue
        idx = int(sort_order or 0)
        if 0 <= idx < len(tokens) and tokens[idx]:
            token_by_url[str(url)] = tokens[idx]
    for item in items:
        token = ""
        for key in ("raw_url", "url", "origin_url", "original_url"):
            candidate = _legacy_stb_r2_url(item.get(key))
            if candidate and candidate in token_by_url:
                token = token_by_url[candidate]
                break
        if not token:
            continue
        # 存图已是完整尺寸的 JPG/PNG 且体积充足时保留存图原图，避免被平台转码版（更小）覆盖；
        # 只有压缩 webp/小图才回退平台母版。
        stored_url = str(item.get("url") or item.get("raw_url") or "").split("?", 1)[0].lower()
        try:
            stored_size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            stored_size = 0
        if stored_size >= 300 * 1024 and stored_url.endswith((".jpg", ".jpeg", ".png")):
            continue
        item["original_url"] = (
            f"{api_base}/api/media/xhs-original?token={quote(token, safe='')}&fmt=jpg&v=2"
        )


def _stb_item(
    record: dict[str, Any],
    *,
    album_id: str,
    kind: str,
    base: str,
    api_base: str,
) -> dict[str, Any]:
    url, raw_url = _stb_display_url(record.get("r2Url") or record.get("url"), base)
    thumb, thumb_raw = _stb_display_url(record.get("thumb"), base)
    if not thumb:
        thumb, thumb_raw = url, raw_url
    origin_url, _origin_raw = _stb_display_url(record.get("originUrl"), base)
    origin_external = str(record.get("originUrl") or "").strip()
    platform = str(record.get("platform") or record.get("source") or "")
    original_url, _original_raw = _stb_display_url(record.get("originalUrl"), base)
    if not original_url:
        original_url = _pick_original_by_priority(record, base)
    if not original_url:
        original_url = (
            _xhs_original_url(origin_external, api_base)
            or _weibo_original_url(origin_external)
            or _google_original_url(origin_external)
            or _external_original_url(origin_external)
            or _xhs_original_url(raw_url, api_base)
            or _xhs_original_url(url, api_base)
        )
    is_video = record.get("mediaType") == "video"
    resolved_kind = "video" if is_video else ("image" if kind == "all" else kind)
    preview_thumb = ""
    preview_hd = ""
    fallback_thumb = ""
    stored_proxy = ""
    if resolved_kind != "video":
        original_url = _proxy_original_url(original_url or raw_url, api_base, platform)
        # 预览大图走 API 代理域名，小程序 wx.getImageInfo/downloadFile 可直接访问
        stored_proxy = _proxy_original_url(raw_url or url, api_base, platform)
        # 宽 >1600px 的高清预览改为 1600 宽压缩缓存图；≤1600px 保留原图，下载仍用 original_url/url
        compressed_hd = _preview_hd_url(raw_url or url, api_base, record.get("width"))
        direct_thumb = _direct_thumb_url(thumb_raw or raw_url)
        proxy_thumb = _thumb_proxy_url(thumb_raw or raw_url, api_base)
        if proxy_thumb:
            # 国内可达的 EdgeOne 代理优先（源站与边缘缓存均已预热），B2 直连仅作兜底
            thumb = proxy_thumb
            preview_thumb = proxy_thumb
            preview_hd = compressed_hd or stored_proxy or original_url or raw_url or url or ""
            fallback_thumb = direct_thumb
        elif direct_thumb:
            thumb = direct_thumb
            preview_thumb = direct_thumb
            preview_hd = compressed_hd or stored_proxy or original_url or raw_url or url or ""
    if resolved_kind == "video" and api_base and _looks_like_video_url(thumb):
        thumb = f"{api_base}/api/notes/assets/video-thumb?url={quote(thumb, safe='')}&w=640"
    return {
        "id": str(record.get("_id") or ""),
        "url": url,
        "thumb": thumb,
        "preview_thumb": preview_thumb,
        "preview_hd": preview_hd,
        "fallback_thumb": fallback_thumb,
        "raw_url": raw_url,
        "original_url": original_url or raw_url,
        "origin_url": origin_url or "",
        "remarks": str(record.get("remarks") or record.get("desc") or record.get("content") or ""),
        "title": str(record.get("title") or record.get("name") or ""),
        "platform": platform,
        "author_name": str(record.get("author") or record.get("authorName") or record.get("author_name") or ""),
        "media_type": resolved_kind,
        "name": str(record.get("name") or record.get("filename") or ""),
        "filename": str(record.get("name") or record.get("filename") or ""),
        "size": int(record.get("size") or 0) or 0,
        "source_page_url": str(record.get("sourcePageUrl") or "").strip(),
        "source_index": record.get("sourceIndex") if isinstance(record.get("sourceIndex"), int) else None,
        "source_image_id": str(record.get("sourceImageId") or "").strip(),
        "source_image_count": int(record.get("sourceImageCount") or 0) or 0,
        "album_id": album_id,
        "width": int(record.get("width") or 0),
        "height": int(record.get("height") or 0),
        "duration": float(record.get("duration") or 0) or None,
        "created_at": record.get("date") or record.get("createdAt") or record.get("uploadedAt"),
        "captured_at": record.get("capturedAt"),
    }


def list_stb_notes(
    *,
    album_id: str = "",
    page: int = 1,
    page_size: int = 20,
    access_token: str = "",
) -> dict[str, Any]:
    data = stb_public_album(
        album_id,
        path="notes",
        page=page,
        page_size=page_size,
        access_token=access_token,
    )
    base = stb_public_base()
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    items = [
        _stb_item(note, album_id=album_id, kind="image", base=base, api_base=api_base)
        for note in (data.get("notes") or [])
        if isinstance(note, dict)
    ]
    stats = data.get("stats") if isinstance(data.get("stats"), dict) else None
    total = int(data.get("total") or len(items))
    return {"total": total, "page": page, "page_size": page_size, "items": items, "stats": stats}


def stb_album_stats(*, album_id: str = "", access_token: str = "") -> dict[str, Any]:
    data = stb_public_album(
        album_id,
        path="images",
        page=1,
        page_size=1,
        access_token=access_token,
    )
    stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
    return {
        "photos": int(stats.get("photos") or 0),
        "videos": int(stats.get("videos") or 0),
        "view_count": int(stats.get("viewCount") or 0),
    }


def stb_public_base() -> str:
    return (os.getenv("STB_PUBLIC_BASE") or "https://stb.wo58.cn").strip().rstrip("/")


def _stb_display_url(value: Any, base: str) -> tuple[str, str]:
    """返回 (展示地址, 解析后的地址)；绝对地址直接使用，相对地址按公网基地址解析。"""
    raw = str(value or "").strip()
    if not raw:
        return "", ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw, raw
    resolved = f"{base}/{raw.lstrip('/')}"
    return sign_remote_image_url(resolved), resolved


_VIDEO_SUFFIXES = (".mp4", ".m3u8", ".mov", ".m4v", ".webm", ".avi", ".mkv")


def _looks_like_video_url(value: str) -> bool:
    path = urlsplit(str(value or "")).path.lower()
    return path.endswith(_VIDEO_SUFFIXES)


def _fill_stb_origin_meta(items: list[dict[str, Any]]) -> None:
    """公开相册接口不下发 originUrl；按图片 id 向 STB 批量回查，供原图映射使用。"""
    pending = [
        str(item.get("id") or "").strip()
        for item in items
        if str(item.get("id") or "").strip() and not str(item.get("origin_url") or "").strip()
    ]
    if not pending:
        return
    from backend.app.api.stb_admin import _call

    try:
        data = _call("POST", "/api/admin/images/origin-meta", json={"ids": pending})
    except Exception:
        logger.warning("fill stb origin meta failed for {} image(s)", len(pending))
        return
    meta = data.get("items") if isinstance(data, dict) else None
    if not isinstance(meta, dict):
        return
    for item in items:
        info = meta.get(str(item.get("id") or "").strip())
        if not isinstance(info, dict):
            continue
        origin = str(info.get("originUrl") or "").strip()
        if origin.startswith(("http://", "https://")) and not str(item.get("origin_url") or "").strip():
            item["origin_url"] = origin
        if not str(item.get("source_image_id") or "").strip():
            item["source_image_id"] = str(info.get("sourceImageId") or "").strip()
        if not str(item.get("source_page_url") or "").strip():
            item["source_page_url"] = str(info.get("sourcePageUrl") or "").strip()


def list_stb_media(
    *,
    album_id: str = "",
    media_type: str = "image",
    page: int = 1,
    page_size: int = 40,
    access_token: str = "",
    sort: str = "desc",
    sort_field: str = "capturedAt",
    day: str = "",
) -> dict[str, Any]:
    from backend.app.api.stb_admin import _call

    kind = "video" if media_type == "video" else ("all" if media_type == "all" else "image")
    sort = "asc" if str(sort).lower() == "asc" else "desc"
    sort_field = "createdAt" if sort_field == "createdAt" else "capturedAt"
    base = stb_public_base()
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    data: dict[str, Any] = {}
    images: list[Any] = []
    public_failed = False
    public_used = False

    if access_token:
        data = stb_public_album(
            album_id,
            path="images",
            page=page,
            page_size=page_size,
            access_token=access_token,
            extra={"mediaType": kind, "sort": sort, "sortField": sort_field, **({"day": day} if day else {})},
        )
        # {} means STB public call failed (exception swallowed inside helper)
        if not data:
            public_failed = True
        else:
            images = data.get("images") or []
            public_total = int(data.get("total") or 0)
            # total>0 且本页无图：公开接口口径异常，回退 admin，避免「共 N 张」空列表
            if public_total > 0 and not images:
                public_failed = True
            else:
                public_used = True

    if not access_token or public_failed:
        body: dict[str, Any] = {
            "page": page,
            "limit": page_size,
            "mediaType": kind,
            "sort": sort,
            "sortField": sort_field,
        }
        if album_id:
            body["albumId"] = album_id
        if day:
            day_text = str(day).strip()
            if len(day_text) == 10:
                body["dateFrom"] = day_text
                body["dateTo"] = day_text
        try:
            data = _call("POST", "/api/admin/images", json=body)
            images = data.get("images") if isinstance(data, dict) else []
        except Exception:
            # 双路径失败时抛错，避免客户端把「暂不可用」显示成「暂无图片」
            from fastapi import HTTPException

            raise HTTPException(status_code=502, detail="相册图片服务暂不可用，请稍后重试")
        public_used = False

    items: list[dict[str, Any]] = []
    for image in images or []:
        if not isinstance(image, dict):
            continue
        if str(image.get("status") or "").lower() in ("pending", "rejected"):
            continue
        item = _stb_item(image, album_id=album_id, kind=kind, base=base, api_base=api_base)
        if not item["url"]:
            continue
        items.append(item)

    # 公开路径有 total 但映射后无可用项时，再走一次 admin（映射过滤误伤兜底）
    if public_used and not items and int(data.get("total") or 0) > 0:
        body = {
            "page": page,
            "limit": page_size,
            "mediaType": kind,
            "sort": sort,
            "sortField": sort_field,
        }
        if album_id:
            body["albumId"] = album_id
        if day:
            day_text = str(day).strip()
            if len(day_text) == 10:
                body["dateFrom"] = day_text
                body["dateTo"] = day_text
        try:
            data = _call("POST", "/api/admin/images", json=body)
            images = data.get("images") if isinstance(data, dict) else []
        except Exception:
            from fastapi import HTTPException

            raise HTTPException(status_code=502, detail="相册图片服务暂不可用，请稍后重试")
        items = []
        for image in images or []:
            if not isinstance(image, dict):
                continue
            if str(image.get("status") or "").lower() in ("pending", "rejected"):
                continue
            item = _stb_item(image, album_id=album_id, kind=kind, base=base, api_base=api_base)
            if not item["url"]:
                continue
            items.append(item)

    if public_used and items:
        _fill_stb_origin_meta(items)
    _enrich_xhs_original_urls(items, api_base)

    stats = data.get("stats") if isinstance(data.get("stats"), dict) else None
    total = int(data.get("total") or 0)
    if total <= 0:
        total = len(items)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
        "stats": stats,
    }


def apply_photo_api(
    url: str,
    *,
    photo_api_base: str = "",
    photo_api_mode: str = "off",
    album_id: str = "",
) -> str:
    """按绑定配置改写图片地址。

    off：原样返回。
    proxy：base + urlencode(url)，base 形如 https://proxy.example/?url=
    album：base + album_id + &img=/path，base 形如 https://proxy.example/album?albumId=
    """
    base = str(photo_api_base or "").strip()
    mode = str(photo_api_mode or "off").strip().lower()
    source = str(url or "").strip()
    if not source or mode in ("", "off") or not base:
        return source
    if not base.startswith(("http://", "https://")):
        return source
    if mode == "proxy":
        sep = "" if base.endswith(("=", "?", "&", "/")) else ("&" if "?" in base else "?")
        if base.endswith("=") or base.endswith("?") or base.endswith("&"):
            return f"{base}{quote(source, safe='')}"
        return f"{base}{sep}{quote(source, safe='')}"
    if mode == "album":
        parsed = urlsplit(source)
        path = parsed.path or ""
        query = f"?{parsed.query}" if parsed.query else ""
        img_path = f"{path}{query}" if path else source
        if not img_path.startswith("/"):
            img_path = "/" + img_path
        if not album_id:
            return source
        if base.endswith("="):
            return f"{base}{album_id}&img={quote(img_path, safe='/')}"
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}albumId={album_id}&img={quote(img_path, safe='/')}"
    return source


def rewrite_items_photo_api(
    items: list[dict[str, Any]],
    *,
    photo_api_base: str = "",
    photo_api_mode: str = "off",
    album_id: str = "",
) -> list[dict[str, Any]]:
    mode = str(photo_api_mode or "off").strip().lower()
    base = str(photo_api_base or "").strip()
    if mode in ("", "off") or not base:
        return items
    rewritten: list[dict[str, Any]] = []
    for item in items:
        record = dict(item)
        raw = str(record.get("raw_url") or record.get("url") or "")
        display = str(record.get("url") or "")
        thumb_src = str(record.get("thumb") or display or raw)
        next_url = apply_photo_api(
            display or raw,
            photo_api_base=base,
            photo_api_mode=mode,
            album_id=album_id,
        )
        next_thumb = apply_photo_api(
            thumb_src,
            photo_api_base=base,
            photo_api_mode=mode,
            album_id=album_id,
        )
        if next_url:
            record["url"] = next_url
        if next_thumb:
            record["thumb"] = next_thumb
        if raw and not record.get("raw_url"):
            record["raw_url"] = raw
        record["photo_api_mode"] = mode
        rewritten.append(record)
    return rewritten
