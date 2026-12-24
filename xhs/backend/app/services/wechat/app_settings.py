from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import WechatAppSetting, WechatReaderDoc
from backend.app.services.wechat import content_files, pdf_crypto

# 不再内置硬编码默认密码；如需初始默认值，通过环境变量显式注入。
DEFAULT_READER_PDF_PASSWORD = os.environ.get("READER_PDF_DEFAULT_PASSWORD", "").strip()
MAX_PASSWORD_LENGTH = 64


def _row(db: Session) -> WechatAppSetting | None:
    return db.get(WechatAppSetting, 1)


def get_reader_pdf_password(db: Session) -> str:
    row = _row(db)
    value = str(row.reader_pdf_password or "").strip() if row is not None else ""
    return value or DEFAULT_READER_PDF_PASSWORD


def get_settings(db: Session) -> dict[str, Any]:
    password = get_reader_pdf_password(db)
    return {
        "reader_pdf_password": password,
        "default_reader_pdf_password": DEFAULT_READER_PDF_PASSWORD,
        "using_default": bool(password) and password == DEFAULT_READER_PDF_PASSWORD,
    }


def _write_temp(path: Path, data: bytes) -> Path:
    fd, name = tempfile.mkstemp(prefix=".pdfenc_", suffix=".tmp", dir=str(path.parent))
    temp_path = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except Exception:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise
    return temp_path


def _local_reader_rows(db: Session) -> list[tuple[WechatReaderDoc, Path]]:
    rows = db.scalars(select(WechatReaderDoc).where(WechatReaderDoc.kind == "pdf")).all()
    result: list[tuple[WechatReaderDoc, Path]] = []
    for row in rows:
        path = content_files.material_path_from_url(row.file_url or "")
        if path is not None and path.exists():
            result.append((row, path))
    return result


def _reencrypt_local_reader_pdfs(
    db: Session, old_password: str, new_password: str
) -> dict[str, int]:
    staged: list[tuple[Path, Path]] = []
    updated = 0
    skipped = 0
    try:
        for row, path in _local_reader_rows(db):
            original = path.read_bytes()
            try:
                converted = pdf_crypto.reencrypt_pdf(original, old_password, new_password)
            except pdf_crypto.PdfCryptoError as exc:
                raise ValueError(f"文档「{row.title or row.id}」{exc}") from exc
            if converted == original:
                skipped += 1
                continue
            staged.append((path, _write_temp(path, converted)))
            updated += 1
        for path, temp_path in staged:
            os.replace(temp_path, path)
        staged = []
    finally:
        for _, temp_path in staged:
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except OSError:
                pass
    return {"reencrypted": updated, "skipped": skipped}


def set_reader_pdf_password(db: Session, password: str) -> dict[str, Any]:
    new_password = str(password or "").strip()
    if not new_password:
        raise ValueError("PDF 密码不能为空")
    if len(new_password) > MAX_PASSWORD_LENGTH:
        raise ValueError("PDF 密码不能超过 64 位")
    old_password = get_reader_pdf_password(db)
    result: dict[str, int] = {"reencrypted": 0, "skipped": 0}
    if new_password != old_password:
        result = _reencrypt_local_reader_pdfs(db, old_password, new_password)
    row = _row(db)
    if row is None:
        row = WechatAppSetting(id=1, reader_pdf_password=new_password)
        db.add(row)
    else:
        row.reader_pdf_password = new_password
    db.commit()
    data = get_settings(db)
    data.update(result)
    return data


def ensure_reader_pdfs_encrypted(db: Session) -> dict[str, Any]:
    """历史数据兜底：把本地已上传的 PDF 全部纳入当前密码加密，已有密码匹配则跳过。"""
    password = get_reader_pdf_password(db)
    staged: list[tuple[Path, Path]] = []
    encrypted = 0
    skipped = 0
    failed: list[str] = []
    try:
        for row, path in _local_reader_rows(db):
            original = path.read_bytes()
            try:
                prepared = pdf_crypto.prepare_upload_pdf(original, password)
            except pdf_crypto.PdfCryptoError:
                failed.append(str(row.title or row.id))
                continue
            if prepared == original:
                skipped += 1
                continue
            staged.append((path, _write_temp(path, prepared)))
            encrypted += 1
        for path, temp_path in staged:
            os.replace(temp_path, path)
        staged = []
    finally:
        for _, temp_path in staged:
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except OSError:
                pass
    return {"encrypted": encrypted, "skipped": skipped, "failed": failed}
