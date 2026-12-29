from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.app.platforms.x.adapter import parse_tweet_id


def _orig_image(url: str) -> str:
    text = str(url or "")
    if not text:
        return ""
    if "?" in text:
        return text
    return f"{text}?format=jpg&name=orig"


def _iso_time(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = datetime.strptime(text, "%a %b %d %H:%M:%S %z %Y")
        return parsed.astimezone(timezone.utc).isoformat()
    except Exception:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).isoformat()
    except Exception:
        return ""


def normalize_x_work(item: dict[str, Any], source_url: str = "") -> dict[str, Any]:
    tweet_id = str(item.get("work_id") or "") or parse_tweet_id(source_url)
    screen_name = str(item.get("screen_name") or "")
    text = str(item.get("title") or "")
    image_urls: list[str] = []
    for url in item.get("image_urls") or []:
        value = _orig_image(str(url))
        if value and value not in image_urls:
            image_urls.append(value)
    video_urls: list[str] = []
    for url in item.get("video_urls") or []:
        value = str(url or "")
        if value and value not in video_urls:
            video_urls.append(value)

    cover_url = image_urls[0] if image_urls else str(item.get("cover_url") or "")

    work_type = str(item.get("work_type") or "")
    if video_urls:
        work_type = "video"
    elif image_urls:
        work_type = "image"
    else:
        work_type = "text"

    stripped = text.strip()
    title = stripped.splitlines()[0][:120] if stripped else ""

    raw = {
        "note_url": str(item.get("work_url") or ""),
        "tweet_id": tweet_id,
        "work_type": work_type,
        "lang": str(item.get("lang") or ""),
        "create_time": str(item.get("create_time") or ""),
        "like_count": int(item.get("like_count") or 0),
        "reply_count": int(item.get("reply_count") or 0),
        "retweet_count": int(item.get("retweet_count") or 0),
        "quote_count": int(item.get("quote_count") or 0),
        "bookmark_count": int(item.get("bookmark_count") or 0),
        "view_count": item.get("view_count") or 0,
        "image_urls": image_urls,
        "video_urls": video_urls,
        "cover_url": cover_url,
        "author_username": screen_name,
        "author_id": str(item.get("user_id") or ""),
        "text": text,
    }

    return {
        "note_id": tweet_id,
        "title": title,
        "content": text,
        "author_name": screen_name,
        "author_id": str(item.get("user_id") or ""),
        "author_avatar": "",
        "user_url": f"https://x.com/{screen_name}" if screen_name else "",
        "work_url": str(item.get("work_url") or source_url),
        "work_type": work_type,
        "cover_url": cover_url,
        "video_url": video_urls[0] if video_urls else "",
        "video_urls": video_urls,
        "image_urls": image_urls,
        "caption": text,
        "create_time": _iso_time(item.get("create_time")),
        "digg_count": int(item.get("like_count") or 0),
        "comment_count": int(item.get("reply_count") or 0),
        "repost_count": int(item.get("retweet_count") or 0),
        "raw": raw,
    }
