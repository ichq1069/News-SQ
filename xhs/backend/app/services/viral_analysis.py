from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import Note, NoteAsset

_METRIC_KEYS = {
    "likes": ("likes", "liked_count", "like_count", "likedCount", "like"),
    "collects": ("collects", "collected_count", "collect_count", "collectedCount", "collect"),
    "comments": ("comments", "comment_count", "commentCount", "comment"),
    "shares": ("shares", "share_count", "shareCount", "share"),
}
_TAG_RE = re.compile(r"#([^#\s\[\]【】,，。.!?！？]{1,24})#?")
_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_NUMBER_RE = re.compile(r"\d")


def _as_int(value: Any) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        cleaned = value.strip().lower().replace(",", "")
        multiplier = 1
        if cleaned.endswith(("w", "万")):
            multiplier = 10000
            cleaned = cleaned[:-1]
        try:
            return int(float(cleaned) * multiplier)
        except ValueError:
            return 0
    return 0


def _raw_value(raw: dict[str, Any], keys: tuple[str, ...]) -> int:
    for key in keys:
        if key in raw:
            return _as_int(raw.get(key))
        for nested in ("data", "note", "statistics"):
            inner = raw.get(nested)
            if isinstance(inner, dict) and key in inner:
                return _as_int(inner.get(key))
    return 0


def note_metrics(raw: Optional[dict[str, Any]]) -> dict[str, int]:
    data = raw or {}
    interaction = data.get("interact_info") if isinstance(data.get("interact_info"), dict) else {}
    merged = {**data, **interaction}
    metrics = {name: _raw_value(merged, keys) for name, keys in _METRIC_KEYS.items()}
    metrics["engagement"] = sum(metrics.values())
    return metrics


def extract_tags(note: Note) -> list[str]:
    raw = note.raw_json or {}
    tags: list[str] = []

    def push(value: Any) -> None:
        text = str(value or "").strip().lstrip("#").strip()
        if text and len(text) <= 24 and text not in tags:
            tags.append(text)

    for key in ("tags", "tag_list", "hashtags", "topics"):
        val = raw.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    push(item.get("name") or item.get("tag") or item.get("title"))
                else:
                    push(item)
    text = f"{note.title or ''} {note.content or ''}"
    for match in _TAG_RE.finditer(text):
        push(match.group(1))
    return tags[:12]


def _publish_time(note: Note) -> datetime:
    raw = note.raw_json or {}
    for key in ("published_at", "publish_time", "publishTime", "time", "create_time", "createTime"):
        val = raw.get(key)
        if val is None:
            continue
        if isinstance(val, (int, float)):
            ts = float(val)
            if ts > 1e12:
                ts /= 1000.0
            if ts > 1e9:
                try:
                    return datetime.utcfromtimestamp(ts) + timedelta(hours=8)
                except (OverflowError, OSError, ValueError):
                    pass
        elif isinstance(val, str):
            text = val.strip()
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    return datetime.strptime(text[:19], fmt)
                except ValueError:
                    pass
            try:
                return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                pass
    return note.created_at or shanghai_now()


def _media_type(note: Note) -> str:
    raw = note.raw_json or {}
    val = str(raw.get("work_type") or raw.get("type") or raw.get("media_type") or "").lower()
    if val in ("video", "video_note") or raw.get("video_url") or raw.get("video"):
        return "video"
    return "image"


def _note_url(note: Note) -> str:
    raw = note.raw_json or {}
    for key in ("note_url", "share_url", "url"):
        val = raw.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val
    platform = (note.platform or "").lower()
    note_id = note.note_id or ""
    if not note_id:
        return ""
    if platform == "xhs":
        return f"https://www.xiaohongshu.com/explore/{note_id}"
    if platform == "douyin":
        return f"https://www.douyin.com/video/{note_id}"
    if platform == "weibo":
        return f"https://m.weibo.cn/detail/{note_id}"
    if platform in ("x", "twitter"):
        return f"https://x.com/i/status/{note_id}"
    if platform in ("ins", "instagram"):
        return f"https://www.instagram.com/p/{note_id}/"
    return ""


def _title_features(title: str) -> dict[str, Any]:
    text = title or ""
    return {
        "len": len(text),
        "has_number": bool(_NUMBER_RE.search(text)),
        "has_question": ("?" in text) or ("？" in text),
        "has_exclaim": ("!" in text) or ("！" in text),
        "has_emoji": bool(_EMOJI_RE.search(text)),
        "has_bracket": ("【" in text) or ("】" in text) or ("[" in text) or ("]" in text),
    }


def _length_bucket(length: int) -> str:
    if length <= 10:
        return "≤10"
    if length <= 16:
        return "11-16"
    if length <= 24:
        return "17-24"
    return ">24"


def analyze(
    db: Session,
    *,
    user_id: int,
    platform: str = "",
    keyword: str = "",
    days: int = 0,
    limit: int = 20,
) -> dict[str, Any]:
    limit = max(1, min(100, int(limit or 20)))
    days = max(0, min(365, int(days or 0)))
    platform = (platform or "").strip().lower()
    keyword = (keyword or "").strip()

    statement = select(Note).where(Note.user_id == user_id, Note.deleted_at.is_(None))
    if platform:
        statement = statement.where(Note.platform == platform)
    if days:
        statement = statement.where(Note.created_at >= shanghai_now() - timedelta(days=days))
    if keyword:
        like = f"%{keyword}%"
        statement = statement.where(
            Note.title.ilike(like) | Note.content.ilike(like) | Note.author_name.ilike(like)
        )
    notes = list(db.scalars(statement.order_by(Note.created_at.desc()).limit(5000)).all())

    records: list[dict[str, Any]] = []
    for note in notes:
        metrics = note_metrics(note.raw_json or {})
        tags = extract_tags(note)
        features = _title_features(note.title or "")
        published = _publish_time(note)
        has_metrics = any(metrics[key] > 0 for key in ("likes", "collects", "comments", "shares"))
        records.append(
            {
                "note": note,
                "metrics": metrics,
                "tags": tags,
                "features": features,
                "published": published,
                "media": _media_type(note),
                "has_metrics": has_metrics,
            }
        )

    total = len(records)
    with_metrics = sum(1 for item in records if item["has_metrics"])
    total_engagement = sum(item["metrics"]["engagement"] for item in records)
    max_engagement = max((item["metrics"]["engagement"] for item in records), default=0)

    ranked = sorted(
        records,
        key=lambda item: (item["metrics"]["engagement"], item["metrics"]["likes"]),
        reverse=True,
    )[:limit]

    covers: dict[int, str] = {}
    ranked_ids = [item["note"].id for item in ranked]
    if ranked_ids:
        assets = db.scalars(
            select(NoteAsset)
            .where(
                NoteAsset.note_id.in_(ranked_ids),
                NoteAsset.asset_type == "image",
                NoteAsset.deleted_at.is_(None),
            )
            .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
        ).all()
        for asset in assets:
            if asset.note_id in covers:
                continue
            url = (asset.url or "").strip()
            if url.startswith("http"):
                covers[asset.note_id] = url

    items: list[dict[str, Any]] = []
    for item in ranked:
        note: Note = item["note"]
        items.append(
            {
                "id": note.id,
                "note_id": note.note_id,
                "platform": note.platform,
                "title": note.title or "",
                "author_name": note.author_name or "",
                "url": _note_url(note),
                "cover": covers.get(note.id, ""),
                "content_head": (note.content or "")[:200],
                "tags": item["tags"],
                "likes": item["metrics"]["likes"],
                "collects": item["metrics"]["collects"],
                "comments": item["metrics"]["comments"],
                "shares": item["metrics"]["shares"],
                "engagement": item["metrics"]["engagement"],
                "has_metrics": item["has_metrics"],
                "media_type": item["media"],
                "title_len": item["features"]["len"],
                "title_features": {
                    key: item["features"][key]
                    for key in ("has_number", "has_question", "has_exclaim", "has_emoji", "has_bracket")
                },
                "publish_hour": item["published"].hour,
                "published_at": item["published"].isoformat(),
                "created_at": note.created_at.isoformat() if note.created_at else "",
            }
        )

    # ---- 聚合特征 ----
    tag_counts: Counter[str] = Counter()
    tag_engagement: defaultdict[str, int] = defaultdict(int)
    for item in records:
        for tag in item["tags"]:
            tag_counts[tag] += 1
            tag_engagement[tag] += item["metrics"]["engagement"]
    tags_top = [
        {
            "tag": tag,
            "count": count,
            "avg_engagement": round(tag_engagement[tag] / count, 1) if count else 0,
        }
        for tag, count in tag_counts.most_common(15)
    ]

    titled = [item for item in records if item["note"].title]
    title_avg_len = round(sum(item["features"]["len"] for item in titled) / len(titled), 1) if titled else 0
    bucket_counts: Counter[str] = Counter(_length_bucket(item["features"]["len"]) for item in titled)
    title_buckets = [
        {"label": label, "count": bucket_counts.get(label, 0)}
        for label in ("≤10", "11-16", "17-24", ">24")
    ]
    title_features_summary = {
        key: sum(1 for item in titled if item["features"][key])
        for key in ("has_number", "has_question", "has_exclaim", "has_emoji", "has_bracket")
    }

    hour_counts: Counter[int] = Counter(item["published"].hour for item in records)
    hours = [{"hour": hour, "count": hour_counts.get(hour, 0)} for hour in range(24)]

    media_stats: dict[str, dict[str, Any]] = {}
    for media in ("image", "video"):
        subset = [item for item in records if item["media"] == media]
        engagement = sum(item["metrics"]["engagement"] for item in subset)
        media_stats[media] = {
            "count": len(subset),
            "avg_engagement": round(engagement / len(subset), 1) if subset else 0,
        }

    author_stats: defaultdict[str, dict[str, int]] = defaultdict(lambda: {"count": 0, "engagement": 0})
    for item in records:
        name = (item["note"].author_name or "").strip()
        if not name:
            continue
        author_stats[name]["count"] += 1
        author_stats[name]["engagement"] += item["metrics"]["engagement"]
    authors_top = sorted(
        (
            {
                "author": name,
                "count": stats["count"],
                "total_engagement": stats["engagement"],
                "avg_engagement": round(stats["engagement"] / stats["count"], 1) if stats["count"] else 0,
            }
            for name, stats in author_stats.items()
        ),
        key=lambda row: (row["total_engagement"], row["count"]),
        reverse=True,
    )[:10]

    return {
        "filters": {"platform": platform, "keyword": keyword, "days": days, "limit": limit},
        "summary": {
            "total_notes": total,
            "with_metrics": with_metrics,
            "missing_metrics": total - with_metrics,
            "total_engagement": total_engagement,
            "avg_engagement": round(total_engagement / total, 1) if total else 0,
            "max_engagement": max_engagement,
        },
        "items": items,
        "features": {
            "tags": tags_top,
            "title": {
                "avg_len": title_avg_len,
                "buckets": title_buckets,
                "has_number": title_features_summary["has_number"],
                "has_question": title_features_summary["has_question"],
                "has_exclaim": title_features_summary["has_exclaim"],
                "has_emoji": title_features_summary["has_emoji"],
                "has_bracket": title_features_summary["has_bracket"],
            },
            "hours": hours,
            "media": media_stats,
            "authors": authors_top,
        },
    }
