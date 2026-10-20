from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.api.platforms.weibo._common import (
    fetch_status_json,
    load_account_cookie,
    owned_weibo_account,
    parse_status_id,
    parse_uid,
    search_statuses,
    serialize_row,
)
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.platforms.weibo.loader import WeiboVendorImportError, load_apis
from backend.app.services import crawl_guard
from backend.app.services.weibo_ingest import upsert_works
from backend.app.services.weibo_normalize import normalize_status
from backend.app.services.weibo_visitor import VisitorSessionExpired, visitor_manager

router = APIRouter(prefix="/platforms/weibo", tags=["weibo"])


class UserPostsRequest(BaseModel):
    account_id: int
    uid: str = Field(min_length=1)
    page: int = Field(default=1, ge=1)
    since_id: str = ""
    save: bool = False


class SearchRequest(BaseModel):
    account_id: int
    keyword: str = Field(min_length=1)
    page: int = Field(default=1, ge=1)
    save_ids: list[str] = Field(default_factory=list)


class FetchDetailRequest(BaseModel):
    link: str = Field(min_length=1)
    account_id: Optional[int] = None
    save: bool = False


class HotSearchRequest(BaseModel):
    keyword: str = ""


def _rows_from_statuses(statuses: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for item in statuses:
        try:
            row = normalize_status(item)
            if row.get("note_id"):
                rows.append(row)
        except Exception:
            continue
    return rows


@router.post("/user-posts")
def user_posts(
    payload: UserPostsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_weibo_account(db, current_user, payload.account_id)
    cookie_str = load_account_cookie(db, account)
    uid = parse_uid(payload.uid)
    if not uid:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="无法从输入解析微博 uid（支持数字 uid 或 weibo.com/u/{uid} 链接）",
        )
    crawl_guard.pace("weibo", str(account.id))

    try:
        WeiboApis, _ = load_apis()
        success, msg, res_json = WeiboApis().getUserPosted(
            uid, str(payload.page), payload.since_id, cookie_str
        )
    except WeiboVendorImportError as exc:
        raise HTTPException(status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if not success:
        code = (
            http_status.HTTP_429_TOO_MANY_REQUESTS
            if crawl_guard.is_rate_limited(msg)
            else http_status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=f"主页采集失败: {msg}")
    if not isinstance(res_json, dict) or res_json.get("ok") != 1:
        reason = ""
        if isinstance(res_json, dict):
            reason = str(res_json.get("reason") or res_json.get("msg") or "")
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"主页采集失败: {reason or '接口异常（可能 Cookie 失效或触发风控）'}",
        )

    data = res_json.get("data") or {}
    statuses = data.get("list") if isinstance(data, dict) else None
    if not isinstance(statuses, list):
        statuses = data if isinstance(data, list) else []
    next_since_id = str(data.get("since_id") or "") if isinstance(data, dict) else ""
    total = data.get("total") if isinstance(data, dict) else None

    rows = _rows_from_statuses(statuses)
    counts = {"created": 0, "skipped": 0, "assets_failed": 0}
    if payload.save and rows:
        counts = upsert_works(db, current_user.id, account, rows, source="user_crawl")

    return {
        "items": [serialize_row(row) for row in rows],
        "fetched": len(rows),
        "next_since_id": next_since_id,
        "has_more": bool(next_since_id),
        "total": total,
        "created": counts["created"],
        "skipped": counts["skipped"],
        "assets_failed": counts["assets_failed"],
    }


@router.post("/search")
def search(
    payload: SearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_weibo_account(db, current_user, payload.account_id)
    cookie_str = load_account_cookie(db, account)
    crawl_guard.pace("weibo", str(account.id))

    try:
        mblogs, warning = search_statuses(cookie_str, payload.keyword, payload.page)
    except Exception as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"搜索失败: {exc}") from exc

    rows = _rows_from_statuses(mblogs)
    counts = {"created": 0, "skipped": 0, "assets_failed": 0}
    if payload.save_ids:
        selected = [row for row in rows if row.get("note_id") in set(payload.save_ids)]
        for note_id in set(payload.save_ids) - {str(row.get("note_id")) for row in selected}:
            try:
                crawl_guard.pace("weibo", str(account.id))
                detail = fetch_status_json(note_id, cookie_str)
                row = normalize_status(detail)
                if row.get("note_id"):
                    selected.append(row)
            except Exception:
                continue
        if selected:
            counts = upsert_works(db, current_user.id, account, selected, source="keyword_save")

    return {
        "items": [serialize_row(row) for row in rows],
        "warning": warning,
        "created": counts["created"],
        "skipped": counts["skipped"],
        "assets_failed": counts["assets_failed"],
    }


@router.post("/fetch-detail")
def fetch_detail(
    payload: FetchDetailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    status_id = parse_status_id(payload.link)
    if not status_id:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="无法解析微博链接或 ID（支持 weibo.com/{uid}/{mblogid}、m.weibo.cn/detail/{id}、纯 ID）",
        )

    account = None
    cookie_str = None
    if payload.account_id is not None:
        account = owned_weibo_account(db, current_user, payload.account_id)
        cookie_str = load_account_cookie(db, account)
        crawl_guard.pace("weibo", str(account.id))

    try:
        status_json = fetch_status_json(status_id, cookie_str)
    except Exception as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"详情采集失败: {exc}") from exc

    row = normalize_status(status_json)
    if not row.get("note_id"):
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="详情采集失败: 响应缺少作品 ID（微博可能已删除）",
        )

    counts = {"created": 0, "skipped": 0, "assets_failed": 0}
    if payload.save:
        if account is None:
            raise HTTPException(
                status_code=http_status.HTTP_400_BAD_REQUEST,
                detail="入库需要选择微博账号",
            )
        counts = upsert_works(db, current_user.id, account, [row], source="link_save")

    return {
        "item": serialize_row(row),
        "created": counts["created"],
        "skipped": counts["skipped"],
        "assets_failed": counts["assets_failed"],
    }


@router.post("/hot-search")
def hot_search(
    payload: HotSearchRequest,
):
    keyword = (payload.keyword or "").strip()
    try:
        session = visitor_manager.get_session()
        if keyword:
            response = session.get(
                "https://weibo.com/ajax/side/search",
                params={"keywords": keyword},
                headers={"Referer": "https://weibo.com/"},
                timeout=30,
            )
            data = (response.json().get("data") or {})
            suggestions = [
                str(item.get("word") or item.get("word_scheme") or "")
                for item in (data.get("hotquery") or data.get("users") or [])
                if isinstance(item, dict)
            ]
            return {"items": [w for w in suggestions if w], "warning": "" if suggestions else "联想为空，可直接使用热搜榜"}
        response = session.get(
            "https://weibo.com/ajax/side/hotSearch",
            headers={"Referer": "https://weibo.com/"},
            timeout=30,
        )
        payload_json = response.json()
        items = []
        for item in (payload_json.get("data") or {}).get("realtime") or []:
            if not isinstance(item, dict):
                continue
            items.append({
                "word": str(item.get("word") or ""),
                "num": item.get("num"),
                "rank": item.get("rank"),
                "label_name": str(item.get("label_name") or ""),
                "topic_scheme": str(item.get("word_scheme") or ""),
            })
        return {"items": items, "warning": ""}
    except VisitorSessionExpired as exc:
        raise HTTPException(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"访客会话获取失败: {exc}",
        ) from exc
