"""对齐 server/src/utils/deleteImage.js：删除图片（DB 记录 + 存储文件）。

存储侧清理全部 best-effort：单步失败只记录日志、不阻断 DB 记录删除。
本移植在 QTB 阶段对“本地/cloud”做真实删除；云对象存储（oss/cos/s3/r2/qiniu/
upyun/sftp/ftp/webdav/telegram/github）暂不做远端删除，仅告警，待接入对应 SDK 后补全。
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.storage import resolve_storage_for_image

logger = logging.getLogger("qtb.stb.delete")


def _project_root() -> str:
    return os.getenv("QTB_PROJECT_ROOT", os.getcwd())


def _unlink_local(rel_path: str) -> None:
    if not rel_path:
        return
    target = Path(_project_root()) / rel_path.lstrip("/")
    try:
        target.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.warning("本地文件删除失败(%s): %s", rel_path, exc)


def _delete_storage_file(storage_type: str, url: str, filename: str, file_path: str,
                         storage: dict | None = None) -> None:
    if storage_type == "cloud":
        return
    if storage_type == "local":
        _unlink_local(url)
        return
    if storage_type == "b2":
        from backend.app.qtb.stb import b2storage
        cfg = (storage or {}).get("b2") or {}
        key = b2storage.key_from_url(cfg, url)
        if key:
            try:
                b2storage.delete_object(cfg, key)
            except Exception as exc:
                logger.warning("B2 对象删除失败(%s): %s", key, exc)
        return
    if storage_type == "notion":
        return
    logger.warning("存储类型 %s 远端删除未实现，跳过（%s）", storage_type, filename or url)


def delete_image(image_info: dict, image_id) -> None:
    storage = None
    try:
        storage = resolve_storage_for_image(image_info)
    except Exception as exc:
        logger.warning("存储配置解析失败(%s): %s", image_info.get("filename"), exc)

    if storage:
        try:
            _delete_storage_file(image_info.get("type", ""), image_info.get("url", ""),
                                 image_info.get("filename", ""), image_info.get("filePath", ""),
                                 storage=storage)
        except Exception as exc:
            logger.warning("主文件删除失败(%s): %s", image_info.get("filename"), exc)

    thumb = image_info.get("thumb")
    if thumb:
        if re.match(r"^https?://", str(thumb), re.I) and image_info.get("type") == "b2":
            try:
                _delete_storage_file("b2", str(thumb), image_info.get("filename", ""), "",
                                     storage=storage)
            except Exception as exc:
                logger.warning("缩略图删除失败(%s): %s", thumb, exc)
        elif not re.match(r"^https?://", str(thumb), re.I):
            _unlink_local(str(thumb))

    original_url = image_info.get("originalUrl")
    if storage and original_url:
        try:
            _delete_storage_file(image_info.get("type", ""), original_url,
                                 image_info.get("originalFilename", ""), image_info.get("originalPath", ""),
                                 storage=storage)
        except Exception as exc:
            logger.warning("原图副本删除失败(%s): %s", image_info.get("filename"), exc)

    get_collection("images").delete_one({"_id": image_id})
    get_collection("uploadlogs").delete_many({"image": image_id})