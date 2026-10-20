from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.app.platforms.ins.adapter import canonical_work_url, parse_shortcode


def _best_url(candidates: Any) -> str:
    if not isinstance(candidates, list):
        return ""
    best = ""
    best_area = -1
    for item in candidates:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        if not url:
            continue
        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        area = width * height
        if area >= best_area:
            best_area = area
            best = url
    return best


def _best_video(versions: Any) -> str:
    if not isinstance(versions, list):
        return ""
    best = ""
    best_area = -1
    for item in versions:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        if not url:
            continue
        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        area = width * height
        if area >= best_area:
            best_area = area
            best = url
    return best


def _media_urls(media: dict[str, Any]) -> tuple[str, str, str]:
    versions = media.get("image_versions2")
    cover = _best_url(versions.get("candidates")) if isinstance(versions, dict) else ""
    video = _best_video(media.get("video_versions"))
    return cover, video, ""


def _taken_at(value: Any) -> str:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()
    except Exception:
        return ""


def normalize_ins_work(item: dict[str, Any], source_url: str = "") -> dict[str, Any]:
    shortcode = str(item.get("code") or "") or parse_shortcode(source_url)
    user = item.get("user") if isinstance(item.get("user"), dict) else {}
    caption = item.get("caption") if isinstance(item.get("caption"), dict) else {}
    text = str(caption.get("text") or "")
    username = str(user.get("username") or "")
    media_type = int(item.get("media_type") or 0)

    cover_url = ""
    video_urls: list[str] = []
    image_urls: list[str] = []

    carousel = item.get("carousel_media")
    if isinstance(carousel, list) and carousel:
        for child in carousel:
            if not isinstance(child, dict):
                continue
            child_cover, child_video, _ = _media_urls(child)
            if child_video:
                if child_video not in video_urls:
                    video_urls.append(child_video)
                if child_cover and not cover_url:
                    cover_url = child_cover
            elif child_cover and child_cover not in image_urls:
                image_urls.append(child_cover)
                if not cover_url:
                    cover_url = child_cover
    else:
        cover, video, _ = _media_urls(item)
        cover_url = cover
        if video:
            video_urls.append(video)
        elif cover:
            image_urls.append(cover)

    if not cover_url and image_urls:
        cover_url = image_urls[0]
    if not cover_url and video_urls:
        cover_url = video_urls[0]

    if media_type == 2 or video_urls:
        work_type = "video"
    elif media_type == 8:
        work_type = "carousel"
    else:
        work_type = "image"

    title = text.strip().splitlines()[0][:120] if text.strip() else ""
    raw = {
        "note_url": canonical_work_url(shortcode),
        "shortcode": shortcode,
        "media_type": media_type,
        "taken_at": item.get("taken_at"),
        "like_count": int(item.get("like_count") or 0),
        "comment_count": int(item.get("comment_count") or 0),
        "play_count": int(item.get("play_count") or item.get("view_count") or 0),
        "image_urls": image_urls,
        "video_urls": video_urls,
        "cover_url": cover_url,
        "author_username": username,
        "author_id": str(user.get("pk") or ""),
        "caption": text,
    }

    return {
        "note_id": shortcode,
        "title": title,
        "content": text,
        "author_name": username,
        "author_id": str(user.get("pk") or ""),
        "author_avatar": str(user.get("profile_pic_url") or ""),
        "user_url": f"https://www.instagram.com/{username}/" if username else "",
        "work_url": canonical_work_url(shortcode),
        "work_type": work_type,
        "cover_url": cover_url,
        "video_url": video_urls[0] if video_urls else "",
        "video_urls": video_urls,
        "image_urls": image_urls,
        "caption": text,
        "create_time": _taken_at(item.get("taken_at")),
        "digg_count": int(item.get("like_count") or 0),
        "comment_count": int(item.get("comment_count") or 0),
        "repost_count": 0,
        "raw": raw,
    }
