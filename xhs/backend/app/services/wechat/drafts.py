from __future__ import annotations

import random
import re
from html import escape
from pathlib import Path
from typing import Any, Optional

import httpx

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from loguru import logger

from backend.app.core.time import shanghai_now
from backend.app.core.config import get_settings
from backend.app.models import Note, NoteAsset, User, WechatAccount, WechatAlbumBinding, WechatDraft, WechatDraftArticle, WechatMaterial, WechatPublishRecord
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.materials import upload_material, upload_material_from_url

MAX_NEWS_ARTICLES = 8
MAX_NEWSPIC_IMAGES = 20
MAX_SINGLE_MULTI_IMAGES = 20
MAX_TITLE = 64
MAX_DIGEST = 120
MAX_CONTENT = 20000

_SCRIPT_RE = re.compile(r"<(script|iframe|object|embed)[^>]*>.*?</\1>", re.I | re.S)
_EVENT_ATTR_RE = re.compile(r"\son\w+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)


def sanitize_html(value: str) -> str:
    text = _SCRIPT_RE.sub("", value or "")
    return _EVENT_ATTR_RE.sub("", text)


def _replace_images(content: str, mapping: dict[str, Any]) -> str:
    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        value = str(mapping.get(key) or mapping.get(str(key)) or "")
        return value or match.group(0)

    return re.sub(r"\{\{image:([^}]+)\}\}", repl, content)


def _validate_news(article: dict[str, Any], strict: bool = True) -> dict[str, Any]:
    title = str(article.get("title") or "").strip()
    content = sanitize_html(str(article.get("content_html") or article.get("content") or ""))
    thumb = str(article.get("thumb_media_id") or "").strip()
    digest = str(article.get("digest") or "").strip()
    if strict:
        if not title:
            raise WechatError(45003, "标题不能为空")
        if len(title) > MAX_TITLE:
            raise WechatError(45003, f"标题不能超过 {MAX_TITLE} 字")
        if len(digest) > MAX_DIGEST:
            raise WechatError(45004, f"摘要不能超过 {MAX_DIGEST} 字")
        if not thumb:
            raise WechatError(40007, "请先上传图文封面")
        if not content:
            raise WechatError(45002, "正文不能为空")
        if len(content) > MAX_CONTENT:
            raise WechatError(45002, f"正文不能超过 {MAX_CONTENT} 字")
    content = _replace_images(content, article.get("content_images") or {})
    return {
        "article_type": "news",
        "title": title,
        "author": str(article.get("author") or "")[:16],
        "digest": digest,
        "content": content,
        "content_source_url": str(article.get("content_source_url") or ""),
        "thumb_media_id": thumb,
        "need_open_comment": 1 if article.get("need_open_comment") else 0,
        "only_fans_can_comment": 1 if article.get("only_fans_can_comment") else 0,
    }


def _validate_newspic(article: dict[str, Any], strict: bool = True) -> dict[str, Any]:
    title = str(article.get("title") or "").strip()
    content = sanitize_html(str(article.get("content_html") or article.get("content") or ""))
    images = [str(item) for item in (article.get("image_media_ids") or []) if str(item).strip()]
    if strict:
        if not title:
            raise WechatError(45003, "标题不能为空")
        if len(title) > MAX_TITLE:
            raise WechatError(45003, f"标题不能超过 {MAX_TITLE} 字")
        if not 1 <= len(images) <= MAX_NEWSPIC_IMAGES:
            raise WechatError(45002, f"图集模式需要 1 至 {MAX_NEWSPIC_IMAGES} 张图片")
        if len(content) > MAX_CONTENT:
            raise WechatError(45002, f"说明文字不能超过 {MAX_CONTENT} 字")
    return {
        "article_type": "newspic",
        "title": title,
        "content": content,
        "need_open_comment": 1 if article.get("need_open_comment") else 0,
        "only_fans_can_comment": 1 if article.get("only_fans_can_comment") else 0,
        "image_info": {"image_list": [{"image_media_id": media_id} for media_id in images]},
    }


def _single_multi_html(article: dict[str, Any]) -> str:
    urls = [str(item) for item in (article.get("image_urls") or []) if str(item).strip()]
    parts = []
    description = sanitize_html(str(article.get("content_html") or article.get("content") or "")).strip()
    if description:
        if "<" in description:
            parts.append(description)
        else:
            parts.append(f'<p style="margin:0 0 16px;line-height:1.8;">{escape(description).replace(chr(10), "<br/>")}</p>')
    if not urls:
        return "".join(parts)
    first = escape(urls[0], quote=True)
    parts.append(f'<p style="text-align:center;margin:0;"><img src="{first}" style="max-width:100%;" /></p>')
    rest = urls[1:]
    if rest:
        hidden = "".join(
            f'<img src="{escape(url, quote=True)}" width="1" height="1" '
            f'style="display:none!important;" alt="图片" _width="1px" '
            f'data-report-img-idx="{index}" data-fail="0" />'
            for index, url in enumerate(rest, start=1)
        )
        parts.append(
            '<div style="display:none!important;width:0;height:0;overflow:hidden;visibility:hidden;">'
            f"{hidden}</div>"
        )
    return "".join(parts)


def _validate_single_multi(article: dict[str, Any], strict: bool = True) -> dict[str, Any]:
    title = str(article.get("title") or "").strip()
    media_ids = [str(item) for item in (article.get("image_media_ids") or []) if str(item).strip()]
    urls = [str(item) for item in (article.get("image_urls") or []) if str(item).strip()]
    if strict:
        if not title:
            raise WechatError(45003, "标题不能为空")
        if len(title) > MAX_TITLE:
            raise WechatError(45003, f"标题不能超过 {MAX_TITLE} 字")
        if not 1 <= len(media_ids) <= MAX_SINGLE_MULTI_IMAGES:
            raise WechatError(45002, f"单（多图）模式需要 1 至 {MAX_SINGLE_MULTI_IMAGES} 张图片")
        if len(urls) != len(media_ids):
            raise WechatError(45002, "图片素材与图片地址数量不一致，请重新选择图片")
        content = _single_multi_html(article)
        if len(content) > MAX_CONTENT:
            raise WechatError(45002, f"正文不能超过 {MAX_CONTENT} 字")
    else:
        content = _single_multi_html(article)
    return {
        "article_type": "news",
        "title": title,
        "author": str(article.get("author") or "")[:16],
        "digest": str(article.get("digest") or "")[:MAX_DIGEST],
        "content": content,
        "content_source_url": str(article.get("content_source_url") or ""),
        "thumb_media_id": media_ids[0] if media_ids else "",
        "need_open_comment": 1 if article.get("need_open_comment") else 0,
        "only_fans_can_comment": 1 if article.get("only_fans_can_comment") else 0,
    }


def build_wechat_articles(
    article_type: str,
    articles: list[dict[str, Any]],
    *,
    strict: bool = True,
) -> list[dict[str, Any]]:
    if article_type == "newspic":
        if len(articles) != 1:
            raise WechatError(-1, "图集草稿只能包含一条内容")
        return [_validate_newspic(articles[0], strict=strict)]
    if article_type == "single_multi":
        if len(articles) != 1:
            raise WechatError(-1, "单（多图）草稿只能包含一条内容")
        return [_validate_single_multi(articles[0], strict=strict)]
    if article_type != "news":
        raise WechatError(-1, "不支持的草稿类型")
    if not 1 <= len(articles) <= MAX_NEWS_ARTICLES:
        raise WechatError(-1, f"文章草稿需要 1 至 {MAX_NEWS_ARTICLES} 篇文章")
    return [_validate_news(article, strict=strict) for article in articles]


def _replace_images_deep(value: Any, mapping: dict[str, Any]) -> Any:
    if isinstance(value, str):
        return _replace_images(value, mapping)
    if isinstance(value, list):
        return [_replace_images_deep(item, mapping) for item in value]
    if isinstance(value, dict):
        return {key: _replace_images_deep(item, mapping) for key, item in value.items()}
    return value


def _drop_unresolved_images(html: str) -> str:
    return re.sub(r'<img[^>]+src="\{\{image:[^}]+\}\}"[^>]*>', "", html)


def _save_articles(db: Session, draft: WechatDraft, articles: list[dict[str, Any]]) -> None:
    db.execute(delete(WechatDraftArticle).where(WechatDraftArticle.draft_id == draft.id))
    for index, article in enumerate(articles):
        mapping = dict(article.get("content_images") or {})
        for image_index, url in enumerate(article.get("image_urls") or []):
            mapping.setdefault(str(image_index), str(url))
        content_html = _replace_images(
            str(article.get("content_html") or article.get("content") or ""), mapping
        )
        content_html = _drop_unresolved_images(content_html)
        blocks = _replace_images_deep(article.get("blocks") or [], mapping)
        db.add(
            WechatDraftArticle(
                draft_id=draft.id,
                sort_order=index,
                title=str(article.get("title") or ""),
                author=str(article.get("author") or ""),
                digest=str(article.get("digest") or ""),
                content_html=content_html,
                thumb_media_id=str(article.get("thumb_media_id") or ""),
                content_source_url=str(article.get("content_source_url") or ""),
                need_open_comment=bool(article.get("need_open_comment")),
                only_fans_can_comment=bool(article.get("only_fans_can_comment")),
                image_media_ids=article.get("image_media_ids") or [],
                image_urls=article.get("image_urls") or [],
                blocks_json=blocks,
            )
        )
    draft.article_count = len(articles)
    draft.title = str(articles[0].get("title") or "")[:128] if articles else ""
    draft.digest = str(articles[0].get("digest") or "")[:255] if articles else ""




def _payload_articles(draft: WechatDraft) -> list[dict[str, Any]]:
    payload = draft.payload_json if isinstance(draft.payload_json, dict) else {}
    items = payload.get("articles")
    if not isinstance(items, list):
        return []
    return [dict(item) for item in items if isinstance(item, dict)]


def _payload_detail_articles(draft: WechatDraft) -> list[dict[str, Any]]:
    """生成的占位草稿可能没有文章行，用 payload_json 兜底展示，避免预览为空。"""
    result: list[dict[str, Any]] = []
    for article in _payload_articles(draft):
        content = str(article.get("content") or article.get("content_html") or "")
        media_ids = [str(value) for value in (article.get("image_media_ids") or []) if str(value)]
        if not media_ids:
            image_list = (article.get("image_info") or {}).get("image_list") or []
            media_ids = [
                str(item.get("image_media_id"))
                for item in image_list
                if isinstance(item, dict) and item.get("image_media_id")
            ]
        urls = [str(value) for value in (article.get("image_urls") or []) if str(value)]
        if not urls:
            urls = re.findall(r'<img[^>]+src=["\']([^"\']+)', content)
        result.append(
            {
                "sort_order": len(result),
                "title": str(article.get("title") or ""),
                "author": str(article.get("author") or ""),
                "digest": str(article.get("digest") or ""),
                "content_html": content,
                "thumb_media_id": str(article.get("thumb_media_id") or ""),
                "content_source_url": str(article.get("content_source_url") or ""),
                "need_open_comment": bool(article.get("need_open_comment")),
                "only_fans_can_comment": bool(article.get("only_fans_can_comment")),
                "image_media_ids": media_ids,
                "image_urls": urls,
                "blocks": article.get("blocks") or [],
            }
        )
    return result

def create_draft(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    article_type: str,
    articles: list[dict[str, Any]],
    source_note_ids: Optional[list[int]] = None,
    submit: bool = True,
) -> WechatDraft:
    wechat_articles = build_wechat_articles(article_type, articles, strict=False)
    draft = WechatDraft(
        account_id=account.id,
        user_id=user.id,
        article_type=article_type,
        status="local",
        payload_json={"articles": wechat_articles},
        source_note_ids=source_note_ids or [],
    )
    db.add(draft)
    db.flush()
    _save_articles(db, draft, articles)
    if submit:
        submit_draft(db, account, draft)
    db.commit()
    db.refresh(draft)
    return draft


def submit_draft(db: Session, account: WechatAccount, draft: WechatDraft) -> WechatDraft:
    rows = db.scalars(
        select(WechatDraftArticle)
        .where(WechatDraftArticle.draft_id == draft.id)
        .order_by(WechatDraftArticle.sort_order.asc())
    ).all()
    if rows:
        local_articles = [
            {
                "title": row.title,
                "author": row.author,
                "digest": row.digest,
                "content_html": row.content_html,
                "thumb_media_id": row.thumb_media_id,
                "content_source_url": row.content_source_url,
                "need_open_comment": row.need_open_comment,
                "only_fans_can_comment": row.only_fans_can_comment,
                "image_media_ids": row.image_media_ids or [],
                "image_urls": row.image_urls or [],
                "blocks": row.blocks_json or [],
            }
            for row in rows
        ]
        articles = build_wechat_articles(draft.article_type, local_articles, strict=True)
    else:
        articles = _payload_articles(draft)
        if not articles:
            raise WechatError(-1, "草稿内容为空，无法提交")
    draft.payload_json = {"articles": articles}
    client = WechatClient(db, account)
    try:
        if draft.media_id:
            for index, article in enumerate(articles):
                client.post(
                    "/cgi-bin/draft/update",
                    {"media_id": draft.media_id, "index": index, "articles": article},
                )
        else:
            result = client.post("/cgi-bin/draft/add", {"articles": articles})
            draft.media_id = str(result.get("media_id") or "")
            if not draft.media_id:
                raise WechatError(-1, "微信未返回草稿 media_id")
        draft.status = "submitted"
        draft.wx_error_code = None
        draft.wx_error_message = ""
    except WechatError as exc:
        draft.status = "failed"
        draft.wx_error_code = exc.code
        draft.wx_error_message = exc.message
        db.commit()
        raise
    return draft


def list_drafts(
    db: Session,
    user: User,
    *,
    keyword: str = "",
    article_type: str = "",
    status: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    from sqlalchemy import func

    statement = select(WechatDraft).where(WechatDraft.deleted_at.is_(None))
    if user.role != "admin":
        statement = statement.where(WechatDraft.user_id == user.id)
    if keyword:
        like = f"%{keyword}%"
        statement = statement.where(WechatDraft.title.ilike(like) | WechatDraft.digest.ilike(like))
    if article_type:
        statement = statement.where(WechatDraft.article_type == article_type)
    if status:
        statement = statement.where(WechatDraft.status == status)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatDraft.updated_at.desc(), WechatDraft.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": row.id,
                "account_id": row.account_id,
                "media_id": row.media_id,
                "article_type": row.article_type,
                "title": row.title,
                "digest": row.digest,
                "article_count": row.article_count,
                "status": row.status,
                "wx_error_code": row.wx_error_code,
                "wx_error_message": row.wx_error_message,
                "published_url": row.published_url,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in rows
        ],
    }


def draft_detail(db: Session, draft: WechatDraft) -> dict[str, Any]:
    articles = db.scalars(
        select(WechatDraftArticle)
        .where(WechatDraftArticle.draft_id == draft.id)
        .order_by(WechatDraftArticle.sort_order.asc())
    ).all()
    return {
        "id": draft.id,
        "account_id": draft.account_id,
        "media_id": draft.media_id,
        "article_type": draft.article_type,
        "title": draft.title,
        "digest": draft.digest,
        "article_count": draft.article_count,
        "status": draft.status,
        "wx_error_code": draft.wx_error_code,
        "wx_error_message": draft.wx_error_message,
        "published_url": draft.published_url,
        "source_note_ids": draft.source_note_ids or [],
        "created_at": draft.created_at.isoformat() if draft.created_at else None,
        "updated_at": draft.updated_at.isoformat() if draft.updated_at else None,
        "articles": [
            {
                "sort_order": row.sort_order,
                "title": row.title,
                "author": row.author,
                "digest": row.digest,
                "content_html": row.content_html,
                "thumb_media_id": row.thumb_media_id,
                "content_source_url": row.content_source_url,
                "need_open_comment": row.need_open_comment,
                "only_fans_can_comment": row.only_fans_can_comment,
                "image_media_ids": row.image_media_ids or [],
                "image_urls": row.image_urls or [],
                "blocks": row.blocks_json or [],
            }
            for row in articles
        ]
        or _payload_detail_articles(draft),
    }


def delete_draft(db: Session, account: WechatAccount, draft: WechatDraft) -> None:
    if draft.media_id:
        try:
            WechatClient(db, account).post("/cgi-bin/draft/delete", {"media_id": draft.media_id})
        except WechatError as exc:
            if exc.code not in (40007, 40050):
                raise
    draft.deleted_at = shanghai_now()
    db.commit()


def preview_draft(db: Session, account: WechatAccount, draft: WechatDraft, openid: str) -> None:
    if not draft.media_id:
        raise WechatError(-1, "请先提交草稿到微信再预览")
    WechatClient(db, account).post(
        "/cgi-bin/message/mass/preview",
        {"touser": openid, "msgtype": "mpnews", "mpnews": {"media_id": draft.media_id}},
    )


def publish_draft(db: Session, account: WechatAccount, draft: WechatDraft) -> WechatPublishRecord:
    if not draft.media_id:
        raise WechatError(-1, "请先提交草稿到微信再发布")
    existing = db.scalar(
        select(WechatPublishRecord).where(
            WechatPublishRecord.draft_id == draft.id,
            WechatPublishRecord.status.in_(("submitted", "publishing", "success")),
        )
    )
    if existing is not None:
        raise WechatError(-1, "该草稿已提交发布，请勿重复操作")
    result = WechatClient(db, account).post("/cgi-bin/freepublish/submit", {"media_id": draft.media_id})
    record = WechatPublishRecord(
        draft_id=draft.id,
        account_id=account.id,
        publish_id=str(result.get("publish_id") or ""),
        status="submitted",
    )
    draft.status = "publishing"
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def refresh_publish_record(db: Session, account: WechatAccount, record: WechatPublishRecord) -> WechatPublishRecord:
    if not record.publish_id:
        return record
    result = WechatClient(db, account).post("/cgi-bin/freepublish/get", {"publish_id": record.publish_id})
    status = int(result.get("publish_status") or 0)
    if status == 0:
        record.status = "success"
        for item in result.get("article_detail", {}).get("item", []) or []:
            if item.get("article_url"):
                record.article_url = str(item["article_url"])
                break
        draft = db.get(WechatDraft, record.draft_id)
        if draft is not None:
            draft.status = "published"
            draft.published_url = record.article_url
            draft.published_at = shanghai_now()
    elif status in (1, 2):
        record.status = "publishing"
    else:
        record.status = "failed"
        record.wx_error_code = status
        record.wx_error_message = str(result.get("fail_idx") or "发布失败")
    db.commit()
    db.refresh(record)
    return record


MAX_ASSET_BYTES = 30 * 1024 * 1024
MAX_UPLOAD_BYTES = 9 * 1024 * 1024


def _local_asset_bytes(asset: NoteAsset) -> Optional[bytes]:
    if not asset.local_path:
        return None
    storage = Path(get_settings().storage_dir) / "media"
    for target in (storage / asset.local_path, storage / Path(asset.local_path).name):
        try:
            if target.is_file() and 100 <= target.stat().st_size <= MAX_ASSET_BYTES:
                return target.read_bytes()
        except OSError:
            continue
    return None


def _r2_asset_bytes(asset: NoteAsset) -> Optional[bytes]:
    try:
        from backend.app.services.r2down import query_hash, query_r2_url, r2_enabled

        if not r2_enabled():
            return None
        candidates: list[str] = []
        if asset.url:
            url = query_r2_url(asset.url)
            if url:
                candidates.append(url)
        if not candidates and (asset.md5 or asset.sha1 or asset.sha256):
            info = query_hash(md5=asset.md5 or "", sha1=asset.sha1 or "", sha256=asset.sha256 or "")
            url = str(info.get("r2_url") or "").strip()
            if url:
                candidates.append(url)
        for url in candidates:
            response = httpx.get(url, timeout=30, follow_redirects=True)
            if response.status_code == 200 and 0 < len(response.content) <= MAX_ASSET_BYTES:
                return response.content
    except Exception as exc:
        logger.warning(f"wechat draft resolve r2 failed: {exc}")
    return None


def _remote_asset_bytes(asset: NoteAsset) -> Optional[bytes]:
    if not asset.url:
        return None
    from urllib.parse import urlsplit

    host = (urlsplit(asset.url).hostname or "").lower()
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }
    if "xhscdn" in host or "xiaohongshu" in host:
        headers["Referer"] = "https://www.xiaohongshu.com/"
    try:
        response = httpx.get(asset.url, timeout=30, follow_redirects=True, headers=headers)
        if response.status_code == 200 and 0 < len(response.content) <= MAX_ASSET_BYTES:
            return response.content
    except Exception as exc:
        logger.warning(f"wechat draft download asset failed: {exc}")
    return None


def _normalize_image(content: bytes) -> bytes:
    import imghdr
    from io import BytesIO

    kind = imghdr.what(None, h=content[:32])
    if kind in ("jpeg", "png", "gif", "bmp") and len(content) <= MAX_UPLOAD_BYTES:
        return content
    try:
        from PIL import Image

        with Image.open(BytesIO(content)) as image:
            if max(image.size) > 2560:
                image.thumbnail((2560, 2560))
            if image.mode in ("RGBA", "LA", "P"):
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                converted = background
            else:
                converted = image.convert("RGB")
            for quality in (90, 82, 72, 60):
                buffer = BytesIO()
                converted.save(buffer, format="JPEG", quality=quality, optimize=True)
                if buffer.tell() <= MAX_UPLOAD_BYTES:
                    return buffer.getvalue()
            return buffer.getvalue()
    except Exception as exc:
        logger.warning(f"wechat draft convert image failed: {exc}")
        return content if len(content) <= MAX_UPLOAD_BYTES else b""


def _asset_bytes(asset: NoteAsset) -> Optional[bytes]:
    content = _local_asset_bytes(asset) or _r2_asset_bytes(asset) or _remote_asset_bytes(asset)
    if not content:
        return None
    normalized = _normalize_image(content)
    return normalized or None


def _asset_material(
    db: Session,
    account: WechatAccount,
    user: User,
    asset: NoteAsset,
    usage: str,
) -> Optional[WechatMaterial]:
    existing = db.scalar(
        select(WechatMaterial).where(
            WechatMaterial.account_id == account.id,
            WechatMaterial.source_url == str(asset.id),
            WechatMaterial.usage == usage,
            WechatMaterial.status == "active",
        )
    )
    if existing is not None:
        return existing
    content = _asset_bytes(asset)
    if content is None:
        return None
    import imghdr

    ext = {"jpeg": "jpg", "png": "png", "gif": "gif", "bmp": "bmp"}.get(imghdr.what(None, content[:32]) or "", "jpg")
    stem = Path(asset.local_path).stem if asset.local_path else f"note-{asset.note_id}-{asset.id}"
    filename = f"{stem}.{ext}"
    material = upload_material(
        db,
        account,
        user,
        filename=filename,
        content=content,
        usage=usage,
        media_type="image",
    )
    material.source_url = str(asset.id)
    db.commit()
    return material


def create_from_notes(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    note_ids: list[int],
    article_type: str,
    limit: int,
) -> WechatDraft:
    notes = db.scalars(
        select(Note).where(Note.id.in_(note_ids), Note.user_id == user.id, Note.deleted_at.is_(None))
    ).all()
    if not notes:
        raise WechatError(-1, "未找到可用笔记")
    if article_type not in {"news", "newspic", "single_multi"}:
        raise WechatError(-1, "不支持的草稿类型")
    articles: list[dict[str, Any]] = []
    if article_type == "single_multi":
        media_ids: list[str] = []
        image_urls: list[str] = []
        cap = min(limit, MAX_SINGLE_MULTI_IMAGES)
        for note in notes:
            assets = db.scalars(
                select(NoteAsset).where(
                    NoteAsset.note_id == note.id,
                    NoteAsset.asset_type == "image",
                    NoteAsset.deleted_at.is_(None),
                )
            ).all()
            for asset in assets:
                material = _asset_material(db, account, user, asset, "content")
                if material and material.media_id and material.wx_url:
                    media_ids.append(material.media_id)
                    image_urls.append(material.wx_url)
                if len(media_ids) >= cap:
                    break
            if len(media_ids) >= cap:
                break
        if not media_ids:
            raise WechatError(-1, "所选笔记的图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
        articles.append(
            {
                "title": (notes[0].title or "图集")[:MAX_TITLE],
                "author": notes[0].author_name or "",
                "digest": (notes[0].content or "")[:MAX_DIGEST],
                "content_html": (notes[0].content or "")[:MAX_CONTENT],
                "image_media_ids": media_ids,
                "image_urls": image_urls,
                "need_open_comment": True,
            }
        )
    elif article_type == "newspic":
        media_ids: list[str] = []
        for note in notes:
            assets = db.scalars(
                select(NoteAsset).where(
                    NoteAsset.note_id == note.id,
                    NoteAsset.asset_type == "image",
                    NoteAsset.deleted_at.is_(None),
                )
            ).all()
            for asset in assets:
                material = _asset_material(db, account, user, asset, "newspic")
                if material and material.media_id:
                    media_ids.append(material.media_id)
                if len(media_ids) >= min(limit, MAX_NEWSPIC_IMAGES):
                    break
            if len(media_ids) >= min(limit, MAX_NEWSPIC_IMAGES):
                break
        if not media_ids:
            raise WechatError(-1, "所选笔记的图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
        articles.append(
            {
                "title": notes[0].title or "图集",
                "content_html": (notes[0].content or "")[:MAX_CONTENT],
                "image_media_ids": media_ids,
                "need_open_comment": True,
            }
        )
    else:
        for note in notes[:limit]:
            assets = db.scalars(
                select(NoteAsset).where(
                    NoteAsset.note_id == note.id,
                    NoteAsset.asset_type == "image",
                    NoteAsset.deleted_at.is_(None),
                )
            ).all()
            if not assets:
                continue
            available: list[tuple[NoteAsset, WechatMaterial]] = []
            for asset in assets[:21]:
                material = _asset_material(db, account, user, asset, "cover" if not available else "content")
                if material is not None:
                    available.append((asset, material))
            if not available:
                continue
            cover = available[0][1]
            content_images: dict[str, str] = {}
            extra_html: list[str] = []
            for index, (asset, material) in enumerate(available[1:]):
                if material.wx_url:
                    content_images[str(index)] = material.wx_url
                    extra_html.append(f'<p><img src="{{{{image:{index}}}}}" /></p>')
            content_html = (note.content or "") + "".join(extra_html)
            articles.append(
                {
                    "title": note.title or "未命名",
                    "author": note.author_name or "",
                    "digest": (note.content or "")[:MAX_DIGEST],
                    "content_html": content_html[:MAX_CONTENT],
                    "content_images": content_images,
                    "thumb_media_id": cover.media_id,
                    "content_source_url": "",
                    "need_open_comment": True,
                }
            )
    if not articles:
        raise WechatError(-1, "所选笔记的图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
    return create_draft(db, account, user, article_type=article_type, articles=articles, source_note_ids=note_ids, submit=False)


def create_from_assets(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    asset_ids: list[int],
    article_type: str,
    limit: int,
) -> WechatDraft:
    """按用户勾选的具体图片生成草稿，用于图集/单多图模式。"""
    if article_type not in {"news", "newspic", "single_multi"}:
        raise WechatError(-1, "不支持的草稿类型")
    rows = db.scalars(
        select(NoteAsset).where(
            NoteAsset.id.in_(asset_ids),
            NoteAsset.asset_type == "image",
            NoteAsset.deleted_at.is_(None),
        )
    ).all()
    by_id = {asset.id: asset for asset in rows}
    entries: list[tuple[NoteAsset, Note]] = []
    for asset_id in asset_ids:
        asset = by_id.get(asset_id)
        if asset is None or asset.private_at is not None:
            continue
        note = db.get(Note, asset.note_id)
        if note is None or note.user_id != user.id or note.deleted_at is not None:
            continue
        entries.append((asset, note))
    if not entries:
        raise WechatError(-1, "未找到可用图片，请先在内容库下载图片后重试")

    source_ids: list[int] = []
    for _, note in entries:
        if note.id not in source_ids:
            source_ids.append(note.id)

    if article_type == "news":
        articles: list[dict[str, Any]] = []
        for asset, note in entries[:limit]:
            material = _asset_material(db, account, user, asset, "cover")
            if material is None or not material.media_id:
                continue
            articles.append(
                {
                    "title": note.title or "未命名",
                    "author": note.author_name or "",
                    "digest": (note.content or "")[:MAX_DIGEST],
                    "content_html": (note.content or "")[:MAX_CONTENT],
                    "thumb_media_id": material.media_id,
                    "content_source_url": "",
                    "need_open_comment": True,
                }
            )
    else:
        usage = "newspic" if article_type == "newspic" else "content"
        cap = min(limit, MAX_NEWSPIC_IMAGES if article_type == "newspic" else MAX_SINGLE_MULTI_IMAGES)
        media_ids: list[str] = []
        image_urls: list[str] = []
        for asset, _ in entries:
            material = _asset_material(db, account, user, asset, usage)
            if material is None or not material.media_id:
                continue
            media_ids.append(material.media_id)
            image_urls.append(material.wx_url or "")
            if len(media_ids) >= cap:
                break
        if not media_ids:
            raise WechatError(-1, "所选图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
        first_note = entries[0][1]
        articles = [
            {
                "title": (first_note.title or "图集")[:MAX_TITLE],
                "author": first_note.author_name or "",
                "digest": (first_note.content or "")[:MAX_DIGEST],
                "content_html": (first_note.content or "")[:MAX_CONTENT],
                "image_media_ids": media_ids,
                "image_urls": image_urls,
                "need_open_comment": True,
            }
        ]

    if not articles:
        raise WechatError(-1, "所选图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
    return create_draft(db, account, user, article_type=article_type, articles=articles, source_note_ids=source_ids, submit=False)


def create_auto_from_albums(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    min_images: int = 8,
    max_images: int = 9,
) -> WechatDraft:
    """从公共分享相册随机取图自动生成草稿（单多图模式，图片不重复）。"""
    from backend.app.services.wechat.sources import list_stb_images

    bindings = db.scalars(
        select(WechatAlbumBinding).where(
            WechatAlbumBinding.account_id == account.id,
            WechatAlbumBinding.enabled.is_(True),
        ).order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    ).all()
    if not bindings:
        raise WechatError(-1, "该公众号未绑定任何相册，无法自动生成草稿")

    target = random.randint(min_images, max_images)
    seen_urls: set[str] = set()
    candidates: list[dict[str, Any]] = []
    for binding in bindings:
        try:
            data = list_stb_images(album_id=binding.album_id, page=1, page_size=100, media_type="image")
        except Exception:
            continue
        for item in data.get("items") or []:
            url = str(item.get("url") or "").strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            candidates.append(item)
        if len(candidates) >= target * 3:
            break

    if not candidates:
        raise WechatError(-1, "公共分享相册中没有可用图片")

    picked = random.sample(candidates, min(target, len(candidates)))

    media_ids: list[str] = []
    image_urls: list[str] = []
    source_album_ids: list[str] = []
    for item in picked:
        url = str(item.get("url") or "")
        try:
            material = upload_material_from_url(db, account, user, url=url, usage="content")
        except WechatError:
            continue
        if material.media_id:
            media_ids.append(material.media_id)
            image_urls.append(material.wx_url or url)
            album_id = str(item.get("album_id") or "")
            if album_id and album_id not in source_album_ids:
                source_album_ids.append(album_id)

    if not media_ids:
        raise WechatError(-1, "图片上传失败，请稍后重试")

    articles = [
        {
            "title": "精选图集",
            "author": "",
            "digest": "",
            "content_html": "",
            "image_media_ids": media_ids,
            "image_urls": image_urls,
            "need_open_comment": True,
        }
    ]
    return create_draft(db, account, user, article_type="single_multi", articles=articles, source_note_ids=[], submit=False)


def recover_stale_drafts(db: Session, *, minutes: int = 10) -> int:
    """把长时间停留在生成中的草稿标记为失败，避免前端一直等待。"""
    from datetime import timedelta

    cutoff = shanghai_now() - timedelta(minutes=minutes)
    rows = db.scalars(
        select(WechatDraft).where(
            WechatDraft.status == "generating",
            WechatDraft.updated_at < cutoff,
        )
    ).all()
    for row in rows:
        row.status = "error"
        row.wx_error_code = -1
        row.wx_error_message = "生成超时，请重试"
    if rows:
        db.commit()
    return len(rows)
