from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.signed_url import sign_media_url, sign_remote_image_url
from backend.app.models import Note, NoteAsset, User

_HOTLINK_SUFFIXES = (".sinaimg.cn", ".sinaimg.com", ".weibo.com", ".weibocdn.com", ".mwfb.cn")


def _display_url(asset: NoteAsset) -> str:
    if asset.local_path:
        return sign_media_url(asset.local_path)
    host = (urlparse(asset.url or "").hostname or "").lower()
    if asset.url and any(host.endswith(suffix) for suffix in _HOTLINK_SUFFIXES):
        return sign_remote_image_url(asset.url)
    return asset.url or ""


def list_platforms(
    db: Session, user: User, *, media_type: str = "image"
) -> list[dict[str, Any]]:
    asset_type = "video" if media_type == "video" else "image"
    statement = (
        select(Note.platform, func.count(NoteAsset.id))
        .join(NoteAsset, NoteAsset.note_id == Note.id)
        .where(
            NoteAsset.asset_type == asset_type,
            NoteAsset.deleted_at.is_(None),
            NoteAsset.private_at.is_(None),
            Note.deleted_at.is_(None),
        )
        .group_by(Note.platform)
        .order_by(Note.platform.asc())
    )
    if user.role != "admin":
        statement = statement.where(Note.user_id == user.id)
    return [
        {
            "platform": platform or "unknown",
            "image_count": int(count or 0) if asset_type == "image" else 0,
            "video_count": int(count or 0) if asset_type == "video" else 0,
        }
        for platform, count in db.execute(statement).all()
    ]


def list_platform_images(
    db: Session,
    user: User,
    *,
    platform: str = "",
    keyword: str = "",
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    return list_platform_media(
        db,
        user,
        media_type="image",
        platform=platform,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


def list_platform_media(
    db: Session,
    user: User,
    *,
    media_type: str = "image",
    platform: str = "",
    keyword: str = "",
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    asset_type = "video" if media_type == "video" else "image"
    statement = (
        select(NoteAsset, Note)
        .join(Note, Note.id == NoteAsset.note_id)
        .where(
            NoteAsset.asset_type == asset_type,
            NoteAsset.deleted_at.is_(None),
            NoteAsset.private_at.is_(None),
            Note.deleted_at.is_(None),
        )
    )
    if user.role != "admin":
        statement = statement.where(Note.user_id == user.id)
    if platform:
        statement = statement.where(Note.platform == platform)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where((Note.title.ilike(pattern)) | (Note.author_name.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.execute(
        statement.order_by(NoteAsset.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": asset.id,
                "note_id": note.id,
                "platform": note.platform,
                "note_title": note.title,
                "author_name": note.author_name,
                "url": _display_url(asset),
                "media_type": asset_type,
                "filename": asset.local_path.rsplit("/", 1)[-1] if asset.local_path else "",
                "created_at": asset.id,
            }
            for asset, note in rows
        ],
    }


def list_stb_albums() -> list[dict[str, Any]]:
    from backend.app.api.stb_admin import _call

    data = _call("POST", "/api/admin/albums", json={"page": 1, "limit": 500})
    albums = data.get("albums") if isinstance(data, dict) else []
    return [
        {"id": str(item.get("_id") or ""), "name": str(item.get("name") or "未命名相册")}
        for item in (albums or [])
        if item.get("_id")
    ]


def list_stb_images(*, album_id: str = "", page: int = 1, page_size: int = 40) -> dict[str, Any]:
    return list_stb_media(album_id=album_id, media_type="image", page=page, page_size=page_size)


def list_stb_media(
    *,
    album_id: str = "",
    media_type: str = "image",
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    from backend.app.api.stb_admin import _base_url, _call

    kind = "video" if media_type == "video" else "image"
    body: dict[str, Any] = {"page": page, "limit": page_size, "mediaType": kind}
    if album_id:
        body["albumId"] = album_id
    try:
        data = _call("POST", "/api/admin/images", json=body)
    except Exception:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}
    images = data.get("images") if isinstance(data, dict) else []
    base = _base_url()

    def absolute(value: Any) -> str:
        raw = str(value or "")
        if not raw:
            return ""
        if raw.startswith("http://") or raw.startswith("https://"):
            return raw
        return f"{base}/{raw.lstrip('/')}"

    items: list[dict[str, Any]] = []
    for image in images or []:
        url = absolute(image.get("url"))
        thumb = absolute(image.get("thumb"))
        if not url:
            continue
        items.append(
            {
                "id": str(image.get("_id") or ""),
                "url": sign_remote_image_url(url),
                "thumb": sign_remote_image_url(thumb or url),
                "raw_url": url,
                "media_type": kind,
                "filename": str(image.get("name") or image.get("filename") or ""),
                "album_id": album_id,
                "created_at": image.get("date"),
            }
        )
    return {"total": int(data.get("total") or len(items)), "page": page, "page_size": page_size, "items": items}
