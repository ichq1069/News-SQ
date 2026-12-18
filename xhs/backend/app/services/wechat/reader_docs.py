from __future__ import annotations

import hashlib
import io
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.models import WechatReaderDoc
from backend.app.services.wechat import app_settings, content_files, pdf_crypto

KINDS = ("pdf", "article")
MAX_CONTENT_CHARS = 200_000
MAX_PDF_BYTES = content_files.MAX_MATERIAL_BYTES
DECRYPT_CACHE_DIR_NAME = "newsqt_reader_pdf_cache"
DECRYPT_CACHE_MAX_AGE = 12 * 3600
DECRYPT_CACHE_MAX_FILES = 8
PDF_META_CACHE_MAX = 64
_PDF_META_CACHE: dict[str, dict[str, Any]] = {}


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


def _atomic_write(path, data: bytes) -> None:
    fd, name = tempfile.mkstemp(prefix=".pdf_", suffix=".tmp", dir=str(path.parent))
    temp_path = path.__class__(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def _ensure_pdf_encrypted(
    db: Session, file_url: str, file_name: str
) -> tuple[str, str, int]:
    """确保 PDF 以本地文件 + 当前 APP 密码加密存储；外部地址会下载后加密转存。"""
    password = app_settings.get_reader_pdf_password(db)
    path = content_files.material_path_from_url(file_url)
    if path is not None:
        if not path.exists():
            raise ValueError("PDF 文件不存在")
        original = path.read_bytes()
        try:
            prepared = pdf_crypto.prepare_upload_pdf(original, password)
        except pdf_crypto.PdfCryptoError as exc:
            raise ValueError(str(exc)) from exc
        if prepared != original:
            _atomic_write(path, prepared)
        return file_url, file_name, len(prepared)
    content = _load_pdf_content(file_url)
    try:
        prepared = pdf_crypto.prepare_upload_pdf(content, password)
    except pdf_crypto.PdfCryptoError as exc:
        raise ValueError(str(exc)) from exc
    name = str(file_name or "").strip()
    if not name:
        name = os.path.basename(urlparse(str(file_url or "")).path or "") or "document.pdf"
    if not name.lower().endswith(".pdf"):
        name = name + ".pdf"
    try:
        saved = content_files.save_material(
            prepared, name, allowed_exts=content_files.READER_EXTS, pdf_magic=True
        )
    except content_files.MaterialError as exc:
        raise ValueError(str(exc)) from exc
    return (
        content_files.abs_media_url(str(saved.get("url") or "")),
        str(saved.get("file_name") or name),
        int(saved.get("file_size") or len(prepared)),
    )


def create_admin(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    data = _clean(payload)
    if data["kind"] == "pdf":
        file_url, file_name, file_size = _ensure_pdf_encrypted(
            db, data["file_url"], data["file_name"]
        )
        data["file_url"] = file_url
        data["file_name"] = file_name
        data["file_size"] = file_size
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
    if data["kind"] == "pdf":
        file_url, file_name, file_size = _ensure_pdf_encrypted(
            db, data["file_url"], data["file_name"]
        )
        data["file_url"] = file_url
        data["file_name"] = file_name
        data["file_size"] = file_size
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


def _extract_pdf_meta(data: bytes) -> dict[str, Any]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return {"page_count": 0, "toc": []}
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = len(reader.pages)
        toc: list[dict[str, Any]] = []

        def walk(items: Any, depth: int = 0) -> None:
            for item in items or []:
                if isinstance(item, list):
                    walk(item, depth + 1)
                    continue
                title = str(getattr(item, "title", "") or "").strip()
                if not title:
                    continue
                try:
                    page_index = int(reader.get_destination_page_number(item))
                except Exception:
                    page_index = 0
                if pages > 0:
                    page_index = max(0, min(pages - 1, page_index))
                toc.append(
                    {
                        "title": title[:120],
                        "page_index": page_index,
                        "depth": max(0, min(4, depth)),
                    }
                )
                if len(toc) >= 300:
                    return

        walk(getattr(reader, "outline", None) or [])
        return {"page_count": pages, "toc": toc}
    except Exception:
        return {"page_count": 0, "toc": []}


def get_pdf_meta(db: Session, row: WechatReaderDoc) -> dict[str, Any]:
    updated = row.updated_at.isoformat() if row.updated_at else ""
    cache_key = f"{row.id}:{updated}:{row.file_url or ''}:{int(row.file_size or 0)}"
    cached = _PDF_META_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        data, _ = read_pdf_bytes(db, int(row.id))
        meta = _extract_pdf_meta(data)
    except Exception:
        meta = {"page_count": 0, "toc": []}
    if len(_PDF_META_CACHE) >= PDF_META_CACHE_MAX:
        try:
            _PDF_META_CACHE.pop(next(iter(_PDF_META_CACHE)))
        except (StopIteration, KeyError):
            pass
    _PDF_META_CACHE[cache_key] = meta
    return meta


def get_public(db: Session, doc_id: int) -> dict[str, Any]:
    row = db.get(WechatReaderDoc, int(doc_id))
    if row is None or not row.enabled:
        raise ValueError("文档不存在或已下架")
    data = serialize_public_detail(row)
    if (row.kind or "article") == "pdf":
        data.update(get_pdf_meta(db, row))
    return data


def _load_pdf_content(file_url: str) -> bytes:
    path = content_files.material_path_from_url(file_url)
    if path is not None:
        if not path.exists():
            raise ValueError("PDF 文件不存在")
        return path.read_bytes()
    raw = str(file_url or "").strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        request = Request(raw, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urlopen(request, timeout=20) as response:  # noqa: S310
                content = response.read(MAX_PDF_BYTES + 1)
        except Exception as exc:
            raise ValueError("PDF 文件读取失败") from exc
        if len(content) > MAX_PDF_BYTES:
            raise ValueError("PDF 文件过大")
        return content
    raise ValueError("PDF 文件地址无效")


def _prune_decrypt_cache(cache_dir: Path, keep_name: str = "") -> None:
    try:
        entries: list[tuple[float, Path]] = []
        now = time.time()
        for item in cache_dir.iterdir():
            if not item.is_file() or item.name == keep_name:
                continue
            try:
                stat = item.stat()
            except OSError:
                continue
            if now - stat.st_mtime > DECRYPT_CACHE_MAX_AGE:
                try:
                    item.unlink()
                except OSError:
                    pass
                continue
            entries.append((stat.st_mtime, item))
        entries.sort(key=lambda pair: pair[0])
        while len(entries) > DECRYPT_CACHE_MAX_FILES:
            _, item = entries.pop(0)
            try:
                item.unlink()
            except OSError:
                pass
    except OSError:
        pass


def _decrypt_local_pdf(path: Path, password: str) -> bytes:
    cache_dir = Path(tempfile.gettempdir()) / DECRYPT_CACHE_DIR_NAME
    cache_path: Optional[Path] = None
    try:
        stat = path.stat()
        password_digest = hashlib.sha256(password.encode("utf-8")).hexdigest()[:24]
        raw_key = f"{path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{password_digest}"
        cache_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / f"{cache_key}.pdf"
        if cache_path.exists():
            try:
                cached = cache_path.read_bytes()
                if cached.startswith(b"%PDF"):
                    os.utime(cache_path, None)
                    return cached
            except OSError:
                pass
    except OSError:
        cache_dir = Path(tempfile.gettempdir()) / DECRYPT_CACHE_DIR_NAME
        cache_path = None
    content = path.read_bytes()
    try:
        data = pdf_crypto.decrypt_pdf(content, password)
    except pdf_crypto.PdfCryptoError as exc:
        raise ValueError(str(exc)) from exc
    if cache_path is not None and data.startswith(b"%PDF"):
        temp_path: Optional[Path] = None
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(prefix=".dec_", suffix=".tmp", dir=str(cache_dir))
            temp_path = Path(temp_name)
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(temp_path, cache_path)
            temp_path = None
            _prune_decrypt_cache(cache_dir, keep_name=cache_path.name)
        except OSError:
            pass
        finally:
            if temp_path is not None and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
    return data


def read_pdf_bytes(db: Session, doc_id: int) -> tuple[bytes, str]:
    """读取在线阅读 PDF 并用 APP 模块设置密码在线解密，返回可直接渲染的 PDF 字节。"""
    row = db.get(WechatReaderDoc, int(doc_id))
    if row is None or not row.enabled:
        raise ValueError("文档不存在或已下架")
    if (row.kind or "article") != "pdf":
        raise ValueError("该内容不是 PDF 文档")
    password = app_settings.get_reader_pdf_password(db)
    path = content_files.material_path_from_url(row.file_url or "")
    if path is not None:
        if not path.exists():
            raise ValueError("PDF 文件不存在")
        data = _decrypt_local_pdf(path, password)
    else:
        content = _load_pdf_content(row.file_url or "")
        try:
            data = pdf_crypto.decrypt_pdf(content, password)
        except pdf_crypto.PdfCryptoError as exc:
            raise ValueError(str(exc)) from exc
    return data, row.file_name or f"reader-{row.id}.pdf"
