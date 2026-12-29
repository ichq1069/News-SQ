from __future__ import annotations

import html as html_lib
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

_TAG_RE = re.compile(r"<[^>]+>")
_TOPIC_RE = re.compile(r"#([^#\n]{1,64})#")


def _strip_html(value: str) -> str:
    if not value:
        return ""
    text = _TAG_RE.sub("", value)
    return html_lib.unescape(text).strip()


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


_SINA_SIZE_RE = re.compile(r"^(https?://wx\d+\.sinaimg\.cn/)[^/]+(/[^?]+)")


def _rewrite_sinaimg_no_watermark(url: str) -> str:
    """sinaimg 尺寸路径改写为 oslarge（original large，无水印原图）。

    orj1080/bmiddle/large 等缩放路径会附加微博水印；oslarge 直出原图。
    """
    if not url or "sinaimg.cn/" not in url:
        return url
    return _SINA_SIZE_RE.sub(r"\1oslarge\2", url)


def _pic_url(info: Any) -> str:
    if isinstance(info, str):
        return _rewrite_sinaimg_no_watermark(info)
    if isinstance(info, dict):
        url = info.get("url")
        return _rewrite_sinaimg_no_watermark(str(url)) if url else ""
    return ""


def _image_urls(status: dict[str, Any]) -> list[str]:
    pic_ids = status.get("pic_ids") or []
    pic_infos = status.get("pic_infos") or {}
    urls: list[str] = []
    ordered_pids = [str(pid) for pid in pic_ids] if isinstance(pic_ids, list) else []
    if isinstance(pic_infos, dict):
        for pid in list(pic_infos.keys()) + [p for p in ordered_pids if p not in pic_infos]:
            info = pic_infos.get(pid) or {}
            for key in ("original", "largest", "bmiddle"):
                url = _pic_url(info.get(key) if isinstance(info, dict) else None)
                if url:
                    urls.append(url)
                    break
    elif ordered_pids:
        for pid in ordered_pids:
                urls.append(f"https://wx1.sinaimg.cn/oslarge/{pid}.jpg")
    deduped: list[str] = []
    for url in urls:
        if url and url not in deduped:
            deduped.append(url)
    return deduped


def _video_url(status: dict[str, Any]) -> str:
    page_info = status.get("page_info") or {}
    media_info = page_info.get("media_info") or {}
    for key in ("mp4_720p_mp4", "mp4_hd_url", "mp4_800x450_url", "mp4_ld_url"):
        url = media_info.get(key)
        if url:
            return str(url)
    stream_url = page_info.get("stream_url") or {}
    if isinstance(stream_url, dict):
        for key in ("mp4_720p_mp4", "mp4_hd_mp4", "h265_mp4_720p_mp4", "mp4_ld_mp4"):
            url = stream_url.get(key)
            if url:
                return str(url)
    urls = page_info.get("urls") or {}
    if isinstance(urls, dict):
        for key in ("mp4_720p_mp4", "mp4_hd_mp4", "mp4_ld_mp4"):
            url = urls.get(key)
            if url:
                return str(url)
    return ""


def _video_cover(status: dict[str, Any]) -> str:
    page_info = status.get("page_info") or {}
    if not isinstance(page_info, dict):
        return ""
    page_pic = page_info.get("page_pic") or {}
    if isinstance(page_pic, dict):
        for key in ("url", "pic_big", "pic_small"):
            value = page_pic.get(key)
            if value:
                url = str(value)
                if url.startswith("//"):
                    url = "https:" + url
                if url.startswith("http"):
                    return url
        pid = str(page_pic.get("pid") or "")
        if pid:
            return f"https://wx1.sinaimg.cn/orj480/{pid}.jpg"
    if isinstance(page_pic, str) and page_pic.startswith("http"):
        return page_pic
    return ""


def _content_text(status: dict[str, Any]) -> str:
    long_text = status.get("longText") or status.get("longTextContent")
    if isinstance(long_text, dict):
        raw = long_text.get("text_raw")
        if raw:
            return str(raw).strip()
        content = long_text.get("longTextContent")
        if content:
            return _strip_html(str(content))
    if status.get("text_raw"):
        return str(status["text_raw"]).strip()
    return _strip_html(str(status.get("text") or ""))


def _created_at(status: dict[str, Any]) -> int:
    value = status.get("created_at")
    if not value:
        return 0
    if isinstance(value, (int, float)):
        return _int(value)
    text = str(value)
    if text.isdigit():
        return _int(text)
    try:
        parsed = parsedate_to_datetime(text)
        return int(parsed.timestamp())
    except (TypeError, ValueError):
        pass
    for fmt in ("%a %b %d %H:%M:%S %z %Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return int(datetime.strptime(text, fmt).timestamp())
        except ValueError:
            continue
    return 0


def _topics(text: str) -> list[str]:
    return [m for m in _TOPIC_RE.findall(text or "")][:10]


def _work_url(status: dict[str, Any], user_id: str) -> str:
    mblogid = status.get("mblogid") or ""
    if mblogid and user_id:
        return f"https://weibo.com/{user_id}/{mblogid}"
    note_id = status.get("idstr") or str(status.get("id") or "")
    return f"https://weibo.com/detail/{note_id}" if note_id else ""


def _user_id_of(status: dict[str, Any]) -> str:
    user = status.get("user") or {}
    return str(user.get("idstr") or user.get("id") or "")


def normalize_status(status: dict[str, Any]) -> dict[str, Any]:
    """Normalize a raw ajax/statuses/show payload into a storage row.

    Handles the five shapes: image, video, repost (merged inner media),
    long-text and plain text. Never raises on missing keys.
    """
    if not isinstance(status, dict):
        return {}
    retweeted = status.get("retweeted_status") or {}
    if not isinstance(retweeted, dict):
        retweeted = {}

    note_id = str(status.get("idstr") or status.get("id") or "").strip()
    user = status.get("user") or {}
    author_id = str(user.get("idstr") or user.get("id") or "")
    text = _content_text(status)
    retweeted_text = _content_text(retweeted) if retweeted else ""
    full_text = text
    if retweeted_text:
        full_text = f"{text}\n转发微博\n{retweeted_text}".strip()

    # 纯转发不合并原博图片/视频，避免同一原博被多篇转发笔记重复入库；
    # 原博媒体可通过 retweeted_note_id 与 work_url 到达。
    image_urls = _image_urls(status)
    video_url = _video_url(status)
    video_cover = _rewrite_sinaimg_no_watermark(_video_cover(status)) if video_url else ""

    work_type = "video" if video_url else ("image" if image_urls else "text")

    return {
        "note_id": note_id,
        "title": full_text[:512],
        "content": full_text,
        "author_name": str(user.get("screen_name") or "")[:128],
        "author_id": author_id[:64],
        "author_avatar": str(user.get("avatar_large") or user.get("avatar_hd") or ""),
        "user_url": f"https://weibo.com/u/{author_id}" if author_id else "",
        "work_url": _work_url(status, author_id),
        "work_type": work_type,
        "cover_url": image_urls[0] if image_urls else video_cover,
        "video_url": video_url,
        "image_urls": image_urls,
        "topics": _topics(text),
        "create_time": _created_at(status),
        "digg_count": _int(status.get("attitudes_count")),
        "comment_count": _int(status.get("comments_count")),
        "repost_count": _int(status.get("reposts_count")),
        "follower_count": _int(user.get("followers_count")),
        "is_long_text": bool(status.get("isLongText") or status.get("longText")),
        "retweeted_note_id": str(retweeted.get("idstr") or "") if retweeted else "",
        "raw": status,
    }
