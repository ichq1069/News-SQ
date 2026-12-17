from __future__ import annotations

from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatAlbumShareSetting


def share_enabled_map(db: Session, album_ids: Iterable[str]) -> dict[str, bool]:
    """批量读取相册分享开关；没有记录时默认允许分享。"""
    ids = sorted({str(value or "").strip() for value in album_ids if str(value or "").strip()})
    if not ids:
        return {}
    rows = db.scalars(
        select(WechatAlbumShareSetting).where(WechatAlbumShareSetting.album_id.in_(ids))
    ).all()
    result = {album_id: True for album_id in ids}
    for row in rows:
        result[row.album_id] = bool(row.share_enabled)
    return result


def is_share_enabled(db: Session, album_id: str) -> bool:
    key = str(album_id or "").strip()
    if not key:
        return True
    row = db.scalar(
        select(WechatAlbumShareSetting).where(WechatAlbumShareSetting.album_id == key)
    )
    return True if row is None else bool(row.share_enabled)


def set_share_enabled(db: Session, album_id: str, enabled: bool) -> bool:
    """写入相册级分享开关；默认开启时不保留多余记录。调用方负责 commit。"""
    key = str(album_id or "").strip()
    value = bool(enabled)
    if not key:
        return value
    row = db.scalar(
        select(WechatAlbumShareSetting).where(WechatAlbumShareSetting.album_id == key)
    )
    if row is None:
        if value:
            return True
        db.add(WechatAlbumShareSetting(album_id=key, share_enabled=False))
        return False
    row.share_enabled = value
    row.updated_at = shanghai_now()
    return value
