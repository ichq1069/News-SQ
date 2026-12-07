from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.core.time import shanghai_now
from backend.app.models import Note, PlatformAccount, User

router = APIRouter(prefix="/douyin/analytics", tags=["douyin-analytics"])


def _metrics(note: Note) -> dict[str, int]:
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    likes = int(raw.get("digg_count") or 0)
    collects = int(raw.get("collect_count") or 0)
    comments = int(raw.get("comment_count") or 0)
    shares = int(raw.get("share_count") or 0)
    return {
        "likes": likes,
        "collects": collects,
        "comments": comments,
        "shares": shares,
        "engagement": likes + collects + comments + shares,
    }


@router.get("/overview")
def overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """抖音总览：聚合已入库抖音作品、账号状态、互动与作者分布。"""
    notes = db.scalars(
        select(Note)
        .where(Note.user_id == current_user.id, Note.platform == "douyin", Note.deleted_at.is_(None))
        .order_by(Note.created_at.desc())
    ).all()
    accounts = db.scalars(
        select(PlatformAccount).where(
            PlatformAccount.user_id == current_user.id,
            PlatformAccount.platform == "douyin",
            PlatformAccount.status != "deleted",
        )
    ).all()

    today = shanghai_now().date()
    today_crawls = len([n for n in notes if n.created_at and n.created_at.date() == today])
    total_engagement = sum(_metrics(n)["engagement"] for n in notes)

    type_counts: Counter[str] = Counter()
    author_counts: Counter[str] = Counter()
    for n in notes:
        raw = n.raw_json if isinstance(n.raw_json, dict) else {}
        wt = str(raw.get("work_type") or "")
        if wt:
            type_counts[wt] += 1
        if n.author_name:
            author_counts[n.author_name] += 1

    return {
        "platform": "douyin",
        "today_crawls": today_crawls,
        "saved_notes": len(notes),
        "video_count": int(type_counts.get("video", 0)),
        "image_count": int(type_counts.get("images", 0)),
        "healthy_accounts": len([a for a in accounts if a.status in ("active", "healthy")]),
        "at_risk_accounts": len([a for a in accounts if a.status not in ("active", "healthy")]),
        "total_engagement": total_engagement,
        "top_authors": [
            {"author_name": name, "note_count": count}
            for name, count in author_counts.most_common(5)
        ],
        "recent_activity": [
            {"type": "note", "title": n.title or n.note_id, "status": "saved"}
            for n in notes[:5]
        ],
    }
