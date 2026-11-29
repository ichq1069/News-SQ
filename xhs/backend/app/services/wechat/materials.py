from __future__ import annotations

import imghdr
import io
import ipaddress
import socket
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from PIL import Image, UnidentifiedImageError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import User, WechatAccount, WechatDraft, WechatMaterial
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError

IMAGE_MAX_BYTES = 10 * 1024 * 1024
VIDEO_MAX_BYTES = 20 * 1024 * 1024
VOICE_MAX_BYTES = 2 * 1024 * 1024
CONTENT_IMAGE_MAX_BYTES = 10 * 1024 * 1024

MIME_BY_KIND = {
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "bmp": "image/bmp",
}

GENERIC_BINARY_TYPES = {
    "application/octet-stream",
    "binary/octet-stream",
    "application/binary",
    "application/x-binary",
}


def detect_image_kind(content: bytes) -> str:
    kind = imghdr.what(None, h=content[:32])
    if kind not in MIME_BY_KIND:
        raise WechatError(-1, "仅支持 JPG、PNG、GIF、BMP 图片")
    return kind


def _convert_to_wechat_image(content: bytes, filename: str) -> tuple[bytes, str, str]:
    """Transcode formats WeChat rejects (e.g. WebP) into PNG or JPEG.

    Returns the converted bytes, a filename with the matching extension and the
    detected image kind.
    """
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            has_alpha = image.mode in ("RGBA", "LA") or (
                image.mode == "P" and "transparency" in image.info
            )
            buffer = io.BytesIO()
            if has_alpha:
                kind, ext = "png", "png"
                if image.mode != "RGBA":
                    image = image.convert("RGBA")
                image.save(buffer, "PNG", optimize=True)
            else:
                kind, ext = "jpeg", "jpg"
                if image.mode != "RGB":
                    image = image.convert("RGB")
                image.save(buffer, "JPEG", quality=90, optimize=True)
            data = buffer.getvalue()
            if len(data) > IMAGE_MAX_BYTES and kind == "png":
                buffer = io.BytesIO()
                background = Image.new("RGB", image.size, (255, 255, 255))
                background.paste(image.convert("RGBA"), mask=image.convert("RGBA").split()[-1])
                background.save(buffer, "JPEG", quality=90, optimize=True)
                data, kind, ext = buffer.getvalue(), "jpeg", "jpg"
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise WechatError(-1, "无法识别图片格式，请使用 JPG、PNG、GIF、BMP 图片") from exc
    stem = Path(filename).stem if filename else "image"
    return data, f"{stem}.{ext}", kind


def upload_material(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    filename: str,
    content: bytes,
    usage: str = "cover",
    media_type: str = "image",
    title: str = "",
    introduction: str = "",
) -> WechatMaterial:
    if not content:
        raise WechatError(-1, "上传内容为空")
    usage = usage if usage in ("cover", "content", "newspic") else "cover"
    media_type = media_type if media_type in ("image", "thumb", "video", "voice") else "image"
    media_id = ""
    wx_url = ""
    width = 0
    height = 0

    if media_type == "image":
        kind = imghdr.what(None, h=content[:32])
        if kind not in MIME_BY_KIND:
            content, filename, kind = _convert_to_wechat_image(content, filename)
        content_type = MIME_BY_KIND[kind]
        # normalize extension so WeChat never sees a mismatched file type hint
        ext = {"jpeg": "jpg", "png": "png", "gif": "gif", "bmp": "bmp"}.get(kind, "jpg")
        stem = Path(filename).stem if filename else "image"
        filename = f"{stem}.{ext}"
        if usage == "content":
            if len(content) > CONTENT_IMAGE_MAX_BYTES:
                raise WechatError(-1, "正文图片不能超过 10MB")
            result = WechatClient(db, account).upload(
                "/cgi-bin/media/uploadimg",
                filename=filename or f"content.{kind}",
                content=content,
                content_type=content_type,
            )
            wx_url = str(result.get("url") or "")
            if not wx_url:
                raise WechatError(-1, "微信未返回正文图片 URL")
        else:
            if len(content) > IMAGE_MAX_BYTES:
                raise WechatError(-1, "图片不能超过 10MB")
            result = WechatClient(db, account).upload(
                "/cgi-bin/material/add_material",
                filename=filename or f"image.{kind}",
                content=content,
                content_type=content_type,
                params={"type": "image"},
            )
            media_id = str(result.get("media_id") or "")
            wx_url = str(result.get("url") or "")
            if not media_id:
                raise WechatError(-1, "微信未返回图片 media_id")
    elif media_type == "video":
        if len(content) > VIDEO_MAX_BYTES:
            raise WechatError(-1, "视频不能超过 20MB")
        result = WechatClient(db, account).upload(
            "/cgi-bin/material/add_material",
            filename=filename or "video.mp4",
            content=content,
            content_type="video/mp4",
            data={"description": f'{{"title":"{title or "视频"}","introduction":"{introduction}"}}'},
            params={"type": "video"},
        )
        media_id = str(result.get("media_id") or "")
        if not media_id:
            raise WechatError(-1, "微信未返回视频 media_id")
    else:
        if len(content) > VOICE_MAX_BYTES:
            raise WechatError(-1, "语音不能超过 2MB")
        result = WechatClient(db, account).upload(
            "/cgi-bin/material/add_material",
            filename=filename or "voice.mp3",
            content=content,
            content_type="audio/mpeg",
            params={"type": "voice"},
        )
        media_id = str(result.get("media_id") or "")
        if not media_id:
            raise WechatError(-1, "微信未返回语音 media_id")

    material = WechatMaterial(
        account_id=account.id,
        user_id=user.id,
        media_id=media_id,
        media_type=media_type,
        usage=usage,
        source_url="",
        wx_url=wx_url,
        filename=filename,
        file_size=len(content),
        width=width,
        height=height,
        status="active",
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material


def list_materials(
    db: Session,
    user: User,
    *,
    account_id: Optional[int] = None,
    media_type: Optional[str] = None,
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    statement = select(WechatMaterial).where(WechatMaterial.status == "active")
    if user.role != "admin":
        statement = statement.where(WechatMaterial.user_id == user.id)
    if account_id:
        statement = statement.where(WechatMaterial.account_id == account_id)
    if media_type:
        statement = statement.where(WechatMaterial.media_type == media_type)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatMaterial.id.desc())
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
                "media_type": row.media_type,
                "usage": row.usage,
                "wx_url": row.wx_url,
                "filename": row.filename,
                "file_size": row.file_size,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
    }


def material_reference_count(db: Session, material: WechatMaterial) -> int:
    if not material.media_id:
        return 0
    count = 0
    for draft in db.scalars(select(WechatDraft).where(WechatDraft.deleted_at.is_(None))).all():
        payload = draft.payload_json or {}
        if material.media_id in str(payload):
            count += 1
    return count


def delete_material(db: Session, account: WechatAccount, material: WechatMaterial) -> None:
    if material.media_id:
        WechatClient(db, account).post(
            "/cgi-bin/material/del_material", {"media_id": material.media_id}
        )
    material.status = "deleted"
    db.commit()


def _validate_remote_image_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise WechatError(-1, "仅支持 http/https 图片地址")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise WechatError(-1, f"图片域名解析失败: {exc}") from exc
    for info in addresses:
        host = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise WechatError(-1, "图片地址不允许访问内网资源")


def _download_remote_image(url: str) -> tuple[bytes, str]:
    _validate_remote_image_url(url)
    headers: dict[str, str] = {}
    host = (url.split("/")[2].lower() if "//" in url else "")
    if "mmbiz.qpic." in host:
        headers = {
            "Referer": "https://mp.weixin.qq.com/",
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
                "Mobile/15E148 Safari/604.1"
            ),
        }
    try:
        with httpx.stream("GET", url, timeout=45, follow_redirects=True, headers=headers) as response:
            if response.status_code != 200:
                raise WechatError(-1, f"下载图片失败: HTTP {response.status_code}")
            content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            if (
                content_type
                and not content_type.startswith("image/")
                and content_type not in GENERIC_BINARY_TYPES
            ):
                raise WechatError(-1, f"远程文件不是图片: {content_type}")
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > 10 * 1024 * 1024:
                    raise WechatError(-1, "图片超过 10MB 限制")
            return bytes(body), content_type
    except WechatError:
        raise
    except Exception as exc:
        raise WechatError(-1, f"下载图片失败: {exc}", retryable=True) from exc


def upload_material_from_url(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    url: str,
    usage: str = "cover",
    filename: str = "",
    media_type: str = "image",
) -> WechatMaterial:
    if not url:
        raise WechatError(-1, "图片地址不能为空")
    existing = db.scalar(
        select(WechatMaterial).where(
            WechatMaterial.account_id == account.id,
            WechatMaterial.source_url == url,
            WechatMaterial.usage == usage,
            WechatMaterial.status == "active",
        )
    )
    if existing is not None:
        return existing
    content, _ = _download_remote_image(url)
    name = filename.strip() or Path(url.split("?", 1)[0]).name or "image.jpg"
    material = upload_material(
        db,
        account,
        user,
        filename=name,
        content=content,
        usage=usage,
        media_type=media_type,
    )
    material.source_url = url
    db.commit()
    db.refresh(material)
    return material
