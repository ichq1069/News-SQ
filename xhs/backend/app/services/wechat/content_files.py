from __future__ import annotations

import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from uuid import uuid4

from backend.app.core.config import get_settings
from backend.app.services.wechat import album_links as link_service

MATERIAL_DIR_NAME = "materials"
MAX_MATERIAL_BYTES = 50 * 1024 * 1024
READER_EXTS = {".pdf"}
PICKUP_EXTS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".txt",
    ".zip",
    ".rar",
    ".7z",
    ".epub",
}


class MaterialError(ValueError):
    pass


def material_dir() -> Path:
    return Path(get_settings().qtb_uploads_dir) / MATERIAL_DIR_NAME


def save_material(
    content: bytes,
    filename: str,
    *,
    allowed_exts: set[str],
    max_bytes: int = MAX_MATERIAL_BYTES,
    pdf_magic: bool = False,
) -> dict[str, object]:
    if not content:
        raise MaterialError("文件内容为空")
    if len(content) > max_bytes:
        raise MaterialError(f"文件不能超过 {max_bytes // (1024 * 1024)}MB")
    original = os.path.basename(str(filename or "").replace("\\", "/")).strip()[:200] or "file"
    ext = os.path.splitext(original)[1].lower()
    if ext not in allowed_exts:
        raise MaterialError("不支持的文件类型")
    if pdf_magic and not content.startswith(b"%PDF"):
        raise MaterialError("PDF 文件格式不正确")
    target_dir = material_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid4().hex}{ext}"
    (target_dir / stored).write_bytes(content)
    return {
        "url": f"/uploads/{MATERIAL_DIR_NAME}/{stored}",
        "file_name": original,
        "file_size": len(content),
    }


def material_path_from_url(value: str) -> Optional[Path]:
    """把 /uploads/materials/... 形式（含绝对 URL）解析为本地磁盘路径；外部地址返回 None。"""
    raw = str(value or "").strip()
    if not raw:
        return None
    path = raw
    if raw.startswith("http://") or raw.startswith("https://"):
        path = urlparse(raw).path or ""
    path = path.split("?", 1)[0].split("#", 1)[0]
    prefix = f"/uploads/{MATERIAL_DIR_NAME}/"
    if not path.startswith(prefix):
        return None
    name = path[len(prefix):]
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        return None
    base = material_dir().resolve()
    candidate = (base / name).resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        return None
    return candidate


def abs_media_url(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if raw.startswith("/"):
        base = link_service.public_base()
        return f"{base}{raw}" if base else raw
    return raw
