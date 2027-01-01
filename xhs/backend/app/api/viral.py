from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.services import viral_analysis

router = APIRouter(prefix="/analytics", tags=["viral"])


@router.get("/viral")
def viral(
    platform: str = Query(default="", max_length=32),
    keyword: str = Query(default="", max_length=100),
    days: int = Query(default=0, ge=0, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return viral_analysis.analyze(
        db,
        user_id=current_user.id,
        platform=platform,
        keyword=keyword,
        days=days,
        limit=limit,
    )
