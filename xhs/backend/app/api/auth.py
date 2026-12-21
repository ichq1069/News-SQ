from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin, get_current_user
from backend.app.core.login_throttle import ensure_login_allowed, record_login_failure, record_login_success
from backend.app.core.security import (
    create_access_token,
    create_impersonation_access_token,
    create_impersonation_refresh_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from backend.app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class AuthCredentials(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=6, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class ImpersonateRequest(BaseModel):
    user_id: int = Field(ge=1)


class ImpersonateRefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class UserResponse(BaseModel):
    id: int
    username: str
    role: str = "user"


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: Optional[UserResponse] = None


def _serialize_user(user: User) -> dict:
    return {"id": user.id, "username": user.username, "role": user.role or "user"}


def _token_response(user: User) -> dict:
    return {
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(user.id),
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@router.post("/register")
def register(credentials: AuthCredentials, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.public_registration_enabled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="公开注册已关闭")
    username = credentials.username.strip()
    reserved = (settings.admin_username or "").strip().casefold()
    if reserved and username.casefold() == reserved:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该用户名不可用")
    existing_user = db.scalar(select(User).where(User.username == username))
    if existing_user is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")

    user = User(username=username, password_hash=hash_password(credentials.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token_response(user)


@router.post("/login")
def login(credentials: AuthCredentials, request: Request, db: Session = Depends(get_db)):
    username = credentials.username.strip()
    ensure_login_allowed(request, username, scope="admin")
    user = db.scalar(select(User).where(User.username == username))
    if user is None or not verify_password(credentials.password, user.password_hash):
        record_login_failure(request, username, scope="admin")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    record_login_success(request, username, scope="admin")
    return _token_response(user)


@router.post("/refresh")
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    decoded = decode_token(payload.refresh_token)
    if decoded.get("token_type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    user = db.get(User, decoded["user_id"])
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return {"access_token": create_access_token(user.id), "token_type": "bearer"}


@router.post("/logout")
def logout():
    return {"status": "ok"}


@router.post("/impersonate")
def impersonate(
    payload: ImpersonateRequest,
    actor: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, payload.user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    return {
        "access_token": create_impersonation_access_token(target.id, actor.id),
        "refresh_token": create_impersonation_refresh_token(target.id, actor.id),
        "token_type": "bearer",
        "user": _serialize_user(target),
        "actor": _serialize_user(actor),
    }


@router.post("/impersonate/refresh")
def impersonate_refresh(payload: ImpersonateRefreshRequest, db: Session = Depends(get_db)):
    decoded = decode_token(payload.refresh_token)
    if decoded.get("token_type") != "refresh" or not isinstance(decoded.get("imp"), int):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid impersonation refresh token")
    actor = db.get(User, int(decoded["imp"]))
    if actor is None or (actor.role or "user") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Impersonator is no longer an administrator")
    target = db.get(User, decoded["user_id"])
    if target is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return {
        "access_token": create_impersonation_access_token(target.id, actor.id),
        "token_type": "bearer",
    }


@router.post("/impersonate/exit")
def impersonate_exit(_: User = Depends(get_current_user)):
    return {"status": "ok"}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)
