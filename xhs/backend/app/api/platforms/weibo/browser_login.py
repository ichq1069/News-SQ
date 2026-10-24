from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import User
from backend.app.services import weibo_browser_login
from backend.app.services.account_service import (
    serialize_account,
    upsert_platform_account_from_login,
)

router = APIRouter(prefix="/platforms/weibo", tags=["weibo"])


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
):
    weibo_browser_login.manager.cleanup()
    proxy = (payload.proxy or "").strip()
    session = weibo_browser_login.manager.start(current_user.id, proxy)
    return {"session_id": session.id, "width": 1200, "height": 850}


@router.get("/browser-login/{session_id}/frame")
def browser_login_frame(
    session_id: str,
    after: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
):
    session = weibo_browser_login.manager.get(session_id, current_user.id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="登录窗口已关闭")
    return session.wait_frame(after)


@router.post("/browser-login/{session_id}/input")
def browser_login_input(
    session_id: str,
    payload: BrowserInputPayload,
    current_user: User = Depends(get_current_user),
):
    session = weibo_browser_login.manager.get(session_id, current_user.id)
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
    session = weibo_browser_login.manager.get(session_id, current_user.id)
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
            platform="weibo",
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
    weibo_browser_login.manager.remove(session_id)
    return serialize_account(account, action)


@router.post("/browser-login/{session_id}/cancel")
def cancel_browser_login(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    session = weibo_browser_login.manager.get(session_id, current_user.id)
    if session is not None:
        session.close()
        weibo_browser_login.manager.remove(session_id)
    return {"ok": True}
