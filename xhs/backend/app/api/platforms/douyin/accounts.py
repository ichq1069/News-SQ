from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import PlatformAccount, User
from backend.app.platforms.douyin import adapter
from backend.app.platforms.douyin.loader import DouyinVendorImportError
from backend.app.services.account_service import (
    account_profile_from_user_info,
    upsert_platform_account_from_login,
)
from backend.app.api.platforms.douyin._common import (
    account_auth,
    owned_douyin_account,
    serialize_account,
)

router = APIRouter(prefix="/douyin/accounts", tags=["douyin-accounts"])


class CookieCreateRequest(BaseModel):
    cookie_string: str = Field(min_length=3)


def _user_info_from_verified(verified: dict) -> dict:
    return {
        "external_user_id": verified.get("external_user_id", ""),
        "nickname": verified.get("nickname", ""),
        "avatar_url": verified.get("avatar_url", ""),
    }


@router.get("")
def list_accounts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accounts = db.scalars(
        select(PlatformAccount)
        .where(
            PlatformAccount.user_id == current_user.id,
            PlatformAccount.platform == "douyin",
            PlatformAccount.status != "deleted",
        )
        .order_by(PlatformAccount.created_at.desc())
    ).all()
    return {"items": [serialize_account(account) for account in accounts]}


@router.post("")
def create_account(
    payload: CookieCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        verified = adapter.verify_cookie(payload.cookie_string)
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except adapter.DouyinAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    bundle = adapter.bundle_from_auth(verified["auth"])
    import json

    account, action = upsert_platform_account_from_login(
        db=db,
        user_id=current_user.id,
        platform="douyin",
        sub_type="web",
        user_info=_user_info_from_verified(verified),
        cookies_text=json.dumps(bundle, ensure_ascii=False, separators=(",", ":")),
    )
    db.commit()
    db.refresh(account)
    result = serialize_account(account)
    result["action"] = action
    return result


@router.delete("/{account_id}")
def delete_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, account_id)
    db.delete(account)
    db.commit()
    return {"deleted": True, "id": account_id}


@router.post("/{account_id}/test")
def test_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_douyin_account(db, current_user, account_id)
    try:
        auth = account_auth(db, account)
        DouyinAPI, _, _ = adapter._apis()
        sec_uid = DouyinAPI.get_my_sec_uid(auth)
        account.status = "active"
        account.status_message = ""
    except DouyinVendorImportError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        translated = adapter._translate(exc)
        account.status = "risk" if translated.risk else "expired"
        account.status_message = str(translated)
        db.commit()
        db.refresh(account)
        return serialize_account(account)
    db.commit()
    db.refresh(account)
    return serialize_account(account)
