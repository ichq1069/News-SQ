from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.services import x_browser_login, x_crawl_service
from backend.app.services.account_service import (
    serialize_account,
    upsert_platform_account_from_login,
)

router = APIRouter(prefix="/platforms/x", tags=["x"])


class SettingPayload(BaseModel):
    proxy: str = ""


class PreviewRequest(BaseModel):
    account_id: int
    username: str = ""


class CrawlRequest(BaseModel):
    account_id: int
    username: str = ""
    urls: list[str] = Field(default_factory=list)


@router.get("/settings")
def read_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return x_crawl_service.serialize_setting(x_crawl_service.get_setting(db))


@router.put("/settings")
def update_settings(
    payload: SettingPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = x_crawl_service.save_setting(db, payload.proxy)
    return x_crawl_service.serialize_setting(row)


@router.post("/preview")
def preview(
    payload: PreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """立即返回 task_id；get_user_posts 过重会触发 CDN 524，须后台执行。"""
    x_crawl_service.owned_x_account(db, current_user, payload.account_id)
    from backend.app.platforms.x.adapter import parse_screen_name

    if not parse_screen_name(payload.username):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请输入 X 用户名或主页链接")
    task_id = x_crawl_service.start_preview_task(current_user.id, payload.account_id, payload.username)
    return {"task_id": task_id, "status": "running"}


@router.get("/preview/{task_id}")
def preview_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
):
    return x_crawl_service.get_preview_task(task_id, current_user.id)


@router.post("/crawl")
def crawl(
    payload: CrawlRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.urls:
        return x_crawl_service.create_job(
            db,
            current_user,
            account_id=payload.account_id,
            username=payload.username,
            urls=payload.urls,
        )
    # 整号采集：无 urls 时同步 get_user_posts 同样会 524，改为后台解析。
    x_crawl_service.owned_x_account(db, current_user, payload.account_id)
    from backend.app.platforms.x.adapter import parse_screen_name

    if not parse_screen_name(payload.username):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请输入 X 用户名或主页链接")
    task_id = x_crawl_service.start_crawl_resolve_task(current_user.id, payload.account_id, payload.username)
    return {"task_id": task_id, "status": "running", "mode": "resolve"}


@router.get("/crawl/resolve/{task_id}")
def crawl_resolve_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
):
    return x_crawl_service.get_crawl_resolve_task(task_id, current_user.id)


@router.get("/jobs")
def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return x_crawl_service.list_jobs(db, current_user, page=page, page_size=page_size)


@router.get("/jobs/{job_id}")
def job_detail(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return x_crawl_service.get_job_detail(db, current_user, job_id)


@router.post("/jobs/{job_id}/cancel")
def cancel(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return x_crawl_service.cancel_job(db, current_user, job_id)


@router.post("/jobs/{job_id}/retry-failed")
def retry_failed(
    job_id: int,
    force: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return x_crawl_service.retry_failed(db, current_user, job_id, force=force)


class BrowserLoginStartPayload(BaseModel):
    proxy: str = ""


class BrowserInputPayload(BaseModel):
    type: str = Field(pattern="^(mouse_move|mouse_down|mouse_up|wheel|text|key|navigate)$")
    x: float = 0
    y: float = 0
    button: str = "left"
    delta_y: float = 0
    key: str = ""
    text: str = ""
    url: str = ""


@router.post("/browser-login/start")
def start_browser_login(
    payload: BrowserLoginStartPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    x_browser_login.manager.cleanup()
    proxy = (payload.proxy or "").strip()
    if not proxy:
        setting = x_crawl_service.get_setting(db, create=False)
        proxy = (setting.proxy if setting else "") or ""
    if not proxy and x_browser_login.CONFIG.proxy_required:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未配置代理，请先在上方「全局代理」中保存代理地址",
        )
    session = x_browser_login.manager.start(current_user.id, proxy)
    return {"session_id": session.id, "width": 1200, "height": 850}


@router.get("/browser-login/{session_id}/frame")
def browser_login_frame(
    session_id: str,
    after: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
):
    session = x_browser_login.manager.get(session_id, current_user.id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="登录窗口已关闭")
    return session.wait_frame(after)


@router.post("/browser-login/{session_id}/input")
def browser_login_input(
    session_id: str,
    payload: BrowserInputPayload,
    current_user: User = Depends(get_current_user),
):
    session = x_browser_login.manager.get(session_id, current_user.id)
    if session is None or session.closed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="登录窗口已关闭")
    session.enqueue(payload.model_dump())
    return {"ok": True}


@router.post("/browser-login/{session_id}/finish")
def finish_browser_login(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = x_browser_login.manager.get(session_id, current_user.id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="登录窗口已关闭")
    try:
        result = session.finish()
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    try:
        account, action = upsert_platform_account_from_login(
            db=db,
            user_id=current_user.id,
            platform="x",
            sub_type="web",
            user_info=result["user_info"],
            cookies_text=result["cookie_string"],
        )
        db.commit()
        db.refresh(account)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存账号失败: {exc}",
        ) from exc
    x_browser_login.manager.remove(session_id)
    return serialize_account(account, action)


@router.post("/browser-login/{session_id}/cancel")
def cancel_browser_login(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    session = x_browser_login.manager.get(session_id, current_user.id)
    if session is not None:
        session.close()
        x_browser_login.manager.remove(session_id)
    return {"ok": True}
