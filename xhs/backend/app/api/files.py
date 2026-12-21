from __future__ import annotations

from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from backend.app.core.config import get_settings
from backend.app.core.deps import get_current_user
from backend.app.core.signed_url import sign_media_url, verify_media_sig
from backend.app.models import User
from backend.app.services.image_util import compose_cover_image, resize_image_file

router = APIRouter(prefix="/files", tags=["files"])


class ComposeImageRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(default="", max_length=800)
    width: int = Field(default=1080, ge=320, le=2400)
    height: int = Field(default=1440, ge=320, le=3200)
    background_color: str = Field(default="#fafaf8", max_length=16)
    accent_color: str = Field(default="#111111", max_length=16)


class ResizeImageRequest(BaseModel):
    source_file_name: str = Field(min_length=1, max_length=180)
    width: int = Field(default=1080, ge=128, le=2400)
    height: int = Field(default=1440, ge=128, le=3200)
    mode: Literal["cover", "contain"] = "cover"
    format: Literal["png", "jpeg"] = "png"
    quality: int = Field(default=90, ge=40, le=100)


def _export_media_type(file_name: str) -> str:
    if file_name.endswith(".csv"):
        return "text/csv; charset=utf-8"
    return "application/json"


def _media_dir() -> Path:
    return Path(get_settings().storage_dir) / "media"


def _owner_media_prefix(current_user: User) -> str:
    return f"xhs-image-u{current_user.id}-"


def _validate_owner_media_name(file_name: str, current_user: User) -> str:
    if Path(file_name).name != file_name or ".." in file_name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")
    valid_prefixes = (_owner_media_prefix(current_user), f"xhs-asset-u{current_user.id}-", f"xhs-upload-u{current_user.id}-")
    if not file_name.startswith(valid_prefixes):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")
    return file_name


def _media_type(file_name: str) -> str:
    lower = file_name.lower()
    if lower.endswith(".jpg") or lower.endswith(".jpeg"):
        return "image/jpeg"
    if lower.endswith(".gif"):
        return "image/gif"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".mp4"):
        return "video/mp4"
    if lower.endswith(".mov"):
        return "video/quicktime"
    return "image/png"


def _serialize_media_file(*, file_name: str, width: int, height: int) -> dict:
    return {
        "file_name": file_name,
        "file_path": str(_media_dir() / file_name),
        "download_url": sign_media_url(file_name),
        "width": width,
        "height": height,
        "media_type": _media_type(file_name),
    }


@router.get("/images")
def list_user_images(current_user: User = Depends(get_current_user)):
    prefix = f"xhs-upload-u{current_user.id}-"
    media_dir = _media_dir()
    image_exts = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
    files = []
    if media_dir.is_dir():
        for f in sorted(media_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.name.startswith(prefix) and f.suffix.lower() in image_exts:
                files.append({"file_name": f.name, "url": sign_media_url(f.name), "size": f.stat().st_size})
    return {"items": files}


@router.delete("/images/{file_name}")
def delete_user_image(file_name: str, current_user: User = Depends(get_current_user)):
    prefix = f"xhs-upload-u{current_user.id}-"
    if Path(file_name).name != file_name or ".." in file_name or not file_name.startswith(prefix):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    file_path = _media_dir() / file_name
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    file_path.unlink()
    return {"file_name": file_name, "status": "deleted"}


@router.post("/images/compose")
def compose_image(payload: ComposeImageRequest, current_user: User = Depends(get_current_user)):
    file_name = f"{_owner_media_prefix(current_user)}{uuid4().hex}.png"
    output_path = _media_dir() / file_name
    compose_cover_image(
        output_path=output_path,
        title=payload.title,
        body=payload.body,
        width=payload.width,
        height=payload.height,
        background_color=payload.background_color,
        accent_color=payload.accent_color,
    )
    return _serialize_media_file(file_name=file_name, width=payload.width, height=payload.height)


@router.post("/images/resize")
def resize_image(payload: ResizeImageRequest, current_user: User = Depends(get_current_user)):
    source_file_name = _validate_owner_media_name(payload.source_file_name, current_user)
    source_path = _media_dir() / source_file_name
    if not source_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")

    extension = "jpg" if payload.format == "jpeg" else "png"
    file_name = f"{_owner_media_prefix(current_user)}{uuid4().hex}.{extension}"
    output_path = _media_dir() / file_name
    resize_image_file(
        source_path=source_path,
        output_path=output_path,
        width=payload.width,
        height=payload.height,
        mode=payload.mode,
        image_format=payload.format,
        quality=payload.quality,
    )
    return _serialize_media_file(file_name=file_name, width=payload.width, height=payload.height)


_PUBLIC_MEDIA_FILES = {"wx_pay.png", "zfb_pay.jpg"}


@router.get("/media/{file_name}")
async def download_media(file_name: str, exp: int | None = None, sig: str | None = None):
    if Path(file_name).name != file_name or ".." in file_name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")
    if file_name not in _PUBLIC_MEDIA_FILES and not verify_media_sig(file_name, exp, sig):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Media signature required")
    file_path = _media_dir() / file_name
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")
    return FileResponse(file_path, filename=file_name, media_type=_media_type(file_name))


_REMOTE_IMAGE_HOST_SUFFIXES = (".sinaimg.cn", ".weibo.com", ".weibocdn.com", ".mwfb.cn", ".sinaimg.com")
_REMOTE_IMAGE_MAX_BYTES = 15 * 1024 * 1024


def _remote_image_host_allowed(host: str) -> bool:
    if any(host.endswith(suffix) for suffix in _REMOTE_IMAGE_HOST_SUFFIXES):
        return True
    import os
    from urllib.parse import urlparse

    configured = [
        os.getenv("STB_BASE_URL") or "",
        os.getenv("STB_PUBLIC_BASE") or "https://stb.wo58.cn",
        os.getenv("R2_PUBLIC_URL") or "",
        os.getenv("R2_DOWN_BASE") or "",
    ]
    hosts = {(urlparse(value).hostname or "").lower() for value in configured}
    return host in {item for item in hosts if item}


@router.get("/remote-image")
def remote_image(url: str, exp: int | None = None, sig: str | None = None):
    """Signed proxy for remote images whose local download failed (hotlink protection)."""
    if not verify_media_sig(url, exp, sig):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Remote image signature required")
    from urllib.parse import urlparse

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not _remote_image_host_allowed(host):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Remote host not allowed")
    import requests

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Referer": "https://weibo.com/",
    }
    try:
        upstream = requests.get(url, headers=headers, timeout=(10, 30), stream=True)
        upstream.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Upstream fetch failed: {exc}") from exc
    content_type = (upstream.headers.get("content-type") or "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        upstream.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upstream did not return an image")
    body = bytearray()
    try:
        for chunk in upstream.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            body.extend(chunk)
            if len(body) > _REMOTE_IMAGE_MAX_BYTES:
                raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Remote image too large")
    finally:
        upstream.close()
    return Response(content=bytes(body), media_type=content_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/exports/{file_name}")
def download_export(file_name: str, current_user: User = Depends(get_current_user)):
    if Path(file_name).name != file_name or ".." in file_name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file not found")

    owner_prefixes = (f"xhs-notes-u{current_user.id}-", f"xhs-report-u{current_user.id}-")
    if not file_name.startswith(owner_prefixes):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file not found")

    export_dir = Path(get_settings().storage_dir) / "exports"
    file_path = export_dir / file_name
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file not found")

    return FileResponse(file_path, filename=file_name, media_type=_export_media_type(file_name))


ALLOWED_UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".mov", ".avi", ".mkv"}
MAX_UPLOAD_SIZE = 100 * 1024 * 1024
_UPLOAD_CHUNK_SIZE = 1024 * 1024
_UPLOAD_MAGIC_BYTES = 32


def _upload_magic_matches(ext: str, head: bytes) -> bool:
    ext = ext.lower()
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".gif":
        return head[:6] in (b"GIF87a", b"GIF89a")
    if ext == ".webp":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext in (".mp4", ".mov"):
        return len(head) >= 8 and head[4:8] == b"ftyp"
    if ext == ".avi":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"AVI "
    if ext == ".mkv":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    return False


async def _write_upload_limited(file: UploadFile, output_path: Path, max_bytes: int, ext: str) -> int:
    """Stream an upload to disk while enforcing size and basic file-signature checks."""
    size = 0
    head = bytearray()
    try:
        with output_path.open("wb") as target:
            while True:
                chunk = await file.read(_UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                if len(head) < _UPLOAD_MAGIC_BYTES:
                    head.extend(chunk[: _UPLOAD_MAGIC_BYTES - len(head)])
                size += len(chunk)
                if size > max_bytes:
                    limit_mb = max(1, max_bytes // (1024 * 1024))
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"文件大小超过 {limit_mb}MB 限制",
                    )
                target.write(chunk)
        if not _upload_magic_matches(ext, bytes(head)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="文件内容与扩展名不匹配",
            )
    except BaseException:
        try:
            output_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return size


@router.post("/upload")
async def upload_file(file: UploadFile, current_user: User = Depends(get_current_user)):
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件名不能为空")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"不支持的文件格式: {ext}")

    asset_type = "video" if ext in {".mp4", ".mov", ".avi", ".mkv"} else "image"
    file_name = f"xhs-upload-u{current_user.id}-{uuid4().hex}{ext}"
    media_dir = _media_dir()
    media_dir.mkdir(parents=True, exist_ok=True)
    output_path = media_dir / file_name
    size = await _write_upload_limited(file, output_path, MAX_UPLOAD_SIZE, ext)

    return {
        "file_name": file_name,
        "file_path": str(output_path.resolve()),
        "download_url": sign_media_url(file_name),
        "asset_type": asset_type,
        "size": size,
    }
