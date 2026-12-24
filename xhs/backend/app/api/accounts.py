from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.adapters.xhs.creator_login_adapter import XhsCreatorLoginAdapter
from backend.app.adapters.xhs.pc_api_adapter import XhsPcApiAdapter
from backend.app.adapters.xhs.pc_login_adapter import XhsPcLoginAdapter
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.core.security import decrypt_text
from backend.app.core.time import shanghai_now
from backend.app.models import AccountCookieVersion, PlatformAccount, User
from backend.app.schemas.common import paginated
from backend.app.services.account_service import (
    account_profile_from_user_info,
    cookie_header_from_text,
    decode_cookie_text,
    enrich_user_info_with_xhs_self_profile,
    serialize_account,
    upsert_platform_account_from_login,
)
from xhs_utils.cookie_util import trans_cookies

router = APIRouter(prefix="/accounts", tags=["accounts"])


class CookieImportRequest(BaseModel):
    platform: str = Field(pattern="^(xhs|weibo|ins|x)$")
    sub_type: Optional[str] = Field(default=None, pattern="^(pc|creator)$")
    cookie_string: str = Field(min_length=3)
    sync_creator: bool = False
    username: str = ""


def get_pc_account_adapter() -> XhsPcLoginAdapter:
    return XhsPcLoginAdapter()


def get_creator_account_adapter() -> XhsCreatorLoginAdapter:
    return XhsCreatorLoginAdapter()


class XhsSelfProfileAdapter:
    def get_self_profile(self, cookies_text: str):
        return XhsPcApiAdapter(cookies_text).get_self_info()


def get_xhs_self_profile_adapter() -> XhsSelfProfileAdapter:
    return XhsSelfProfileAdapter()


def _select_adapter(sub_type: str, pc_adapter: XhsPcLoginAdapter, creator_adapter: XhsCreatorLoginAdapter):
    return creator_adapter if sub_type == "creator" else pc_adapter


def _sync_creator_account_from_pc_cookie(
    *,
    db: Session,
    user_id: int,
    platform: str,
    cookie_string: str,
    creator_adapter: XhsCreatorLoginAdapter,
):
    try:
        creator_result = creator_adapter.exchange_from_user_cookies(trans_cookies(cookie_string))
        creator_cookies_text = json.dumps(creator_result["cookies"], ensure_ascii=False, separators=(",", ":"))
        creator_user_info = creator_adapter.get_user_info(creator_result["cookies"])
        upsert_platform_account_from_login(
            db=db,
            user_id=user_id,
            platform=platform,
            sub_type="creator",
            user_info=creator_user_info,
            cookies_text=creator_cookies_text,
        )
    except Exception:
        return None
    return True


@router.get("")
def get_accounts(
    platform: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = select(PlatformAccount).where(
        PlatformAccount.user_id == current_user.id,
        PlatformAccount.status != "deleted",
    )
    if platform:
        statement = statement.where(PlatformAccount.platform == platform)
    accounts = db.scalars(statement.order_by(PlatformAccount.created_at.desc())).all()
    return paginated(
        [serialize_account(account) for account in accounts],
        page,
        page_size,
    )


def _ds_user_id_from_cookie(cookie_string: str) -> str:
    for part in (cookie_string or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key.strip() == "ds_user_id":
            return value.strip()
    return ""


def _has_session_cookie(cookie_string: str) -> bool:
    for part in (cookie_string or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key.strip() == "sessionid" and value.strip():
            return True
    return False


def _is_throttle_error(text: str) -> bool:
    lowered = (text or "").lower()
    return (
        "spam" in lowered
        or "限流" in text
        or "wait a few minutes" in lowered
        or "429" in lowered
    )


@router.post("/import-cookie")
def import_cookie(
    payload: CookieImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    pc_adapter: XhsPcLoginAdapter = Depends(get_pc_account_adapter),
    creator_adapter: XhsCreatorLoginAdapter = Depends(get_creator_account_adapter),
    self_profile_adapter: XhsSelfProfileAdapter = Depends(get_xhs_self_profile_adapter),
):
    if payload.platform == "weibo":
        from backend.app.adapters.weibo.weibo_adapter import WeiboAdapterError, WeiboApiAdapter

        weibo = WeiboApiAdapter(payload.cookie_string)
        try:
            user_info = weibo.get_self_info()
        except WeiboAdapterError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cookie is invalid or expired") from exc
        account, action = upsert_platform_account_from_login(
            db=db,
            user_id=current_user.id,
            platform="weibo",
            sub_type="web",
            user_info=user_info,
            cookies_text=payload.cookie_string,
        )
        db.commit()
        db.refresh(account)
        return serialize_account(account, action)

    if payload.platform == "ins":
        from backend.app.platforms.ins.adapter import InsAdapterError, InsApiAdapter
        from backend.app.services.ins_crawl_service import get_setting

        setting = get_setting(db, create=False)
        proxy = setting.proxy if setting else ""
        try:
            ins = InsApiAdapter(payload.cookie_string, proxy=proxy)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        unverified = False
        try:
            user_info = ins.get_self_info()
        except InsAdapterError as exc:
            username = payload.username.strip()
            if username:
                try:
                    info = ins.get_info(username)
                except Exception as info_exc:
                    ds_user_id = _ds_user_id_from_cookie(payload.cookie_string)
                    if ds_user_id and _has_session_cookie(payload.cookie_string) and _is_throttle_error(f"{exc} {info_exc}"):
                        user_info = {
                            "external_user_id": ds_user_id,
                            "nickname": username,
                            "avatar_url": "",
                            "profile": {"username": username, "unverified": True},
                        }
                        unverified = True
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"{exc}；用户名解析失败: {info_exc}",
                        ) from info_exc
                else:
                    if not isinstance(info, dict):
                        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="解析用户失败: 返回格式异常")
                    username = str(info.get("user_name") or username)
                    user_info = {
                        "external_user_id": str(info.get("user_id") or ""),
                        "nickname": username,
                        "avatar_url": "",
                        "profile": {"username": username},
                    }
            else:
                ds_user_id = _ds_user_id_from_cookie(payload.cookie_string)
                if not (
                    ds_user_id
                    and _has_session_cookie(payload.cookie_string)
                    and _is_throttle_error(str(exc))
                ):
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
                user_info = {
                    "external_user_id": ds_user_id,
                    "nickname": f"Instagram {ds_user_id}",
                    "avatar_url": "",
                    "profile": {"username": "", "unverified": True},
                }
                unverified = True
        account, action = upsert_platform_account_from_login(
            db=db,
            user_id=current_user.id,
            platform="ins",
            sub_type="web",
            user_info=user_info,
            cookies_text=payload.cookie_string,
        )
        if unverified:
            account.status_message = "Instagram 暂时限流，Cookie 未校验；稍后可点「检查」刷新"
        db.commit()
        db.refresh(account)
        return serialize_account(account, action)


    if payload.platform == "x":
        from backend.app.platforms.x.adapter import XAdapterError, XApiAdapter
        from backend.app.services.x_crawl_service import get_setting

        setting = get_setting(db, create=False)
        proxy = setting.proxy if setting else ""
        try:
            x_client = XApiAdapter(payload.cookie_string, proxy=proxy)
            user_info = x_client.get_self_info()
        except XAdapterError as exc:
            if not payload.username.strip():
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            try:
                info = XApiAdapter(payload.cookie_string, proxy=proxy).get_info(payload.username)
            except Exception as info_exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(info_exc)) from info_exc
            user_info = info
        account, action = upsert_platform_account_from_login(
            db=db,
            user_id=current_user.id,
            platform="x",
            sub_type="web",
            user_info=user_info,
            cookies_text=payload.cookie_string,
        )
        db.commit()
        db.refresh(account)
        return serialize_account(account, action)

    if payload.sub_type is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="sub_type is required for xhs accounts")

    adapter = _select_adapter(payload.sub_type, pc_adapter, creator_adapter)
    try:
        user_info = adapter.get_user_info(trans_cookies(payload.cookie_string))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cookie is invalid or expired") from exc

    if payload.sub_type == "pc":
        try:
            self_profile = self_profile_adapter.get_self_profile(cookie_header_from_text(payload.cookie_string))
            user_info = enrich_user_info_with_xhs_self_profile(user_info, self_profile)
        except Exception:
            pass

    account, action = upsert_platform_account_from_login(
        db=db,
        user_id=current_user.id,
        platform=payload.platform,
        sub_type=payload.sub_type,
        user_info=user_info,
        cookies_text=payload.cookie_string,
    )
    if payload.sub_type == "pc" and payload.sync_creator:
        _sync_creator_account_from_pc_cookie(
            db=db,
            user_id=current_user.id,
            platform=payload.platform,
            cookie_string=payload.cookie_string,
            creator_adapter=creator_adapter,
        )
    db.commit()
    db.refresh(account)
    return serialize_account(account, action)


@router.post("/{account_id}/check")
def check_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    pc_adapter: XhsPcLoginAdapter = Depends(get_pc_account_adapter),
    creator_adapter: XhsCreatorLoginAdapter = Depends(get_creator_account_adapter),
    self_profile_adapter: XhsSelfProfileAdapter = Depends(get_xhs_self_profile_adapter),
):
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    cookie_version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if cookie_version is None:
        account.status = "expired"
        account.status_message = "No stored cookie version"
        db.commit()
        db.refresh(account)
        return serialize_account(account)

    if account.platform == "weibo":
        from backend.app.adapters.weibo.weibo_adapter import WeiboApiAdapter

        cookies_text = decrypt_text(cookie_version.encrypted_cookies)
        health = WeiboApiAdapter(cookies_text).check_health(account_id=account.id)
        if health.get("state") == "active":
            account.status = "active"
            account.status_message = ""
            account.nickname = health.get("nickname") or account.nickname
            account.avatar_url = health.get("avatar_url") or account.avatar_url
            if health.get("uid"):
                account.external_user_id = str(health["uid"])
        elif health.get("state") == "expired":
            account.status = "expired"
            account.status_message = health.get("message") or "Cookie expired"
        else:
            message = health.get("message") or "check failed"
            if account.status != "expired":
                account.status_message = f"检查失败(非 Cookie 失效): {message}"
            else:
                account.status_message = f"检查失败: {message}"
        account.updated_at = shanghai_now()
        db.commit()
        db.refresh(account)
        return serialize_account(account)

    if account.platform == "ins":
        from backend.app.platforms.ins.adapter import InsApiAdapter
        from backend.app.services.ins_crawl_service import get_setting

        cookies_text = decrypt_text(cookie_version.encrypted_cookies)
        setting = get_setting(db, create=False)
        proxy = setting.proxy if setting else ""
        try:
            user_info = InsApiAdapter(cookies_text, proxy=proxy).get_self_info()
            account.status = "active"
            account.status_message = ""
            account.nickname = user_info.get("nickname") or account.nickname
            account.avatar_url = user_info.get("avatar_url") or account.avatar_url
            account.external_user_id = user_info.get("external_user_id") or account.external_user_id
            account.profile_json = json.dumps(
                account_profile_from_user_info(user_info), ensure_ascii=False, separators=(",", ":")
            )
        except Exception as exc:
            from backend.app.services.cookie_health import is_auth_failure

            if is_auth_failure(exc):
                account.status = "expired"
                account.status_message = str(exc)
            elif account.status != "expired":
                account.status_message = f"检查失败(非 Cookie 失效): {exc}"
            else:
                account.status_message = f"检查失败: {exc}"
        account.updated_at = shanghai_now()
        db.commit()
        db.refresh(account)
        return serialize_account(account)


    if account.platform == "x":
        from backend.app.platforms.x.adapter import XApiAdapter
        from backend.app.services.x_crawl_service import get_setting

        cookies_text = decrypt_text(cookie_version.encrypted_cookies)
        setting = get_setting(db, create=False)
        proxy = setting.proxy if setting else ""
        try:
            user_info = XApiAdapter(cookies_text, proxy=proxy).get_self_info()
            account.status = "active"
            account.status_message = ""
            account.nickname = user_info.get("nickname") or account.nickname
            account.avatar_url = user_info.get("avatar_url") or account.avatar_url
            account.external_user_id = user_info.get("external_user_id") or account.external_user_id
            account.profile_json = json.dumps(
                account_profile_from_user_info(user_info), ensure_ascii=False, separators=(",", ":")
            )
        except Exception as exc:
            from backend.app.services.cookie_health import is_auth_failure

            if is_auth_failure(exc):
                account.status = "expired"
                account.status_message = str(exc)
            elif account.status != "expired":
                account.status_message = f"检查失败(非 Cookie 失效): {exc}"
            else:
                account.status_message = f"检查失败: {exc}"
        account.updated_at = shanghai_now()
        db.commit()
        db.refresh(account)
        return serialize_account(account)

    adapter = _select_adapter(account.sub_type or "pc", pc_adapter, creator_adapter)
    try:
        cookies_text = decrypt_text(cookie_version.encrypted_cookies)
        user_info = adapter.get_user_info(decode_cookie_text(cookies_text))
        try:
            self_profile = self_profile_adapter.get_self_profile(cookie_header_from_text(cookies_text))
            user_info = enrich_user_info_with_xhs_self_profile(user_info, self_profile)
        except Exception:
            pass
        account.status = "active"
        account.status_message = ""
        account.nickname = user_info.get("nickname", account.nickname)
        account.avatar_url = user_info.get("avatar_url", account.avatar_url)
        account.external_user_id = user_info.get("external_user_id", account.external_user_id)
        account.profile_json = json.dumps(account_profile_from_user_info(user_info), ensure_ascii=False, separators=(",", ":"))
        account.updated_at = shanghai_now()

        if account.sub_type == "creator":
            try:
                from apis.xhs_creator_apis import XHS_Creator_Apis
                creator_cookies = decode_cookie_text(cookies_text)
                api = XHS_Creator_Apis()
                success, msg, _ = api.get_fileIds("image", creator_cookies)
                if not success:
                    account.status = "expired"
                    account.status_message = f"上传凭证获取失败: {msg}"
            except Exception as upload_exc:
                account.status = "expired"
                account.status_message = f"上传凭证验证异常: {upload_exc}"
    except Exception as exc:
        from backend.app.services.cookie_health import is_auth_failure

        if is_auth_failure(exc):
            account.status = "expired"
            account.status_message = str(exc)
        else:
            # 瞬时故障（网络/风控/接口抖动）不判过期，仅提示检查失败
            if account.status != "expired":
                account.status_message = f"检查失败(非 Cookie 失效): {exc}"
            else:
                account.status_message = f"检查失败: {exc}"
        account.updated_at = shanghai_now()

    db.commit()
    db.refresh(account)
    return serialize_account(account)


@router.delete("/{account_id}")
def delete_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = db.get(PlatformAccount, account_id)
    if account is None or account.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    for cookie_version in db.scalars(
        select(AccountCookieVersion).where(AccountCookieVersion.platform_account_id == account.id)
    ).all():
        db.delete(cookie_version)
    # Soft delete: keep the row so crawled notes/jobs keep a valid foreign key,
    # drop stored credentials and hide it from account listings.
    account.status = "deleted"
    account.status_message = ""
    account.profile_json = "{}"
    account.updated_at = shanghai_now()
    db.commit()
    return {"id": account_id, "status": "deleted"}
