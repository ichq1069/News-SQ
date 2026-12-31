from __future__ import annotations

import hashlib
import json
import random
import re
import secrets
from html import escape
from pathlib import Path
from typing import Any, Optional

import httpx

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from loguru import logger

from backend.app.core.time import shanghai_now
from backend.app.core.config import get_settings
from backend.app.models import Note, NoteAsset, User, WechatAccount, WechatAlbumBinding, WechatDraft, WechatDraftArticle, WechatDraftImage, WechatMaterial, WechatMiniUnlock, WechatPublishRecord, WechatQrcode
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.materials import upload_material, upload_material_from_url

MAX_NEWS_ARTICLES = 8
MAX_NEWSPIC_IMAGES = 20
MAX_SINGLE_MULTI_IMAGES = 20
MAX_TITLE = 64
MAX_DIGEST = 120
MAX_CONTENT = 20000

DEFAULT_COPYRIGHT_TEXTS: list[dict[str, Any]] = [
    {
        "id": 1,
        "text": "本文使用素材均来源于公开社交平台，请谨慎识别。",
        "enabled": True,
        "mode": "image",
    },
    {
        "id": 2,
        "text": (
            "专注分享型男、体育生荷尔蒙壁纸，适配手机与电脑，捕捉充满张力的氛围感画面。"
            "所有壁纸素材均来源于网络，仅作壁纸欣赏使用。"
            "图中人物并非博主本人，不存在冒用形象、虚构身份情况，版权归原作者所有，"
            "请理性看待、谨慎使用，切勿将画面形象与账号主体混淆。"
        ),
        "enabled": True,
        "mode": "image",
    },
]

DEFAULT_MOCKUP_MODE = "lock"

# 文末关键词区域的兜底关键词（AI 生成不足或不可用时补齐 5-6 个）
DEFAULT_KEYWORDS = [
    "男生壁纸",
    "型男壁纸",
    "高清壁纸",
    "锁屏壁纸",
    "氛围感壁纸",
    "体育生壁纸",
    "肌肉壁纸",
    "运动型男壁纸",
]

# 读者更买账的吸引力词：与图片真实内容相符时优先选用
ATTRACTIVE_KEYWORD_HINTS = (
    "雄性荷尔蒙",
    "雄性激素",
    "白袜",
    "肌肉",
    "胸肌",
    "运动",
    "野性",
    "帅哥",
    "诱惑",
)

# 文末关键词逐图取词：最多分析前 N 张图（超出时均匀抽样），避免图片过多时调用过久
MAX_KEYWORD_IMAGES = 9

# 标题/关键词 v2 灰度池：只有 strategy.headline_v2_enabled=True 的公众号会用到
VIRAL_KEYWORD_CORE = (
    "男生壁纸",
    "型男壁纸",
    "体育生壁纸",
    "锁屏壁纸",
    "高清壁纸",
    "手机壁纸",
    "氛围感壁纸",
)
VIRAL_KEYWORD_BENEFITS = (
    "iOS锁屏壁纸",
    "iPhone壁纸",
    "4K高清壁纸",
    "高清无水印",
    "可直存壁纸",
    "不撞款壁纸",
    "手机锁屏壁纸",
    "电脑壁纸",
)
VIRAL_KEYWORD_SCENE_RULES = (
    ("体育生", "体育生写真"),
    ("球场", "球场男生壁纸"),
    ("篮球", "篮球少年壁纸"),
    ("白衬衫", "白衬衫男生"),
    ("看海", "看海少年"),
    ("海边", "海边少年壁纸"),
    ("泳池", "泳池少年"),
    ("窗边", "窗边逆光"),
    ("逆光", "逆光少年"),
    ("黑皮", "黑皮体育生"),
    ("肌肉", "肌肉线条"),
    ("极简黑", "极简黑壁纸"),
    ("黑色", "黑色系壁纸"),
    ("运动", "运动型男壁纸"),
    ("少年感", "少年感壁纸"),
    ("松弛感", "松弛感氛围"),
    ("氛围感", "氛围感壁纸"),
    ("荷尔蒙", "荷尔蒙壁纸"),
    ("雄性", "雄性激素"),
    ("白袜", "白袜男生"),
    ("胸肌", "胸肌线条"),
    ("野性", "野性氛围"),
    ("帅哥", "帅哥壁纸"),
    ("诱惑", "氛围感诱惑"),
)
VIRAL_KEYWORD_SCENE_POOL = ("运动型男", "氛围感壁纸", "型男写真")
VIRAL_TITLE_SCENE_WORDS = (
    "男生",
    "型男",
    "体育生",
    "球场",
    "篮球",
    "白衬衫",
    "看海",
    "海边",
    "泳池",
    "窗边",
    "逆光",
    "黑皮",
    "肌肉",
    "运动",
    "少年感",
    "松弛感",
    "氛围感",
    "极简黑",
    "黑色",
    "夜景",
    "荷尔蒙",
    "男友感",
    "阳光",
)
VIRAL_TITLE_BENEFIT_WORDS = (
    "高清",
    "锁屏",
    "可直存",
    "无水印",
    "不撞款",
    "氛围感",
    "拉满",
    "耐看",
    "高级感",
    "清爽",
    "合集",
    "每天",
    "适配",
    "一张比一张",
    "绝了",
)
VIRAL_TITLE_BANNED_WORDS = ("最佳", "最强", "最好", "最帅", "第一", "唯一", "100%", "顶级", "极品", "神器", "必看", "震惊")
VIRAL_TITLE_MAX_LEN = 32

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
    description = str(article.get("content_html") or article.get("content") or "")
    return render_layout_html("single_multi", urls, columns=3, description=description)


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
    tracking_id: str = "",
) -> WechatDraft:
    wechat_articles = build_wechat_articles(article_type, articles, strict=False)
    draft = WechatDraft(
        account_id=account.id,
        user_id=user.id,
        article_type=article_type,
        status="local",
        payload_json={"articles": wechat_articles},
        source_note_ids=source_note_ids or [],
        tracking_id=str(tracking_id or ""),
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
    account_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    from sqlalchemy import func

    statement = select(WechatDraft).where(WechatDraft.deleted_at.is_(None))
    if user.role != "admin":
        statement = statement.where(WechatDraft.user_id == user.id)
    if account_id:
        statement = statement.where(WechatDraft.account_id == account_id)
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
    qr_map = _draft_qr_summaries(db, rows)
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
                "layout": row.layout or "",
                "tracking_id": row.tracking_id or "",
                "qr": _draft_qr_for(row, qr_map),
                "is_adopted": bool(row.is_adopted),
                "sync_status": row.sync_status or "",
                "progress": (row.payload_json or {}).get("progress") if isinstance(row.payload_json, dict) else None,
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
    qr_map = _draft_qr_summaries(db, [draft])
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
        "layout": draft.layout or "",
        "tracking_id": draft.tracking_id or "",
        "qr": _draft_qr_for(draft, qr_map),
        "is_adopted": bool(draft.is_adopted),
        "sync_status": draft.sync_status or "",
        "progress": (draft.payload_json or {}).get("progress") if isinstance(draft.payload_json, dict) else None,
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


def _mockup_cache_key(base: str, strategy: dict[str, Any]) -> str:
    """套壳开启时用独立缓存键，避免命中上传时未套壳的旧素材。"""
    if not strategy.get("mockup_enabled", True):
        return base
    mode = str(strategy.get("mockup_mode") or DEFAULT_MOCKUP_MODE)
    return f"{base}#shell:{mode}"


def _asset_material(
    db: Session,
    account: WechatAccount,
    user: User,
    asset: NoteAsset,
    usage: str,
) -> Optional[WechatMaterial]:
    strategy = _strategy_for(db, account)
    cache_key = _mockup_cache_key(str(asset.id), strategy)
    existing = db.scalar(
        select(WechatMaterial).where(
            WechatMaterial.account_id == account.id,
            WechatMaterial.source_url == cache_key,
            WechatMaterial.usage == usage,
            WechatMaterial.status == "active",
        )
    )
    if existing is not None:
        return existing
    content = _asset_bytes(asset)
    if content is None:
        return None
    content = _maybe_mockup_content(db, account, content)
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
    material.source_url = cache_key
    db.commit()
    return material


def _note_tag_map(db: Session, note_ids: list[int]) -> dict[int, list[str]]:
    ids = [int(note_id) for note_id in note_ids if note_id]
    if not ids or db is None:
        return {}
    from backend.app.models.note import Tag, note_tags

    rows = db.execute(
        select(note_tags.c.note_id, Tag.name)
        .join(Tag, Tag.id == note_tags.c.tag_id)
        .where(note_tags.c.note_id.in_(ids))
    ).all()
    result: dict[int, list[str]] = {}
    for note_id, name in rows:
        value = str(name or "").strip()
        if value:
            result.setdefault(int(note_id), []).append(value)
    return result


def _note_image_meta(note: Note, tag_map: dict[int, list[str]]) -> dict[str, Any]:
    return {
        "title": str(note.title or "").strip()[:120],
        "content": str(note.content or "").strip()[:160],
        "tags": [str(tag).strip() for tag in tag_map.get(int(note.id), []) if str(tag).strip()][:8],
    }


def create_from_notes(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    note_ids: list[int],
    article_type: str,
    limit: int,
    business_day: str = "",
) -> WechatDraft:
    day = normalize_business_day(business_day)
    notes = db.scalars(
        select(Note).where(Note.id.in_(note_ids), Note.user_id == user.id, Note.deleted_at.is_(None))
    ).all()
    if not notes:
        raise WechatError(-1, "未找到可用笔记")
    if article_type not in {"news", "newspic", "single_multi"}:
        raise WechatError(-1, "不支持的草稿类型")
    articles: list[dict[str, Any]] = []
    note_tag_map = _note_tag_map(db, [note.id for note in notes])
    if article_type == "single_multi":
        media_ids: list[str] = []
        image_urls: list[str] = []
        image_meta: list[dict[str, Any]] = []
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
                material = _asset_material(db, account, user, asset, "newspic")
                if material and material.media_id:
                    media_ids.append(material.media_id)
                    image_urls.append(material.wx_url or "")
                    image_meta.append(_note_image_meta(note, note_tag_map))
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
                "_image_meta": image_meta,
                "need_open_comment": True,
            }
        )
    else:
        article_type = "news"
        media_ids: list[str] = []
        image_urls: list[str] = []
        image_meta: list[dict[str, Any]] = []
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
                    image_urls.append(material.wx_url or "")
                    image_meta.append(_note_image_meta(note, note_tag_map))
                if len(media_ids) >= min(limit, MAX_NEWSPIC_IMAGES):
                    break
            if len(media_ids) >= min(limit, MAX_NEWSPIC_IMAGES):
                break
        if not media_ids:
            raise WechatError(-1, "所选笔记的图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
        title = (notes[0].title or "图文")[:MAX_TITLE]
        description = (notes[0].content or "")[:MAX_CONTENT]
        graded_layout = build_graded_article_layout(
            db, user, "big_multi", media_ids, image_urls, columns=3, description=description
        )
        if graded_layout is not None:
            content_html, blocks = graded_layout
        else:
            content_html = render_layout_html("big_multi", image_urls, columns=3, description=description)
            blocks = [
                {
                    "id": f"block_{shanghai_now().timestamp():.0f}",
                    "type": "big_multi",
                    "images": [
                        {"mediaId": media_id, "url": url}
                        for media_id, url in zip(media_ids, image_urls)
                    ],
                    "columns": 3,
                }
            ]
        articles.append(
            {
                "title": title,
                "author": notes[0].author_name or "",
                "digest": (notes[0].content or "")[:MAX_DIGEST],
                "content_html": content_html,
                "thumb_media_id": media_ids[0],
                "need_open_comment": True,
                "image_urls": image_urls,
                "_image_meta": image_meta,
                "blocks": blocks,
            }
        )
    if not articles:
        raise WechatError(-1, "所选笔记的图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
    subtitle = generate_ai_subtitle(db, user, list(articles[0].get("image_urls") or [])[:3], day)
    articles[0]["title"] = compose_title(str(articles[0].get("title") or ""), subtitle, day)
    articles = apply_draft_defaults(db, account, articles, day, user=user)
    articles = attach_generated_extras_to_articles(db, account, user, articles, day)
    tracking_id = _make_tracking_id()
    articles, _qrs = attach_date_qr_to_articles(
        db, account, user, articles, day, tracking_id=tracking_id
    )
    articles = attach_keywords_to_articles(articles)
    articles = attach_image_captions_to_articles(articles, _strategy_for(db, account))
    if article_type == "single_multi":
        articles[0]["image_media_ids"] = articles[0].get("image_media_ids") or []
        articles[0]["image_urls"] = articles[0].get("image_urls") or []
    return create_draft(
        db,
        account,
        user,
        article_type=article_type,
        articles=articles,
        source_note_ids=note_ids,
        submit=False,
        tracking_id=tracking_id,
    )


def create_from_assets(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    asset_ids: list[int],
    article_type: str,
    limit: int,
    business_day: str = "",
) -> WechatDraft:
    """按用户勾选的具体图片生成草稿，用于图集/单多图模式。"""
    day = normalize_business_day(business_day)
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

    note_tag_map = _note_tag_map(db, source_ids)

    if article_type == "single_multi":
        usage = "newspic"
        cap = min(limit, MAX_SINGLE_MULTI_IMAGES)
        media_ids: list[str] = []
        image_urls: list[str] = []
        image_meta: list[dict[str, Any]] = []
        for asset, note in entries:
            material = _asset_material(db, account, user, asset, usage)
            if material is None or not material.media_id:
                continue
            media_ids.append(material.media_id)
            image_urls.append(material.wx_url or "")
            image_meta.append(_note_image_meta(note, note_tag_map))
            if len(media_ids) >= cap:
                break
        if not media_ids:
            raise WechatError(-1, "所选图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
        first_note = entries[0][1]
        article_type = "single_multi"
        articles = [
            {
                "title": (first_note.title or "图集")[:MAX_TITLE],
                "author": first_note.author_name or "",
                "digest": (first_note.content or "")[:MAX_DIGEST],
                "content_html": (first_note.content or "")[:MAX_CONTENT],
                "image_media_ids": media_ids,
                "image_urls": image_urls,
                "_image_meta": image_meta,
                "need_open_comment": True,
            }
        ]
    else:
        article_type = "news"
        usage = "newspic"
        cap = min(limit, MAX_NEWSPIC_IMAGES)
        media_ids: list[str] = []
        image_urls: list[str] = []
        image_meta: list[dict[str, Any]] = []
        for asset, note in entries:
            material = _asset_material(db, account, user, asset, usage)
            if material is None or not material.media_id:
                continue
            media_ids.append(material.media_id)
            image_urls.append(material.wx_url or "")
            image_meta.append(_note_image_meta(note, note_tag_map))
            if len(media_ids) >= cap:
                break
        if not media_ids:
            raise WechatError(-1, "所选图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
        first_note = entries[0][1]
        title = (first_note.title or "图文")[:MAX_TITLE]
        description = (first_note.content or "")[:MAX_CONTENT]
        graded_layout = build_graded_article_layout(
            db, user, "big_multi", media_ids, image_urls, columns=3, description=description
        )
        if graded_layout is not None:
            content_html, blocks = graded_layout
        else:
            content_html = render_layout_html("big_multi", image_urls, columns=3, description=description)
            blocks = [
                {
                    "id": f"block_{shanghai_now().timestamp():.0f}",
                    "type": "big_multi",
                    "images": [
                        {"mediaId": media_id, "url": url}
                        for media_id, url in zip(media_ids, image_urls)
                    ],
                    "columns": 3,
                }
            ]
        articles = [
            {
                "title": title,
                "author": first_note.author_name or "",
                "digest": (first_note.content or "")[:MAX_DIGEST],
                "content_html": content_html,
                "thumb_media_id": media_ids[0],
                "need_open_comment": True,
                "image_urls": image_urls,
                "_image_meta": image_meta,
                "blocks": blocks,
            }
        ]

    if not articles:
        raise WechatError(-1, "所选图片均不可用，请先在内容库下载图片或同步到 STB 后重试")
    subtitle = generate_ai_subtitle(db, user, list(articles[0].get("image_urls") or [])[:3], day)
    articles[0]["title"] = compose_title(str(articles[0].get("title") or ""), subtitle, day)
    articles = apply_draft_defaults(db, account, articles, day, user=user)
    articles = attach_generated_extras_to_articles(db, account, user, articles, day)
    tracking_id = _make_tracking_id()
    articles, _qrs = attach_date_qr_to_articles(
        db, account, user, articles, day, tracking_id=tracking_id
    )
    articles = attach_keywords_to_articles(articles)
    articles = attach_image_captions_to_articles(articles, _strategy_for(db, account))
    if article_type == "single_multi":
        articles[0]["image_media_ids"] = articles[0].get("image_media_ids") or []
        articles[0]["image_urls"] = articles[0].get("image_urls") or []
    return create_draft(
        db,
        account,
        user,
        article_type=article_type,
        articles=articles,
        source_note_ids=source_ids,
        submit=False,
        tracking_id=tracking_id,
    )


def create_auto_from_albums(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    min_images: int = 8,
    max_images: int = 9,
    business_day: str = "",
) -> WechatDraft:
    """从已绑定相册按业务日随机取图自动生成草稿。"""
    from backend.app.services.wechat.sources import list_stb_images

    day = normalize_business_day(business_day)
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
    # 每个绑定相册都取一批候选，避免第一个相册图片足够时就跳过其余相册
    per_album_limit = max(1, max_images)
    for binding in bindings:
        try:
            data = list_stb_images(album_id=binding.album_id, page=1, page_size=100, media_type="image", day=day)
        except Exception as exc:  # noqa: BLE001
            logger.warning("wechat draft list_stb_images failed album_id={}: {}", binding.album_id, exc)
            continue
        album_items: list[dict[str, Any]] = []
        for item in data.get("items") or []:
            url = str(item.get("url") or "").strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            album_items.append(item)
        random.shuffle(album_items)
        candidates.extend(album_items[:per_album_limit])

    if not candidates:
        raise WechatError(-1, "当日无可用图片")

    picked = random.sample(candidates, min(target, len(candidates)))

    media_ids: list[str] = []
    image_urls: list[str] = []
    origin_urls: list[str] = []
    image_meta: list[dict[str, Any]] = []
    source_album_ids: list[str] = []
    for item in picked:
        url = str(item.get("url") or "")
        try:
            material = _upload_shelled_from_url(
                db, account, user, url=url, usage="newspic"
            )
        except WechatError:
            continue
        if material.media_id:
            media_ids.append(material.media_id)
            image_urls.append(material.wx_url or url)
            origin_urls.append(url)
            image_meta.append(
                {
                    "title": str(item.get("title") or item.get("name") or "").strip()[:120],
                    "content": str(item.get("description") or item.get("caption") or "").strip()[:160],
                    "tags": [str(tag).strip() for tag in (item.get("tags") or []) if str(tag).strip()][:8]
                    if isinstance(item.get("tags"), list)
                    else [],
                }
            )
            album_id = str(item.get("album_id") or "")
            if album_id and album_id not in source_album_ids:
                source_album_ids.append(album_id)

    if not media_ids:
        raise WechatError(-1, "图片上传失败，请稍后重试")

    subtitle = generate_ai_subtitle(db, user, (origin_urls or image_urls)[:2], day)
    graded_layout = build_graded_article_layout(
        db, user, "big_multi", media_ids, image_urls, columns=3, description=""
    )
    if graded_layout is not None:
        auto_content_html, auto_blocks = graded_layout
    else:
        auto_content_html = render_layout_html("big_multi", image_urls, columns=3, description="")
        auto_blocks = [
            {
                "id": f"block_{shanghai_now().timestamp():.0f}",
                "type": "big_multi",
                "images": [
                    {"mediaId": media_id, "url": url}
                    for media_id, url in zip(media_ids, image_urls)
                ],
                "columns": 3,
            }
        ]
    articles = [
        {
            "title": compose_title(f"每日精选{_mmdd(day)}", subtitle, day),
            "author": "",
            "digest": "",
            "content_html": auto_content_html,
            "thumb_media_id": media_ids[0],
            "need_open_comment": True,
            "image_urls": image_urls,
            "_ai_image_urls": list(origin_urls or image_urls),
            "_image_meta": image_meta,
            "blocks": auto_blocks,
        }
    ]
    articles = apply_draft_defaults(db, account, articles, day, user=user)
    articles = attach_generated_extras_to_articles(db, account, user, articles, day)
    tracking_id = _make_tracking_id()
    articles, _qrs = attach_date_qr_to_articles(
        db, account, user, articles, day, tracking_id=tracking_id
    )
    articles = attach_keywords_to_articles(articles)
    articles = attach_copyright_to_articles(
        articles, _strategy_for(db, account), db=db, account=account, user=user
    )
    articles = attach_image_captions_to_articles(articles, _strategy_for(db, account))
    articles[0]["thumb_media_id"] = media_ids[0]
    articles[0]["image_urls"] = image_urls
    draft = create_draft(
        db,
        account,
        user,
        article_type="news",
        articles=articles,
        source_note_ids=[],
        submit=False,
        tracking_id=tracking_id,
    )
    _finish_draft_local_cleanup(db, account, [])
    return draft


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


LAYOUT_LABELS = {
    "single": "单图",
    "grid": "宫格图",
    "sliding": "滑动图",
    "concatenated": "连体图",
    "big_multi": "大多图",
    "newspic": "小多图",
    "single_multi": "单（多图）",
}
IMAGE_LAYOUTS = {"single", "grid", "sliding", "concatenated", "big_multi", "newspic", "single_multi"}


def _layout_image_tag(url: str, style: str = "max-width:100%;") -> str:
    return f'<img src="{escape(url, quote=True)}" style="{style}" />'


def _layout_table_images(urls: list[str], columns: int) -> str:
    cols = min(4, max(2, columns or 3))
    rows: list[list[str]] = []
    for index in range(0, len(urls), cols):
        rows.append(urls[index : index + cols])
    body = "".join(
        "<tr>"
        + "".join(
            f'<td style="padding:2px;width:{100 // cols}%;vertical-align:top;">'
            f'{_layout_image_tag(url, "width:100%;display:block;")}</td>'
            for url in row
        )
        + "</tr>"
        for row in rows
    )
    return (
        '<table style="width:100%;border-collapse:collapse;table-layout:fixed;">'
        f"{body}</table>"
    )


def _layout_big_multi_html(urls: list[str]) -> str:
    if not urls:
        return ""
    parts = [f'<p style="text-align:center;margin:0;">{_layout_image_tag(urls[0])}</p>']
    if len(urls) > 1:
        parts.append(_hidden_gallery_images(urls[1:]))
    return "".join(parts)


def _hidden_gallery_images(urls: list[str]) -> str:
    """把图片按正常尺寸写入正文，外层容器只保留 1px 高度。

    微信会把 1x1 的图片当作追踪像素过滤掉，导致大图浏览只剩首图；
    这里让图片本身保持正常尺寸，仅用固定高度的容器裁剪显示区域，
    读者肉眼看不到，但图片仍会进入文章的大图浏览列表。
    """
    if not urls:
        return ""
    images = "".join(
        f'<img src="{escape(url, quote=True)}" alt="图片" data-fail="0" '
        'style="width:100%;display:block;margin:0;padding:0;border:0;" />'
        for url in urls
    )
    return (
        '<section style="height:1px;line-height:0;font-size:0;overflow:hidden;'
        f'margin:0;padding:0;">{images}</section>'
    )


def _layout_single_multi_html(urls: list[str], columns: int = 3) -> str:
    """单（多图）：首图正常显示，其余图片以 1px 高度裁剪保留在大图浏览列表中。"""
    clean = [str(url) for url in urls if str(url).strip()]
    if not clean:
        return ""
    parts = [f'<p style="text-align:center;margin:0;">{_layout_image_tag(clean[0])}</p>']
    if len(clean) > 1:
        parts.append(_hidden_gallery_images(clean[1:]))
    return "".join(parts)


def render_layout_html(
    layout: str,
    urls: list[str],
    *,
    columns: int = 3,
    description: str = "",
) -> str:
    """把图片列表渲染成微信公众号安全的表格布局 HTML，对齐前端 draft-blocks.ts。"""
    clean = [str(url) for url in urls if str(url).strip()]
    parts: list[str] = []
    text = (description or "").strip()
    if text:
        if "<" in text:
            parts.append(sanitize_html(text))
        else:
            parts.append(
                f'<p style="margin:0 0 16px;line-height:1.8;">'
                f"{escape(text).replace(chr(10), '<br/>')}</p>"
            )
    if not clean:
        return "".join(parts)
    if layout == "single":
        parts.append(f'<p style="text-align:center;margin:0;">{_layout_image_tag(clean[0])}</p>')
    elif layout == "concatenated":
        width = 100 // len(clean)
        parts.append(
            '<table style="width:100%;border-collapse:collapse;table-layout:fixed;"><tr>'
            + "".join(
                f'<td style="padding:0;width:{width}%;vertical-align:top;">'
                f'{_layout_image_tag(url, "width:100%;display:block;")}</td>'
                for url in clean
            )
            + "</tr></table>"
        )
    elif layout == "sliding":
        parts.append(
            '<section style="white-space:nowrap;overflow-x:auto;margin:0 0 16px;">'
            + "".join(
                _layout_image_tag(url, "display:inline-block;width:72%;margin-right:8px;vertical-align:top;")
                for url in clean
            )
            + "</section>"
        )
    elif layout == "grid":
        parts.append(_layout_table_images(clean, columns))
    elif layout == "big_multi":
        parts.append(_layout_big_multi_html(clean))
    elif layout == "newspic":
        parts.append(_layout_big_multi_html(clean))
    elif layout == "single_multi":
        parts.append(_layout_single_multi_html(clean, columns))
    else:
        parts.append(_layout_table_images(clean, columns))
    return "".join(parts)


_EXPOSURE_HIDE_LAYOUTS = {"newspic", "big_multi", "sliding"}
_IMAGE_EXPOSURE_CACHE: dict[str, int] = {}
DEFAULT_FOOTER_CTA_TEXT = "喜欢今天这组壁纸，点个「在看」或转发给朋友，明天同一时间继续更新。"


def _normalize_exposure_level(value: Any) -> int:
    try:
        level = int(value)
    except (TypeError, ValueError):
        return 1
    if level <= 0:
        return 0
    if level == 1:
        return 1
    return 2


def _classify_image_exposure(config: Any, api_key: str, image_url: str) -> int:
    url = str(image_url or "").strip()
    if not url:
        return 1
    cached = _IMAGE_EXPOSURE_CACHE.get(url)
    if cached is not None:
        return cached
    if config is None or not api_key:
        return 1
    if not _ai_image_data_url(url):
        return 1
    prompt = (
        "你是内容安全分级助手。请只根据图片判断人物裸露程度，输出 JSON 对象：{\"level\":0|1|2}。\n"
        "0=无裸露：人物衣着完整，胸腹、臀部和大腿根均未裸露，正常穿搭写真、人像或风景；\n"
        "1=轻度暴露：赤膊、无袖/背心、泳装、短裤、明显肌肉裸露，但无敏感部位；\n"
        "2=明显暴露：半裸/仅内衣、敏感部位或性暗示姿势，容易被微信判定色情。\n"
        "无法判断时输出 1。只输出 JSON 对象，不要解释。"
    )
    level = 1
    try:
        raw = _ai_chat_with_images(config, api_key, prompt, [url], max_tokens=80, temperature=0, timeout=30)
        data = _parse_ai_json_object(raw)
        if "level" in data:
            level = _normalize_exposure_level(data.get("level"))
        else:
            match = re.search(r'"?level"?\s*[:：]\s*([012])', str(raw))
            if match:
                level = int(match.group(1))
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat image exposure classify failed {}: {}", url[:80], exc)
        level = 1
    if len(_IMAGE_EXPOSURE_CACHE) > 800:
        _IMAGE_EXPOSURE_CACHE.clear()
    _IMAGE_EXPOSURE_CACHE[url] = level
    return level


def classify_images_exposure(db: Session, user: Optional[User], image_urls: list[str]) -> list[int]:
    """并发调用视觉模型给图片分级：0 无裸露，1 轻度暴露，2 明显暴露；无法判断按 1 处理。"""
    urls = [str(u or "").strip() for u in (image_urls or [])]
    if not urls:
        return []
    config, api_key = _get_default_text_model(db, user) if user is not None else (None, "")
    if config is None or not api_key:
        return [1] * len(urls)
    unique: list[str] = []
    for url in urls:
        if url and url not in unique:
            unique.append(url)
    if not unique:
        return [1] * len(urls)
    from concurrent.futures import ThreadPoolExecutor

    results: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=min(3, len(unique))) as pool:
        futures = {pool.submit(_classify_image_exposure, config, api_key, url): url for url in unique}
        for future, url in futures.items():
            try:
                results[url] = int(future.result())
            except Exception:  # noqa: BLE001
                results[url] = 1
    return [results.get(url, 1) for url in urls]


def _description_html(description: str) -> str:
    text = str(description or "").strip()
    if not text:
        return ""
    if "<" in text:
        return sanitize_html(text)
    return f'<p style="margin:0 0 16px;line-height:1.8;">{escape(text).replace(chr(10), "<br/>")}</p>'


def _spread_image_html(url: str) -> str:
    return (
        '<p style="text-align:center;margin:0 0 8px;">'
        f'<img src="{escape(str(url or ""), quote=True)}" '
        'style="width:100%;max-width:100%;height:auto;display:block;margin:0 auto;" />'
        "</p>"
    )


def build_graded_article_layout(
    db: Session,
    user: Optional[User],
    layout: str,
    media_ids: list[str],
    urls: list[str],
    *,
    columns: int = 3,
    description: str = "",
) -> Optional[tuple[str, list[dict[str, Any]]]]:
    """隐藏/滑动类布局按裸露等级展开：无裸露图片全宽铺开，有裸露图片仍放 1px 隐藏相册供左右滑动。"""
    if layout not in _EXPOSURE_HIDE_LAYOUTS:
        return None
    clean_pairs = [
        (str(mid or ""), str(url or "").strip())
        for mid, url in zip(media_ids or [], urls or [])
        if str(url or "").strip()
    ]
    if not clean_pairs:
        return None
    levels = classify_images_exposure(db, user, [url for _mid, url in clean_pairs])
    safe_pairs = [pair for pair, level in zip(clean_pairs, levels) if level == 0]
    risky_urls = [pair[1] for pair, level in zip(clean_pairs, levels) if level != 0]
    if not safe_pairs:
        return None
    ts = int(shanghai_now().timestamp())
    parts: list[str] = [_description_html(description)]
    blocks: list[dict[str, Any]] = []
    for index, (mid, url) in enumerate(safe_pairs):
        parts.append(_spread_image_html(url))
        blocks.append(
            {
                "id": f"block_spread_{ts}_{index}",
                "type": "image",
                "images": [{"mediaId": mid, "url": url, "caption": ""}],
            }
        )
    if risky_urls:
        hidden_html = _hidden_gallery_images(risky_urls)
        parts.append(hidden_html)
        blocks.append(
            {
                "id": f"block_swipe_{ts}",
                "type": "raw_html",
                "html": hidden_html,
            }
        )
    return "".join(part for part in parts if part), blocks


def apply_layout_strategy(urls: list[str], layout: str, strategy: Optional[dict[str, Any]]) -> list[str]:
    """按库策略在大多图中补插首图/第 N 张/尾图，去重并保持顺序。"""
    if layout != "big_multi" or not strategy or not strategy.get("enabled"):
        return urls
    result = list(urls)
    first = str(strategy.get("first_url") or "").strip()
    last = str(strategy.get("last_url") or "").strip()
    nth_url = str(strategy.get("nth_url") or "").strip()
    try:
        nth_n = int(strategy.get("nth_n") or 0)
    except (TypeError, ValueError):
        nth_n = 0

    def insert(position: int, url: str) -> None:
        if not url or url in result:
            return
        result.insert(max(0, min(position, len(result))), url)

    if first:
        insert(0, first)
    if nth_url and nth_n > 0:
        insert(nth_n - 1, nth_url)
    if last:
        insert(len(result), last)
    return result


def _config_row(db: Session, account: WechatAccount) -> Optional["WechatDraftConfig"]:
    from backend.app.models import WechatDraftConfig

    return db.scalar(select(WechatDraftConfig).where(WechatDraftConfig.account_id == account.id))


def get_draft_config(db: Session, account: WechatAccount) -> dict[str, Any]:
    row = _config_row(db, account)
    strategy = dict(row.strategy) if row is not None and isinstance(row.strategy, dict) else {}
    strategy = _ensure_strategy_defaults(strategy)
    if row is None:
        return {
            "strategy": strategy,
            "default_author": "",
            "default_digest": "",
        }
    # 首次读取时把默认版权写回，便于前端直接展示
    if not isinstance(row.strategy, dict) or "copyright_texts" not in (row.strategy or {}):
        row.strategy = strategy
        db.commit()
        db.refresh(row)
    return {
        "strategy": strategy,
        "default_author": row.default_author or "",
        "default_digest": row.default_digest or "",
    }


def _normalize_copyright_texts(value: Any) -> list[dict[str, Any]]:
    if value is None or not isinstance(value, list):
        return [dict(item) for item in DEFAULT_COPYRIGHT_TEXTS]
    if not value:
        return []
    out: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        mode = str(entry.get("mode") or entry.get("display") or "image").strip().lower()
        if mode not in ("image", "text"):
            mode = "image"
        entry["text"] = text
        entry["mode"] = mode
        out.append(entry)
    return out


def _ensure_strategy_defaults(strategy: dict[str, Any]) -> dict[str, Any]:
    out = dict(strategy or {})
    out["copyright_texts"] = _normalize_copyright_texts(out.get("copyright_texts"))
    if "copyright_enabled" not in out:
        out["copyright_enabled"] = True
    if not out.get("mockup_mode"):
        out["mockup_mode"] = DEFAULT_MOCKUP_MODE
    if "mockup_enabled" not in out:
        out["mockup_enabled"] = True
    if "delete_local_after_draft" not in out:
        out["delete_local_after_draft"] = True
    raw_tags = out.get("tags")
    tags: list[str] = []
    if isinstance(raw_tags, list):
        for item in raw_tags:
            tag = str(item or "").strip().lstrip("#")[:12]
            if tag and tag not in tags:
                tags.append(tag)
    out["tags"] = tags[:10]
    out["title_keyword"] = str(out.get("title_keyword") or "").strip()[:16]
    if "ai_digest_enabled" not in out:
        out["ai_digest_enabled"] = True
    # 标题/关键词 v2 灰度开关：默认关闭，仅显式开启的公众号生效
    out["headline_v2_enabled"] = out.get("headline_v2_enabled") is True
    # 每图描述词开关：默认关闭，开启后在每张正文图片下方显示灰色小字描述词
    if "image_caption_enabled" not in out:
        out["image_caption_enabled"] = False
    out["image_caption_enabled"] = out.get("image_caption_enabled") is True
    return out


def save_draft_config(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    strategy: Optional[dict[str, Any]],
    default_author: str = "",
    default_digest: str = "",
) -> dict[str, Any]:
    from backend.app.models import WechatDraftConfig

    row = _config_row(db, account)
    if row is None:
        row = WechatDraftConfig(account_id=account.id)
        db.add(row)
    row.strategy = _ensure_strategy_defaults(strategy or {})
    row.default_author = (default_author or "")[:64]
    row.default_digest = (default_digest or "")[:255]
    db.commit()
    db.refresh(row)
    return get_draft_config(db, account)


def _strategy_for(db: Session, account: WechatAccount) -> dict[str, Any]:
    row = _config_row(db, account)
    base = dict(row.strategy) if row is not None and isinstance(row.strategy, dict) else {}
    return _ensure_strategy_defaults(base)


def _get_default_text_model(db: Session, user: User):
    from backend.app.core.security import decrypt_text
    from backend.app.models import ModelConfig

    config = db.scalar(
        select(ModelConfig).where(
            ModelConfig.user_id == user.id,
            ModelConfig.model_type == "text",
            ModelConfig.is_default.is_(True),
        )
    )
    if config is None or not config.base_url or not config.model_name or not config.encrypted_api_key:
        return None, ""
    return config, decrypt_text(config.encrypted_api_key)


def _ai_chat_raw(
    config: Any,
    api_key: str,
    content: Any,
    *,
    max_tokens: int = 800,
    temperature: float = 0.5,
    timeout: int = 45,
) -> str:
    import requests as _requests

    from backend.app.core.net import build_openai_headers

    response = _requests.post(
        f"{str(config.base_url).rstrip('/')}/chat/completions",
        headers=build_openai_headers(config.base_url, api_key),
        json={
            "model": config.model_name,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        },
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    return str(payload["choices"][0]["message"]["content"] or "").strip()


_AI_IMAGE_DATA_CACHE: dict[str, str] = {}


def _ai_image_data_url(url: str) -> str:
    """下载图片并压缩成 base64 data URL，避免模型拉取远程图片超时。"""
    clean = str(url or "").strip()
    if not clean:
        return ""
    cached = _AI_IMAGE_DATA_CACHE.get(clean)
    if cached:
        return cached
    try:
        import base64
        from io import BytesIO

        import httpx as _httpx
        from PIL import Image

        response = _httpx.get(clean, timeout=12, follow_redirects=True)
        response.raise_for_status()
        raw = response.content or b""
        if not raw or len(raw) > 15 * 1024 * 1024:
            return ""
        image = Image.open(BytesIO(raw)).convert("RGB")
        image.thumbnail((512, 512))
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=72, optimize=True)
        data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        if len(_AI_IMAGE_DATA_CACHE) >= 80:
            _AI_IMAGE_DATA_CACHE.clear()
        _AI_IMAGE_DATA_CACHE[clean] = data_url
        return data_url
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat ai image encode failed {}: {}", clean[:80], exc)
        return ""


def _ai_chat_with_images(config: Any, api_key: str, prompt: str, image_urls: list[str], **kwargs) -> str:
    urls = [str(u or "").strip() for u in (image_urls or []) if str(u or "").strip()][:2]
    image_parts: list[dict[str, Any]] = []
    for url in urls:
        data_url = _ai_image_data_url(url)
        if data_url:
            image_parts.append({"type": "image_url", "image_url": {"url": data_url}})
    if image_parts:
        attempts: list[list[dict[str, Any]]] = [[{"type": "text", "text": prompt}] + image_parts]
        if len(image_parts) > 1:
            attempts.append([{"type": "text", "text": prompt}, image_parts[0]])
        for content in attempts:
            try:
                return _ai_chat_raw(config, api_key, content, **kwargs)
            except Exception as exc:  # noqa: BLE001
                logger.warning("wechat ai vision call failed images={}: {}", len(content) - 1, exc)
    return _ai_chat_raw(config, api_key, prompt, **kwargs)


def _parse_ai_json_object(raw: str) -> dict[str, Any]:
    text = str(raw or "").strip()
    if not text:
        return {}
    text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    candidates = [text]
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidates.append(text[start : end + 1])
    for item in candidates:
        try:
            data = json.loads(item)
            if isinstance(data, dict):
                return data
        except Exception:  # noqa: BLE001
            continue
    return {}


def _clean_ai_list(value: Any, *, limit: int, max_len: int, strip_hash: bool = False) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for raw in value:
        text = re.sub(r"\s+", " ", str(raw or "")).strip()
        text = text.strip('"\'“”‘’「」『』')
        if strip_hash:
            text = text.lstrip("#").strip()
        if not text:
            continue
        text = text[:max_len]
        if text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _sample_image_urls_for_account(db: Session, account: WechatAccount, limit: int = 3) -> list[str]:
    from backend.app.services.wechat.sources import list_stb_images

    urls: list[str] = []
    bindings = db.scalars(
        select(WechatAlbumBinding)
        .where(WechatAlbumBinding.account_id == account.id, WechatAlbumBinding.enabled.is_(True))
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    ).all()
    for binding in bindings:
        try:
            data = list_stb_images(album_id=binding.album_id, page=1, page_size=8, media_type="image")
        except Exception as exc:  # noqa: BLE001
            logger.warning("wechat ai suggestion list_stb_images failed album={}: {}", binding.album_id, exc)
            continue
        for item in data.get("items") or []:
            url = str(item.get("url") or "").strip()
            if url and url not in urls:
                urls.append(url)
            if len(urls) >= limit:
                return urls
    return urls


def generate_ai_draft_suggestions(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    title_keyword: str = "",
    tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    """调用默认文本模型生成草稿设置的点击候选项：摘要、标题关键词、搜索标签。"""
    config, api_key = _get_default_text_model(db, user)
    if config is None:
        raise WechatError(-1, "未配置默认文本模型，无法 AI 生成")
    image_urls = _sample_image_urls_for_account(db, account, 3)
    clean_tags = [str(t or "").strip().lstrip("#")[:12] for t in (tags or []) if str(t or "").strip()][:10]
    keyword = str(title_keyword or "").strip()[:16]
    prompt = (
        "你是微信公众号「男生壁纸 / 型男摄影」类账号的内容运营，账号定位：分享高清男生壁纸、型男写真、体育生与氛围感壁纸，适配手机与电脑。请参考图片（若有）和账号信息，生成可直接填入公众号草稿设置的候选项。\n"
        "只输出一个 JSON 对象，不要代码块或解释，格式："
        '{"digests":["摘要1","摘要2","摘要3"],"title_keywords":["关键词1","关键词2","关键词3","关键词4","关键词5"],"tags":["标签1","标签2","标签3","标签4","标签5","标签6","标签7","标签8"]}\n'
        "要求：\n"
        "1. digests 给 3 条公众号文章摘要，每条 40-90 字且不超过 120 字，自然克制、有吸引力，围绕每日精选男生壁纸合集与账号定位，自然包含标题关键词和搜索标签，不夸张、不低俗、不引导遐想；不要虚构看不清的具体人物、数量、风景或颜色；\n"
        "2. title_keywords 给 5 个短关键词，每个 2-8 个字，适合放在文章标题最前面，优先从「男生壁纸、型男壁纸、高清壁纸、锁屏壁纸、氛围感壁纸、体育生壁纸、肌肉壁纸、白袜男生、雄性荷尔蒙」中选；\n"
        "3. tags 给 8 个搜索标签，每个 2-10 个字，不带 # 号、不重复，优先从「男生壁纸、型男、体育生、荷尔蒙、雄性、雄性激素、白袜、肌肉、胸肌、运动、野性、帅哥、诱惑、锁屏壁纸、高清壁纸、氛围感、手机壁纸、电脑壁纸」中选；\n"
        f"账号名称：{account.name}；当前标题关键词：{keyword or '无'}；当前标签：{'、'.join(clean_tags) or '无'}。"
    )
    try:
        raw = _ai_chat_with_images(config, api_key, prompt, image_urls, max_tokens=900, temperature=0.6, timeout=45)
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"AI 生成失败：{exc}") from exc
    data = _parse_ai_json_object(raw)
    digests = _clean_ai_list(data.get("digests"), limit=3, max_len=MAX_DIGEST)
    keywords = _clean_ai_list(data.get("title_keywords") or data.get("keywords"), limit=6, max_len=16)
    ai_tags = _clean_ai_list(data.get("tags"), limit=10, max_len=12, strip_hash=True)
    if not digests and not keywords and not ai_tags:
        raise WechatError(-1, "AI 未返回有效的摘要或标签，请稍后重试")
    return {
        "digests": digests,
        "title_keywords": keywords,
        "tags": ai_tags,
        "sample_images": len(image_urls),
    }


def generate_ai_digest(
    db: Session,
    user: User,
    article: dict[str, Any],
    business_day: str,
    *,
    keyword: str = "",
    tags: Optional[list[str]] = None,
) -> str:
    """按草稿图片/标题生成一条公众号摘要；失败或无模型时返回空串。"""
    config, api_key = _get_default_text_model(db, user)
    if config is None:
        return ""
    title = str(article.get("title") or "").strip()
    raw_urls = article.get("_ai_image_urls") or article.get("image_urls") or []
    image_urls = [str(u or "").strip() for u in raw_urls if str(u or "").strip()][:2]
    prompt = (
        "你是微信公众号「男生壁纸 / 型男摄影」类账号的内容编辑，账号定位：分享高清男生壁纸、型男写真、体育生与氛围感壁纸，适配手机与电脑。请根据标题、关键词和图片写一条公众号文章摘要（digest），只输出摘要正文，不要引号、解释或换行。\n"
        "要求：40-100 字（最多 120 字），自然克制、有吸引力，结合图片里的具体场景、人物气质或风格来写（不要虚构看不清的细节），围绕每日精选男生壁纸合集，自然包含搜索关键词，不夸张、不低俗、不引导遐想，不绑定博主本人。\n"
        f"标题：{title}；标题关键词：{keyword or '无'}；标签：{'、'.join(tags or []) or '无'}；业务日：{business_day}。"
    )
    try:
        raw = _ai_chat_with_images(config, api_key, prompt, image_urls, max_tokens=260, temperature=0.55, timeout=45)
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat ai digest failed day={}: {}", business_day, exc)
        return ""
    for line in str(raw or "").splitlines():
        line = line.strip().strip('"\'“”‘’「」『』').strip()
        if line:
            return line[:MAX_DIGEST]
    return ""


def _clean_keyword_text(value: Any) -> str:
    text = re.sub(r"\s+", "", str(value or "")).lstrip("#").strip("，,、;；。.")
    return text[:16]


def _is_viral_benefit_keyword(value: str) -> bool:
    item = str(value or "").strip()
    if not item:
        return False
    if item in VIRAL_KEYWORD_BENEFITS:
        return True
    if item in VIRAL_KEYWORD_CORE:
        return False
    return any(token in item for token in ("无水印", "可直存", "不撞款", "iPhone", "iOS", "4K", "电脑壁纸"))


def _pick_viral_core_keyword(title: str, keyword: str, tags: list[str]) -> str:
    clean = _clean_keyword_text(keyword)
    if clean in VIRAL_KEYWORD_CORE:
        return clean
    if clean.endswith("壁纸") and 2 <= len(clean) <= 8:
        return clean
    text = str(title or "")
    if "体育生" in text:
        return "体育生壁纸"
    if "型男" in text:
        return "型男壁纸"
    if "锁屏" in text:
        return "锁屏壁纸"
    for tag in tags or []:
        item = _clean_keyword_text(tag)
        if item in VIRAL_KEYWORD_CORE:
            return item
    return "男生壁纸"


def _extract_viral_scene_keywords(title: str, tags: list[str]) -> list[str]:
    text = f"{title or ''} {' '.join(tags or [])}"
    out: list[str] = []
    for needle, word in VIRAL_KEYWORD_SCENE_RULES:
        if needle in text and word not in out:
            out.append(word)
    return out


def _compose_viral_keywords(
    ai_items: list[str],
    *,
    title: str = "",
    keyword: str = "",
    tags: Optional[list[str]] = None,
) -> list[str]:
    """按 1 个核心大词 + 3 个当篇具体长尾 + 2 个设备/利益词组装 6 个关键词。"""
    tag_list = [str(t or "").strip().lstrip("#")[:12] for t in (tags or []) if str(t or "").strip()][:10]
    cleaned: list[str] = []
    for raw in ai_items or []:
        value = _clean_keyword_text(raw)
        if not value or value in cleaned or "#" in value or " " in value:
            continue
        if 1 < len(value) <= 8:
            cleaned.append(value)
    core = _pick_viral_core_keyword(title, keyword, tag_list)
    used = {core}
    scenes: list[str] = []
    benefits: list[str] = []
    for item in cleaned:
        if item in used or not _is_viral_benefit_keyword(item):
            continue
        benefits.append(item)
        used.add(item)
        if len(benefits) >= 2:
            break
    for item in cleaned:
        if len(scenes) >= 3:
            break
        if item in used or item in VIRAL_KEYWORD_CORE or _is_viral_benefit_keyword(item):
            continue
        scenes.append(item)
        used.add(item)
    for word in _extract_viral_scene_keywords(title, tag_list):
        if len(scenes) >= 3:
            break
        if word not in used:
            scenes.append(word)
            used.add(word)
    for word in VIRAL_KEYWORD_SCENE_POOL:
        if len(scenes) >= 3:
            break
        if word not in used:
            scenes.append(word)
            used.add(word)
    for word in VIRAL_KEYWORD_BENEFITS:
        if len(benefits) >= 2:
            break
        if word not in used:
            benefits.append(word)
            used.add(word)
    return [core, *scenes[:3], *benefits[:2]]


def _fallback_viral_keywords(keyword: str, tags: list[str], title: str = "") -> list[str]:
    return _compose_viral_keywords([], title=title, keyword=keyword, tags=tags)


def _is_valid_viral_title(value: str) -> bool:
    title = str(value or "").strip()
    if not title or len(title) < 10 or len(title) > VIRAL_TITLE_MAX_LEN:
        return False
    if "壁纸" not in title[:12] and "锁屏" not in title[:12]:
        return False
    if "每日精选" in title or "特控荷尔蒙" in title or title.startswith("【"):
        return False
    if "{" in title or "}" in title or "#" in title:
        return False
    if any(word in title for word in VIRAL_TITLE_BANNED_WORDS):
        return False
    parts = [part.strip() for part in re.split(r"[｜|]", title) if part.strip()]
    if len(parts) < 2:
        return False
    if not any(word in title for word in VIRAL_TITLE_SCENE_WORDS):
        return False
    if not any(word in title for word in VIRAL_TITLE_BENEFIT_WORDS):
        return False
    return True


def _normalize_viral_title(value: str) -> str:
    title = str(value or "").strip().strip('"\'“”‘’「」『』')
    return re.sub(r"\s+", " ", title).replace("|", "｜")


def _build_viral_fallback_title(
    base_title: str,
    keyword: str,
    tags: Optional[list[str]],
    business_day: str,
) -> str:
    tag_list = [str(t or "").strip() for t in (tags or []) if str(t or "").strip()]
    core = _pick_viral_core_keyword(base_title, keyword, tag_list)
    mmdd = _mmdd(business_day) if business_day and len(str(business_day)) >= 10 else ""
    suffix = f"{mmdd} 高清锁屏，可直存".strip()
    return _normalize_viral_title(f"{core}｜{suffix}")


def generate_viral_title(
    db: Session,
    user: Optional[User],
    image_urls: list[str],
    business_day: str,
    *,
    base_title: str = "",
    keyword: str = "",
    tags: Optional[list[str]] = None,
) -> str:
    """v2 灰度标题：具体场景词 + 壁纸｜日期 + 情绪/利益钩子，失败时退回规则标题。"""
    tag_list = [str(t or "").strip() for t in (tags or []) if str(t or "").strip()][:10]
    fallback = _build_viral_fallback_title(base_title, keyword, tag_list, business_day)
    if user is None:
        return fallback
    try:
        config, api_key = _get_default_text_model(db, user)
        if config is None:
            return fallback
        urls = [str(u or "").strip() for u in (image_urls or []) if str(u or "").strip()][:2]
        mmdd = _mmdd(business_day) if business_day and len(str(business_day)) >= 10 else ""
        prompt = (
            "你是微信公众号「男生壁纸 / 型男摄影」类账号的标题编辑，账号定位：分享高清男生壁纸、型男写真、体育生与氛围感壁纸，适配手机与电脑。"
            "请根据图片和业务日，生成 3 条可直接用于公众号文章的标题候选，只输出一个 JSON 对象，不要代码块或解释，格式："
            '{"titles":["标题1","标题2","标题3"]}\n'
            "要求：\n"
            "1. 每条 16-32 字；标题前 10 个字内必须出现「壁纸」或「锁屏壁纸」；用「｜」分成两段：前半段放具体人物/场景/风格搜索词，后半段放日期和情绪或利益钩子。\n"
            "2. 三条分别覆盖：A 搜索型（具体人物/场景壁纸｜日期+钩子，如「球场型男壁纸｜1207 荷尔蒙拉满，高清锁屏」）；"
            "B 合集型（N张+风格+男生壁纸｜结果承诺，如「6张黑皮体育生壁纸｜高清无水印，锁屏不撞款」）；"
            "C 从众/好奇型（具体画面壁纸｜情绪钩子，如「白衬衫男生壁纸｜1223 松弛感拉满，可直存」）。\n"
            "3. 必须先看图片里真实可见的特征来写具体场景词（如 体育生、球场、白衬衫、白袜、看海、泳池、窗边逆光、黑皮、肌肉、胸肌、极简黑、运动、少年感、松弛感、雄性激素、野性、帅哥），不要虚构看不清的细节；每条至少一个具体场景词和一个情绪/利益词（高清、锁屏、可直存、无水印、不撞款、耐看、诱惑、氛围感等）。\n"
            "4. 禁止用「【特控荷尔蒙壁纸】」「每日精选」开头或作为前缀；禁止「最佳、最强、最好、最帅、第一、唯一、100%、顶级、极品、神器、必看、震惊」等绝对化/标题党用语；不低俗、不引导遐想、不绑定博主本人。\n"
            f"5. 日期使用「{mmdd}」；不要输出模板变量或占位符。\n"
        )
        raw = _ai_chat_with_images(config, api_key, prompt, urls, max_tokens=320, temperature=0.6, timeout=45)
        data = _parse_ai_json_object(raw)
        titles = _clean_ai_list(data.get("titles") or data.get("标题"), limit=6, max_len=VIRAL_TITLE_MAX_LEN + 8)
        for item in titles:
            candidate = _normalize_viral_title(item)
            if _is_valid_viral_title(candidate):
                return candidate
        logger.warning("wechat viral title candidates invalid day=%s raw=%s", business_day, str(raw)[:200])
        return fallback
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat viral title failed day=%s: %s", business_day, exc)
        return fallback


def _fallback_keywords(keyword: str, tags: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in [keyword, *(tags or []), *DEFAULT_KEYWORDS]:
        value = re.sub(r"\s+", "", str(raw or "")).lstrip("#").strip("，,、;；")
        if not value or value in seen:
            continue
        seen.add(value)
        out.append(value[:16])
        if len(out) >= 6:
            break
    return out


def _select_keyword_image_indices(total: int, limit: int = MAX_KEYWORD_IMAGES) -> list[int]:
    if total <= 0:
        return []
    if total <= limit:
        return list(range(total))
    if limit <= 1:
        return [0]
    step = (total - 1) / float(limit - 1)
    indices = sorted({int(round(i * step)) for i in range(limit)})
    return [max(0, min(total - 1, index)) for index in indices]


def _round_robin_keywords(lists: list[list[str]]):
    max_len = max((len(items) for items in lists), default=0)
    for position in range(max_len):
        for items in lists:
            if position < len(items):
                yield items[position]


def _coerce_keyword_list(value: Any, *, limit: int = 2) -> list[str]:
    if isinstance(value, str):
        raw_items: list[Any] = re.split(r"[,，、;；\n]+", value)
    elif isinstance(value, (list, tuple)):
        raw_items = list(value)
    else:
        return []
    out: list[str] = []
    for raw in raw_items:
        item = _clean_keyword_text(raw)
        if not item or len(item) < 2 or len(item) > 8 or " " in item or "#" in item:
            continue
        if item not in out:
            out.append(item)
        if len(out) >= limit:
            break
    return out


def _normalize_image_meta(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {"title": "", "content": "", "tags": []}
    tags = value.get("tags") or []
    if isinstance(tags, str):
        tags = re.split(r"[,，、;；\s]+", tags)
    if not isinstance(tags, list):
        tags = []
    clean_tags: list[str] = []
    for raw in tags[:8]:
        item = str(raw or "").strip().lstrip("#")[:16]
        if item and item not in clean_tags:
            clean_tags.append(item)
    return {
        "title": str(value.get("title") or value.get("name") or "").strip()[:120],
        "content": str(value.get("content") or value.get("description") or "").strip()[:160],
        "tags": clean_tags,
    }


def _fallback_image_keywords_from_meta(value: Any) -> list[str]:
    info = _normalize_image_meta(value)
    text = f"{info['title']} {info['content']}"
    out: list[str] = []
    for word in _extract_viral_scene_keywords(text, info["tags"]):
        item = _clean_keyword_text(word)
        if item and item not in out:
            out.append(item)
        if len(out) >= 2:
            return out
    for tag in info["tags"]:
        item = _clean_keyword_text(tag)
        if not item or len(item) < 2 or len(item) > 8 or item in out:
            continue
        if item in VIRAL_KEYWORD_CORE or _is_viral_benefit_keyword(item):
            continue
        out.append(item)
        if len(out) >= 2:
            break
    return out


def _compose_per_image_keywords(
    per_image: list[list[str]],
    *,
    title: str = "",
    keyword: str = "",
    tags: Optional[list[str]] = None,
    viral: bool = False,
) -> list[str]:
    """把每张图各自选的 1-2 个词去重汇总成文末关键词；viral 仍保持 1+3+2 分层。"""
    tag_list = [str(t or "").strip() for t in (tags or []) if str(t or "").strip()][:10]
    lists: list[list[str]] = []
    for raw_list in per_image or []:
        cleaned: list[str] = []
        for raw in raw_list or []:
            item = _clean_keyword_text(raw)
            if not item or len(item) < 2 or len(item) > 16 or " " in item or "#" in item:
                continue
            if item not in cleaned:
                cleaned.append(item)
        if cleaned:
            lists.append(cleaned)
    if viral:
        core = _pick_viral_core_keyword(title, keyword, tag_list)
        used = {core}
        benefits: list[str] = []
        scenes: list[str] = []
        for item in _round_robin_keywords(lists):
            if len(benefits) >= 2:
                break
            if len(item) > 8 or item in used or not _is_viral_benefit_keyword(item):
                continue
            benefits.append(item)
            used.add(item)
        for item in _round_robin_keywords(lists):
            if len(scenes) >= 3:
                break
            if len(item) > 8 or item in used or item in VIRAL_KEYWORD_CORE or _is_viral_benefit_keyword(item):
                continue
            scenes.append(item)
            used.add(item)
        for word in _extract_viral_scene_keywords(title, tag_list):
            if len(scenes) >= 3:
                break
            item = _clean_keyword_text(word)
            if not item or len(item) > 8 or item in used or item in VIRAL_KEYWORD_CORE or _is_viral_benefit_keyword(item):
                continue
            scenes.append(item)
            used.add(item)
        for word in VIRAL_KEYWORD_SCENE_POOL:
            if len(scenes) >= 3:
                break
            item = _clean_keyword_text(word)
            if not item or item in used or item in VIRAL_KEYWORD_CORE or _is_viral_benefit_keyword(item):
                continue
            scenes.append(item)
            used.add(item)
        for word in VIRAL_KEYWORD_BENEFITS:
            if len(benefits) >= 2:
                break
            item = _clean_keyword_text(word)
            if not item or item in used:
                continue
            benefits.append(item)
            used.add(item)
        return [core, *scenes[:3], *benefits[:2]]
    merged: list[str] = []
    seen: set[str] = set()
    for item in _round_robin_keywords(lists):
        if item in seen:
            continue
        seen.add(item)
        merged.append(item[:16])
        if len(merged) >= 6:
            return merged
    for raw in [keyword, *tag_list, *DEFAULT_KEYWORDS]:
        item = _clean_keyword_text(raw)
        if not item or item in seen:
            continue
        seen.add(item)
        merged.append(item[:16])
        if len(merged) >= 6:
            break
    return merged[:6]


def _per_image_keywords_prompt(
    hints: list[Any],
    *,
    business_day: str,
    title: str = "",
    keyword: str = "",
    tags: Optional[list[str]] = None,
    viral: bool = False,
    include_descriptions: bool = False,
) -> str:
    if include_descriptions:
        format_line = '{"items":[{"index":1,"keywords":["关键词1","关键词2"],"desc":"描述词"},{"index":2,"keywords":["关键词3"],"desc":"描述词"}]}'
    else:
        format_line = '{"items":[{"index":1,"keywords":["关键词1","关键词2"]},{"index":2,"keywords":["关键词3"]}]}'
    lines = [
        "你是微信公众号「男生壁纸 / 型男摄影」类账号的内容编辑，账号定位：分享高清男生壁纸、型男写真、体育生与氛围感壁纸，适配手机与电脑。",
        f"请分别观察下面 {len(hints)} 张图片，为每张图片选 1-2 个关键词"
        + ("，并为每张图片写一段描述词" if include_descriptions else "")
        + "（用于文章正文/文末展示）；只输出一个 JSON 对象，不要代码块或解释，格式：",
        format_line,
        "要求：",
        "1. 每张图 1-2 个关键词，每个 2-8 个字，不带 # 号、不重复、不含标点；",
        "2. 关键词根据该图真实可见的人物/场景/风格来写，如 球场男生壁纸、白衬衫男生、看海少年、窗边逆光、黑皮体育生、泳池少年、极简黑壁纸、运动型男壁纸、少年感壁纸、松弛感氛围、雄性荷尔蒙、雄性激素、白袜、肌肉线条、胸肌、运动、野性、帅哥、诱惑；不要虚构看不清的细节；",
        "3. 在符合图片真实内容的前提下，优先选用更有读者吸引力的风格词（雄性荷尔蒙、雄性激素、白袜、肌肉、胸肌、运动、野性、帅哥、诱惑等）；避免每张图都选同一个通用大词（男生壁纸、型男壁纸、锁屏壁纸等由系统统一补核心词）；不夸张、不低俗、不露骨、不虚构。",
    ]
    req_no = 4
    if include_descriptions:
        lines.append(
            f"{req_no}. 同时为每张图写一段 90-120 字的中文描述词 desc：具体描写画面中可见的人物状态、穿搭、动作、场景、光影与整体风格，自然带出适合做手机壁纸的卖点；语句通顺，不夸张、不低俗、不引导遐想、不绑定博主本人，每张图的描述不要重复，也不要出现序号或引号。"
        )
        req_no += 1
    if viral:
        lines.append(f"{req_no}. 这是标题/关键词 v2 账号，关键词需能补充当篇具体长尾（1 个核心大词 + 3 个当篇长尾 + 2 个设备/利益词由系统汇总）。")
    clue_lines: list[str] = []
    for position, hint in enumerate(hints, start=1):
        info = _normalize_image_meta(hint)
        parts: list[str] = []
        if info["title"]:
            parts.append(f"标题：{info['title'][:40]}")
        if info["tags"]:
            parts.append(f"标签：{'、'.join(info['tags'][:5])}")
        if parts:
            clue_lines.append(f"图{position}线索：" + "；".join(parts))
    if clue_lines:
        lines.append("图片线索：" + " | ".join(clue_lines))
    lines.append(
        f"标题：{title or '无'}；标题关键词：{keyword or '无'}；标签：{'、'.join(tags or []) or '无'}；业务日：{business_day}。"
    )
    return "\n".join(lines)


def _parse_per_image_keyword_response(raw: str, expected_count: int) -> tuple[dict[int, list[str]], dict[int, str]]:
    data = _parse_ai_json_object(raw)
    parsed: dict[int, list[str]] = {}
    descriptions: dict[int, str] = {}
    if not data:
        return parsed, descriptions
    items = data.get("items") or data.get("images") or data.get("results")
    if isinstance(items, dict):
        items = [items]
    if isinstance(items, list):
        for position, entry in enumerate(items, start=1):
            if not isinstance(entry, dict):
                continue
            raw_index = entry.get("index", entry.get("i", position))
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                index = position
            if index < 1 or index > expected_count:
                index = position
            keywords = _coerce_keyword_list(
                entry.get("keywords", entry.get("关键词", entry.get("words"))), limit=2
            )
            if keywords:
                parsed[index] = keywords
            raw_desc = entry.get("desc", entry.get("description", entry.get("描述", entry.get("描述词"))))
            if isinstance(raw_desc, (list, tuple)):
                raw_desc = "".join(str(item) for item in raw_desc)
            desc = re.sub(r"\s+", " ", str(raw_desc or "")).strip().strip('"\'“”‘’「」『』')
            if len(desc) >= 20:
                descriptions[index] = desc[:200]
    if not parsed:
        legacy = _coerce_keyword_list(data.get("keywords", data.get("关键词")), limit=2)
        if legacy and expected_count == 1:
            parsed[1] = legacy
    if not descriptions:
        legacy_desc = data.get("desc", data.get("description", data.get("描述")))
        if isinstance(legacy_desc, (list, tuple)):
            legacy_desc = "".join(str(item) for item in legacy_desc)
        desc_text = re.sub(r"\s+", " ", str(legacy_desc or "")).strip()
        if desc_text and expected_count == 1 and len(desc_text) >= 20:
            descriptions[1] = desc_text[:200]
    return parsed, descriptions


def _generate_per_image_keywords(
    article: dict[str, Any],
    image_urls: list[str],
    *,
    config: Any,
    api_key: str,
    business_day: str,
    keyword: str = "",
    tags: Optional[list[str]] = None,
    viral: bool = False,
    include_descriptions: bool = False,
) -> list[str]:
    title = str(article.get("title") or "").strip()
    tag_list = [str(t or "").strip() for t in (tags or []) if str(t or "").strip()][:10]
    selected_indices = _select_keyword_image_indices(len(image_urls))
    if not selected_indices:
        return _compose_viral_keywords([], title=title, keyword=keyword, tags=tag_list) if viral else _fallback_keywords(keyword, tag_list)
    raw_meta = article.get("_image_meta") or []
    meta_list = raw_meta if isinstance(raw_meta, list) else []
    def meta_for(index: int) -> Any:
        return meta_list[index] if index < len(meta_list) else {}
    fallback_per_image = [_fallback_image_keywords_from_meta(meta_for(index)) for index in selected_indices]
    per_image: list[list[str]] = [[] for _ in selected_indices]
    descriptions_by_url: dict[str, str] = {}
    if config is None:
        per_image = [list(items) for items in fallback_per_image]
    else:
        groups: list[tuple[int, list[int]]] = [
            (start, selected_indices[start : start + 2]) for start in range(0, len(selected_indices), 2)
        ]

        def run_group(group: tuple[int, list[int]]) -> tuple[int, list[int], str]:
            start, chunk = group
            hints = [meta_for(index) for index in chunk]
            prompt = _per_image_keywords_prompt(
                hints,
                business_day=business_day,
                title=title,
                keyword=keyword,
                tags=tag_list,
                viral=viral,
                include_descriptions=include_descriptions,
            )
            urls = [image_urls[index] for index in chunk]
            try:
                raw = _ai_chat_with_images(
                    config,
                    api_key,
                    prompt,
                    urls,
                    max_tokens=700 if include_descriptions else 220,
                    temperature=0.45,
                    timeout=45,
                )
                return start, chunk, raw
            except Exception as exc:  # noqa: BLE001
                logger.warning("wechat per-image keywords failed images={}: {}", len(urls), exc)
                return start, chunk, ""

        if len(groups) > 1:
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=min(3, len(groups))) as pool:
                group_results = list(pool.map(run_group, groups))
        else:
            group_results = [run_group(group) for group in groups]
        for start, chunk, raw in group_results:
            parsed, descs = _parse_per_image_keyword_response(raw, len(chunk))
            for offset, image_index in enumerate(chunk):
                keywords = parsed.get(offset + 1) or []
                per_image[start + offset] = keywords
                if include_descriptions:
                    desc = descs.get(offset + 1) or ""
                    if desc:
                        descriptions_by_url[image_urls[image_index]] = desc
        for position, keywords in enumerate(per_image):
            if not keywords:
                per_image[position] = fallback_per_image[position]
    if include_descriptions and descriptions_by_url:
        existing = article.get("_image_descriptions")
        merged = dict(existing) if isinstance(existing, dict) else {}
        merged.update(descriptions_by_url)
        display_urls = article.get("image_urls") or []
        if isinstance(display_urls, list):
            for ai_index, ai_url in enumerate(image_urls):
                desc = descriptions_by_url.get(ai_url)
                if not desc:
                    continue
                if ai_index < len(display_urls):
                    display_url = str(display_urls[ai_index] or "").strip()
                    if display_url:
                        merged[display_url] = desc
        article["_image_descriptions"] = merged
    return _compose_per_image_keywords(per_image, title=title, keyword=keyword, tags=tag_list, viral=viral)


def generate_ai_keywords(
    db: Session,
    user: User,
    article: dict[str, Any],
    business_day: str,
    *,
    keyword: str = "",
    tags: Optional[list[str]] = None,
    viral: bool = False,
    include_descriptions: bool = False,
) -> list[str]:
    """按当篇标题/摘要/图片生成 5-6 个文末关键词；viral=True 时按 1+3+2 分层。"""
    tag_list = [str(t or "").strip() for t in (tags or []) if str(t or "").strip()][:10]
    title = str(article.get("title") or "").strip()
    if viral:
        fallback = _compose_viral_keywords([], title=title, keyword=keyword, tags=tag_list)
    else:
        fallback = _fallback_keywords(keyword, tag_list)
    config, api_key = _get_default_text_model(db, user)
    raw_urls = article.get("_ai_image_urls") or article.get("image_urls") or []
    all_image_urls = [str(u or "").strip() for u in raw_urls if str(u or "").strip()]
    if len(all_image_urls) >= 2:
        return _generate_per_image_keywords(
            article,
            all_image_urls,
            config=config,
            api_key=api_key,
            business_day=business_day,
            keyword=keyword,
            tags=tag_list,
            viral=viral,
            include_descriptions=include_descriptions,
        )
    if config is None:
        return fallback
    digest = str(article.get("digest") or "").strip()
    body_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(article.get("content_html") or ""))).strip()[:260]
    image_urls = all_image_urls[:2]
    if viral:
        prompt = (
            "你是微信公众号「男生壁纸 / 型男摄影」类账号的内容编辑，账号定位：分享高清男生壁纸、型男写真、体育生与氛围感壁纸，适配手机与电脑。"
            "请根据标题、摘要和图片，生成 6 个用于文章文末「关键词」区域的搜索关键词，按 1+3+2 分层；只输出一个 JSON 对象，不要代码块或解释，格式："
            '{"keywords":["关键词1","关键词2","关键词3","关键词4","关键词5","关键词6"]}\n'
            "要求：\n"
            "1. 1 个核心大词：从「男生壁纸、型男壁纸、体育生壁纸、锁屏壁纸」中选 1 个；\n"
            "2. 3 个当篇具体长尾：根据图片和标题里真实可见的特征写，如 球场男生壁纸、白衬衫男生、看海少年、窗边逆光、黑皮体育生、泳池少年、极简黑壁纸、运动型男壁纸、少年感壁纸、松弛感氛围、雄性荷尔蒙、白袜、肌肉线条、胸肌、野性、帅哥、诱惑；不能与核心大词重复；\n"
            "3. 2 个设备或利益词：从「iOS锁屏壁纸、iPhone壁纸、4K高清壁纸、高清无水印、可直存壁纸、不撞款壁纸、手机锁屏壁纸」中选；\n"
            "4. 每个 2-8 个字，不带 # 号、不重复、不含标点；禁止 6 个都是通用大词；不夸张、不低俗、不露骨。\n"
            f"标题：{title or '无'}；摘要：{digest or '无'}；标题关键词：{keyword or '无'}；标签：{'、'.join(tag_list) or '无'}；业务日：{business_day}。"
        )
    else:
        prompt = (
            "你是微信公众号「男生壁纸 / 型男摄影」类账号的内容编辑，账号定位：分享高清男生壁纸、型男写真、体育生与氛围感壁纸，适配手机与电脑。"
            "请根据标题、摘要和图片，生成 5-6 个用于文章文末「关键词」区域的搜索关键词，只输出一个 JSON 对象，不要代码块或解释，格式："
            '{"keywords":["关键词1","关键词2","关键词3","关键词4","关键词5","关键词6"]}\n'
            "要求：5-6 个，每个 2-8 个字，不带 # 号、不重复、不含标点；围绕图片风格、人物气质和账号定位，优先使用"
            "「男生壁纸、型男壁纸、高清壁纸、锁屏壁纸、氛围感壁纸、体育生壁纸、肌肉壁纸、白袜男生、雄性荷尔蒙」等搜索词，"
            "并在符合图片内容时优先选用 白袜、肌肉、胸肌、运动、野性、帅哥、诱惑 等更有吸引力的风格词；不夸张、不低俗、不露骨。\n"
            f"标题：{title or '无'}；摘要：{digest or '无'}；标题关键词：{keyword or '无'}；标签：{'、'.join(tag_list) or '无'}；业务日：{business_day}。"
        )
    if body_text:
        prompt += f"；正文摘录：{body_text}"
    try:
        raw = _ai_chat_with_images(config, api_key, prompt, image_urls, max_tokens=260 if viral else 240, temperature=0.5, timeout=45)
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat ai keywords failed day={}: {}", business_day, exc)
        return fallback
    data = _parse_ai_json_object(raw)
    items = _clean_ai_list(data.get("keywords") or data.get("关键词"), limit=6, max_len=16, strip_hash=True)
    items = [item for item in items if 1 < len(item) <= 16 and " " not in item]
    if viral:
        return _compose_viral_keywords(items, title=title, keyword=keyword, tags=tag_list)
    if len(items) >= 5:
        return items[:6]
    merged: list[str] = []
    for item in items + fallback:
        if item and item not in merged:
            merged.append(item)
        if len(merged) >= 6:
            break
    return merged[:6]


def _normalize_title_for_match(value: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(value or "").lower(), flags=re.UNICODE)


def _title_date_token(value: str) -> str:
    match = re.search(r"(?<!\d)(\d{4})(?!\d)", str(value or ""))
    return match.group(1) if match else ""


def _valid_article_url(url: str) -> bool:
    text = str(url or "").strip()
    return text.startswith(("http://", "https://")) and "mp.weixin.qq.com" in text


def _wechat_published_latest(db: Session, account: WechatAccount) -> Optional[dict[str, str]]:
    """读取公众号最近一篇已发布文章（需要账号开通发布能力接口）。"""
    try:
        payload = WechatClient(db, account).post(
            "/cgi-bin/freepublish/batchget",
            {"offset": 0, "count": 1, "no_content": 1},
            timeout=12,
        )
    except WechatError as exc:
        logger.info(
            "wechat previous article api unavailable account={} code={}",
            account.id,
            getattr(exc, "code", None),
        )
        return None
    except Exception as exc:  # noqa: BLE001
        logger.info("wechat previous article api failed account={}: {}", account.id, exc)
        return None
    for item in payload.get("item") or []:
        content = item.get("content") if isinstance(item, dict) else None
        news_list = content.get("news_item") if isinstance(content, dict) else None
        for news in news_list or []:
            if not isinstance(news, dict):
                continue
            url = str(news.get("url") or "").strip()
            if not _valid_article_url(url):
                continue
            if url.startswith("http://"):
                url = "https://" + url[len("http://"):]
            title = str(news.get("title") or "").strip()[:80] or "上一篇文章"
            return {"url": url, "title": title, "source": "freepublish"}
    return None


def _local_previous_article(db: Session, account: WechatAccount) -> Optional[dict[str, str]]:
    """读取本系统内该公众号最近一次发布记录里的文章链接。"""
    row = db.execute(
        select(WechatPublishRecord.article_url, WechatDraftArticle.title)
        .join(WechatDraft, WechatDraft.id == WechatPublishRecord.draft_id)
        .join(WechatDraftArticle, WechatDraftArticle.draft_id == WechatDraft.id)
        .where(
            WechatPublishRecord.account_id == account.id,
            WechatPublishRecord.article_url != "",
            WechatDraft.deleted_at.is_(None),
        )
        .order_by(WechatPublishRecord.id.desc(), WechatDraftArticle.sort_order.asc())
        .limit(1)
    ).first()
    if row and _valid_article_url(row[0]):
        return {"url": str(row[0]), "title": str(row[1] or "上一篇文章")[:80], "source": "publish_record"}
    draft = db.scalar(
        select(WechatDraft)
        .where(
            WechatDraft.account_id == account.id,
            WechatDraft.published_url != "",
            WechatDraft.deleted_at.is_(None),
        )
        .order_by(WechatDraft.published_at.desc(), WechatDraft.id.desc())
        .limit(1)
    )
    if draft is not None and _valid_article_url(draft.published_url):
        art = db.scalar(
            select(WechatDraftArticle)
            .where(WechatDraftArticle.draft_id == draft.id)
            .order_by(WechatDraftArticle.sort_order.asc())
            .limit(1)
        )
        title = str((art.title if art else draft.title) or "上一篇文章")[:80]
        return {"url": str(draft.published_url), "title": title, "source": "draft_published"}
    return None


def _message_previous_article(db: Session, account: WechatAccount) -> Optional[dict[str, str]]:
    """无发布接口权限时的兜底：匹配公众号收到的同日期文章链接消息（支持当天多篇草稿）。"""
    from datetime import timedelta
    from difflib import SequenceMatcher

    from backend.app.models import WechatMessage

    cutoff = shanghai_now() - timedelta(days=4)
    recent_drafts = db.execute(
        select(WechatDraft.id, WechatDraft.created_at)
        .join(WechatDraftArticle, WechatDraftArticle.draft_id == WechatDraft.id)
        .where(
            WechatDraft.account_id == account.id,
            WechatDraft.deleted_at.is_(None),
            WechatDraft.status.in_(("local", "submitted", "published")),
            WechatDraft.created_at >= cutoff,
        )
        .group_by(WechatDraft.id, WechatDraft.created_at)
        .order_by(WechatDraft.id.desc())
        .limit(8)
    ).all()
    if not recent_drafts:
        return None
    titles_by_draft: dict[int, list[str]] = {}
    for draft_id, _created in recent_drafts:
        titles = [
            str(t or "").strip()
            for t in db.scalars(
                select(WechatDraftArticle.title).where(WechatDraftArticle.draft_id == draft_id)
            ).all()
            if str(t or "").strip()
        ]
        if titles:
            titles_by_draft[int(draft_id)] = titles
    if not titles_by_draft:
        return None
    messages = db.scalars(
        select(WechatMessage)
        .where(WechatMessage.account_id == account.id, WechatMessage.msg_type == "link")
        .order_by(WechatMessage.id.desc())
        .limit(120)
    ).all()
    best: Optional[tuple[int, float, dict[str, str]]] = None
    for msg in messages:
        raw = msg.raw_json if isinstance(msg.raw_json, dict) else {}
        title = str(raw.get("Title") or raw.get("title") or "").strip()
        url = str(raw.get("Url") or raw.get("url") or "").strip()
        if not title or not _valid_article_url(url):
            continue
        norm_msg = _normalize_title_for_match(title)
        if not norm_msg:
            continue
        token_msg = _title_date_token(title)
        msg_created_at = getattr(msg, "created_at", None)
        for draft_id, draft_created_at in recent_drafts:
            article_titles = titles_by_draft.get(int(draft_id))
            if not article_titles:
                continue
            if msg_created_at and draft_created_at and msg_created_at < draft_created_at:
                continue
            score = 0.0
            for art_title in article_titles:
                norm_art = _normalize_title_for_match(art_title)
                if not norm_art:
                    continue
                token_art = _title_date_token(art_title)
                if token_msg and token_art and token_msg != token_art:
                    continue
                ratio = SequenceMatcher(None, norm_art, norm_msg).ratio()
                if norm_art in norm_msg or norm_msg in norm_art:
                    ratio = max(ratio, 0.92)
                if ratio > score:
                    score = ratio
            if score < 0.55:
                continue
            candidate = (int(draft_id), score)
            if best is None or candidate[0] > best[0] or (candidate[0] == best[0] and score > best[1]):
                if url.startswith("http://"):
                    url = "https://" + url[len("http://"):]
                best = (int(draft_id), score, {"url": url, "title": title[:80], "source": "link_message"})
    return best[2] if best else None


def find_previous_published_article(db: Session, account: WechatAccount) -> Optional[dict[str, str]]:
    """查找同一公众号的上一篇文章：微信已发布接口 → 本系统发布记录 → 公众号链接消息。"""
    return (
        _wechat_published_latest(db, account)
        or _local_previous_article(db, account)
        or _message_previous_article(db, account)
    )


def _strategy_has_cta(strategy: dict[str, Any]) -> bool:
    """判断已选版权文案中是否已包含点赞/在看/转发等互动引导，避免重复追加。"""
    if not strategy.get("copyright_enabled", True):
        return False
    raw_texts = strategy.get("copyright_texts")
    if not isinstance(raw_texts, list) or not raw_texts:
        return False
    texts = _normalize_copyright_texts(raw_texts)
    enabled_ids = strategy.get("copyright_ids")
    id_filter: Optional[set[int]] = None
    if isinstance(enabled_ids, list):
        try:
            id_filter = {int(x) for x in enabled_ids}
        except (TypeError, ValueError):
            id_filter = set()
    markers = ("在看", "转发", "点赞", "星标", "三连")
    for item in texts:
        if not isinstance(item, dict):
            continue
        try:
            item_id = int(item.get("id") or 0)
        except (TypeError, ValueError):
            item_id = 0
        if id_filter is not None:
            if item_id not in id_filter:
                continue
        elif not item.get("enabled", True):
            continue
        text = str(item.get("text") or "")
        if any(marker in text for marker in markers):
            return True
    return False


def attach_generated_extras_to_articles(
    db: Session,
    account: WechatAccount,
    user: Optional[User],
    articles: list[dict[str, Any]],
    business_day: str,
    *,
    strategy: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """为生成的草稿追加互动引导和上一篇链接，并预备关键词（二维码之后由 attach_keywords_to_articles 插入）。"""
    if not articles:
        return articles
    strat = _ensure_strategy_defaults(strategy) if isinstance(strategy, dict) else _strategy_for(db, account)
    viral = strat.get("headline_v2_enabled") is True
    captions_enabled = strat.get("image_caption_enabled") is True
    keyword = str(strat.get("title_keyword") or "").strip()[:16]
    tags = [str(t or "").strip() for t in (strat.get("tags") or []) if str(t or "").strip()][:10]
    explicit_cta = str(strat.get("footer_cta") or "").strip()
    cta_text = explicit_cta or ("" if _strategy_has_cta(strat) else DEFAULT_FOOTER_CTA_TEXT)
    previous = find_previous_published_article(db, account)
    ai_user = user if user is not None else db.get(User, account.user_id)
    ts = int(shanghai_now().timestamp())
    cta_html = (
        '<p style="margin:14px 0 0;font-size:15px;line-height:1.8;text-align:center;color:#3c4043;">'
        f"{escape(cta_text)}</p>"
        if cta_text
        else ""
    )
    for index, art in enumerate(articles):
        if viral:
            raw_urls = art.get("_ai_image_urls") or art.get("image_urls") or []
            art["title"] = generate_viral_title(
                db,
                ai_user,
                [str(u or "") for u in raw_urls],
                business_day,
                base_title=str(art.get("title") or ""),
                keyword=keyword,
                tags=tags,
            )
            art["_viral_title_applied"] = True
        if ai_user is not None:
            if viral:
                keywords = generate_ai_keywords(
                    db,
                    ai_user,
                    art,
                    business_day,
                    keyword=keyword,
                    tags=tags,
                    viral=True,
                    include_descriptions=captions_enabled,
                )
            else:
                keywords = generate_ai_keywords(
                    db,
                    ai_user,
                    art,
                    business_day,
                    keyword=keyword,
                    tags=tags,
                    include_descriptions=captions_enabled,
                )
        else:
            keywords = (
                _compose_viral_keywords([], title=str(art.get("title") or ""), keyword=keyword, tags=tags)
                if viral
                else _fallback_keywords(keyword, tags)
            )
        art["_generated_keywords"] = keywords
        art.pop("_image_meta", None)
        if cta_html:
            art["content_html"] = (str(art.get("content_html") or "") + cta_html).strip()
            blocks = art.get("blocks")
            if isinstance(blocks, list):
                blocks.append(
                    {
                        "id": f"block_cta_{ts}_{index}_{len(blocks)}",
                        "type": "raw_html",
                        "html": cta_html,
                    }
                )
        if previous and str(previous.get("url") or "").strip():
            prev_url = str(previous.get("url") or "").strip()
            prev_title = str(previous.get("title") or "上一篇文章").strip()[:80] or "上一篇文章"
            link_html = (
                '<p style="margin:10px 0 0;font-size:14px;line-height:1.8;text-align:center;">'
                '<span style="color:#8a8f99;">上一篇：</span>'
                f'<a href="{escape(prev_url, quote=True)}" style="color:#576b95;text-decoration:none;">'
                f"{escape(prev_title)}</a></p>"
            )
            art["content_html"] = (str(art.get("content_html") or "") + link_html).strip()
            blocks = art.get("blocks")
            if isinstance(blocks, list):
                blocks.append(
                    {
                        "id": f"block_prev_{ts}_{index}_{len(blocks)}",
                        "type": "raw_html",
                        "html": link_html,
                    }
                )
    return articles


_CAPTION_FALLBACK_TEMPLATES = (
    "画面以{scene}为主体，构图干净利落，柔和光影与低饱和色调自然呼应，人物气质松弛又耐看；整体不挑屏幕尺寸，适合设为每日换新的手机锁屏壁纸，每天换一张也不容易看腻，喜欢的话可以直接保存使用。",
    "这一张聚焦{scene}的瞬间，背景层次清爽、主体线条自然，冷暖色调搭配克制，放在手机桌面或锁屏里都很协调；日常换壁纸不容易看腻，整体风格干净耐看，用来做日常锁屏或桌面背景都很合适。",
    "镜头记录下{scene}的画面，人物神态与周围环境自然融合，光线柔和、细节耐看，既保留少年感又不显张扬；适配常见手机屏幕比例，作为锁屏壁纸能突出时间区域，喜欢这种氛围感壁纸的读者可以收藏后慢慢挑选使用。",
)


def _image_caption_html(desc: str) -> str:
    text_value = re.sub(r"\s+", " ", str(desc or "")).strip()
    if not text_value:
        return ""
    return (
        '<section style="margin:6px 0 14px;padding:0 6px;overflow-x:auto;white-space:nowrap;'
        '-webkit-overflow-scrolling:touch;line-height:1.7;">'
        '<span style="display:inline-block;font-size:12px;color:#9aa0a6;letter-spacing:0.2px;">'
        f"{escape(text_value)}</span></section>"
    )


def _fallback_image_description(
    article: dict[str, Any],
    index: int,
    keyword: str = "",
    tags: Optional[list[str]] = None,
) -> str:
    title = str(article.get("title") or "").strip()
    tag_list = [str(t or "").strip() for t in (tags or []) if str(t or "").strip()][:10]
    scenes = _extract_viral_scene_keywords(title, tag_list)
    scene = scenes[index % len(scenes)] if scenes else (str(keyword or "").strip() or "少年感画面")
    template = _CAPTION_FALLBACK_TEMPLATES[index % len(_CAPTION_FALLBACK_TEMPLATES)]
    return template.format(scene=scene)


def _insert_image_caption_html(content_html: str, url: str, caption_html: str) -> str:
    if not content_html or not url or not caption_html:
        return content_html
    escaped_url = escape(str(url), quote=True)
    spread = _spread_image_html(url)
    if spread and spread in content_html:
        return content_html.replace(spread, spread + caption_html, 1)
    pattern_p = re.compile(
        r'<p[^>]*>\s*<img[^>]+src="' + re.escape(escaped_url) + r'"[^>]*/?>\s*</p>'
    )
    match = pattern_p.search(content_html)
    if match:
        return content_html[: match.end()] + caption_html + content_html[match.end():]
    pattern_td = re.compile(
        r'(<td[^>]*>\s*<img[^>]+src="' + re.escape(escaped_url) + r'"[^>]*/?>\s*)(</td>)'
    )
    match = pattern_td.search(content_html)
    if match:
        return content_html[: match.start(2)] + caption_html + content_html[match.start(2):]
    sliding_img = (
        f'<img src="{escaped_url}" style="display:inline-block;width:72%;margin-right:8px;vertical-align:top;" />'
    )
    if sliding_img in content_html:
        replacement = (
            '<section style="display:inline-block;width:72%;margin-right:8px;vertical-align:top;">'
            f'<img src="{escaped_url}" style="width:100%;display:block;" />'
            f'{caption_html}</section>'
        )
        return content_html.replace(sliding_img, replacement, 1)
    return content_html


def attach_image_captions_to_articles(
    articles: list[dict[str, Any]],
    strategy: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """开启「每图描述词」时，在每张正文图片下方插入灰色小字描述词（单行可左右滑动）。"""
    strat = strategy or {}
    if strat.get("image_caption_enabled") is not True:
        for art in articles:
            art.pop("_image_descriptions", None)
        return articles
    keyword = str(strat.get("title_keyword") or "").strip()[:16]
    tags = [str(t or "").strip() for t in (strat.get("tags") or []) if str(t or "").strip()][:10]
    ts = int(shanghai_now().timestamp())
    for index, art in enumerate(articles):
        raw_descs = art.pop("_image_descriptions", None) or {}
        descs = raw_descs if isinstance(raw_descs, dict) else {}
        blocks = art.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            continue
        content_html = str(art.get("content_html") or "")
        caption_index = 0
        for block in blocks:
            if not isinstance(block, dict):
                continue
            btype = str(block.get("type") or "")
            block_id = str(block.get("id") or "")
            if block_id.startswith("block_qr") or block_id.startswith("block_copyright"):
                continue
            images = [
                img
                for img in (block.get("images") or [])
                if isinstance(img, dict) and str(img.get("url") or "").strip()
            ]
            if not images:
                continue
            if btype in {"image", "big_multi", "newspic", "single"}:
                targets = images[:1]
            elif btype in {"grid", "concatenated", "sliding"}:
                targets = images
            else:
                continue
            for image in targets:
                url = str(image.get("url") or "").strip()
                existing = str(image.get("caption") or "").strip()
                if existing and (existing in {"版权说明"} or existing.startswith("扫码") or existing.startswith("侵权删除")):
                    continue
                desc = existing or str(descs.get(url) or "").strip()
                if not desc:
                    desc = _fallback_image_description(art, caption_index, keyword=keyword, tags=tags)
                desc = re.sub(r"\s+", " ", desc).strip()[:200]
                if not desc:
                    continue
                cap_html = _image_caption_html(desc)
                if not cap_html:
                    continue
                image["caption"] = desc
                if not (existing and cap_html in content_html):
                    content_html = _insert_image_caption_html(content_html, url, cap_html)
                caption_index += 1
        art["content_html"] = content_html
    return articles


def attach_keywords_to_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """在二维码之后、版权说明之前插入低视觉重量的关键词一行（无底色、浅灰小字）。"""
    ts = int(shanghai_now().timestamp())
    for index, art in enumerate(articles):
        art.pop("_image_meta", None)
        keywords = art.pop("_generated_keywords", None) or []
        kw_text = " · ".join(str(item).strip() for item in keywords if str(item or "").strip())
        if not kw_text:
            continue
        kw_html = (
            '<p style="margin:10px 0 0;font-size:12px;line-height:1.7;color:#9aa0a6;text-align:center;">'
            f'<span style="color:#b0b5ba;">关键词：</span>{escape(kw_text)}</p>'
        )
        art["content_html"] = (str(art.get("content_html") or "") + kw_html).strip()
        blocks = art.get("blocks")
        if isinstance(blocks, list):
            blocks.append(
                {
                    "id": f"block_keywords_{ts}_{index}_{len(blocks)}",
                    "type": "raw_html",
                    "html": kw_html,
                }
            )
    return articles


def apply_draft_defaults(
    db: Session,
    account: WechatAccount,
    articles: list[dict[str, Any]],
    business_day: str,
    *,
    user: Optional[User] = None,
) -> list[dict[str, Any]]:
    """应用默认作者、默认摘要、标题关键词与标签；摘要为空时优先自动 AI 生成。"""
    row = _config_row(db, account)
    if row is None:
        return articles
    author = str(row.default_author or "").strip()[:16]
    digest_template = str(row.default_digest or "").strip()
    strategy = _ensure_strategy_defaults(dict(row.strategy) if isinstance(row.strategy, dict) else {})
    keyword = str(strategy.get("title_keyword") or "").strip()[:16]
    tags = [str(t) for t in (strategy.get("tags") or []) if str(t).strip()][:10]
    ai_enabled = strategy.get("ai_digest_enabled", True) is not False
    ai_user = user if user is not None else db.get(User, account.user_id)
    for art in articles:
        title = str(art.get("title") or "").strip()
        viral_title_applied = bool(art.pop("_viral_title_applied", False))
        if keyword and keyword not in title and not viral_title_applied:
            art["title"] = (f"{keyword}｜{title}" if title else keyword)[:MAX_TITLE]
        if author:
            art["author"] = author
        if not str(art.get("digest") or "").strip():
            digest = ""
            if ai_enabled and ai_user is not None:
                digest = generate_ai_digest(db, ai_user, art, business_day, keyword=keyword, tags=tags)
            if not digest and not ai_enabled and digest_template:
                digest = render_title_template(digest_template, business_day=business_day)
                digest = digest.replace("{title}", str(art.get("title") or ""))
                digest = digest.replace("{tags}", " ".join(tags))
                digest = digest.strip()
            if digest:
                art["digest"] = digest[:MAX_DIGEST]
        art.pop("_ai_image_urls", None)
    return articles


_COPYRIGHT_IMAGE_WIDTH = 640
_COPYRIGHT_IMAGE_FONT_SIZE = 22
_COPYRIGHT_IMAGE_LINE_HEIGHT = 30
_COPYRIGHT_IMAGE_PADDING_X = 18
_COPYRIGHT_IMAGE_PADDING_Y = 6


def _copyright_cache_key(text: str) -> str:
    digest = hashlib.sha256(f"copyright-image-v3|{text}".encode("utf-8")).hexdigest()[:32]
    return f"copyright-image:{digest}"


def render_copyright_image(text: str) -> bytes:
    """把文末版权说明渲染为居中灰字白底 PNG，供草稿正文以图片形式展示。"""
    from io import BytesIO

    from PIL import Image, ImageDraw

    from backend.app.services.image_util import _font, _wrap_text

    raw = str(text or "").strip()
    if not raw:
        raise ValueError("empty copyright text")
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = _font(_COPYRIGHT_IMAGE_FONT_SIZE)
    max_text_width = _COPYRIGHT_IMAGE_WIDTH - _COPYRIGHT_IMAGE_PADDING_X * 2
    lines: list[str] = []
    for paragraph in [part.strip() for part in raw.splitlines() if part.strip()] or [raw]:
        lines.extend(_wrap_text(probe, paragraph, font, max_text_width))
    if not lines:
        raise ValueError("empty copyright text")
    # 避免句号/逗号等标点单独占一行，减少图片空白高度
    merged_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if merged_lines and stripped and all(ch in "。，,.！？；;：:、" for ch in stripped):
            merged_lines[-1] = merged_lines[-1] + stripped
        else:
            merged_lines.append(line)
    lines = merged_lines
    height = _COPYRIGHT_IMAGE_PADDING_Y * 2 + len(lines) * _COPYRIGHT_IMAGE_LINE_HEIGHT
    image = Image.new("RGB", (_COPYRIGHT_IMAGE_WIDTH, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    y = _COPYRIGHT_IMAGE_PADDING_Y
    for line in lines:
        box = draw.textbbox((0, 0), line, font=font)
        text_width = box[2] - box[0]
        x = max(_COPYRIGHT_IMAGE_PADDING_X, (_COPYRIGHT_IMAGE_WIDTH - text_width) // 2)
        draw.text((x, y), line, font=font, fill=(138, 143, 153))
        y += _COPYRIGHT_IMAGE_LINE_HEIGHT
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _copyright_material(
    db: Session,
    account: WechatAccount,
    user: User,
    text: str,
) -> WechatMaterial:
    cache_key = _copyright_cache_key(text)
    existing = db.scalar(
        select(WechatMaterial)
        .where(
            WechatMaterial.account_id == account.id,
            WechatMaterial.source_url == cache_key,
            WechatMaterial.usage == "cover",
            WechatMaterial.status == "active",
        )
        .order_by(WechatMaterial.id.desc())
    )
    if (
        existing is not None
        and str(existing.media_id or "").strip()
        and str(existing.wx_url or "").strip()
    ):
        return existing
    content = render_copyright_image(text)
    filename = f"copyright_{hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]}.png"
    material = upload_material(
        db,
        account,
        user,
        filename=filename,
        content=content,
        usage="cover",
        media_type="image",
    )
    material.source_url = cache_key
    db.commit()
    db.refresh(material)
    return material


def attach_copyright_to_articles(
    articles: list[dict[str, Any]],
    strategy: dict[str, Any],
    *,
    db: Optional[Session] = None,
    account: Optional[WechatAccount] = None,
    user: Optional[User] = None,
) -> list[dict[str, Any]]:
    """文末按启用列表插入版权说明；每条支持图片/文字模式，默认图片（上传失败回退文字）。"""
    if not strategy.get("copyright_enabled", True):
        return articles
    texts = _normalize_copyright_texts(strategy.get("copyright_texts"))
    selected: list[dict[str, str]] = []
    enabled_ids = strategy.get("copyright_ids")
    id_filter: Optional[set[int]] = None
    if isinstance(enabled_ids, list):
        try:
            id_filter = {int(x) for x in enabled_ids}
        except (TypeError, ValueError):
            id_filter = set()
    for item in texts:
        if not isinstance(item, dict):
            continue
        try:
            item_id = int(item.get("id") or 0)
        except (TypeError, ValueError):
            item_id = 0
        if id_filter is not None:
            if item_id not in id_filter:
                continue
        elif not item.get("enabled", True):
            continue
        selected.append({"text": str(item.get("text") or "").strip(), "mode": str(item.get("mode") or "image")})
    if not selected:
        return articles
    image_context = db is not None and account is not None and user is not None
    for art in articles:
        html_parts: list[str] = []
        block_parts: list[dict[str, Any]] = []
        for entry in selected:
            text = entry["text"]
            if not text:
                continue
            if entry["mode"] == "image" and image_context:
                try:
                    material = _copyright_material(db, account, user, text)
                    wx_url = str(material.wx_url or "").strip()
                    media_id = str(material.media_id or "").strip()
                    if wx_url and media_id:
                        html_parts.append(
                            '<p style="text-align:center;margin:8px 0 0;">'
                            f'<img src="{escape(wx_url, quote=True)}" '
                            'style="width:94%;max-width:94%;height:auto;display:block;margin:0 auto;" '
                            'alt="版权说明" /></p>'
                        )
                        block_parts.append(
                            {
                                "id": f"block_copyright_{len(block_parts)}",
                                "type": "image",
                                "images": [{"mediaId": media_id, "url": wx_url, "caption": "版权说明"}],
                            }
                        )
                        continue
                except Exception as exc:  # noqa: BLE001
                    logger.warning("copyright image upload failed, fallback to text: {}", exc)
            safe = escape(text)
            html_parts.append(
                f'<p style="text-align:center;margin:8px 0 0;color:#9aa0a6;'
                f'font-size:12px;line-height:1.6;">{safe}</p>'
            )
            block_parts.append(
                {
                    "id": f"block_copyright_{len(block_parts)}",
                    "type": "text",
                    "text": text,
                    "align": "center",
                }
            )
        art["content_html"] = (
            str(art.get("content_html") or "") + "".join(html_parts)
        ).strip()
        blocks = art.get("blocks")
        if isinstance(blocks, list):
            for part in block_parts:
                blocks.append({**part, "id": f"{part['id']}_{len(blocks)}"})
    return articles


def _collect_title_templates(db: Session, user_id: int) -> str:
    from backend.app.models import WechatDraftSchedule, WechatDraftTemplate

    templates: list[str] = []
    rows = db.scalars(
        select(WechatDraftTemplate.title_template).where(
            WechatDraftTemplate.user_id == user_id,
            WechatDraftTemplate.title_template != "",
        )
    ).all()
    templates.extend(str(r or "").strip() for r in rows)
    rows2 = db.scalars(
        select(WechatDraftSchedule.title_template).where(
            WechatDraftSchedule.user_id == user_id,
            WechatDraftSchedule.title_template != "",
        )
    ).all()
    templates.extend(str(r or "").strip() for r in rows2)
    seen: list[str] = []
    for t in templates:
        if t and t not in seen:
            seen.append(t)
    return "；".join(seen)[:200]


def _maybe_mockup_content(db: Session, account: WechatAccount, content: bytes) -> bytes:
    strategy = _strategy_for(db, account)
    if not strategy.get("mockup_enabled", True):
        return content
    from backend.app.services.wechat.mockup_shell import render_mockup_shell

    mode = str(strategy.get("mockup_mode") or DEFAULT_MOCKUP_MODE)
    return render_mockup_shell(content, mode)


def _delete_local_assets(db: Session, asset_ids: list[int]) -> int:
    """删除本地原图并清空 local_path；文件不存在时忽略。"""
    if not asset_ids:
        return 0
    from pathlib import Path

    storage = Path(get_settings().storage_dir) / "media"
    removed = 0
    rows = db.scalars(
        select(NoteAsset).where(NoteAsset.id.in_(asset_ids))
    ).all()
    for asset in rows:
        local = str(asset.local_path or "").strip()
        if not local:
            continue
        for target in (storage / local, storage / Path(local).name):
            try:
                if target.is_file():
                    target.unlink()
                    removed += 1
                    break
            except OSError:
                continue
        asset.local_path = ""
    db.commit()
    return removed


def _finish_draft_local_cleanup(
    db: Session,
    account: WechatAccount,
    asset_ids: list[int],
) -> None:
    if not asset_ids:
        return
    strategy = _strategy_for(db, account)
    if not strategy.get("delete_local_after_draft", True):
        return
    try:
        _delete_local_assets(db, asset_ids)
    except Exception as exc:  # noqa: BLE001
        logger.warning("delete local after draft failed: {}", exc)


def _upload_shelled_from_url(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    url: str,
    usage: str,
    filename: str = "",
) -> WechatMaterial:
    """下载远程图 → 套壳 → 上传素材；失败抛 WechatError。"""
    from backend.app.services.wechat.materials import _download_remote_image

    strategy = _strategy_for(db, account)
    cache_key = _mockup_cache_key(url, strategy)
    existing = db.scalar(
        select(WechatMaterial).where(
            WechatMaterial.account_id == account.id,
            WechatMaterial.source_url == cache_key,
            WechatMaterial.usage == usage,
            WechatMaterial.status == "active",
        )
    )
    if existing is not None:
        return existing
    try:
        content, _ct = _download_remote_image(url)
    except WechatError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"下载图片失败: {exc}") from exc
    content = _maybe_mockup_content(db, account, content)
    name = filename.strip() or Path(url.split("?", 1)[0]).name or "image.jpg"
    material = upload_material(
        db,
        account,
        user,
        filename=name,
        content=content,
        usage=usage,
        media_type="image",
    )
    material.source_url = cache_key
    db.commit()
    db.refresh(material)
    return material


def _resolve_item_material(
    db: Session,
    account: WechatAccount,
    user: User,
    item: dict[str, Any],
    usage: str,
) -> Optional[tuple[WechatMaterial, Optional[int], str]]:
    """返回 (素材, asset_id, 原始地址)。素材为永久素材，同时带 media_id 与 wx_url。"""
    asset_id = item.get("asset_id")
    if asset_id is not None:
        try:
            asset = db.get(NoteAsset, int(asset_id))
        except (TypeError, ValueError):
            return None
        if asset is None or asset.private_at is not None or asset.deleted_at is not None:
            return None
        note = db.get(Note, asset.note_id)
        if note is None or note.deleted_at is not None or (user.role != "admin" and note.user_id != user.id):
            return None
        material = _asset_material(db, account, user, asset, usage)
        if material is None or not material.media_id:
            return None
        return material, asset.id, str(asset.url or "")
    url = str(item.get("url") or "").strip()
    if not url:
        return None
    if url.startswith("/"):
        base = str(get_settings().public_base_url or "").rstrip("/")
        if base:
            url = f"{base}{url}"
    try:
        material = _upload_shelled_from_url(
            db, account, user, url=url, usage=usage, filename=str(item.get("filename") or "")
        )
    except WechatError:
        return None
    if not material.media_id:
        return None
    return material, None, url


def render_title_template(template: str, *, now=None, business_day: str = "") -> str:
    """渲染标题日期变数：{date}=1120、{date_dash}=11-20、{YYYY-MM-DD}=2026-11-20 等。"""
    if business_day:
        from datetime import datetime as _dt

        try:
            current = _dt.strptime(business_day, "%Y-%m-%d")
        except ValueError:
            current = now or shanghai_now()
    else:
        current = now or shanghai_now()
    value = str(template or "")
    replacements = {
        "{date}": current.strftime("%m%d"),
        "{MMDD}": current.strftime("%m%d"),
        "{date_dash}": current.strftime("%m-%d"),
        "{MM-DD}": current.strftime("%m-%d"),
        "{YYYY-MM-DD}": current.strftime("%Y-%m-%d"),
        "{YYYYMMDD}": current.strftime("%Y%m%d"),
        "{YYYY}": current.strftime("%Y"),
        "{MM}": current.strftime("%m"),
        "{DD}": current.strftime("%d"),
    }
    for key, repl in replacements.items():
        value = value.replace(key, repl)
    return value.strip()


def normalize_business_day(day: Optional[str] = None) -> str:
    """业务日 YYYY-MM-DD；空则取东八区当日。"""
    text = str(day or "").strip()
    if not text:
        return shanghai_now().strftime("%Y-%m-%d")
    from datetime import datetime as _dt

    try:
        return _dt.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError as exc:
        raise WechatError(-1, f"业务日格式应为 YYYY-MM-DD：{text}") from exc


def _mmdd(business_day: str) -> str:
    return f"{business_day[5:7]}{business_day[8:10]}"


def compose_title(base_title: str, subtitle: Optional[str], business_day: str) -> str:
    base = (base_title or "").strip()
    if not base:
        base = f"每日精选{_mmdd(business_day)}"
    text = f"{base} {subtitle}".strip() if subtitle else base
    return text[:MAX_TITLE]


def generate_ai_subtitle(
    db: Session,
    user: User,
    image_urls: list[str],
    business_day: str,
) -> Optional[str]:
    """按当日图片生成 ≤7 字中文副标题（允许标点）；失败返回 None。"""
    urls = [str(u or "").strip() for u in (image_urls or []) if str(u or "").strip()][:2]
    if not urls:
        return None
    try:
        config, api_key = _get_default_text_model(db, user)
        if config is None:
            logger.info("wechat subtitle skip: no default text model user_id={}", user.id)
            return None
        prompt = (
            f"业务日 {business_day}。根据这些图片，写一个不超过7个字的中文副标题"
            "（可含标点如？！。，），用于微信文章标题结尾。"
            "可用词：型男、体育生、荷尔蒙、雄性、肌肉、白袜、运动、野性、帅哥、诱惑等；措辞克制、不低俗、不露骨、不绑定博主本人。"
            "风格二选一：短句清爽款 或 柔和氛围感款。"
            f"不得与以下标题模板重复：{_collect_title_templates(db, user.id) or '（无）'}。"
            "只输出副标题本身，不要引号、解释或换行。"
        )
        raw = _ai_chat_with_images(config, api_key, prompt, urls, max_tokens=32, temperature=0.4, timeout=45)
        line = next((ln.strip() for ln in str(raw or "").splitlines() if ln.strip()), "")
        line = line.strip("\"'「」『』“”‘’").strip()
        if not line:
            return None
        return line[:7]
    except Exception as exc:  # noqa: BLE001
        logger.warning("wechat subtitle failed day={}: {}", business_day, exc)
        return None


def _resolve_dated_binding_id(
    db: Session,
    account: WechatAccount,
    base: WechatQrcode,
) -> Optional[int]:
    """日期码绑定解析：原绑定有效则沿用，否则默认公共分享，再回落任一启用绑定。"""
    from backend.app.services.stb_intermediate import PUBLIC_ALBUM_NAME

    cfg = base.action_config if isinstance(base.action_config, dict) else {}
    binding_id = base.binding_id or (int(cfg["binding_id"]) if cfg.get("binding_id") else None)
    if binding_id:
        binding = db.get(WechatAlbumBinding, int(binding_id))
        if binding is not None and binding.enabled:
            if binding.account_id == account.id or (binding.account_scope or "") == "all":
                return int(binding.id)
    public = db.scalar(
        select(WechatAlbumBinding)
        .where(
            WechatAlbumBinding.account_id == account.id,
            WechatAlbumBinding.enabled.is_(True),
            WechatAlbumBinding.album_name == PUBLIC_ALBUM_NAME,
        )
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    )
    if public is not None:
        return int(public.id)
    public_shared = db.scalar(
        select(WechatAlbumBinding)
        .where(
            WechatAlbumBinding.enabled.is_(True),
            WechatAlbumBinding.album_name == PUBLIC_ALBUM_NAME,
            WechatAlbumBinding.account_scope == "all",
        )
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    )
    if public_shared is not None:
        return int(public_shared.id)
    any_binding = db.scalar(
        select(WechatAlbumBinding)
        .where(
            WechatAlbumBinding.account_id == account.id,
            WechatAlbumBinding.enabled.is_(True),
        )
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    )
    if any_binding is not None:
        return int(any_binding.id)
    return None


def _clean_generated_channel_name(text: str) -> str:
    """生成渠道码名称时去掉“测试”等临时字样，保留正式名称。"""
    cleaned = re.sub(r"测试[_\-\s]*", "", str(text or "")).strip(" _-")
    return cleaned or "channel"


def _qr_base_from_tracking(tracking_id: str) -> str:
    raw = str(tracking_id or "").strip()
    if raw.startswith("trk_"):
        raw = raw[4:]
    hexchars = re.sub(r"[^0-9a-fA-F]", "", raw)
    return hexchars[-10:] if len(hexchars) >= 10 else ""


def _draft_qr_token(tracking_id: str, index: int = 0, count: int = 1) -> str:
    base = _qr_base_from_tracking(tracking_id)
    if not base:
        base = secrets.token_hex(5)
    return f"{base}{index}" if count > 1 else base


def _draft_qr_summaries(db: Session, drafts: list[WechatDraft]) -> dict[tuple[int, str], dict[str, Any]]:
    pairs: dict[tuple[int, str], str] = {}
    for row in drafts:
        base = _qr_base_from_tracking(row.tracking_id)
        if base:
            pairs[(row.account_id, base)] = base
    if not pairs:
        return {}
    account_ids = {account_id for account_id, _ in pairs}
    bases = set(pairs.values())
    qr_rows = db.scalars(
        select(WechatQrcode).where(
            WechatQrcode.account_id.in_(account_ids),
            or_(*[WechatQrcode.channel.like(f"d{base}%") for base in bases]),
        )
    ).all()
    grouped: dict[tuple[int, str], list[WechatQrcode]] = {}
    for qr in qr_rows:
        channel = str(qr.channel or "")
        if not channel.startswith("d") or len(channel) < 11:
            continue
        base = channel[1:11]
        if base not in bases:
            continue
        grouped.setdefault((qr.account_id, base), []).append(qr)
    ids = [qr.id for items in grouped.values() for qr in items]
    unlock_map: dict[int, int] = {}
    if ids:
        counts = db.execute(
            select(WechatMiniUnlock.qrcode_id, func.count())
            .where(WechatMiniUnlock.qrcode_id.in_(ids))
            .group_by(WechatMiniUnlock.qrcode_id)
        ).all()
        unlock_map = {int(qid): int(cnt) for qid, cnt in counts if qid}
    result: dict[tuple[int, str], dict[str, Any]] = {}
    for key, items in grouped.items():
        result[key] = {
            "count": len(items),
            "scan_count": sum(int(item.scan_count or 0) for item in items),
            "unlock_count": sum(unlock_map.get(item.id, 0) for item in items),
            "qrcode_ids": [item.id for item in items],
        }
    return result


def _draft_qr_for(row: WechatDraft, qr_map: dict[tuple[int, str], dict[str, Any]]) -> dict[str, Any]:
    base = _qr_base_from_tracking(row.tracking_id)
    return qr_map.get(
        (row.account_id, base),
        {"count": 0, "scan_count": 0, "unlock_count": 0, "qrcode_ids": []},
    )


def ensure_dated_channel_qr(
    db: Session,
    account: WechatAccount,
    user: User,
    business_day: str,
    preferred_qrcode_id: Optional[int] = None,
) -> WechatQrcode:
    """按业务日 upsert 小程序渠道码；scene/channel 含日期，避免跨日缓存串内容。"""
    from urllib.parse import quote

    from backend.app.services.wechat import mini_qr

    yyyymmdd = business_day.replace("-", "")
    base: Optional[WechatQrcode] = None
    if preferred_qrcode_id:
        base = db.get(WechatQrcode, int(preferred_qrcode_id))
        if base is not None and base.account_id != account.id:
            base = None
    if base is None:
        rows = db.scalars(
            select(WechatQrcode)
            .where(
                WechatQrcode.account_id == account.id,
                WechatQrcode.enabled.is_(True),
            )
            .order_by(WechatQrcode.id)
        ).all()
        for row in rows:
            cfg = row.action_config if isinstance(row.action_config, dict) else {}
            if cfg.get("code_type") == "miniprogram" or "brandcode" in str(row.qr_url or ""):
                base = row
                break
        if base is None:
            base = next((row for row in rows if str(row.channel or "").strip()), None)
    if base is None:
        raise WechatError(-1, "未配置小程序渠道码，无法生成日期小程序码")

    cfg = base.action_config if isinstance(base.action_config, dict) else {}
    binding_id = _resolve_dated_binding_id(db, account, base)
    base_ch = re.sub(r"[^A-Za-z0-9_-]", "", str(base.channel or "home"))[:16] or "home"
    page = str(cfg.get("page") or "").strip() or "pages/index/index"
    if binding_id:
        scene = f"{int(binding_id)}.{yyyymmdd}"
        channel = f"b{int(binding_id)}_{yyyymmdd}"
        page = "pages/album/album"
    else:
        scene = f"{base_ch}_{yyyymmdd}"
        channel = scene
        page = "pages/index/index"
    scene = scene[:32]
    channel = channel[:64]

    existing = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.account_id == account.id,
            WechatQrcode.channel == channel,
        )
    )
    if existing is None:
        # 同业务日已生成过但绑定变化导致 channel 变了：按 business_day 回落更新同一行
        same_day_rows = db.scalars(
            select(WechatQrcode).where(
                WechatQrcode.account_id == account.id,
                WechatQrcode.enabled.is_(True),
            )
        ).all()
        for candidate in same_day_rows:
            cfg_candidate = candidate.action_config if isinstance(candidate.action_config, dict) else {}
            if str(cfg_candidate.get("business_day") or "") == business_day:
                existing = candidate
                break
    from backend.app.services.wechat import album_links as _album_links

    try:
        link_base = (_album_links.public_base() or "").rstrip("/")
    except Exception:  # noqa: BLE001
        link_base = ""
    if not link_base:
        link_base = "https://xhs-down.wo58.cn"
    qr_url = f"{link_base}/api/wechat/mini/brandcode?scene={quote(scene, safe='')}&page={quote(page, safe='')}"
    try:
        from backend.app.services.wechat import mini as mini_service

        mini_account = mini_service.runtime_account(db)
        if mini_account is not None:
            from backend.app.services.wechat import mini_client

            token = mini_client.get_access_token(account=mini_account)
            from backend.app.services.wechat.mini_qr import _request_code

            _request_code(scene, page, 430, token)
        else:
            mini_qr.brand_code(scene=scene, page=page)
    except WechatError as exc:
        raise WechatError(-1, f"小程序码生成失败：{exc.message}") from exc
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"小程序码生成失败：{exc}") from exc

    name = f"{_clean_generated_channel_name(base.name or base.channel or 'channel')}_{business_day}"[:64]
    action_config = {
        **cfg,
        "code_type": "miniprogram",
        "page": page,
        "business_day": business_day,
        "base_qrcode_id": base.id,
        "base_channel": base_ch,
    }
    if binding_id:
        action_config["binding_id"] = int(binding_id)
    else:
        action_config.pop("binding_id", None)
    if existing is None:
        row = WechatQrcode(
            account_id=account.id,
            user_id=user.id,
            name=name,
            channel=channel,
            scene_str=scene,
            ticket="",
            qr_url=qr_url,
            binding_id=int(binding_id) if binding_id else None,
            action_type="album",
            action_config=action_config,
            enabled=True,
        )
        db.add(row)
        db.flush()
        return row
    existing.name = name
    existing.channel = channel
    existing.scene_str = scene
    existing.qr_url = qr_url
    existing.action_config = action_config
    existing.binding_id = int(binding_id) if binding_id else None
    existing.enabled = True
    db.flush()
    return existing


def ensure_draft_channel_qr(
    db: Session,
    account: WechatAccount,
    user: User,
    business_day: str,
    preferred_qrcode_id: Optional[int] = None,
    *,
    tracking_id: str = "",
    article_index: int = 0,
    article_count: int = 1,
    label: str = "",
) -> WechatQrcode:
    """为一篇文章生成独立渠道码：scene 带唯一 token，用于按草稿/文章统计扫码与解锁。"""
    from urllib.parse import quote

    from backend.app.services.wechat import mini_qr

    yyyymmdd = business_day.replace("-", "")
    base: Optional[WechatQrcode] = None
    if preferred_qrcode_id:
        base = db.get(WechatQrcode, int(preferred_qrcode_id))
        if base is not None and base.account_id != account.id:
            base = None
    if base is None:
        rows = db.scalars(
            select(WechatQrcode)
            .where(WechatQrcode.account_id == account.id, WechatQrcode.enabled.is_(True))
            .order_by(WechatQrcode.id)
        ).all()
        for row in rows:
            cfg = row.action_config if isinstance(row.action_config, dict) else {}
            if cfg.get("per_draft"):
                continue
            if cfg.get("code_type") == "miniprogram" or "brandcode" in str(row.qr_url or ""):
                base = row
                break
        if base is None:
            base = next(
                (
                    row
                    for row in rows
                    if str(row.channel or "").strip()
                    and not (isinstance(row.action_config, dict) and row.action_config.get("per_draft"))
                ),
                None,
            )
    if base is None:
        raise WechatError(-1, "未配置小程序渠道码，无法生成文章渠道码")

    cfg = base.action_config if isinstance(base.action_config, dict) else {}
    binding_id = _resolve_dated_binding_id(db, account, base)
    base_ch = re.sub(r"[^A-Za-z0-9_-]", "", str(base.channel or "home"))[:10] or "home"
    page = str(cfg.get("page") or "").strip() or "pages/index/index"

    from backend.app.services.wechat import album_links as _album_links

    try:
        link_base = (_album_links.public_base() or "").rstrip("/")
    except Exception:  # noqa: BLE001
        link_base = ""
    if not link_base:
        link_base = "https://xhs-down.wo58.cn"

    token = _draft_qr_token(tracking_id, article_index, article_count)
    scene = ""
    channel = ""
    for _attempt in range(5):
        if binding_id:
            scene = f"{int(binding_id)}.{yyyymmdd}.{token}"[:32]
            channel = f"d{token}"[:64]
            page = "pages/album/album"
        else:
            scene = f"{base_ch}_{yyyymmdd}_{token}"[:32]
            channel = f"d{token}"[:64]
        dup = db.scalar(
            select(WechatQrcode.id).where(
                WechatQrcode.account_id == account.id,
                WechatQrcode.channel == channel,
            )
        )
        if dup is None:
            break
        token = f"{token}{secrets.token_hex(1)}"[:12]
    else:
        raise WechatError(-1, "生成文章渠道码失败：渠道标识重复")

    qr_url = f"{link_base}/api/wechat/mini/brandcode?scene={quote(scene, safe='')}&page={quote(page, safe='')}"
    try:
        from backend.app.services.wechat import mini as mini_service

        mini_account = mini_service.runtime_account(db)
        if mini_account is not None:
            from backend.app.services.wechat import mini_client

            access_token = mini_client.get_access_token(account=mini_account)
            from backend.app.services.wechat.mini_qr import _request_code

            _request_code(scene, page, 430, access_token)
        else:
            mini_qr.brand_code(scene=scene, page=page)
    except WechatError as exc:
        raise WechatError(-1, f"小程序码生成失败：{exc.message}") from exc
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"小程序码生成失败：{exc}") from exc

    clean_label = _clean_generated_channel_name(label or base.name or base.channel or "channel")
    name = f"{clean_label[:36]}_{_mmdd(business_day)}_{token}"[:64]
    action_config = {
        **cfg,
        "code_type": "miniprogram",
        "page": page,
        "business_day": business_day,
        "base_qrcode_id": base.id,
        "base_channel": base_ch,
        "per_draft": True,
        "draft_tracking_id": str(tracking_id or ""),
        "draft_token": token,
        "article_index": int(article_index),
    }
    if binding_id:
        action_config["binding_id"] = int(binding_id)
    else:
        action_config.pop("binding_id", None)
    row = WechatQrcode(
        account_id=account.id,
        user_id=user.id,
        name=name,
        channel=channel,
        scene_str=scene,
        ticket="",
        qr_url=qr_url,
        binding_id=int(binding_id) if binding_id else None,
        action_type="album",
        action_config=action_config,
        enabled=True,
    )
    db.add(row)
    db.flush()
    return row


def attach_date_qr_to_articles(
    db: Session,
    account: WechatAccount,
    user: User,
    articles: list[dict[str, Any]],
    business_day: str,
    preferred_qrcode_id: Optional[int] = None,
    qr_mode: str = "auto",
    qr_material_id: Optional[int] = None,
    tracking_id: str = "",
) -> tuple[list[dict[str, Any]], list[WechatQrcode]]:
    """草稿文末插入小程序码：auto=每篇文章独立渠道码（可统计扫码/解锁），manual=管理员上传替换图。"""
    if str(qr_mode or "auto") == "manual":
        return _attach_manual_qr_to_articles(db, account, user, articles, qr_material_id), []
    if not str(tracking_id or "").strip():
        tracking_id = _make_tracking_id()
    qrs: list[WechatQrcode] = []
    total = len(articles)
    ts = int(shanghai_now().timestamp())
    for index, art in enumerate(articles):
        label = str(art.get("title") or "").strip() or "每日精选"
        qr = ensure_draft_channel_qr(
            db,
            account,
            user,
            business_day,
            preferred_qrcode_id,
            tracking_id=tracking_id,
            article_index=index,
            article_count=total,
            label=label,
        )
        try:
            material = upload_material_from_url(
                db, account, user, url=str(qr.qr_url), usage="cover", filename=f"qrcode_{qr.id}.jpg"
            )
        except WechatError as exc:
            qr.enabled = False
            db.flush()
            raise WechatError(-1, f"日期小程序码上传失败：{exc.message}") from exc
        if not material.media_id:
            qr.enabled = False
            db.flush()
            raise WechatError(-1, "日期小程序码上传失败")
        wx_url = material.wx_url or str(qr.qr_url)
        caption = f"扫码看 {_mmdd(business_day)} 内容"
        img_html = (
            f'<p style="text-align:center;margin:12px 0 0;">'
            f'<img src="{escape(wx_url, quote=True)}" style="width:140px;max-width:36%;" alt="{escape(caption, quote=True)}" /></p>'
        )
        block = {
            "id": f"block_qr_{ts}_{index}",
            "type": "image",
            "images": [{"mediaId": material.media_id, "url": wx_url, "caption": caption}],
        }
        art["content_html"] = (str(art.get("content_html") or "") + img_html).strip()
        blocks = art.get("blocks")
        if isinstance(blocks, list):
            blocks.append({**block, "id": f"{block['id']}_{len(blocks)}"})
        else:
            art["blocks"] = [{**block}]
        qrs.append(qr)
    return articles, qrs


def _attach_manual_qr_to_articles(
    db: Session,
    account: WechatAccount,
    user: User,
    articles: list[dict[str, Any]],
    qr_material_id: Optional[int],
) -> list[dict[str, Any]]:
    """文末插入管理员上传的固定小程序码图（微信素材库）。"""
    from backend.app.models import WechatMaterial

    if not qr_material_id:
        raise WechatError(-1, "上传替换模式需要先上传小程序码图片")
    material = db.get(WechatMaterial, int(qr_material_id))
    if material is None or material.account_id != account.id or material.status != "active":
        raise WechatError(-1, "上传替换图不存在或已删除")
    wx_url = str(material.wx_url or "").strip()
    media_id = str(material.media_id or "").strip()
    if not media_id or not wx_url:
        try:
            uploaded = upload_material_from_url(
                db,
                account,
                user,
                url=wx_url or str(material.source_url or ""),
                usage="cover",
                filename=str(material.filename or f"qrcode_{material.id}.jpg"),
            )
        except WechatError as exc:
            raise WechatError(-1, f"上传替换图不可用：{exc.message}") from exc
        if not uploaded.media_id:
            raise WechatError(-1, "上传替换图不可用")
        media_id = uploaded.media_id
        wx_url = uploaded.wx_url or wx_url
    caption = str(material.filename or "小程序码")
    img_html = (
        f'<p style="text-align:center;margin:12px 0 0;">'
        f'<img src="{escape(wx_url, quote=True)}" style="width:140px;max-width:36%;" alt="{escape(caption, quote=True)}" /></p>'
    )
    block = {
        "id": f"block_qr_{int(shanghai_now().timestamp())}",
        "type": "image",
        "images": [{"mediaId": media_id, "url": wx_url, "caption": caption}],
    }
    for art in articles:
        art["content_html"] = (str(art.get("content_html") or "") + img_html).strip()
        blocks = art.get("blocks")
        if isinstance(blocks, list):
            blocks.append({**block, "id": f"{block['id']}_{len(blocks)}"})
        else:
            art["blocks"] = [{**block}]
    return articles


def _blocks_to_html(blocks: list[dict[str, Any]]) -> str:
    """后端渲染 blocks JSON 为 HTML，对齐前端 draft-blocks.ts blocksToHtml。"""
    parts: list[str] = []
    for block in blocks or []:
        btype = str(block.get("type") or "")
        images = [img for img in (block.get("images") or []) if str(img.get("url") or "").strip()]
        if btype == "text":
            text = str(block.get("text") or "").strip()
            if text:
                parts.append(
                    f'<p style="line-height:1.8;margin:0 0 16px;">{escape(text).replace(chr(10), "<br/>")}</p>'
                )
        elif btype == "image":
            if not images:
                continue
            image = images[0]
            parts.append(
                f'<p style="text-align:center;margin:0;">'
                f'{_layout_image_tag(str(image.get("url") or ""))}</p>'
            )
            caption_html = _image_caption_html(str(image.get("caption") or ""))
            if caption_html:
                parts.append(caption_html)
        elif btype == "concatenated":
            if not images:
                continue
            width = 100 // len(images)
            cells = "".join(
                f'<td style="padding:0;width:{width}%;vertical-align:top;">'
                f'{_layout_image_tag(str(img.get("url") or ""), "width:100%;display:block;")}</td>'
                for img in images
            )
            parts.append(
                f'<table style="width:100%;border-collapse:collapse;table-layout:fixed;"><tr>{cells}</tr></table>'
            )
        elif btype == "sliding":
            if not images:
                continue
            cells = "".join(
                f'{_layout_image_tag(str(img.get("url") or ""), "display:inline-block;width:72%;margin-right:8px;vertical-align:top;")}'
                for img in images
            )
            parts.append(
                f'<section style="white-space:nowrap;overflow-x:auto;margin:0 0 16px;">{cells}</section>'
            )
        elif btype in {"grid", "big_multi", "single", "newspic"}:
            if not images:
                continue
            layout = "big_multi" if btype in {"big_multi", "newspic"} else btype
            if layout == "single":
                layout = "single"
            columns = int(block.get("columns") or 3)
            urls = [str(img.get("url") or "") for img in images]
            parts.append(render_layout_html(layout if layout in {"single", "concatenated", "sliding", "grid", "big_multi"} else "grid", urls, columns=columns))
        elif btype == "divider":
            parts.append('<hr style="border:none;border-top:1px solid #e5e7eb;margin:24px 0;" />')
        elif btype == "spacer":
            height = max(4, min(200, int(block.get("height") or 24)))
            parts.append(f'<p style="height:{height}px;margin:0;"></p>')
        elif btype == "raw_html":
            html = str(block.get("html") or "")
            if html:
                parts.append(sanitize_html(html))
    return "".join(parts)


def _fill_template_images(
    blocks: list[dict[str, Any]],
    media_pairs: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    """把已上传的 (media_id, url) 按顺序填入模板中的图片类 block。"""
    filled: list[dict[str, Any]] = []
    cursor = 0
    for block in blocks or []:
        item = dict(block)
        btype = str(item.get("type") or "")
        if btype in {"image", "concatenated", "sliding", "grid", "big_multi", "single", "newspic"}:
            existing = item.get("images") or []
            if existing and any(str(img.get("mediaId") or img.get("url") or "").strip() for img in existing):
                filled.append(item)
                continue
            take = 1 if btype == "image" else len(media_pairs) - cursor
            if btype == "image":
                take = min(1, max(0, len(media_pairs) - cursor))
            else:
                take = max(0, len(media_pairs) - cursor)
            picked = media_pairs[cursor : cursor + take]
            cursor += len(picked)
            item["images"] = [
                {"mediaId": media_id, "url": url} for media_id, url in picked
            ]
            if "columns" not in item:
                item["columns"] = 3
        filled.append(item)
    # 剩余图片追加到第一个可扩展图片 block 或末尾
    remaining = media_pairs[cursor:]
    if remaining:
        target_idx = next(
            (
                i
                for i, b in enumerate(filled)
                if str(b.get("type") or "") in {"grid", "big_multi", "sliding", "concatenated"}
            ),
            None,
        )
        if target_idx is not None:
            block = dict(filled[target_idx])
            images = list(block.get("images") or [])
            images.extend({"mediaId": mid, "url": url} for mid, url in remaining)
            block["images"] = images
            filled[target_idx] = block
        else:
            filled.append(
                {
                    "id": f"block_{shanghai_now().timestamp():.0f}",
                    "type": "grid",
                    "columns": 3,
                    "images": [{"mediaId": mid, "url": url} for mid, url in remaining],
                }
            )
    return filled


def _append_qrcode_block(
    db: Session,
    account: WechatAccount,
    user: User,
    blocks: list[dict[str, Any]],
    qrcode_id: Optional[int],
) -> list[dict[str, Any]]:
    if not qrcode_id:
        return blocks
    from backend.app.models import WechatQrcode

    qr = db.get(WechatQrcode, int(qrcode_id))
    if qr is None or not str(qr.qr_url or "").strip():
        return blocks
    try:
        material = upload_material_from_url(
            db, account, user, url=str(qr.qr_url), usage="cover", filename=f"qrcode_{qr.id}.jpg"
        )
    except WechatError as exc:
        logger.warning("wechat schedule qrcode upload failed id={}: {}", qr.id, exc)
        return blocks
    if not material.media_id:
        return blocks
    result = list(blocks or [])
    result.append(
        {
            "id": f"block_qr_{shanghai_now().timestamp():.0f}",
            "type": "image",
            "images": [
                {
                    "mediaId": material.media_id,
                    "url": material.wx_url or str(qr.qr_url),
                    "caption": qr.name or "扫码关注",
                }
            ],
        }
    )
    return result


def create_from_image_items(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    items: list[dict[str, Any]],
    layout: str = "grid",
    columns: int = 3,
    title: str = "",
    description: str = "",
    strategy: Optional[dict[str, Any]] = None,
    submit: bool = False,
    progress: Optional[Any] = None,
    source_note_ids: Optional[list[int]] = None,
    template_blocks: Optional[list[dict[str, Any]]] = None,
    qrcode_id: Optional[int] = None,
    business_day: str = "",
    preferred_qrcode_id: Optional[int] = None,
    qr_mode: str = "auto",
    qr_material_id: Optional[int] = None,
) -> WechatDraft:
    """按选中的图片和布局生成草稿，逐张上传并记录进度；文末强制日期小程序码。"""
    layout = layout if layout in IMAGE_LAYOUTS else "grid"
    if not items:
        raise WechatError(-1, "请至少选择一张图片")
    day = normalize_business_day(business_day)
    usage = "newspic" if layout in {"newspic", "single_multi"} else "cover"
    cap = MAX_NEWSPIC_IMAGES if layout == "newspic" else MAX_SINGLE_MULTI_IMAGES if layout == "single_multi" else MAX_NEWS_ARTICLES * 50
    total = min(len(items), cap)

    media_ids: list[str] = []
    urls: list[str] = []
    origin_urls: list[str] = []
    recorded: list[tuple[WechatMaterial, Optional[int], str]] = []
    for index, item in enumerate(items[:total]):
        if progress is not None:
            try:
                progress(index, total)
            except Exception:
                pass
        resolved = _resolve_item_material(db, account, user, item, usage)
        if resolved is None:
            continue
        material, asset_id, origin_url = resolved
        media_ids.append(material.media_id)
        urls.append(material.wx_url or origin_url)
        origin_urls.append(origin_url)
        recorded.append((material, asset_id, origin_url))
    if not media_ids:
        raise WechatError(-1, "所选图片均不可用，请先同步图片或更换素材后重试")

    final_urls = apply_layout_strategy(urls, layout, strategy)
    subtitle = generate_ai_subtitle(db, user, origin_urls or urls, day)
    final_title = compose_title(title, subtitle, day)
    digest = (description or "").strip()[:MAX_DIGEST]
    preferred = preferred_qrcode_id if preferred_qrcode_id is not None else qrcode_id
    qr_block_holder: list[dict[str, Any]] = []
    tracking_id = _make_tracking_id()

    if layout == "single_multi":
        article_type = "single_multi"
        content_html = description or ""
        articles = [
            {
                "title": final_title,
                "author": "",
                "digest": digest,
                "content_html": content_html,
                "image_media_ids": media_ids,
                "image_urls": urls,
                "need_open_comment": True,
            }
        ]
        if origin_urls:
            articles[0]["_ai_image_urls"] = list(origin_urls)
        articles = attach_generated_extras_to_articles(db, account, user, articles, day)
        articles, _qrs = attach_date_qr_to_articles(
            db,
            account,
            user,
            articles,
            day,
            preferred,
            qr_mode=qr_mode,
            qr_material_id=qr_material_id,
            tracking_id=tracking_id,
        )
        articles = attach_keywords_to_articles(articles)
        articles = attach_copyright_to_articles(
            articles, _strategy_for(db, account), db=db, account=account, user=user
        )
        articles[0]["image_media_ids"] = media_ids
        articles[0]["image_urls"] = urls
    else:
        article_type = "news"
        media_pairs = list(zip(media_ids, urls))
        if template_blocks:
            blocks = _fill_template_images(template_blocks, media_pairs)
            content_html = _blocks_to_html(blocks) or render_layout_html(layout, final_urls, columns=columns, description=description)
        else:
            graded_layout = build_graded_article_layout(
                db, user, layout, media_ids, urls, columns=columns, description=description
            )
            if graded_layout is not None:
                content_html, blocks = graded_layout
            else:
                content_html = render_layout_html(layout, final_urls, columns=columns, description=description)
                blocks = [
                    {
                        "id": f"block_{shanghai_now().timestamp():.0f}",
                        "type": layout,
                        "images": [
                            {"mediaId": media_id, "url": url}
                            for media_id, url in zip(media_ids, urls)
                        ],
                        "columns": columns,
                    }
                ]
        articles = [
            {
                "title": final_title,
                "author": "",
                "digest": digest,
                "content_html": content_html,
                "thumb_media_id": media_ids[0],
                "need_open_comment": True,
                "image_urls": urls,
                "blocks": blocks,
            }
        ]
        if origin_urls:
            articles[0]["_ai_image_urls"] = list(origin_urls)
        articles = attach_generated_extras_to_articles(db, account, user, articles, day)
        articles, _qrs = attach_date_qr_to_articles(
            db,
            account,
            user,
            articles,
            day,
            preferred,
            qr_mode=qr_mode,
            qr_material_id=qr_material_id,
            tracking_id=tracking_id,
        )
        articles = attach_keywords_to_articles(articles)
        articles = attach_copyright_to_articles(
            articles, _strategy_for(db, account), db=db, account=account, user=user
        )
        articles[0]["thumb_media_id"] = media_ids[0]
        articles[0]["image_urls"] = urls

    if origin_urls:
        articles[0]["_ai_image_urls"] = list(origin_urls)
    articles = attach_image_captions_to_articles(articles, _strategy_for(db, account))
    articles = apply_draft_defaults(db, account, articles, day, user=user)
    draft = create_draft(
        db,
        account,
        user,
        article_type=article_type,
        articles=articles,
        source_note_ids=source_note_ids or [],
        submit=submit,
        tracking_id=tracking_id,
    )
    draft.layout = layout
    if not draft.tracking_id:
        draft.tracking_id = _make_tracking_id()
    for material, asset_id, origin_url in recorded:
        db.add(
            WechatDraftImage(
                draft_id=draft.id,
                account_id=account.id,
                asset_id=asset_id,
                source_url=origin_url[:1024],
                preview_url=(material.wx_url or origin_url)[:1024],
                wx_url=(material.wx_url or "")[:1024],
                media_id=material.media_id,
            )
        )
    db.commit()
    db.refresh(draft)
    used_asset_ids = [aid for _m, aid, _u in recorded if aid is not None]
    _finish_draft_local_cleanup(db, account, used_asset_ids)
    return draft


def _make_tracking_id() -> str:
    import secrets

    return f"trk_{secrets.token_hex(8)}"


def set_draft_adopted(db: Session, draft: WechatDraft, adopted: bool) -> WechatDraft:
    draft.is_adopted = bool(adopted)
    if adopted and not draft.tracking_id:
        draft.tracking_id = _make_tracking_id()
    db.commit()
    db.refresh(draft)
    return draft


def sync_draft_status(db: Session, account: WechatAccount) -> dict[str, Any]:
    """调用微信 draft/batchget 同步本地草稿是否仍存在于微信草稿箱。"""
    rows = db.scalars(
        select(WechatDraft).where(
            WechatDraft.account_id == account.id,
            WechatDraft.deleted_at.is_(None),
            WechatDraft.media_id != "",
        )
    ).all()
    media_ids = [row.media_id for row in rows if row.media_id]
    if not media_ids:
        return {"checked": 0, "exists": 0, "missing": 0}
    client = WechatClient(db, account)
    exists: set[str] = set()
    for start in range(0, len(media_ids), 20):
        chunk = media_ids[start : start + 20]
        try:
            result = client.post(
                "/cgi-bin/draft/batchget",
                {"offset": 0, "count": len(chunk), "no_content": 1},
            )
        except WechatError:
            continue
        for item in result.get("item") or []:
            media_id = str(item.get("media_id") or "")
            if media_id:
                exists.add(media_id)
    missing = 0
    for row in rows:
        if row.media_id in exists:
            row.sync_status = "exists"
        else:
            row.sync_status = "missing"
            missing += 1
    db.commit()
    return {"checked": len(rows), "exists": len(rows) - missing, "missing": missing}


def list_used_images(
    db: Session,
    user: User,
    *,
    account_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    from sqlalchemy import func

    statement = (
        select(WechatDraftImage, WechatDraft)
        .join(WechatDraft, WechatDraft.id == WechatDraftImage.draft_id)
        .where(WechatDraft.deleted_at.is_(None))
    )
    if user.role != "admin":
        statement = statement.where(WechatDraft.user_id == user.id)
    if account_id:
        statement = statement.where(WechatDraftImage.account_id == account_id)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatDraftImage.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": image.id,
                "draft_id": image.draft_id,
                "draft_title": draft.title,
                "draft_status": draft.status,
                "tracking_id": draft.tracking_id,
                "is_adopted": draft.is_adopted,
                "asset_id": image.asset_id,
                "source_url": image.source_url,
                "preview_url": image.preview_url,
                "media_id": image.media_id,
                "used_at": image.used_at.isoformat() if image.used_at else None,
            }
            for image, draft in rows
        ],
    }


def remove_used_image(db: Session, user: User, row_id: int) -> bool:
    row = db.get(WechatDraftImage, row_id)
    if row is None:
        return False
    draft = db.get(WechatDraft, row.draft_id)
    if draft is None:
        return False
    if user.role != "admin" and draft.user_id != user.id:
        return False
    db.delete(row)
    db.commit()
    return True


def _schedule_row(db: Session, account: WechatAccount) -> Optional["WechatDraftSchedule"]:
    from backend.app.models import WechatDraftSchedule

    return db.scalar(select(WechatDraftSchedule).where(WechatDraftSchedule.account_id == account.id))


def schedule_to_dict(row: Optional["WechatDraftSchedule"], account: WechatAccount) -> dict[str, Any]:
    if row is None:
        return {
            "account_id": account.id,
            "enabled": False,
            "generate_time": "09:00",
            "layout": "big_multi",
            "columns": 3,
            "min_images": 8,
            "max_images": 9,
            "source": "auto",
            "platform": "",
            "album_id": "",
            "title_template": "",
            "submit": False,
            "qrcode_id": None,
            "template_id": None,
            "qr_mode": "auto",
            "qr_material_id": None,
            "token": "",
            "last_run_date": "",
            "last_status": "",
            "last_message": "",
            "next_run_at": "",
        }
    return {
        "account_id": row.account_id,
        "enabled": bool(row.enabled),
        "generate_time": row.generate_time or "09:00",
        "layout": row.layout or "big_multi",
        "columns": row.columns or 3,
        "min_images": row.min_images or 8,
        "max_images": row.max_images or 9,
        "source": row.source or "auto",
        "platform": row.platform or "",
        "album_id": row.album_id or "",
        "title_template": row.title_template or "",
        "submit": bool(row.submit),
        "qrcode_id": row.qrcode_id,
        "template_id": row.template_id,
        "qr_mode": (row.qr_mode or "auto") if row.qr_mode in ("auto", "manual") else "auto",
        "qr_material_id": row.qr_material_id,
        "token": row.token or "",
        "last_run_date": row.last_run_date or "",
        "last_status": row.last_status or "",
        "last_message": row.last_message or "",
        "next_run_at": "",
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_schedule(
    db: Session,
    account: WechatAccount,
    user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    import secrets

    from backend.app.models import WechatDraftSchedule

    row = _schedule_row(db, account)
    if row is None:
        row = WechatDraftSchedule(account_id=account.id, user_id=user.id, token=secrets.token_hex(16))
        db.add(row)
    generate_time = str(payload.get("generate_time") or "09:00").strip()[:5]
    if len(generate_time) != 5 or generate_time[2] != ":":
        generate_time = "09:00"
    row.enabled = bool(payload.get("enabled", False))
    row.generate_time = generate_time
    row.layout = str(payload.get("layout") or "big_multi")[:16]
    row.columns = max(2, min(4, int(payload.get("columns") or 3)))
    row.min_images = max(1, min(20, int(payload.get("min_images") or 8)))
    row.max_images = max(row.min_images, min(20, int(payload.get("max_images") or 9)))
    row.source = str(payload.get("source") or "auto")[:16]
    row.platform = str(payload.get("platform") or "")[:32]
    row.album_id = str(payload.get("album_id") or "")[:64]
    row.title_template = str(payload.get("title_template") or "")[:128]
    row.submit = bool(payload.get("submit", False))
    qrcode_id = payload.get("qrcode_id")
    row.qrcode_id = int(qrcode_id) if qrcode_id else None
    template_id = payload.get("template_id")
    row.template_id = int(template_id) if template_id else None
    qr_mode = str(payload.get("qr_mode") or "auto").strip().lower()
    if qr_mode not in ("auto", "manual"):
        qr_mode = "auto"
    qr_material_id = payload.get("qr_material_id")
    qr_material_id_int = int(qr_material_id) if qr_material_id else None
    if qr_mode == "manual":
        if not qr_material_id_int:
            raise WechatError(-1, "上传替换模式需要先上传小程序码图片")
        from backend.app.models import WechatMaterial

        material = db.get(WechatMaterial, qr_material_id_int)
        if material is None or material.account_id != account.id or material.status != "active":
            raise WechatError(-1, "上传替换图不存在或已失效")
    row.qr_mode = qr_mode
    row.qr_material_id = qr_material_id_int if qr_mode == "manual" else None
    if not row.token:
        row.token = secrets.token_hex(16)
    db.commit()
    db.refresh(row)
    return schedule_to_dict(row, account)


def _schedule_items(
    db: Session,
    user: User,
    row: "WechatDraftSchedule",
    *,
    business_day: str,
) -> list[dict[str, Any]]:
    """按业务日抽选图片，返回 batch 生成所需 items。"""
    import random as _random

    from backend.app.services.wechat import sources as source_service

    day = normalize_business_day(business_day)
    target = _random.randint(row.min_images, max(row.min_images, row.max_images))
    items: list[dict[str, Any]] = []
    if row.source == "platform":
        data = source_service.list_platform_media(
            db, user, media_type="image", platform=row.platform or "", page=1, page_size=100, day=day
        )
        candidates = [
            item for item in (data.get("items") or []) if item.get("id") and item.get("url")
        ]
        if not candidates:
            raise WechatError(-1, "当日无可用图片")
        picked = _random.sample(candidates, min(target, len(candidates)))
        items = [{"asset_id": int(item["id"])} for item in picked]
        return items
    if row.source == "album" and row.album_id:
        data = source_service.list_stb_images(album_id=row.album_id, page=1, page_size=100, day=day)
        candidates = [item for item in (data.get("items") or []) if item.get("url")]
        if not candidates:
            raise WechatError(-1, "当日无可用图片")
        picked = _random.sample(candidates, min(target, len(candidates)))
        items = [{"url": str(item.get("url")), "filename": str(item.get("title") or "")} for item in picked]
        return items
    bindings = db.scalars(
        select(WechatAlbumBinding)
        .where(WechatAlbumBinding.account_id == row.account_id, WechatAlbumBinding.enabled.is_(True))
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    ).all()
    def _collect_binding_images(use_day: bool) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for binding in bindings:
            try:
                data = source_service.list_stb_images(
                    album_id=binding.album_id,
                    page=1,
                    page_size=100,
                    day=day if use_day else "",
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "wechat draft schedule list_stb_images failed album_id={}: {}",
                    binding.album_id,
                    exc,
                )
                continue
            for item in data.get("items") or []:
                url = str(item.get("url") or "")
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                found.append(item)
            if len(found) >= target * 3:
                break
        return found

    candidates = _collect_binding_images(True)
    if not candidates and bindings:
        # 绑定相册当日无新图时回退到相册最新图片，避免定时草稿每天直接失败
        candidates = _collect_binding_images(False)
        if candidates:
            logger.info(
                "wechat draft schedule fallback to recent images account={} schedule={} count={}",
                row.account_id,
                row.id,
                len(candidates),
            )
    if not candidates:
        raise WechatError(-1, "当日无可用图片")
    picked = _random.sample(candidates, min(target, len(candidates)))
    return [{"url": str(item.get("url")), "filename": str(item.get("title") or "")} for item in picked]


def _schedule_account_issue(db: Session, account: Optional[WechatAccount]) -> str:
    """定时草稿执行前校验对应公众号：未设置/已停用/非公众号/缺凭证/取 token 失败时返回原因。"""
    if account is None:
        return "未设置对应公众号"
    if (account.account_type or "") not in ("subscription", "service"):
        return f"对应账号不是公众号（类型：{account.account_type or '未知'}）"
    if not account.enabled:
        return "对应公众号已停用"
    if not str(account.app_id or "").strip() or not str(account.app_secret_enc or "").strip():
        return "对应公众号未配置 AppID/AppSecret"
    from backend.app.services.wechat import token as token_service

    try:
        token_service.get_access_token(db, account, timeout=10)
    except WechatError as exc:
        return f"对应公众号凭证不可用：{exc}"
    except Exception as exc:  # noqa: BLE001
        return f"对应公众号凭证校验失败：{exc}"
    return ""


_PERMANENT_ACCOUNT_ISSUE_MARKERS = (
    "未设置对应公众号",
    "不是公众号",
    "已停用",
    "未配置 AppID",
    "invalid ip",
    "not in whitelist",
    "invalid appid",
    "invalid appsecret",
    "IP 不在公众号白名单",
)


def _is_permanent_account_issue(issue: str) -> bool:
    """配置类问题（未设置/停用/凭证或 IP 白名单错误）才自动停用定时任务，瞬时网络错误只跳过本次。"""
    text = str(issue or "")
    return any(marker in text for marker in _PERMANENT_ACCOUNT_ISSUE_MARKERS)


def _notify_schedule_alert(
    db: Session,
    row: "WechatDraftSchedule",
    account: Optional[WechatAccount],
    message: str,
) -> None:
    """定时草稿失败或自动停用时发送邮件报警（默认 23144229716@qq.com）。

    调度器每天每个定时任务只会触发一次，因此无需额外去重；手动/HTTP 触发不在此报警。
    """
    from backend.app.services.wechat import alert_mailer

    label = (account.name if account is not None else "") or f"账号 #{row.account_id}"
    app_id = (account.app_id if account is not None else "") or "-"
    stopped = row.enabled is False
    state = "已自动停用定时任务" if stopped else "执行失败"
    subject = f"【SQ 定时草稿】{label} {state}"
    body = (
        f"定时任务：#{row.id}（账号 {label} / {app_id}）\n"
        f"每日执行时间：{row.generate_time}\n"
        f"结果：{state}\n"
        f"详情：{message}\n"
        f"时间：{shanghai_now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    )
    alert_mailer.send_alert_async(subject, body)


def run_schedule(db: Session, row: "WechatDraftSchedule", *, task_name: str = "scheduled_draft") -> dict[str, Any]:
    """执行一次定时草稿生成并写任务日志。"""
    import time as _time

    from backend.app.models import WechatDraftTaskLog, WechatDraftTemplate

    started = _time.monotonic()
    account = db.get(WechatAccount, row.account_id)
    user = db.get(User, row.user_id)
    status = "failed"
    message = "公众号或用户不存在"
    draft_id: Optional[int] = None
    business_day = normalize_business_day()
    subtitle_note = ""
    qr_scene = ""
    account_issue = _schedule_account_issue(db, account) if user is not None else ""
    if user is None:
        message = "定时任务所属用户不存在"
    elif account_issue:
        # 未设置对应公众号或公众号不可用：不执行定时生成；定时任务自动停用并邮件报警
        status = "skipped"
        message = f"未设置可用的对应公众号，已跳过定时生成：{account_issue}"
        if task_name == "scheduled_draft":
            if _is_permanent_account_issue(account_issue):
                row.enabled = False
            _notify_schedule_alert(db, row, account, message)
    else:
        try:
            items = _schedule_items(db, user, row, business_day=business_day)
            if not items:
                raise WechatError(-1, "当日无可用图片")
            config = get_draft_config(db, account)
            template = db.get(WechatDraftTemplate, row.template_id) if row.template_id else None
            title_source = row.title_template or (template.title_template if template else "") or "每日精选{date}"
            base_title = render_title_template(title_source, business_day=business_day)
            preview_urls: list[str] = []
            for item in items[:3]:
                url = str(item.get("url") or "")
                if url:
                    preview_urls.append(url)
                elif item.get("asset_id"):
                    asset = db.get(NoteAsset, int(item["asset_id"]))
                    if asset is not None:
                        from backend.app.services.wechat.sources import _display_url

                        preview_urls.append(_display_url(asset))
            template_blocks = None
            layout = row.layout
            columns = row.columns
            if template is not None:
                if template.blocks:
                    template_blocks = list(template.blocks)
                if template.layout:
                    layout = template.layout
                if template.columns:
                    columns = int(template.columns)
            draft = create_from_image_items(
                db,
                account,
                user,
                items=items,
                layout=layout,
                columns=columns,
                title=base_title,
                description="",
                strategy=config.get("strategy") if isinstance(config.get("strategy"), dict) else None,
                submit=bool(row.submit),
                template_blocks=template_blocks,
                business_day=business_day,
                preferred_qrcode_id=row.qrcode_id,
                qr_mode=row.qr_mode or "auto",
                qr_material_id=row.qr_material_id,
            )
            draft_id = draft.id
            status = "success"
            final_title = str(getattr(draft, "title", "") or "")
            if not final_title:
                try:
                    if draft.articles:
                        final_title = str(draft.articles[0].title or "")
                except Exception:  # noqa: BLE001
                    final_title = ""
            qr_label = "manual" if (row.qr_mode or "auto") == "manual" else (qr_scene or "dated")
            if (row.qr_mode or "auto") == "manual" and row.qr_material_id:
                qr_label = f"manual#{row.qr_material_id}"
            message = (
                f"已生成草稿 #{draft.id}，共 {draft.article_count} 篇；"
                f"day={business_day} title={final_title} qr={qr_label}"
            )
        except WechatError as exc:
            db.rollback()
            message = str(exc)
        except Exception as exc:
            db.rollback()
            message = f"生成失败：{exc}"
        if status == "failed" and task_name == "scheduled_draft":
            _notify_schedule_alert(db, row, account, message)
    duration_ms = int((_time.monotonic() - started) * 1000)
    row.last_run_date = shanghai_now().strftime("%Y-%m-%d")
    row.last_status = status
    row.last_message = message[:500]
    db.add(
        WechatDraftTaskLog(
            account_id=row.account_id,
            task_name=task_name,
            status=status,
            message=message[:1000],
            duration_ms=duration_ms,
            draft_id=draft_id,
        )
    )
    db.commit()
    return {"status": status, "message": message, "draft_id": draft_id, "duration_ms": duration_ms}


def run_due_schedules(db: Session) -> int:
    """扫描并执行到点的定时生成任务，返回执行数量。"""
    from backend.app.models import WechatDraftSchedule

    now = shanghai_now()
    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")
    rows = db.scalars(
        select(WechatDraftSchedule).where(
            WechatDraftSchedule.enabled.is_(True),
            WechatDraftSchedule.generate_time == current_time,
            WechatDraftSchedule.last_run_date != today,
        )
    ).all()
    count = 0
    for row in rows:
        row.last_run_date = today
        db.commit()
        run_schedule(db, row)
        count += 1
    return count


def list_task_logs(
    db: Session,
    user: User,
    *,
    account_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    from sqlalchemy import func

    from backend.app.models import WechatDraftTaskLog

    statement = select(WechatDraftTaskLog, WechatAccount).join(
        WechatAccount, WechatAccount.id == WechatDraftTaskLog.account_id
    )
    if user.role != "admin":
        statement = statement.where(WechatAccount.user_id == user.id)
    if account_id:
        statement = statement.where(WechatDraftTaskLog.account_id == account_id)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(WechatDraftTaskLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": log.id,
                "account_id": log.account_id,
                "account_name": account.name or account.app_id,
                "task_name": log.task_name,
                "status": log.status,
                "message": log.message,
                "duration_ms": log.duration_ms,
                "draft_id": log.draft_id,
                "execution_time": log.execution_time.isoformat() if log.execution_time else None,
            }
            for log, account in rows
        ],
    }


def template_to_dict(row: "WechatDraftTemplate") -> dict[str, Any]:
    return {
        "id": row.id,
        "account_id": row.account_id,
        "user_id": row.user_id,
        "name": row.name or "",
        "layout": row.layout or "big_multi",
        "columns": row.columns or 3,
        "title_template": row.title_template or "",
        "blocks": row.blocks or [],
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_templates(
    db: Session,
    user: User,
    *,
    account_id: Optional[int] = None,
) -> dict[str, Any]:
    from backend.app.models import WechatDraftTemplate

    statement = select(WechatDraftTemplate)
    if user.role != "admin":
        statement = statement.where(WechatDraftTemplate.user_id == user.id)
    if account_id:
        statement = statement.where(WechatDraftTemplate.account_id == account_id)
    rows = db.scalars(statement.order_by(WechatDraftTemplate.id.desc())).all()
    return {"items": [template_to_dict(row) for row in rows]}


def save_template(
    db: Session,
    account: WechatAccount,
    user: User,
    payload: dict[str, Any],
    *,
    template_id: Optional[int] = None,
) -> dict[str, Any]:
    from backend.app.models import WechatDraftTemplate

    row = db.get(WechatDraftTemplate, template_id) if template_id else None
    if row is not None and row.account_id != account.id:
        raise WechatError(-1, "模板不存在")
    if row is None:
        row = WechatDraftTemplate(account_id=account.id, user_id=user.id)
        db.add(row)
    row.name = str(payload.get("name") or "未命名模板")[:128]
    row.layout = str(payload.get("layout") or "big_multi")[:16]
    row.columns = max(2, min(4, int(payload.get("columns") or 3)))
    row.title_template = str(payload.get("title_template") or "")[:128]
    blocks = payload.get("blocks")
    row.blocks = blocks if isinstance(blocks, list) else []
    db.commit()
    db.refresh(row)
    return template_to_dict(row)


def delete_template(db: Session, user: User, template_id: int) -> None:
    from backend.app.models import WechatDraftSchedule, WechatDraftTemplate

    row = db.get(WechatDraftTemplate, template_id)
    if row is None or (user.role != "admin" and row.user_id != user.id):
        raise WechatError(-1, "模板不存在")
    schedules = db.scalars(
        select(WechatDraftSchedule).where(WechatDraftSchedule.template_id == template_id)
    ).all()
    for schedule in schedules:
        schedule.template_id = None
    db.delete(row)
    db.commit()


def start_draft_schedule_scheduler(interval_seconds: int = 60):
    """启动定时生成草稿的后台线程，返回停止信号。"""
    import threading

    stop_event = threading.Event()

    def _loop() -> None:
        from backend.app.core.database import SessionLocal

        while not stop_event.is_set():
            try:
                db = SessionLocal()
                try:
                    run_due_schedules(db)
                finally:
                    db.close()
            except Exception as exc:
                logger.warning(f"draft schedule loop failed: {exc}")
            stop_event.wait(max(10, interval_seconds))

    thread = threading.Thread(target=_loop, name="wechat-draft-schedule", daemon=True)
    thread.start()
    return stop_event


def shutdown_draft_schedule_scheduler(stop_event) -> None:
    if stop_event is not None:
        stop_event.set()
