from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import PlainTextResponse, Response
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin, get_current_user
from backend.app.core.time import shanghai_now
from backend.app.models import (
    NoteAsset,
    User,
    WechatAccount,
    WechatCallbackConfig,
    WechatDraft,
    WechatDraftArticle,
    WechatKeyword,
    WechatMaterial,
    WechatMessage,
    WechatPublishRecord,
    WechatQrcode,
)
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import drafts as draft_service
from backend.app.services.wechat import materials as material_service
from backend.app.services.wechat import messages as message_service
from backend.app.services.wechat import leaderboards as leaderboard_service
from backend.app.services.wechat import image_detail as image_detail_service
from backend.app.services.wechat import mini_assets
from backend.app.services.wechat import mini_capture as mini_capture_service
from backend.app.services.wechat import mini_growth
from backend.app.services.wechat import mini_pages as mini_page_service
from backend.app.services.wechat import mini_style
from backend.app.services.wechat import mini_tabbar as mini_tabbar_service
from backend.app.services.wechat import mini_ui as mini_ui_service
from backend.app.services.wechat import miniprogram_ci
from backend.app.services.wechat import path_maps as path_map_service
from backend.app.services.wechat import qrcodes as qrcode_service
from backend.app.services.wechat import sources as source_service
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.token import get_access_token
from backend.app.core.security import encrypt_text

router = APIRouter(prefix="/wechat", tags=["wechat"])


def _fail(exc: WechatError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=exc.as_dict())


def _account(db: Session, user: User, account_id: int) -> WechatAccount:
    account = db.get(WechatAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="公众号账号不存在")
    if account.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="无权操作该公众号")
    return account


def _adopt_generated_draft(db: Session, placeholder: WechatDraft, generated: WechatDraft) -> None:
    """把后台生成草稿的文章迁移到占位草稿，再删除临时草稿，避免外键约束和文章丢失。"""
    db.execute(delete(WechatDraftArticle).where(WechatDraftArticle.draft_id == placeholder.id))
    db.execute(
        update(WechatDraftArticle)
        .where(WechatDraftArticle.draft_id == generated.id)
        .values(draft_id=placeholder.id)
    )
    db.delete(generated)



class AccountPayload(BaseModel):
    name: str = Field(default="", max_length=128)
    app_id: str = Field(min_length=4, max_length=64)
    app_secret: str = Field(default="", max_length=128)
    account_type: str = "service"
    original_id: str = ""
    mini_private_key_path: str = Field(default="", max_length=255)
    follow_qr_url: str = Field(default="", max_length=1024)
    subscribe_reply: str = Field(default="", max_length=2000)
    subscribe_image_url: str = Field(default="", max_length=1024)


class AccountUpdatePayload(BaseModel):
    name: Optional[str] = None
    app_secret: Optional[str] = None
    account_type: Optional[str] = None
    original_id: Optional[str] = None
    mini_private_key_path: Optional[str] = None
    follow_qr_url: Optional[str] = Field(default=None, max_length=1024)
    subscribe_reply: Optional[str] = Field(default=None, max_length=2000)
    subscribe_image_url: Optional[str] = Field(default=None, max_length=1024)
    enabled: Optional[bool] = None


class MiniProgramPreviewPayload(BaseModel):
    version: str = Field(default="", max_length=32)


class MiniProgramUploadPayload(BaseModel):
    version: str = Field(default="", max_length=32)
    desc: str = Field(default="", max_length=100)
    robot: int = Field(default=1, ge=1, le=30)


class MiniPageSavePayload(BaseModel):
    config: dict[str, Any]


class MiniPagePublishPayload(BaseModel):
    note: str = Field(default="", max_length=255)


class MiniTabBarPayload(BaseModel):
    tabs: list[dict[str, Any]] = Field(default_factory=list)


class MiniUiPayload(BaseModel):
    enabled: bool = True
    tokens: dict[str, Any] = Field(default_factory=dict)


class MiniCapturePayload(BaseModel):
    allow_reviewer: bool = True
    group_ids: list[int] = Field(default_factory=list)
    uids: list[str] = Field(default_factory=list)


class MiniGroupPayload(BaseModel):
    name: str = Field(default="", max_length=64)
    remark: str = Field(default="", max_length=255)
    privileges: Optional[dict[str, Any]] = None
    default_duration: str = Field(default="permanent", max_length=16)
    is_default: bool = False


class MiniGroupUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)
    remark: Optional[str] = Field(default=None, max_length=255)
    privileges: Optional[dict[str, Any]] = None
    default_duration: Optional[str] = Field(default=None, max_length=16)
    is_default: Optional[bool] = None


class MiniGroupMemberDurationPayload(BaseModel):
    duration: str = Field(default="permanent", max_length=16)


class MiniGroupMembersPayload(BaseModel):
    user_ids: list[int] = Field(default_factory=list)
    duration: str = Field(default="", max_length=16)


class MiniGroupCodePayload(BaseModel):
    max_uses: int = Field(default=1, ge=1, le=100000)
    expires_days: int = Field(default=0, ge=0, le=3650)


class MiniPointAdjustPayload(BaseModel):
    delta: int = Field(default=0)
    reason: str = Field(default="", max_length=64)


class MiniGrowthConfigPayload(BaseModel):
    checkin_points: int | None = None
    streak_bonus: int | None = None
    streak_bonus_max_days: int | None = None
    upload_points: int | None = None
    invite_points: int | None = None
    browse_points: int | None = None
    share_points: int | None = None
    ad_double: int | None = None
    trial_group_id: int | None = None
    browse_limit: int | None = None
    share_limit: int | None = None
    upload_limit: int | None = None
    view_images_points: int | None = None
    view_images_limit: int | None = None
    album_seconds_points: int | None = None
    album_seconds_target: int | None = None
    app_duration_points: int | None = None
    app_duration_target: int | None = None
    makeup_days: int | None = None
    ad_unit_id: str | None = None
    custom_tasks: list[dict[str, Any]] | None = None
    spend_items: list[dict[str, Any]] | None = None
    entry_group_rules: list[dict[str, Any]] | None = None


class MiniPageAccessPayload(BaseModel):
    mode: str = Field(default="public", max_length=16)
    user_ids: list[int] | None = None
    group_ids: list[int] | None = None
    access_code: str = Field(default="", max_length=64)


class ArticlePayload(BaseModel):
    title: str = ""
    author: str = ""
    digest: str = ""
    content_html: str = ""
    content: str = ""
    thumb_media_id: str = ""
    content_source_url: str = ""
    need_open_comment: bool = False
    only_fans_can_comment: bool = False
    content_images: dict[str, Any] = Field(default_factory=dict)
    image_media_ids: list[str] = Field(default_factory=list)
    image_urls: list[str] = Field(default_factory=list)
    blocks: list[dict[str, Any]] = Field(default_factory=list)


class DraftPayload(BaseModel):
    account_id: int
    article_type: str = "news"
    articles: list[ArticlePayload] = Field(default_factory=list)
    source_note_ids: list[int] = Field(default_factory=list)
    submit: bool = True
    business_day: str = Field(default="", max_length=10)


class PreviewPayload(BaseModel):
    openid: str


class FromNotesPayload(BaseModel):
    account_id: int
    note_ids: list[int] = Field(default_factory=list)
    asset_ids: list[int] = Field(default_factory=list)
    article_type: str = "news"
    limit: int = Field(default=8, ge=1, le=20)
    business_day: str = Field(default="", max_length=10)


class MaterialFromUrlPayload(BaseModel):
    account_id: int
    url: str
    usage: str = "cover"
    filename: str = ""


class MaterialFromAssetPayload(BaseModel):
    account_id: int
    asset_id: int
    usage: str = "cover"


class CallbackConfigPayload(BaseModel):
    token: str = Field(default="", max_length=128)
    enabled: bool = False


class KeywordPayload(BaseModel):
    account_id: int
    keyword: str = Field(min_length=1, max_length=128)
    match_type: str = "exact"
    reply_content: str = Field(min_length=1)
    reply_image_url: str = Field(default="", max_length=1024)
    priority: int = Field(default=0, ge=0, le=100)
    enabled: bool = True


class QrcodePayload(BaseModel):
    account_id: int
    name: str = Field(default="", max_length=64)
    channel: str = Field(default="", max_length=64)
    subscribe_reply: str = ""
    scan_reply: str = ""
    binding_id: Optional[int] = None
    action_type: str = "album"
    action_config: dict[str, Any] = Field(default_factory=dict)


class QrcodeUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)
    subscribe_reply: Optional[str] = None
    scan_reply: Optional[str] = None
    binding_id: Optional[int] = None
    action_type: Optional[str] = None
    action_config: Optional[dict[str, Any]] = None
    enabled: Optional[bool] = None


class PathMapPayload(BaseModel):
    account_id: int
    path: str = Field(min_length=1, max_length=512)
    kind: str = Field(default="custom", max_length=24)
    binding_id: Optional[int] = None


class PathMapSaveQrcodePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)
    channel: Optional[str] = Field(default=None, max_length=64)


class KeywordUpdatePayload(BaseModel):
    keyword: Optional[str] = Field(default=None, min_length=1, max_length=128)
    match_type: Optional[str] = None
    reply_content: Optional[str] = None
    reply_image_url: Optional[str] = Field(default=None, max_length=1024)
    priority: Optional[int] = Field(default=None, ge=0, le=100)
    enabled: Optional[bool] = None


class MessageReplyPayload(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


ACCOUNT_TYPES = ("service", "subscription", "mini")


@router.get("/accounts")
def list_accounts(
    include_mini: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = select(WechatAccount)
    if not include_mini:
        statement = statement.where(WechatAccount.account_type != "mini")
    if current_user.role != "admin":
        statement = statement.where(WechatAccount.user_id == current_user.id)
    rows = db.scalars(statement.order_by(WechatAccount.id.desc())).all()
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "app_id": row.app_id,
                "account_type": row.account_type,
                "original_id": row.original_id,
                "mini_private_key_path": row.mini_private_key_path,
                "follow_qr_url": row.follow_qr_url or "",
                "subscribe_reply": row.subscribe_reply or "",
                "subscribe_image_url": row.subscribe_image_url or "",
                "enabled": row.enabled,
                "last_error": row.last_error,
                "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
    }


@router.post("/accounts")
def create_account(payload: AccountPayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.account_type not in ACCOUNT_TYPES:
        raise HTTPException(status_code=400, detail="不支持的账号类型")
    if not payload.app_secret:
        raise HTTPException(status_code=400, detail="AppSecret 不能为空")
    if db.scalar(select(WechatAccount).where(WechatAccount.app_id == payload.app_id)):
        raise HTTPException(status_code=400, detail="该 AppID 已绑定")
    account = WechatAccount(
        user_id=current_user.id,
        name=payload.name,
        app_id=payload.app_id,
        app_secret_enc=encrypt_text(payload.app_secret),
        account_type=payload.account_type,
        original_id=payload.original_id,
        mini_private_key_path=payload.mini_private_key_path,
        follow_qr_url=payload.follow_qr_url,
        subscribe_reply=payload.subscribe_reply,
        subscribe_image_url=payload.subscribe_image_url,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return {"id": account.id}


@router.put("/accounts/{account_id}")
def update_account(account_id: int, payload: AccountUpdatePayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = _account(db, current_user, account_id)
    if payload.name is not None:
        account.name = payload.name
    if payload.app_secret:
        account.app_secret_enc = encrypt_text(payload.app_secret)
        account.access_token_enc = ""
        account.token_expires_at = None
    if payload.account_type is not None:
        if payload.account_type not in ACCOUNT_TYPES:
            raise HTTPException(status_code=400, detail="不支持的账号类型")
        account.account_type = payload.account_type
    if payload.original_id is not None:
        account.original_id = payload.original_id
    if payload.mini_private_key_path is not None:
        account.mini_private_key_path = payload.mini_private_key_path
    if payload.follow_qr_url is not None:
        account.follow_qr_url = payload.follow_qr_url
    if payload.subscribe_reply is not None:
        account.subscribe_reply = payload.subscribe_reply.strip()
    if payload.subscribe_image_url is not None:
        account.subscribe_image_url = payload.subscribe_image_url.strip()
    if payload.enabled is not None:
        account.enabled = payload.enabled
    db.commit()
    return {"id": account.id}


@router.post("/accounts/{account_id}/follow-qr")
async def upload_follow_qr(
    account_id: int,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _account(db, current_user, account_id)
    content = await file.read(mini_assets.MAX_ASSET_BYTES + 1)
    try:
        result = mini_assets.save_image(account_id, content)
    except mini_assets.AssetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    base = link_service.public_base(request)
    path = f"/api/wechat/mini/assets/{account_id}/{result['file_name']}"
    return {
        **result,
        "path": path,
        "url": f"{base}{path}" if base else path,
    }


@router.delete("/accounts/{account_id}")
def delete_account(account_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = _account(db, current_user, account_id)
    account.enabled = False
    db.commit()
    return {"id": account.id, "status": "disabled"}


@router.post("/accounts/{account_id}/test")
def test_account(account_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = _account(db, current_user, account_id)
    try:
        get_access_token(db, account, force=True)
    except WechatError as exc:
        account.last_error = exc.message
        account.last_checked_at = shanghai_now()
        db.commit()
        raise _fail(exc) from exc
    account.last_error = ""
    account.last_checked_at = shanghai_now()
    db.commit()
    return {"ok": True}


def _mini_account(db: Session, user: User, account_id: int) -> WechatAccount:
    account = _account(db, user, account_id)
    if account.account_type != "mini":
        raise HTTPException(status_code=400, detail="该账号不是小程序账号")
    return account


def _mini_page_fail(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/accounts/{account_id}/miniprogram/pages")
def list_mini_pages(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return {"items": mini_page_service.list_pages(db, account_id)}


@router.get("/accounts/{account_id}/miniprogram/review-version")
def get_mini_review_version(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    account = db.get(WechatAccount, account_id)
    return {"review_version": account.review_version if account else ""}


@router.put("/accounts/{account_id}/miniprogram/review-version")
def set_mini_review_version(
    account_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    account = db.get(WechatAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    account.review_version = str(payload.get("review_version", "")).strip()
    db.commit()
    return {"review_version": account.review_version}


@router.get("/accounts/{account_id}/miniprogram/pages/{page_key}")
def get_mini_page(
    account_id: int,
    page_key: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.get_page(db, account_id, page_key)
    except ValueError as exc:
        raise _mini_page_fail(exc)


@router.put("/accounts/{account_id}/miniprogram/pages/{page_key}")
def save_mini_page(
    account_id: int,
    page_key: str,
    payload: MiniPageSavePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.save_draft(db, account_id, page_key, payload.config, user.id)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.post("/accounts/{account_id}/miniprogram/pages/{page_key}/publish")
def publish_mini_page(
    account_id: int,
    page_key: str,
    payload: MiniPagePublishPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.publish(db, account_id, page_key, user.id, payload.note)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/pages/{page_key}/access")
def get_mini_page_access(
    account_id: int,
    page_key: str,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.list_access(
            db, account_id, page_key, keyword=keyword, page=page, page_size=page_size
        )
    except ValueError as exc:
        raise _mini_page_fail(exc)


@router.put("/accounts/{account_id}/miniprogram/pages/{page_key}/access")
def save_mini_page_access(
    account_id: int,
    page_key: str,
    payload: MiniPageAccessPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.set_access(
            db,
            account_id,
            page_key,
            payload.mode,
            payload.user_ids,
            payload.access_code,
            payload.group_ids,
        )
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/pages/{page_key}/versions")
def list_mini_page_versions(
    account_id: int,
    page_key: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return {"items": mini_page_service.list_versions(db, account_id, page_key)}
    except ValueError as exc:
        raise _mini_page_fail(exc)


@router.post("/accounts/{account_id}/miniprogram/pages/{page_key}/versions/{version_id}/restore")
def restore_mini_page_version(
    account_id: int,
    page_key: str,
    version_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.restore_version(db, account_id, page_key, version_id, user.id)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.delete("/accounts/{account_id}/miniprogram/pages/{page_key}")
def delete_mini_page(
    account_id: int,
    page_key: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_page_service.delete_page(db, account_id, page_key)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/tabbar")
def get_mini_tabbar(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_tabbar_service.get_tab_config(db, account_id)


@router.put("/accounts/{account_id}/miniprogram/tabbar")
def save_mini_tabbar(
    account_id: int,
    payload: MiniTabBarPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_tabbar_service.set_tab_config(db, account_id, {"tabs": payload.tabs})
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/ui")
def get_mini_ui(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_ui_service.get_config(db, account_id)


@router.put("/accounts/{account_id}/miniprogram/ui")
def save_mini_ui(
    account_id: int,
    payload: MiniUiPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_ui_service.set_config(db, account_id, {"enabled": payload.enabled, "tokens": payload.tokens})


class ImageDetailConfigPayload(BaseModel):
    enabled: bool = True
    fields: dict[str, Any] = Field(default_factory=dict)


class ImageDetailOverridePayload(BaseModel):
    fields: dict[str, Any] = Field(default_factory=dict)


def _mini_binding(db: Session, account_id: int, binding_id: int):
    from backend.app.models import WechatAlbumBinding, WechatAccount

    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="album binding not found")
    if int(binding.account_id or 0) == int(account_id):
        return binding
    if str(getattr(binding, "account_scope", "") or "") == "all":
        mini = db.get(WechatAccount, account_id)
        owner = db.get(WechatAccount, int(binding.account_id or 0))
        if (
            mini is not None
            and owner is not None
            and int(mini.user_id or 0) == int(owner.user_id or 0)
        ):
            return binding
    raise HTTPException(status_code=404, detail="album binding not found")


@router.get("/accounts/{account_id}/miniprogram/image-detail")
def get_image_detail_config(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    config = image_detail_service.get_account_config(db, account_id)
    return {"config": config, "defs": [
        {"key": key, "label": label} for key, label in image_detail_service.FIELD_DEFS
    ]}


@router.put("/accounts/{account_id}/miniprogram/image-detail")
def save_image_detail_config(
    account_id: int,
    payload: ImageDetailConfigPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return image_detail_service.set_account_config(db, account_id, payload.model_dump())


@router.get("/accounts/{account_id}/miniprogram/image-detail/stats")
def image_detail_stats(
    account_id: int,
    binding_id: int = Query(default=0, ge=0),
    days: int = Query(default=30, ge=1, le=365),
    start: str = Query(default="", max_length=10),
    end: str = Query(default="", max_length=10),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return image_detail_service.download_stats(
        db,
        account_id,
        binding_id=binding_id,
        days=days,
        start=start,
        end=end,
    )


@router.get("/accounts/{account_id}/miniprogram/download-lookup")
def download_lookup(
    account_id: int,
    image_id: str = Query(min_length=1, max_length=128),
    album_id: str = Query(default="", max_length=128),
    binding_id: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    from backend.app.services.wechat.download_info import lookup_download

    return lookup_download(
        db,
        image_id=image_id,
        album_id=album_id,
        binding_id=binding_id,
        account_id=account_id,
    )


@router.get("/accounts/{account_id}/miniprogram/ad-fail-codes")
def list_ad_fail_codes(
    account_id: int,
    day_key: str = Query(default="", max_length=10),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可查看解锁码记录")
    _mini_account(db, user, account_id)
    from backend.app.services.wechat import mini as mini_service

    return {
        "items": mini_service.list_ad_fail_codes(
            db, account_id, day_key=day_key, limit=limit
        )
    }


@router.get("/accounts/{account_id}/miniprogram/albums/{binding_id}/image-detail")
def get_album_image_detail(
    account_id: int,
    binding_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    _mini_binding(db, account_id, binding_id)
    enabled, fields, override = image_detail_service.effective_fields(db, account_id, binding_id)
    return {"enabled": enabled, "fields": fields, "override": override}


@router.put("/accounts/{account_id}/miniprogram/albums/{binding_id}/image-detail")
def save_album_image_detail(
    account_id: int,
    binding_id: int,
    payload: ImageDetailOverridePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    _mini_binding(db, account_id, binding_id)
    override = image_detail_service.set_album_override(
        db, account_id, binding_id, payload.fields
    )
    enabled, fields, _ = image_detail_service.effective_fields(db, account_id, binding_id)
    return {"enabled": enabled, "fields": fields, "override": override}


@router.delete("/accounts/{account_id}/miniprogram/albums/{binding_id}/image-detail")
def reset_album_image_detail(
    account_id: int,
    binding_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    _mini_binding(db, account_id, binding_id)
    image_detail_service.clear_album_override(db, account_id, binding_id)
    enabled, fields, _ = image_detail_service.effective_fields(db, account_id, binding_id)
    return {"enabled": enabled, "fields": fields, "override": {}}


@router.get("/accounts/{account_id}/miniprogram/capture-policy")
def get_mini_capture_policy(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_capture_service.get_config(db, account_id)


@router.put("/accounts/{account_id}/miniprogram/capture-policy")
def save_mini_capture_policy(
    account_id: int,
    payload: MiniCapturePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_capture_service.set_config(
        db,
        account_id,
        {
            "allow_reviewer": payload.allow_reviewer,
            "group_ids": payload.group_ids,
            "uids": payload.uids,
        },
    )


@router.post("/accounts/{account_id}/miniprogram/assets")
async def upload_mini_asset(
    account_id: int,
    request: Request,
    file: UploadFile = File(...),
    purpose: str = Form("general"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    if purpose == "style":
        content = await file.read(mini_assets.STYLE_MAX_BYTES + 1)
        try:
            result = mini_assets.save_style_image(account_id, content)
        except mini_assets.AssetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        content = await file.read(mini_assets.MAX_ASSET_BYTES + 1)
        try:
            result = mini_assets.save_image(account_id, content)
        except mini_assets.AssetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    base = link_service.public_base(request)
    path = f"/api/wechat/mini/assets/{account_id}/{result['file_name']}"
    return {
        **result,
        "path": path,
        "url": f"{base}{path}" if base else path,
    }


@router.get("/accounts/{account_id}/miniprogram/status")
def miniprogram_status(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    if account.account_type != "mini":
        raise HTTPException(status_code=400, detail="该账号不是小程序账号")
    return miniprogram_ci.status(account)


@router.post("/accounts/{account_id}/miniprogram/preview")
def miniprogram_preview(
    account_id: int,
    payload: MiniProgramPreviewPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    if account.account_type != "mini":
        raise HTTPException(status_code=400, detail="该账号不是小程序账号")
    try:
        return miniprogram_ci.preview(account, payload.version)
    except WechatError as exc:
        raise _fail(exc) from exc


@router.post("/accounts/{account_id}/miniprogram/upload")
def miniprogram_upload(
    account_id: int,
    payload: MiniProgramUploadPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    if account.account_type != "mini":
        raise HTTPException(status_code=400, detail="该账号不是小程序账号")
    try:
        return miniprogram_ci.upload_async(
            account,
            version=payload.version,
            desc=payload.desc,
            robot=payload.robot,
        )
    except WechatError as exc:
        raise _fail(exc) from exc


@router.get("/accounts/{account_id}/miniprogram/jobs/{job_id}")
def miniprogram_job_status(
    account_id: int,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _account(db, current_user, account_id)
    job = miniprogram_ci.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="上传任务不存在")
    return job


@router.get("/materials")
def list_materials(
    account_id: Optional[int] = None,
    media_type: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return material_service.list_materials(
        db, current_user, account_id=account_id, media_type=media_type, page=page, page_size=page_size
    )


@router.post("/materials/upload")
async def upload_material(
    account_id: int = Form(...),
    usage: str = Form("cover"),
    media_type: str = Form("image"),
    title: str = Form(""),
    introduction: str = Form(""),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    max_material_bytes = 20 * 1024 * 1024
    content_buf = bytearray()
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        content_buf.extend(chunk)
        if len(content_buf) > max_material_bytes:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="素材文件大小超过 20MB 限制")
    content = bytes(content_buf)
    try:
        material = material_service.upload_material(
            db,
            account,
            current_user,
            filename=file.filename or "upload",
            content=content,
            usage=usage,
            media_type=media_type,
            title=title,
            introduction=introduction,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return {
        "id": material.id,
        "media_id": material.media_id,
        "wx_url": material.wx_url,
        "usage": material.usage,
        "media_type": material.media_type,
    }


@router.delete("/materials/{material_id}")
def delete_material(material_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    material = db.get(WechatMaterial, material_id)
    if material is None or material.status != "active":
        raise HTTPException(status_code=404, detail="素材不存在")
    account = _account(db, current_user, material.account_id)
    if material.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="无权删除该素材")
    referenced = material_service.material_reference_count(db, material)
    if referenced:
        raise HTTPException(status_code=400, detail=f"该素材仍被 {referenced} 个草稿引用")
    try:
        material_service.delete_material(db, account, material)
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"id": material_id, "status": "deleted"}


@router.get("/drafts")
def list_drafts(
    keyword: str = "",
    article_type: str = "",
    status: str = "",
    account_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return draft_service.list_drafts(
        db, current_user, keyword=keyword, article_type=article_type, status=status, account_id=account_id, page=page, page_size=page_size
    )


@router.post("/drafts")
def create_draft(payload: DraftPayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = _account(db, current_user, payload.account_id)
    try:
        day = draft_service.normalize_business_day(payload.business_day)
        articles = [item.model_dump() for item in payload.articles]
        articles = draft_service.apply_draft_defaults(db, account, articles, day, user=current_user)
        tracking_id = draft_service._make_tracking_id()
        articles, _qrs = draft_service.attach_date_qr_to_articles(
            db, account, current_user, articles, day, tracking_id=tracking_id
        )
        draft = draft_service.create_draft(
            db,
            account,
            current_user,
            article_type=payload.article_type,
            articles=articles,
            source_note_ids=payload.source_note_ids,
            submit=payload.submit,
            tracking_id=tracking_id,
        )
    except WechatError as exc:
        db.rollback()
        raise _fail(exc) from exc
    return draft_service.draft_detail(db, draft)


def _run_from_notes_draft(
    draft_id: int,
    account_id: int,
    user_id: int,
    note_ids: list[int],
    asset_ids: list[int],
    article_type: str,
    limit: int,
    business_day: str = "",
) -> None:
    from backend.app.core.database import SessionLocal

    db = SessionLocal()
    try:
        account = db.get(WechatAccount, account_id)
        user = db.get(User, user_id)
        placeholder = db.get(WechatDraft, draft_id)
        if account is None or user is None or placeholder is None:
            return
        try:
            if asset_ids:
                draft = draft_service.create_from_assets(
                    db, account, user,
                    asset_ids=asset_ids, article_type=article_type, limit=limit,
                    business_day=business_day,
                )
            else:
                draft = draft_service.create_from_notes(
                    db, account, user,
                    note_ids=note_ids, article_type=article_type, limit=limit,
                    business_day=business_day,
                )
            placeholder.media_id = draft.media_id
            placeholder.article_type = draft.article_type
            placeholder.title = draft.title
            placeholder.digest = draft.digest
            placeholder.article_count = draft.article_count
            placeholder.status = draft.status
            placeholder.payload_json = draft.payload_json
            placeholder.source_note_ids = draft.source_note_ids
            placeholder.wx_error_code = draft.wx_error_code
            placeholder.wx_error_message = draft.wx_error_message
            _adopt_generated_draft(db, placeholder, draft)
            db.commit()
        except WechatError as exc:
            db.rollback()
            placeholder.status = "error"
            placeholder.wx_error_code = exc.code
            placeholder.wx_error_message = str(exc)
            db.commit()
        except Exception as exc:
            db.rollback()
            placeholder.status = "error"
            placeholder.wx_error_code = -1
            placeholder.wx_error_message = f"生成失败：{exc}"
            db.commit()
    finally:
        db.close()


@router.post("/drafts/from-notes")
def create_from_notes(
    payload: FromNotesPayload,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    placeholder = WechatDraft(
        account_id=account.id,
        user_id=current_user.id,
        article_type=payload.article_type,
        title="生成中...",
        status="generating",
    )
    db.add(placeholder)
    db.commit()
    db.refresh(placeholder)
    background_tasks.add_task(
        _run_from_notes_draft,
        placeholder.id,
        account.id,
        current_user.id,
        payload.note_ids or [],
        payload.asset_ids or [],
        payload.article_type,
        payload.limit,
        payload.business_day or "",
    )
    return {
        "id": placeholder.id,
        "status": "generating",
        "poll_url": f"/wechat/drafts/{placeholder.id}",
    }


class AutoDraftPayload(BaseModel):
    account_id: int
    min_images: int = Field(default=8, ge=1, le=20)
    max_images: int = Field(default=9, ge=1, le=20)
    business_day: str = Field(default="", max_length=10)


def _run_auto_draft(
    draft_id: int,
    account_id: int,
    user_id: int,
    min_images: int,
    max_images: int,
    business_day: str = "",
) -> None:
    from backend.app.core.database import SessionLocal

    db = SessionLocal()
    try:
        account = db.get(WechatAccount, account_id)
        user = db.get(User, user_id)
        placeholder = db.get(WechatDraft, draft_id)
        if account is None or user is None or placeholder is None:
            return
        try:
            draft = draft_service.create_auto_from_albums(
                db, account, user,
                min_images=min_images, max_images=max_images,
                business_day=business_day,
            )
            placeholder.media_id = draft.media_id
            placeholder.article_type = draft.article_type
            placeholder.title = draft.title
            placeholder.digest = draft.digest
            placeholder.article_count = draft.article_count
            placeholder.status = draft.status
            placeholder.payload_json = draft.payload_json
            placeholder.source_note_ids = draft.source_note_ids
            placeholder.wx_error_code = draft.wx_error_code
            placeholder.wx_error_message = draft.wx_error_message
            _adopt_generated_draft(db, placeholder, draft)
            db.commit()
        except WechatError as exc:
            db.rollback()
            placeholder.status = "error"
            placeholder.wx_error_code = exc.code
            placeholder.wx_error_message = str(exc)
            db.commit()
        except Exception as exc:
            db.rollback()
            placeholder.status = "error"
            placeholder.wx_error_code = -1
            placeholder.wx_error_message = f"生成失败：{exc}"
            db.commit()
    finally:
        db.close()


@router.post("/drafts/auto-from-albums")
def create_auto_draft(
    payload: AutoDraftPayload,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    min_images = payload.min_images
    max_images = max(payload.max_images, min_images)
    placeholder = WechatDraft(
        account_id=account.id,
        user_id=current_user.id,
        article_type="news",
        title="生成中...",
        status="generating",
    )
    db.add(placeholder)
    db.commit()
    db.refresh(placeholder)
    background_tasks.add_task(
        _run_auto_draft,
        placeholder.id,
        account.id,
        current_user.id,
        min_images,
        max_images,
        payload.business_day or "",
    )
    return {
        "id": placeholder.id,
        "status": "generating",
        "poll_url": f"/wechat/drafts/{placeholder.id}",
    }


class BatchGenerateItem(BaseModel):
    asset_id: Optional[int] = None
    url: str = ""
    filename: str = ""


class BatchGeneratePayload(BaseModel):
    account_id: int
    layout: str = "grid"
    columns: int = 3
    title: str = ""
    description: str = ""
    items: list[BatchGenerateItem] = Field(default_factory=list)
    submit: bool = False
    source_note_ids: list[int] = Field(default_factory=list)
    business_day: str = Field(default="", max_length=10)


def _run_batch_generate(draft_id: int, account_id: int, user_id: int, payload: dict[str, Any]) -> None:
    from backend.app.core.database import SessionLocal

    db = SessionLocal()
    try:
        account = db.get(WechatAccount, account_id)
        user = db.get(User, user_id)
        placeholder = db.get(WechatDraft, draft_id)
        if account is None or user is None or placeholder is None:
            return

        def progress(index: int, total: int) -> None:
            placeholder.payload_json = {
                "progress": {"done": index, "total": total, "step": "上传图片"}
            }
            db.commit()

        try:
            draft = draft_service.create_from_image_items(
                db,
                account,
                user,
                items=payload.get("items") or [],
                layout=str(payload.get("layout") or "grid"),
                columns=int(payload.get("columns") or 3),
                title=str(payload.get("title") or ""),
                description=str(payload.get("description") or ""),
                strategy=payload.get("strategy") if isinstance(payload.get("strategy"), dict) else None,
                submit=bool(payload.get("submit")),
                progress=progress,
                source_note_ids=payload.get("source_note_ids") or [],
                business_day=str(payload.get("business_day") or ""),
            )
            placeholder.media_id = draft.media_id
            placeholder.article_type = draft.article_type
            placeholder.title = draft.title
            placeholder.digest = draft.digest
            placeholder.article_count = draft.article_count
            placeholder.status = draft.status
            placeholder.layout = draft.layout
            placeholder.tracking_id = draft.tracking_id
            placeholder.payload_json = draft.payload_json
            placeholder.source_note_ids = draft.source_note_ids
            placeholder.wx_error_code = draft.wx_error_code
            placeholder.wx_error_message = draft.wx_error_message
            _adopt_generated_draft(db, placeholder, draft)
            db.commit()
        except WechatError as exc:
            db.rollback()
            placeholder.status = "error"
            placeholder.wx_error_code = exc.code
            placeholder.wx_error_message = str(exc)
            db.commit()
        except Exception as exc:
            db.rollback()
            placeholder.status = "error"
            placeholder.wx_error_code = -1
            placeholder.wx_error_message = f"生成失败：{exc}"
            db.commit()
    finally:
        db.close()


@router.post("/drafts/batch-generate")
def batch_generate_draft(
    payload: BatchGeneratePayload,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    if not payload.items:
        raise HTTPException(status_code=400, detail="请至少选择一张图片")
    config = draft_service.get_draft_config(db, account)
    article_type = "single_multi" if payload.layout == "single_multi" else "news"
    placeholder = WechatDraft(
        account_id=account.id,
        user_id=current_user.id,
        article_type=article_type,
        layout=payload.layout,
        title="生成中...",
        status="generating",
        payload_json={"progress": {"done": 0, "total": len(payload.items), "step": "准备中"}},
    )
    db.add(placeholder)
    db.commit()
    db.refresh(placeholder)
    task_payload = {
        "layout": payload.layout,
        "columns": payload.columns,
        "title": payload.title,
        "description": payload.description,
        "items": [item.model_dump() for item in payload.items],
        "submit": payload.submit,
        "strategy": config.get("strategy") if isinstance(config.get("strategy"), dict) else None,
        "source_note_ids": payload.source_note_ids,
        "business_day": payload.business_day or "",
    }
    background_tasks.add_task(
        _run_batch_generate, placeholder.id, account.id, current_user.id, task_payload
    )
    return {
        "id": placeholder.id,
        "status": "generating",
        "poll_url": f"/wechat/drafts/{placeholder.id}",
    }


class DraftConfigPayload(BaseModel):
    strategy: Optional[dict[str, Any]] = None
    default_author: str = ""
    default_digest: str = ""


class DraftAiSuggestPayload(BaseModel):
    title_keyword: str = ""
    tags: list[str] = []


@router.get("/drafts/config")
def get_draft_config(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    return draft_service.get_draft_config(db, account)


@router.put("/drafts/config")
def update_draft_config(
    payload: DraftConfigPayload,
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    return draft_service.save_draft_config(
        db,
        account,
        current_user,
        strategy=payload.strategy,
        default_author=payload.default_author,
        default_digest=payload.default_digest,
    )


@router.post("/drafts/config/ai-suggest")
def suggest_draft_config(
    payload: DraftAiSuggestPayload,
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    try:
        return draft_service.generate_ai_draft_suggestions(
            db,
            account,
            current_user,
            title_keyword=payload.title_keyword,
            tags=payload.tags,
        )
    except WechatError as exc:
        raise _fail(exc) from exc


class DraftAdoptPayload(BaseModel):
    is_adopted: bool = True


@router.post("/drafts/sync-status")
def sync_draft_status(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    try:
        return draft_service.sync_draft_status(db, account)
    except WechatError as exc:
        db.rollback()
        raise _fail(exc) from exc


@router.get("/drafts/used-images")
def list_used_images(
    account_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return draft_service.list_used_images(
        db, current_user, account_id=account_id, page=page, page_size=page_size
    )


@router.delete("/drafts/used-images/{row_id}")
def delete_used_image(
    row_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not draft_service.remove_used_image(db, current_user, row_id):
        raise HTTPException(status_code=404, detail="记录不存在或无权限")
    return {"ok": True}


class DraftSchedulePayload(BaseModel):
    enabled: bool = False
    generate_time: str = "09:00"
    layout: str = "big_multi"
    columns: int = 3
    min_images: int = 8
    max_images: int = 9
    source: str = "auto"
    platform: str = ""
    album_id: str = ""
    title_template: str = ""
    submit: bool = False
    qrcode_id: Optional[int] = None
    template_id: Optional[int] = None
    qr_mode: str = "auto"
    qr_material_id: Optional[int] = None


class DraftTemplatePayload(BaseModel):
    name: str = ""
    layout: str = "big_multi"
    columns: int = 3
    title_template: str = ""
    blocks: Optional[list] = None


@router.get("/drafts/templates")
def list_draft_templates(
    account_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return draft_service.list_templates(db, current_user, account_id=account_id)


@router.post("/drafts/templates")
def create_draft_template(
    payload: DraftTemplatePayload,
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    try:
        return draft_service.save_template(db, account, current_user, payload.model_dump())
    except WechatError as exc:
        raise _fail(exc)


@router.put("/drafts/templates/{template_id}")
def update_draft_template(
    template_id: int,
    payload: DraftTemplatePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from backend.app.models import WechatDraftTemplate

    row = db.get(WechatDraftTemplate, template_id)
    if row is None:
        raise HTTPException(status_code=404, detail="模板不存在")
    account = _account(db, current_user, row.account_id)
    try:
        return draft_service.save_template(
            db, account, current_user, payload.model_dump(), template_id=template_id
        )
    except WechatError as exc:
        raise _fail(exc)


@router.delete("/drafts/templates/{template_id}")
def remove_draft_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        draft_service.delete_template(db, current_user, template_id)
    except WechatError as exc:
        raise _fail(exc)
    return {"ok": True}


@router.get("/drafts/schedule")
def get_draft_schedule(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    return draft_service.schedule_to_dict(draft_service._schedule_row(db, account), account)


@router.put("/drafts/schedule")
def update_draft_schedule(
    payload: DraftSchedulePayload,
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    return draft_service.save_schedule(db, account, current_user, payload.model_dump())


def _run_schedule_background(schedule_id: int, task_name: str) -> None:
    from backend.app.core.database import SessionLocal
    from backend.app.models import WechatDraftSchedule

    db = SessionLocal()
    try:
        row = db.get(WechatDraftSchedule, schedule_id)
        if row is None:
            return
        draft_service.run_schedule(db, row, task_name=task_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"draft schedule background run failed id={schedule_id}: {exc}")
    finally:
        db.close()


@router.post("/drafts/schedule/run")
def run_draft_schedule(
    account_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    row = draft_service._schedule_row(db, account)
    if row is None:
        raise HTTPException(status_code=404, detail="尚未配置定时任务")
    # 生成需上传多张图，同步执行会触发 CDN 524；改为后台跑，前端轮询任务记录
    background_tasks.add_task(_run_schedule_background, row.id, "manual_draft")
    return {
        "status": "started",
        "message": "任务已在后台执行，请稍后刷新任务记录",
        "schedule_id": row.id,
        "account_id": account.id,
    }


@router.get("/drafts/schedule/trigger")
def trigger_draft_schedule(
    background_tasks: BackgroundTasks,
    token: str = "",
    db: Session = Depends(get_db),
):
    from backend.app.models import WechatDraftSchedule

    if not token:
        raise HTTPException(status_code=400, detail="缺少 token")
    row = db.scalar(select(WechatDraftSchedule).where(WechatDraftSchedule.token == token))
    if row is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    background_tasks.add_task(_run_schedule_background, row.id, "http_trigger")
    return {"status": "started", "message": "任务已接收，后台执行中", "schedule_id": row.id}


@router.get("/drafts/task-logs")
def list_draft_task_logs(
    account_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return draft_service.list_task_logs(
        db, current_user, account_id=account_id, page=page, page_size=page_size
    )


@router.get("/drafts/{draft_id}")
def get_draft(draft_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    _account(db, current_user, draft.account_id)
    return draft_service.draft_detail(db, draft)


@router.put("/drafts/{draft_id}")
def update_draft(draft_id: int, payload: DraftPayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    account = _account(db, current_user, draft.account_id)
    try:
        wechat_articles = draft_service.build_wechat_articles(payload.article_type, [item.model_dump() for item in payload.articles], strict=False)
        draft.payload_json = {"articles": wechat_articles}
        draft.article_type = payload.article_type
        draft_service._save_articles(db, draft, [item.model_dump() for item in payload.articles])
        if payload.submit:
            draft_service.submit_draft(db, account, draft)
        db.commit()
    except WechatError as exc:
        db.rollback()
        raise _fail(exc) from exc
    db.refresh(draft)
    return draft_service.draft_detail(db, draft)


@router.post("/drafts/{draft_id}/adopt")
def adopt_draft(
    draft_id: int,
    payload: DraftAdoptPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    _account(db, current_user, draft.account_id)
    return draft_service.draft_detail(db, draft_service.set_draft_adopted(db, draft, payload.is_adopted))


@router.post("/drafts/{draft_id}/submit")
def submit_draft(draft_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    account = _account(db, current_user, draft.account_id)
    try:
        draft_service.submit_draft(db, account, draft)
        db.commit()
    except WechatError as exc:
        raise _fail(exc) from exc
    db.refresh(draft)
    return draft_service.draft_detail(db, draft)


@router.delete("/drafts/{draft_id}")
def delete_draft(draft_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    account = _account(db, current_user, draft.account_id)
    try:
        draft_service.delete_draft(db, account, draft)
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"id": draft_id, "status": "deleted"}


@router.post("/drafts/{draft_id}/preview")
def preview_draft(draft_id: int, payload: PreviewPayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    account = _account(db, current_user, draft.account_id)
    try:
        draft_service.preview_draft(db, account, draft, payload.openid)
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"ok": True}


@router.post("/drafts/{draft_id}/publish")
def publish_draft(draft_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.get(WechatDraft, draft_id)
    if draft is None or draft.deleted_at is not None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    account = _account(db, current_user, draft.account_id)
    try:
        record = draft_service.publish_draft(db, account, draft)
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"id": record.id, "publish_id": record.publish_id, "status": record.status}


@router.get("/publish-records")
def list_publish_records(
    draft_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = select(WechatPublishRecord).join(WechatDraft, WechatDraft.id == WechatPublishRecord.draft_id)
    if current_user.role != "admin":
        statement = statement.where(WechatDraft.user_id == current_user.id)
    if draft_id:
        statement = statement.where(WechatPublishRecord.draft_id == draft_id)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatPublishRecord.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "draft_id": row.draft_id,
                "publish_id": row.publish_id,
                "status": row.status,
                "article_url": row.article_url,
                "wx_error_code": row.wx_error_code,
                "wx_error_message": row.wx_error_message,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in rows
        ],
    }


@router.post("/publish-records/{record_id}/refresh")
def refresh_publish_record(record_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    record = db.get(WechatPublishRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="发布记录不存在")
    account = _account(db, current_user, record.account_id)
    try:
        record = draft_service.refresh_publish_record(db, account, record)
    except WechatError as exc:
        raise _fail(exc) from exc
    return {
        "id": record.id,
        "status": record.status,
        "article_url": record.article_url,
        "wx_error_code": record.wx_error_code,
        "wx_error_message": record.wx_error_message,
    }


@router.get("/image-sources/platforms")
def list_image_platforms(
    media_type: str = "image",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"items": source_service.list_platforms(db, current_user, media_type=media_type)}


@router.get("/image-sources/platform-assets")
def list_platform_assets(
    media_type: str = "image",
    platform: str = "",
    keyword: str = "",
    exclude_used: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return source_service.list_platform_media(
        db,
        current_user,
        media_type=media_type,
        platform=platform,
        keyword=keyword,
        page=page,
        page_size=page_size,
        exclude_used=exclude_used,
    )


@router.get("/image-sources/platform-images")
def list_platform_images(
    platform: str = "",
    keyword: str = "",
    exclude_used: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return source_service.list_platform_images(
        db,
        current_user,
        platform=platform,
        keyword=keyword,
        page=page,
        page_size=page_size,
        exclude_used=exclude_used,
    )


@router.get("/image-sources/stb-albums")
def list_stb_albums(current_user: User = Depends(get_current_user)):
    return {"items": source_service.list_stb_albums()}


@router.get("/image-sources/stb-images")
def list_stb_images(
    album_id: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    day: str = "",
    sort_field: str = "createdAt",
    current_user: User = Depends(get_current_user),
):
    from backend.app.services.wechat.album_links import day_key

    # 草稿选图只取当天上传的图片，避免引用的图片次日不再可见
    target_day = (day or "").strip() or day_key()
    target_field = sort_field if sort_field in ("createdAt", "capturedAt") else "createdAt"
    return source_service.list_stb_images(
        album_id=album_id,
        page=page,
        page_size=page_size,
        day=target_day,
        sort_field=target_field,
    )


@router.get("/image-sources/stb-assets")
def list_stb_assets(
    album_id: str = "",
    media_type: str = "image",
    page: int = Query(1, ge=1),
    page_size: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
):
    return source_service.list_stb_media(
        album_id=album_id, media_type=media_type, page=page, page_size=page_size
    )


@router.post("/materials/from-url")
def material_from_url(
    payload: MaterialFromUrlPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    try:
        material = material_service.upload_material_from_url(
            db,
            account,
            current_user,
            url=payload.url,
            usage=payload.usage,
            filename=payload.filename,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return {
        "id": material.id,
        "media_id": material.media_id,
        "wx_url": material.wx_url,
        "usage": material.usage,
        "media_type": material.media_type,
    }


@router.post("/materials/from-asset")
def material_from_asset(
    payload: MaterialFromAssetPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    asset = db.get(NoteAsset, payload.asset_id)
    if asset is None or asset.deleted_at is not None or asset.private_at is not None:
        raise HTTPException(status_code=404, detail="平台图片不存在")
    if current_user.role != "admin":
        owner_id = db.scalar(select(Note.user_id).where(Note.id == asset.note_id, Note.deleted_at.is_(None)))
        if owner_id != current_user.id:
            raise HTTPException(status_code=404, detail="平台图片不存在")
    try:
        material = draft_service._asset_material(db, account, current_user, asset, payload.usage)
    except WechatError as exc:
        raise _fail(exc) from exc
    if material is None:
        raise HTTPException(status_code=422, detail="无法读取该笔记图片，请确认图片可访问后重试")
    return {
        "id": material.id,
        "media_id": material.media_id,
        "wx_url": material.wx_url,
        "usage": material.usage,
        "media_type": material.media_type,
    }


@router.get("/accounts/{account_id}/callback")
def get_callback_config(account_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = _account(db, current_user, account_id)
    config = db.scalar(select(WechatCallbackConfig).where(WechatCallbackConfig.account_id == account.id))
    return {
        "account_id": account.id,
        "callback_path": f"/api/wechat/callback/{account.id}",
        "token": config.token if config else "",
        "enabled": bool(config.enabled) if config else False,
    }


@router.put("/accounts/{account_id}/callback")
def save_callback_config(
    account_id: int,
    payload: CallbackConfigPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    config = db.scalar(select(WechatCallbackConfig).where(WechatCallbackConfig.account_id == account.id))
    if config is None:
        config = WechatCallbackConfig(account_id=account.id)
        db.add(config)
    config.token = payload.token.strip()
    config.enabled = bool(payload.enabled and config.token)
    db.commit()
    return {
        "account_id": account.id,
        "callback_path": f"/api/wechat/callback/{account.id}",
        "token": config.token,
        "enabled": config.enabled,
    }


@router.get("/callback/{account_id}")
def verify_callback(
    account_id: int,
    signature: str = "",
    timestamp: str = "",
    nonce: str = "",
    echostr: str = "",
    db: Session = Depends(get_db),
):
    account = db.get(WechatAccount, account_id)
    if account is None or not account.enabled:
        raise HTTPException(status_code=404, detail="公众号账号不存在")
    config = db.scalar(select(WechatCallbackConfig).where(WechatCallbackConfig.account_id == account.id))
    if config is None or not config.enabled or not config.token:
        raise HTTPException(status_code=404, detail="消息回调未启用")
    if not message_service.verify_signature(config.token, signature, timestamp, nonce):
        raise HTTPException(status_code=403, detail="签名校验失败")
    return PlainTextResponse(echostr)


@router.post("/callback/{account_id}")
async def receive_callback(
    account_id: int,
    request: Request,
    signature: str = "",
    timestamp: str = "",
    nonce: str = "",
    db: Session = Depends(get_db),
):
    account = db.get(WechatAccount, account_id)
    if account is None or not account.enabled:
        raise HTTPException(status_code=404, detail="公众号账号不存在")
    config = db.scalar(select(WechatCallbackConfig).where(WechatCallbackConfig.account_id == account.id))
    if config is None or not config.enabled or not config.token:
        raise HTTPException(status_code=404, detail="消息回调未启用")
    if not message_service.verify_signature(config.token, signature, timestamp, nonce):
        raise HTTPException(status_code=403, detail="签名校验失败")
    body = await request.body()
    try:
        data = message_service.parse_message_xml(body)
        from backend.app.services.wechat.album_links import public_base

        _, _, xml = message_service.handle_inbound(db, account, data, base=public_base(request))
    except WechatError as exc:
        raise _fail(exc) from exc
    if xml:
        return Response(content=xml, media_type="application/xml")
    return PlainTextResponse("success")


def _keyword_scope(db: Session, user: User):
    statement = select(WechatKeyword).join(WechatAccount, WechatAccount.id == WechatKeyword.account_id)
    if user.role != "admin":
        statement = statement.where(WechatKeyword.user_id == user.id)
    return statement


@router.get("/qrcodes")
def list_qrcodes(
    account_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if account_id:
        _account(db, current_user, account_id)
    return {"items": qrcode_service.list_qrcodes(db, current_user, account_id=account_id)}


@router.post("/qrcodes")
def create_qrcode(
    payload: QrcodePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    try:
        row = qrcode_service.create_qrcode(
            db,
            account,
            current_user,
            name=payload.name,
            channel=payload.channel,
            subscribe_reply=payload.subscribe_reply,
            scan_reply=payload.scan_reply,
            binding_id=payload.binding_id,
            action_type=payload.action_type,
            action_config=payload.action_config,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return qrcode_service._detail(row, account)


@router.get("/qrcodes/{qrcode_id}/stats")
def qrcode_stats(
    qrcode_id: int,
    date_from: str = "",
    date_to: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(WechatQrcode, qrcode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="渠道二维码不存在")
    _account(db, current_user, row.account_id)
    try:
        return qrcode_service.qrcode_stats(
            db,
            current_user,
            row,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
    except WechatError as exc:
        raise _fail(exc) from exc


@router.put("/qrcodes/{qrcode_id}")
def update_qrcode(
    qrcode_id: int,
    payload: QrcodeUpdatePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(WechatQrcode, qrcode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="渠道二维码不存在")
    _account(db, current_user, row.account_id)
    try:
        row = qrcode_service.update_qrcode(
            db,
            row,
            name=payload.name,
            subscribe_reply=payload.subscribe_reply,
            scan_reply=payload.scan_reply,
            binding_id=payload.binding_id,
            action_type=payload.action_type,
            action_config=payload.action_config,
            enabled=payload.enabled,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return qrcode_service._detail(row, db.get(WechatAccount, row.account_id))


@router.post("/qrcodes/{qrcode_id}/rebuild")
def rebuild_qrcode(
    qrcode_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(WechatQrcode, qrcode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="渠道二维码不存在")
    account = _account(db, current_user, row.account_id)
    try:
        row = qrcode_service.rebuild_qrcode(db, account, row)
    except WechatError as exc:
        raise _fail(exc) from exc
    return qrcode_service._detail(row, account)


@router.delete("/qrcodes/{qrcode_id}")
def delete_qrcode(
    qrcode_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(WechatQrcode, qrcode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="渠道二维码不存在")
    _account(db, current_user, row.account_id)
    qrcode_service.remove_qrcode(db, row)
    return {"id": qrcode_id, "status": "disabled"}


@router.get("/path-maps")
def list_path_maps(
    account_id: int = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    return {"items": path_map_service.list_path_maps(db, account)}


@router.post("/path-maps")
def create_path_map(
    payload: PathMapPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id)
    try:
        return path_map_service.create_path_map_with_qr(
            db,
            account,
            current_user,
            path=payload.path,
            kind=payload.kind,
            binding_id=payload.binding_id,
        )
    except WechatError as exc:
        raise _fail(exc) from exc


@router.post("/path-maps/{path_map_id}/save-qrcode")
def save_path_map_qrcode(
    path_map_id: int,
    payload: PathMapSaveQrcodePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from backend.app.models import WechatPathMap

    row = db.get(WechatPathMap, path_map_id)
    if row is None:
        raise HTTPException(status_code=404, detail="路径映射不存在")
    account = _account(db, current_user, row.account_id)
    try:
        qr = path_map_service.save_path_map_as_qrcode(
            db,
            account,
            current_user,
            row,
            name=payload.name,
            channel=payload.channel,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return path_map_service.path_map_to_dict(row, qrcode=qr)


@router.get("/keywords")
def list_keywords(
    account_id: Optional[int] = None,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = _keyword_scope(db, current_user)
    if account_id:
        statement = statement.where(WechatKeyword.account_id == account_id)
    if keyword.strip():
        statement = statement.where(WechatKeyword.keyword.ilike(f"%{keyword.strip()}%"))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatKeyword.priority.desc(), WechatKeyword.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "account_id": row.account_id,
                "keyword": row.keyword,
                "match_type": row.match_type,
                "reply_content": row.reply_content,
                "reply_image_url": row.reply_image_url or "",
                "priority": row.priority,
                "enabled": row.enabled,
                "hit_count": row.hit_count,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in rows
        ],
    }


@router.post("/keywords")
def create_keyword(payload: KeywordPayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = _account(db, current_user, payload.account_id)
    if payload.match_type not in ("exact", "contains"):
        raise HTTPException(status_code=400, detail="匹配方式仅支持 exact 或 contains")
    row = WechatKeyword(
        account_id=account.id,
        user_id=current_user.id,
        keyword=payload.keyword.strip(),
        match_type=payload.match_type,
        reply_content=payload.reply_content.strip(),
        reply_image_url=(payload.reply_image_url or "").strip(),
        priority=payload.priority,
        enabled=payload.enabled,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id}


@router.put("/keywords/{keyword_id}")
def update_keyword(
    keyword_id: int,
    payload: KeywordUpdatePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(WechatKeyword, keyword_id)
    if row is None:
        raise HTTPException(status_code=404, detail="关键词规则不存在")
    _account(db, current_user, row.account_id)
    if payload.match_type is not None and payload.match_type not in ("exact", "contains"):
        raise HTTPException(status_code=400, detail="匹配方式仅支持 exact 或 contains")
    if payload.keyword is not None:
        row.keyword = payload.keyword.strip()
    if payload.match_type is not None:
        row.match_type = payload.match_type
    if payload.reply_content is not None:
        row.reply_content = payload.reply_content.strip()
    if payload.reply_image_url is not None:
        row.reply_image_url = payload.reply_image_url.strip()
    if payload.priority is not None:
        row.priority = payload.priority
    if payload.enabled is not None:
        row.enabled = payload.enabled
    db.commit()
    return {"id": row.id}


@router.delete("/keywords/{keyword_id}")
def delete_keyword(keyword_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(WechatKeyword, keyword_id)
    if row is None:
        raise HTTPException(status_code=404, detail="关键词规则不存在")
    _account(db, current_user, row.account_id)
    db.delete(row)
    db.commit()
    return {"id": keyword_id, "status": "deleted"}


@router.get("/messages")
def list_messages(
    account_id: Optional[int] = None,
    keyword: str = "",
    direction: str = "",
    msg_type: str = "",
    event: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account_ids = None
    if current_user.role != "admin":
        account_ids = list(db.scalars(select(WechatAccount.id).where(WechatAccount.user_id == current_user.id)).all())
        if account_id and account_id not in account_ids:
            raise HTTPException(status_code=403, detail="无权查看该公众号消息")
    return message_service.list_messages(
        db,
        account_id=account_id,
        account_ids=account_ids,
        keyword=keyword,
        direction=direction,
        msg_type=msg_type,
        event=event,
        page=page,
        page_size=page_size,
    )


@router.post("/messages/{message_id}/reply")
def reply_message(
    message_id: int,
    payload: MessageReplyPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    message = db.get(WechatMessage, message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="消息不存在")
    account = _account(db, current_user, message.account_id)
    try:
        outbound = message_service.send_text_reply(
            db,
            account,
            openid=message.openid,
            content=payload.content,
            source_message_id=message.id,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"id": outbound.id, "status": outbound.status}

@router.get("/accounts/{account_id}/miniprogram/groups")
def list_mini_groups(
    account_id: int,
    keyword: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.list_groups(db, account_id, keyword)


@router.post("/accounts/{account_id}/miniprogram/groups/backfill")
def backfill_mini_group_members(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        result = mini_growth.backfill_default_members(db, account_id)
        result["active_fixed"] = mini_growth.backfill_active_groups(db, account_id)
        return result
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.post("/accounts/{account_id}/miniprogram/groups/regroup")
def regroup_mini_groups_by_source(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.regroup_by_entry_source(db, account_id)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.post("/accounts/{account_id}/miniprogram/groups")
def create_mini_group(
    account_id: int,
    payload: MiniGroupPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.create_group(
            db,
            account_id,
            payload.name,
            payload.remark,
            payload.privileges,
            payload.default_duration,
            payload.is_default,
        )
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.patch("/accounts/{account_id}/miniprogram/groups/{group_id}")
def update_mini_group(
    account_id: int,
    group_id: int,
    payload: MiniGroupUpdatePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.update_group(
            db,
            account_id,
            group_id,
            name=payload.name,
            remark=payload.remark,
            privileges=payload.privileges,
            default_duration=payload.default_duration,
            is_default=payload.is_default,
        )
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.delete("/accounts/{account_id}/miniprogram/groups/{group_id}")
def delete_mini_group(
    account_id: int,
    group_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        mini_growth.delete_group(db, account_id, group_id)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)
    return {"deleted": True}


@router.get("/accounts/{account_id}/miniprogram/groups/{group_id}/members")
def list_mini_group_members(
    account_id: int,
    group_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.list_members(db, account_id, group_id)
    except ValueError as exc:
        raise _mini_page_fail(exc)


@router.patch("/accounts/{account_id}/miniprogram/groups/{group_id}/members/{user_id}")
def update_mini_group_member(
    account_id: int,
    group_id: int,
    user_id: int,
    payload: MiniGroupMemberDurationPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.update_member_duration(
            db, account_id, group_id, user_id, payload.duration
        )
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.post("/accounts/{account_id}/miniprogram/groups/{group_id}/members")
def add_mini_group_members(
    account_id: int,
    group_id: int,
    payload: MiniGroupMembersPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.add_members(
            db, account_id, group_id, payload.user_ids, payload.duration
        )
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.delete("/accounts/{account_id}/miniprogram/groups/{group_id}/members/{member_id}")
def remove_mini_group_member(
    account_id: int,
    group_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        mini_growth.remove_member(db, account_id, group_id, member_id)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)
    return {"removed": True}


@router.get("/accounts/{account_id}/miniprogram/group-codes")
def list_mini_group_codes(
    account_id: int,
    group_id: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.list_codes(db, account_id, group_id or None)


@router.post("/accounts/{account_id}/miniprogram/groups/{group_id}/codes")
def create_mini_group_code(
    account_id: int,
    group_id: int,
    payload: MiniGroupCodePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.create_code(
            db,
            account_id,
            group_id,
            max_uses=payload.max_uses,
            expires_days=payload.expires_days,
        )
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/points")
def list_mini_points(
    account_id: int,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.list_point_accounts(db, account_id, keyword, page, page_size)


@router.post("/accounts/{account_id}/miniprogram/points/{point_user_id}/adjust")
def adjust_mini_points(
    account_id: int,
    point_user_id: int,
    payload: MiniPointAdjustPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.adjust_points(db, point_user_id, payload.delta, payload.reason)
    except ValueError as exc:
        db.rollback()
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/users")
def list_mini_users(
    account_id: int,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.list_users(db, account_id, keyword, page, page_size)


@router.get("/accounts/{account_id}/miniprogram/users/{user_id}")
def get_mini_user(
    account_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_growth.get_user_detail(db, account_id, user_id)
    except ValueError as exc:
        raise _mini_page_fail(exc)


@router.get("/accounts/{account_id}/miniprogram/checkins")
def list_mini_checkins(
    account_id: int,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.list_checkins(db, account_id, keyword, page, page_size)


@router.get("/accounts/{account_id}/miniprogram/point-logs")
def list_mini_point_logs(
    account_id: int,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.list_point_logs(db, account_id, keyword, page, page_size)


@router.get("/mini-admin/leaderboard")
def mini_leaderboard(
    kind: str = Query("unlock", pattern="^(unlock|login|points|ads)$"),
    period: str = Query("7d", pattern="^(today|7d|30d|all)$"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_admin),
) -> dict[str, Any]:
    try:
        return leaderboard_service.list_leaderboard(db, kind, period=period, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/miniprogram/growth-config")
def get_mini_growth_config(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.get_config(db, account_id)


@router.put("/accounts/{account_id}/miniprogram/growth-config")
def update_mini_growth_config(
    account_id: int,
    payload: MiniGrowthConfigPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_growth.update_config(db, account_id, payload.model_dump(exclude_none=True))


@router.get("/accounts/{account_id}/miniprogram/medals")
def list_mini_medals(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_style.list_medals(db, account_id)


@router.post("/accounts/{account_id}/miniprogram/medals")
def create_mini_medal(
    account_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.create_medal(db, account_id, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/accounts/{account_id}/miniprogram/medals/{medal_id}")
def update_mini_medal(
    account_id: int,
    medal_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.update_medal(db, account_id, medal_id, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/accounts/{account_id}/miniprogram/medals/{medal_id}")
def delete_mini_medal(
    account_id: int,
    medal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        mini_style.delete_medal(db, account_id, medal_id)
        return {"ok": True}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/accounts/{account_id}/miniprogram/medals/{medal_id}/grant")
def grant_mini_medal(
    account_id: int,
    medal_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.grant_medal_to_user(
            db, account_id, medal_id, int(payload.get("user_id") or 0)
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/miniprogram/frames")
def list_mini_frames(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    return mini_style.list_frames(db, account_id)


@router.post("/accounts/{account_id}/miniprogram/frames")
def create_mini_frame(
    account_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.create_frame(db, account_id, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/accounts/{account_id}/miniprogram/frames/{frame_id}")
def update_mini_frame(
    account_id: int,
    frame_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.update_frame(db, account_id, frame_id, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/accounts/{account_id}/miniprogram/frames/ai-style")
def generate_mini_frame_style(
    account_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.generate_ai_frame_style(
            db,
            account_id,
            name=str(payload.get("name") or ""),
            hint=str(payload.get("hint") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/accounts/{account_id}/miniprogram/frames/ai-image")
def generate_mini_frame_image(
    account_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        return mini_style.generate_ai_frame_image(
            db,
            account_id,
            name=str(payload.get("name") or ""),
            hint=str(payload.get("hint") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/accounts/{account_id}/miniprogram/frames/{frame_id}")
def delete_mini_frame(
    account_id: int,
    frame_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _mini_account(db, user, account_id)
    try:
        mini_style.delete_frame(db, account_id, frame_id)
        return {"ok": True}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

# ---------------------------------------------------------------------------
# App 管理（后台）：启动页 + App 内通知（弹窗 / 页面 / 机制）
# ---------------------------------------------------------------------------


@router.get("/app/splash")
def admin_app_splash(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    data = app_ops.get_splash(db)
    url = data.get("splash_url") or ""
    if url.startswith("/"):
        url = "/uploads" + url[len("/uploads"):] if url.startswith("/uploads") else url
    return {
        "splash_url": data.get("splash_url") or "",
        "splash_enabled": bool(data.get("splash_enabled")),
        "splash_seconds": int(data.get("splash_seconds") or 2),
    }


@router.post("/app/splash")
def admin_set_app_splash(
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    return app_ops.set_splash(
        db,
        url=str(payload.get("splash_url") or ""),
        enabled=bool(payload.get("splash_enabled", True)),
        seconds=int(payload.get("splash_seconds") or 2),
    )


@router.post("/app/splash/upload")
async def admin_upload_app_splash(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    content = await file.read(8 * 1024 * 1024 + 1)
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片不能超过 8MB")
    path = app_ops.save_splash_image(content, file.filename or "")
    return app_ops.set_splash(db, url=path, enabled=True)


@router.get("/app/notices")
def admin_app_notices(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    return {"items": app_ops.list_notices(db)}


@router.post("/app/notices")
def admin_create_app_notice(
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    return app_ops.create_notice(db, payload, created_by=getattr(user, "id", None))


@router.put("/app/notices/{notice_id}")
def admin_update_app_notice(
    notice_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    try:
        return app_ops.update_notice(db, notice_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/app/notices/{notice_id}")
def admin_delete_app_notice(
    notice_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_ops

    return app_ops.delete_notice(db, notice_id)


# ---------------------------------------------------------------------------
# App 专区在线阅读（PDF / 图文文章）
# ---------------------------------------------------------------------------


@router.get("/app/reader/docs")
def admin_reader_docs(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import reader_docs

    return reader_docs.list_admin(db)


@router.post("/app/reader/docs")
def admin_create_reader_doc(
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import reader_docs

    try:
        return reader_docs.create_admin(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/app/reader/docs/{doc_id}")
def admin_update_reader_doc(
    doc_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import reader_docs

    try:
        return reader_docs.update_admin(db, doc_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/app/reader/docs/{doc_id}")
def admin_delete_reader_doc(
    doc_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import reader_docs

    try:
        return reader_docs.delete_admin(db, doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/app/reader/upload")
async def admin_upload_reader_pdf(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_settings, content_files, pdf_crypto

    content = await file.read(content_files.MAX_MATERIAL_BYTES + 1)
    password = app_settings.get_reader_pdf_password(db)
    try:
        prepared = pdf_crypto.prepare_upload_pdf(content, password)
        saved = content_files.save_material(
            prepared, file.filename or "document.pdf", allowed_exts=content_files.READER_EXTS, pdf_magic=True
        )
    except (content_files.MaterialError, pdf_crypto.PdfCryptoError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "url": content_files.abs_media_url(str(saved.get("url") or "")),
        "file_name": str(saved.get("file_name") or ""),
        "file_size": int(saved.get("file_size") or 0),
        "encrypted": True,
    }


@router.get("/app/settings")
def admin_app_settings(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_settings

    return app_settings.get_settings(db)


@router.put("/app/settings")
def admin_update_app_settings(
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import app_settings

    try:
        return app_settings.set_reader_pdf_password(
            db, str(payload.get("reader_pdf_password") or "")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 小程序在线取件管理
# ---------------------------------------------------------------------------


@router.get("/app/pickup/items")
def admin_pickup_items(
    keyword: str = Query(default="", max_length=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_pickup

    return mini_pickup.admin_list(db, keyword=keyword)


@router.post("/app/pickup/items")
def admin_create_pickup_item(
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_pickup

    try:
        return mini_pickup.admin_create(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/app/pickup/items/{item_id}")
def admin_update_pickup_item(
    item_id: int,
    payload: dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_pickup

    try:
        return mini_pickup.admin_update(db, item_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/app/pickup/items/{item_id}")
def admin_delete_pickup_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_pickup

    try:
        return mini_pickup.admin_delete(db, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/app/pickup/items/{item_id}/share")
def admin_pickup_item_share(
    item_id: int,
    request: Request,
    width: int = Query(default=430, ge=280, le=1280),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_pickup

    try:
        return mini_pickup.admin_share(
            db,
            item_id,
            base_url=link_service.public_base(request),
            width=width,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/app/pickup/upload")
async def admin_upload_pickup_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import content_files

    content = await file.read(content_files.MAX_MATERIAL_BYTES + 1)
    try:
        saved = content_files.save_material(
            content, file.filename or "file", allowed_exts=content_files.PICKUP_EXTS
        )
    except content_files.MaterialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "url": content_files.abs_media_url(str(saved.get("url") or "")),
        "file_name": str(saved.get("file_name") or ""),
        "file_size": int(saved.get("file_size") or 0),
    }


@router.get("/app/pickup/unlocks")
def admin_pickup_unlocks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    item_id: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_pickup

    return mini_pickup.admin_list_unlocks(db, page=page, page_size=page_size, item_id=item_id)
