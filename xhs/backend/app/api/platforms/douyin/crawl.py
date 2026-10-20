from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.platforms.douyin import adapter
from backend.app.platforms.douyin.ingest import upsert_works
from backend.app.platforms.douyin.loader import DouyinVendorImportError
from backend.app.platforms.douyin.normalize import work_info_to_row
from backend.app.api.platforms.douyin._common import (
    account_auth,
    owned_douyin_account,
    serialize_row,
)

router = APIRouter(prefix="/douyin/crawl", tags=["douyin-crawl"])


class UserWorksRequest(BaseModel):
    account_id: int
    user_url: str = Field(min_length=1)
    max_cursor: str = "0"
    save: bool = False


class WorkDetailRequest(BaseModel):
    account_id: int
    url: str = Field(min_length=1)


class WorkMediaResolveRequest(BaseModel):
    account_id: int
    url: str = Field(min_length=1)


def _rows_from_items(items: list[dict]) -> list[dict]:
    rows = []
    for item in items:
        try:
            rows.append(work_info_to_row(item))
        except Exception:
            continue
    return rows


@router.post("/user-works")
def user_works(
    payload: UserWorksRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, payload.account_id)
    try:
        auth = account_auth(db, account)
        user_url = adapter.normalize_user_url(payload.user_url)
        result = adapter.fetch_user_works(auth, user_url, payload.max_cursor)
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    rows = _rows_from_items(result["items"])
    counts = {"created": 0, "skipped": 0, "assets_failed": 0}
    if payload.save and rows:
        counts = upsert_works(db, current_user.id, account, rows, source="user_crawl")
    return {
        "items": [serialize_row(row) for row in rows],
        "max_cursor": result["max_cursor"],
        "has_more": result["has_more"],
        "created": counts["created"],
        "skipped": counts["skipped"],
        "assets_failed": counts["assets_failed"],
    }


@router.post("/work-detail")
def work_detail(
    payload: WorkDetailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, payload.account_id)
    try:
        auth = account_auth(db, account)
        aweme = adapter.fetch_work_detail(auth, payload.url)
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return serialize_row(work_info_to_row(aweme))


@router.post("/work-media/resolve")
def work_media_resolve(
    payload: WorkMediaResolveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, payload.account_id)
    try:
        auth = account_auth(db, account)
        media = adapter.resolve_work_media(auth, payload.url)
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return media
