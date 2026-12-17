from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.models import WechatReaderDoc
from backend.app.services.wechat import content_files

KINDS = ("pdf", "article")
MAX_CONTENT_CHARS = 200_000


def _iso(value: Any) -> str:
    return value.isoformat() if value else ""


def serialize_admin(row: WechatReaderDoc) -> dict[str, Any]:
    return {
        "id": row.id,
        "kind": row.kind or "article",
        "title": row.title or "",
        "summary": row.summary or "",
        "cover_url": content_files.abs_media_url(row.cover_url),
        "category": row.category or "",
        "content_html": row.content_html or "",
        "file_url": content_files.abs_media_url(row.file_url),
        "file_name": row.file_name or "",
        "file_size": int(row.file_size or 0),
        "enabled": bool(row.enabled),
        "sort_order": int(row.sort_order or 0),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def serialize_public_list(row: WechatReaderDoc) -> dict[str, Any]:
    return {
        "id": row.id,
        "kind": row.kind or "article",
        "title": row.title or "",
        "summary": row.summary or "",
        "cover_url": content_files.abs_media_url(row.cover_url),
        "category": row.category or "",
        "file_name": row.file_name or "",
        "file_size": int(row.file_size or 0),
        "updated_at": _iso(row.updated_at),
    }


def serialize_public_detail(row: WechatReaderDoc) -> dict[str, Any]:
    data = serialize_public_list(row)
    if (row.kind or "article") == "pdf":
        data["file_url"] = content_files.abs_media_url(row.file_url)
        data["content_html"] = ""
    else:
        data["content_html"] = row.content_html or ""
        data["file_url"] = ""
    return data


def _text(payload: dict[str, Any], key: str, limit: int, default: str = "") -> str:
    if key in payload and payload.get(key) is not None:
        return str(payload.get(key) or "").strip()[:limit]
    return default


def _clean(payload: dict[str, Any], current: Optional[WechatReaderDoc] = None) -> dict[str, Any]:
    src = payload if isinstance(payload, dict) else {}
    kind = str(src.get("kind") if "kind" in src else (current.kind if current else "article") or "article").strip().lower()
    if kind not in KINDS:
        raise ValueError("文档类型仅支持 PDF 或图文文章")
    title = _text(src, "title", 128, current.title if current else "")
    if not title:
        raise ValueError("请填写标题")
    summary = _text(src, "summary", 500, current.summary if current else "")
    cover_url = _text(src, "cover_url", 512, current.cover_url if current else "")
    category = _text(src, "category", 64, current.category if current else "")
    content_html = str(
        src.get("content_html") if "content_html" in src and src.get("content_html") is not None
        else (current.content_html if current else "") or ""
    ).strip()
    if len(content_html) > MAX_CONTENT_CHARS:
        raise ValueError("文章内容过长")
    file_url = _text(src, "file_url", 512, current.file_url if current else "")
    file_name = _text(src, "file_name", 255, current.file_name if current else "")
    file_size_raw = src.get("file_size") if "file_size" in src else (current.file_size if current else 0)
    try:
        file_size = max(0, int(file_size_raw or 0))
    except (TypeError, ValueError):
        file_size = 0
    enabled = bool(src.get("enabled", current.enabled if current else True))
    sort_raw = src.get("sort_order") if "sort_order" in src else (current.sort_order if current else 0)
    try:
        sort_order = max(-1_000_000, min(1_000_000, int(sort_raw or 0)))
    except (TypeError, ValueError):
        sort_order = 0
    if kind == "pdf":
        if not file_url:
            raise ValueError("PDF 文档需要先上传文件或填写文件地址")
        content_html = ""
    else:
        if not content_html:
            raise ValueError("图文文章需要填写内容")
        file_url = ""
        file_name = ""
        file_size = 0
    return {
        "kind": kind,
        "title": title,
        "summary": summary,
        "cover_url": cover_url,
        "category": category,
        "content_html": content_html,
        "file_url": file_url,
        "file_name": file_name,
        "file_size": file_size,
        "enabled": enabled,
        "sort_order": sort_order,
    }


def list_admin(db: Session) -> dict[str, Any]:
    rows = db.scalars(
        select(WechatReaderDoc).order_by(WechatReaderDoc.sort_order.desc(), WechatReaderDoc.id.desc())
    ).all()
    return {"items": [serialize_admin(row) for row in rows]}


def create_admin(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    data = _clean(payload)
    row = WechatReaderDoc(**data)
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_admin(row)


def update_admin(db: Session, doc_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.get(WechatReaderDoc, int(doc_id))
    if row is None:
        raise ValueError("文档不存在")
    data = _clean(payload, row)
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return serialize_admin(row)


def delete_admin(db: Session, doc_id: int) -> dict[str, Any]:
    row = db.get(WechatReaderDoc, int(doc_id))
    if row is None:
        raise ValueError("文档不存在")
    db.execute(delete(WechatReaderDoc).where(WechatReaderDoc.id == row.id))
    db.commit()
    return {"ok": True, "id": int(doc_id)}


def list_public(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WechatReaderDoc)
        .where(WechatReaderDoc.enabled.is_(True))
        .order_by(WechatReaderDoc.sort_order.desc(), WechatReaderDoc.id.desc())
    ).all()
    return [serialize_public_list(row) for row in rows]


def get_public(db: Session, doc_id: int) -> dict[str, Any]:
    row = db.get(WechatReaderDoc, int(doc_id))
    if row is None or not row.enabled:
        raise ValueError("文档不存在或已下架")
    return serialize_public_detail(row)
