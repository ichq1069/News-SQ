"""对齐 server/src/utils/exif.js：解析图片 EXIF 拍摄时间。

优先 DateTimeOriginal，回退 DateTime；无 EXIF 或解析失败返回 None。
用 Pillow 读取，避免引入 sharp 依赖。
"""

from __future__ import annotations

from datetime import datetime

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


def _parse_exif_datetime(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().strip("\x00")
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def get_capture_time(file_path: str) -> datetime | None:
    if Image is None:
        return None
    try:
        with Image.open(file_path) as im:
            exif = im.getexif()
            if not exif:
                return None
            exif_ifd = exif.get_ifd(0x8769) if hasattr(exif, "get_ifd") else {}
            for source in (exif_ifd, exif):
                for tag in (0x9003, 0x0132):
                    value = source.get(tag) if source else None
                    parsed = _parse_exif_datetime(value)
                    if parsed is not None:
                        return parsed
            return None
    except Exception:
        return None
