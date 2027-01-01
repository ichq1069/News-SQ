from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import KeywordCollectRun, KeywordCollectTask, PlatformAccount, User
from backend.app.schemas.common import paginated

router = APIRouter(prefix="/keyword-collect", tags=["keyword-collect"])


class KeywordCollectTaskUpsert(BaseModel):
    name: str = Field(default="", max_length=128)
    platform_account_id: int
    keywords: list[str] = Field(default_factory=list, max_length=50)
    # 采集来源：keyword=关键词搜索；homefeed=账号首页推荐；both=两者都采
    collect_mode: str = Field(default="keyword", pattern="^(keyword|homefeed|both)$")
    # 首页推荐频道：homefeed_recommend=推荐，或 homefeed.fitness_v3 等垂类频道
    homefeed_category: str = Field(default="homefeed_recommend", max_length=64)
    interval_minutes: int = Field(default=60, ge=30, le=1440)
    max_notes_per_keyword: int = Field(default=20, ge=1, le=100)
    fetch_comments: bool = False
    enabled: bool = True


class CollectPreferenceUpdate(BaseModel):
    enabled: Optional[bool] = None
    rule_enabled: Optional[bool] = None
    ai_enabled: Optional[bool] = None
    min_score: Optional[int] = Field(default=None, ge=0, le=100)
    ai_max_calls_per_run: Optional[int] = Field(default=None, ge=1, le=200)
    manual_blocked_authors: Optional[list[str]] = Field(default=None, max_length=100)
    manual_negative_terms: Optional[list[str]] = Field(default=None, max_length=100)
    manual_positive_terms: Optional[list[str]] = Field(default=None, max_length=100)


def _serialize_task(t: KeywordCollectTask, db: Session) -> dict:
    last_runs = db.scalars(
        select(KeywordCollectRun)
        .where(KeywordCollectRun.task_id == t.id)
        .order_by(KeywordCollectRun.id.desc())
        .limit(20)
    ).all()
    account = db.get(PlatformAccount, t.platform_account_id)
    return {
        "id": t.id,
        "name": t.name or "",
        "platform_account_id": t.platform_account_id,
        "account": {
            "id": account.id,
            "nickname": account.nickname or "",
            "sub_type": account.sub_type or "",
            "status": account.status or "",
            "status_message": account.status_message or "",
        } if account is not None else None,
        "keywords": t.keywords or [],
        "collect_mode": t.collect_mode or "keyword",
        "homefeed_category": t.homefeed_category or "homefeed_recommend",
        "interval_minutes": t.interval_minutes,
        "max_notes_per_keyword": t.max_notes_per_keyword,
        "fetch_comments": bool(t.fetch_comments),
        "enabled": bool(t.enabled),
        "last_run_at": t.last_run_at.isoformat() if t.last_run_at else None,
        "last_result": t.last_result or None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "runs": [{
            "id": r.id,
            "keyword": r.keyword,
            "added": r.added,
            "skipped": r.skipped,
            "failed": r.failed,
            "error": r.error or "",
            "details": r.details or None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        } for r in last_runs],
    }


def _owned_account(db: Session, user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.get("")
def list_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    q = select(KeywordCollectTask).where(KeywordCollectTask.user_id == current_user.id)
    items = db.scalars(q.order_by(KeywordCollectTask.id.desc())).all()
    return paginated([_serialize_task(t, db) for t in items], page, page_size)


@router.post("")
def create_task(
    payload: KeywordCollectTaskUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _owned_account(db, current_user, payload.platform_account_id)
    keywords = [k.strip() for k in payload.keywords if k and k.strip()]
    if payload.collect_mode in ("keyword", "both") and not keywords:
        raise HTTPException(status_code=400, detail="keywords required")
    default_name = keywords[0] if keywords else ("首页推荐" if payload.collect_mode == "homefeed" else "")
    task = KeywordCollectTask(
        user_id=current_user.id,
        name=payload.name or default_name,
        platform_account_id=payload.platform_account_id,
        keywords=keywords,
        collect_mode=payload.collect_mode,
        homefeed_category=(payload.homefeed_category or "homefeed_recommend").strip() or "homefeed_recommend",
        interval_minutes=max(payload.interval_minutes, 30),
        max_notes_per_keyword=payload.max_notes_per_keyword,
        fetch_comments=1 if payload.fetch_comments else 0,
        enabled=1 if payload.enabled else 0,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return _serialize_task(task, db)


@router.get("/preference")
def get_collect_preference(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """采集偏好学习：开关、学到的规则、AI 偏好画像与反馈统计。"""
    from backend.app.services import collect_preference as pref_service

    pref = pref_service.get_or_create_preference(db, current_user.id)
    return pref_service.serialize_preference(db, pref)


@router.put("/preference")
def update_collect_preference(
    payload: CollectPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from backend.app.services import collect_preference as pref_service

    pref = pref_service.get_or_create_preference(db, current_user.id)
    pref = pref_service.update_preference(db, pref, payload.model_dump(exclude_unset=True))
    return pref_service.serialize_preference(db, pref)


@router.post("/preference/refresh")
def refresh_collect_preference(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """立即重新学习规则并用文本模型重建偏好画像。"""
    from backend.app.services import collect_preference as pref_service

    pref = pref_service.get_or_create_preference(db, current_user.id)
    return pref_service.refresh_preference(db, pref, rebuild_profile=True)


@router.put("/{task_id}")
def update_task(
    task_id: int,
    payload: KeywordCollectTaskUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    _owned_account(db, current_user, payload.platform_account_id)
    keywords = [k.strip() for k in payload.keywords if k and k.strip()]
    if payload.collect_mode in ("keyword", "both") and not keywords:
        raise HTTPException(status_code=400, detail="keywords required")
    default_name = keywords[0] if keywords else ("首页推荐" if payload.collect_mode == "homefeed" else "")
    task.name = payload.name or default_name
    task.platform_account_id = payload.platform_account_id
    task.keywords = keywords
    task.collect_mode = payload.collect_mode
    task.homefeed_category = (payload.homefeed_category or "homefeed_recommend").strip() or "homefeed_recommend"
    task.interval_minutes = max(payload.interval_minutes, 30)
    task.max_notes_per_keyword = payload.max_notes_per_keyword
    task.fetch_comments = 1 if payload.fetch_comments else 0
    task.enabled = 1 if payload.enabled else 0
    db.commit()
    db.refresh(task)
    return _serialize_task(task, db)


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    from sqlalchemy import delete as sa_delete
    db.execute(sa_delete(KeywordCollectRun).where(KeywordCollectRun.task_id == task.id))
    db.delete(task)
    db.commit()
    return {"ok": True}


@router.get("/homefeed/channels")
def list_homefeed_channels(
    account_id: int = Query(..., ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """返回首页推荐可选频道（推荐 + 穿搭/美食/健身等垂类）；接口失败时回退内置列表。"""
    from backend.app.services.keyword_collect_service import HOME_FEED_CHANNELS

    account = _owned_account(db, current_user, account_id)
    fallback = [{"id": cid, "name": name} for cid, name in HOME_FEED_CHANNELS.items()]
    from backend.app.models import AccountCookieVersion
    from backend.app.core.security import decrypt_text
    from backend.app.api.platforms.xhs.pc import _cookies_to_string, get_xhs_pc_api_adapter_factory

    cookie_version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if cookie_version is None:
        return {"items": fallback, "ok": False, "error": "账号没有登录 Cookie，请先登录"}
    try:
        cookies = _cookies_to_string(decrypt_text(cookie_version.encrypted_cookies))
        adapter = get_xhs_pc_api_adapter_factory()(cookies)
        ok, message, channels = adapter.get_homefeed_channels()
        if ok and channels:
            return {"items": channels, "ok": True, "error": ""}
        return {"items": fallback, "ok": False, "error": message or "频道列表获取失败"}
    except Exception as exc:  # noqa: BLE001
        return {"items": fallback, "ok": False, "error": str(exc)[:200]}


@router.get("/{task_id}")
def get_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return _serialize_task(task, db)


@router.post("/{task_id}/run-now")
def run_task_now(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """立即执行一轮关键词采集：后台线程运行，接口立即返回，避免网关 524 超时。"""
    task = db.scalars(
        select(KeywordCollectTask).where(
            KeywordCollectTask.id == task_id,
            KeywordCollectTask.user_id == current_user.id,
        )
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    from backend.app.services.keyword_collect_service import (
        is_keyword_task_running,
        start_keyword_task_background,
    )

    if is_keyword_task_running(task_id) or not start_keyword_task_background(task_id):
        db.refresh(task)
        return {
            "ok": True,
            "started": False,
            "running": True,
            "message": "任务正在执行中，请稍后刷新详情",
            "task": _serialize_task(task, db),
        }
    db.refresh(task)
    return {
        "ok": True,
        "started": True,
        "running": True,
        "message": "已开始执行，后台采集运行中",
        "task": _serialize_task(task, db),
    }
