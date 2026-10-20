from __future__ import annotations

from typing import Any

from backend.app.services.url_clean import clean_media_url


def _first_url(value: Any) -> str:
    if isinstance(value, str):
        return clean_media_url(value)
    if isinstance(value, list) and value:
        return _first_url(value[0])
    if isinstance(value, dict):
        for key in ("url_list", "url", "src", "url_default", "url_pre"):
            if value.get(key):
                return _first_url(value[key])
    return ""


def _all_image_urls(images: Any) -> list[str]:
    if not isinstance(images, list):
        return []
    urls: list[str] = []
    for image in images:
        url = _first_url(image)
        if url and url not in urls:
            urls.append(url)
    return urls


def _int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def work_type_from_aweme(aweme: dict[str, Any]) -> str:
    aweme_type = aweme.get("aweme_type")
    if aweme_type == 68:
        return "images"
    if aweme_type == 0:
        return "video"
    images = aweme.get("images")
    if isinstance(images, list) and images:
        return "images"
    return "video"


def _topics(aweme: dict[str, Any]) -> list[str]:
    topics: list[str] = []
    for item in aweme.get("text_extra") or []:
        if isinstance(item, dict):
            name = item.get("hashtag_name") or item.get("topic_name") or ""
            if name and name not in topics:
                topics.append(name)
    return topics


def work_info_to_row(aweme: dict[str, Any]) -> dict[str, Any]:
    """Defensively normalize a raw aweme object into a storage row.

    Mirrors upstream ``handle_work_info`` but never raises on missing keys.
    """
    author = aweme.get("author") or {}
    video = aweme.get("video") or {}
    statistics = aweme.get("statistics") or {}
    aweme_id = str(aweme.get("aweme_id") or "")
    sec_uid = str(author.get("sec_uid") or "")
    desc = str(aweme.get("desc") or "")
    work_type = work_type_from_aweme(aweme)
    video_url = _first_url(video.get("play_addr")) if video else ""
    cover_url = _first_url(video.get("cover") or video.get("origin_cover")) if video else ""
    images = _all_image_urls(aweme.get("images"))
    if not cover_url and images:
        cover_url = images[0]
    create_time = _int(aweme.get("create_time"))
    return {
        "note_id": aweme_id,
        "title": desc[:512],
        "content": desc,
        "author_name": str(author.get("nickname") or ""),
        "author_id": sec_uid,
        "author_avatar": _first_url(author.get("avatar_thumb") or author.get("avatar_medium")),
        "user_url": f"https://www.douyin.com/user/{sec_uid}" if sec_uid else "",
        "work_url": f"https://www.douyin.com/video/{aweme_id}" if aweme_id else "",
        "work_type": work_type,
        "cover_url": cover_url,
        "video_url": video_url,
        "image_urls": images,
        "topics": _topics(aweme),
        "create_time": create_time,
        "digg_count": _int(statistics.get("digg_count")),
        "comment_count": _int(statistics.get("comment_count")),
        "collect_count": _int(statistics.get("collect_count")),
        "share_count": _int(statistics.get("share_count")),
        "follower_count": _int(author.get("follower_count")),
        "raw": aweme,
    }


def extract_aweme_from_search_item(item: Any) -> dict[str, Any] | None:
    """Pull the aweme object out of a search hit card, if present."""
    if not isinstance(item, dict):
        return None
    aweme = item.get("aweme_info")
    if isinstance(aweme, dict) and aweme.get("aweme_id"):
        return aweme
    if item.get("aweme_id"):
        return item
    return None
