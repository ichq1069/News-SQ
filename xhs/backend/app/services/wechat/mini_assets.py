from __future__ import annotations

import io
import re
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from backend.app.core.config import get_settings

ASSET_DIR = "wechat-mini-assets"
MAX_ASSET_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 40_000_000
ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png", "GIF": "gif", "WEBP": "webp"}
STYLE_MAX_BYTES = 2 * 1024 * 1024
STYLE_MAX_SIDE = 512
STYLE_FORMATS = {"PNG": "png", "WEBP": "webp"}
FILE_NAME_PATTERN = re.compile(r"^[a-f0-9]{32}\.(jpg|png|gif|webp)$")


class AssetError(ValueError):
    pass


def _root() -> Path:
    return Path(get_settings().storage_dir) / ASSET_DIR


def account_dir(account_id: int) -> Path:
    return _root() / str(int(account_id))


def save_image(account_id: int, content: bytes) -> dict[str, object]:
    validated = validate_image(content)
    return _write(account_id, validated)


def save_style_image(account_id: int, content: bytes) -> dict[str, object]:
    validated = validate_style_image(content)
    return _write(account_id, validated)


def _write(account_id: int, validated: dict[str, object]) -> dict[str, object]:
    file_name = validated["file_name"]
    target = account_dir(account_id)
    target.mkdir(parents=True, exist_ok=True)
    (target / str(file_name)).write_bytes(validated["content"])
    payload = dict(validated)
    payload.pop("content", None)
    return payload


def validate_image(content: bytes) -> dict[str, object]:
    """校验并规范图片，不落盘。返回 file_name/size/width/height/content_type/content。"""
    if not content:
        raise AssetError("图片内容为空")
    if len(content) > MAX_ASSET_BYTES:
        raise AssetError("图片不能超过 8MB")
    try:
        image = Image.open(io.BytesIO(content))
        width, height = image.size
        if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
            raise AssetError("图片尺寸过大")
        image.load()
    except AssetError:
        raise
    except Exception as exc:
        raise AssetError("无法识别的图片文件") from exc
    fmt = str(image.format or "").upper()
    ext = ALLOWED_FORMATS.get(fmt)
    if not ext:
        raise AssetError("仅支持 JPG、PNG、GIF、WEBP 图片")

    if fmt in ("JPEG", "PNG"):
        try:
            image = ImageOps.exif_transpose(image)
            if fmt == "JPEG" and image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            if fmt == "PNG" and image.mode not in ("RGB", "RGBA", "L", "LA", "P"):
                image = image.convert("RGBA")
            buffer = io.BytesIO()
            image.save(buffer, format=fmt, optimize=True)
            content = buffer.getvalue()
        except Exception as exc:
            raise AssetError("图片处理失败，请更换图片") from exc

    file_name = f"{uuid4().hex}.{ext}"
    return {
        "file_name": file_name,
        "size": len(content),
        "width": width,
        "height": height,
        "content_type": f"image/{'jpeg' if ext == 'jpg' else ext}",
        "content": content,
    }


def validate_style_image(content: bytes) -> dict[str, object]:
    """校验勋章/头像框图片：PNG/WEBP、最长边不超过 512、2MB 以内。"""
    if not content:
        raise AssetError("图片内容为空")
    if len(content) > STYLE_MAX_BYTES:
        raise AssetError("图片不能超过 2MB")
    try:
        image = Image.open(io.BytesIO(content))
        width, height = image.size
        image.load()
    except AssetError:
        raise
    except Exception as exc:
        raise AssetError("无法识别的图片文件") from exc
    if width <= 0 or height <= 0:
        raise AssetError("图片尺寸不合法")
    if max(width, height) > STYLE_MAX_SIDE:
        raise AssetError("图片最长边不能超过 512px")
    fmt = str(image.format or "").upper()
    ext = STYLE_FORMATS.get(fmt)
    if not ext:
        raise AssetError("仅支持 PNG、WEBP 图片")
    file_name = f"{uuid4().hex}.{ext}"
    return {
        "file_name": file_name,
        "size": len(content),
        "width": width,
        "height": height,
        "content_type": f"image/{ext}",
        "content": content,
    }


def asset_path(account_id: int, file_name: str) -> Path:
    if not FILE_NAME_PATTERN.match(file_name or ""):
        raise AssetError("图片地址不合法")
    path = account_dir(account_id) / file_name
    if not path.is_file():
        raise AssetError("图片不存在")
    return path
