from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.core.ttl_cache import TTLCache
from backend.app.models import User, WechatAccount
from backend.app.services.unified import audience as audience_service
from backend.app.services.wechat import mini_notices as notice_service
from backend.app.services.wechat import mini_segments as segment_service
from backend.app.services.wechat import notifications as notify_service
from backend.app.services.wechat import users as users_service
from backend.app.services.wechat.errors import WechatError

router = APIRouter(prefix="/wechat", tags=["wechat-notify"])
_ADMIN_STATS_CACHE = TTLCache(ttl_seconds=15.0, max_items=64)


def _fail(exc: WechatError) -> HTTPException:
    return HTTPException(status_code=400, detail=exc.as_dict())


def _account(db: Session, user: User, account_id: int) -> WechatAccount:
    account = db.get(WechatAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="公众号账号不存在")
    if account.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="无权操作该公众号")
    return account


class SegmentNoticePayload(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    body: str = Field(min_length=1)
    level: str = "info"
    show_inbox: bool = True
    show_popup: bool = False
    show_banner: bool = False
    popup_policy: str = "once"
    action_type: str = "none"
    action_value: str = ""
    enabled: bool = True
    # 今日类分群：true 时通知按动态分群生效，今天后续登录的用户也会收到
    auto_repeat: bool = False


class SegmentGiftPayload(BaseModel):
    action: str = Field(pattern="^(points|unlock|makeup|item|code)$")
    amount: int = 0
    item_id: str = ""
    quantity: int = 1
    unlock_validity: str = Field(default="permanent", pattern="^(day|permanent)$")
    group_id: int = 0
    expires_days: int = 0
    max_uses: int = 0
    title: str = ""
    body: str = ""
    level: str = "success"
    show_inbox: bool = True
    show_popup: bool = True
    show_banner: bool = False
    popup_policy: str = "once"
    maintenance_compensation: bool = False


class UserGiftPayload(SegmentGiftPayload):
    uids: list[str] = Field(default_factory=list, max_length=500)
    user_ids: list[int] = Field(default_factory=list, max_length=500)


class MaintenanceTargetPayload(BaseModel):
    user_id: int = 0
    uid: str = Field(default="", max_length=32)
    nickname: str = Field(default="", max_length=64)


class MaintenanceIgnorePayload(BaseModel):
    targets: list[MaintenanceTargetPayload] = Field(default_factory=list, max_length=500)


class TemplateSyncPayload(BaseModel):
    channel: str = "official"
    account_id: int = 0


class TemplatePrimaryPayload(BaseModel):
    is_primary: bool = True


class NotificationPayload(BaseModel):
    channel: str = "official"
    account_id: int = 0
    template_id: str = Field(min_length=1, max_length=128)
    title: str = Field(default="", max_length=128)
    audience_type: str = "all"
    audience: dict[str, Any] = Field(default_factory=dict)
    data: dict[str, Any] = Field(default_factory=dict)
    page: str = Field(default="", max_length=255)


@router.get("/users")
def users(
    keyword: str = "",
    channel: str = Query("", pattern="^(|mini|official)$"),
    binding: str = Query("", pattern="^(|shared|single)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = Query("last_seen", pattern="^(last_seen|first_seen)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    payload = users_service.list_users(
        db,
        keyword=keyword,
        channel=channel,
        binding=binding,
        page=page,
        page_size=page_size,
        sort=sort,
        order=order,
    )
    return audience_service.attach_uids_to_users(db, payload)


@router.get("/mini-admin/overview")
def mini_overview(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return _ADMIN_STATS_CACHE.get_or_set("mini_overview", lambda: notify_service.mini_overview(db))


@router.get("/mini-admin/segments")
def mini_segments_overview(
    current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)
):
    return _ADMIN_STATS_CACHE.get_or_set(
        "segment_counts", lambda: {"items": segment_service.counts(db)}
    )


@router.get("/mini-admin/segments/{segment}/users")
def mini_segment_users(
    segment: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return segment_service.list_users(db, segment, page=page, page_size=page_size)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/mini-admin/segments/campaigns")
def mini_segment_campaigns(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return segment_service.list_campaigns(db, limit=limit)


@router.post("/mini-admin/segments/campaigns/{campaign_id}/disable")
def mini_segment_campaign_disable(
    campaign_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return segment_service.disable_campaign(db, campaign_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/mini-admin/segments/{segment}/notice")
def mini_segment_notice(
    segment: str,
    payload: SegmentNoticePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return segment_service.send_notice(
            db, segment, payload.model_dump(), created_by=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except notice_service.NoticeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get("/mini-admin/segments/gift-groups")
def mini_gift_groups(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return segment_service.list_gift_groups(db)


@router.post("/mini-admin/segments/{segment}/gift")
def mini_segment_gift(
    segment: str,
    payload: SegmentGiftPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return segment_service.send_gift(
            db, segment, payload.model_dump(), created_by=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except notice_service.NoticeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("/mini-admin/users/gift")
def mini_users_gift(
    payload: UserGiftPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return segment_service.send_gift_to_users(
            db, payload.model_dump(), created_by=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except notice_service.NoticeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get("/mini-admin/maintenance-users")
def mini_maintenance_users(
    days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return segment_service.maintenance_affected_users(db, days=days, limit=limit)


@router.post("/mini-admin/maintenance-users/ignore")
def mini_maintenance_ignore(
    payload: MaintenanceIgnorePayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return segment_service.ignore_maintenance_users(
            db, [item.model_dump() for item in payload.targets], created_by=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/mini-admin/live")
def mini_live(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    from backend.app.services.wechat import mini as mini_service

    return _ADMIN_STATS_CACHE.get_or_set("mini_live", lambda: mini_service.live_status(db))


@router.get("/mini-admin/users")
def mini_users(
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return notify_service.mini_users(db, keyword=keyword, page=page, page_size=page_size)


@router.get("/mini-admin/unlocks")
def mini_unlocks(
    day: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return notify_service.mini_unlocks(db, day=day, page=page, page_size=page_size)


@router.get("/mini-admin/templates")
def mini_templates(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return {"items": notify_service.list_templates(db, channel="mini", account_id=0)}


@router.post("/mini-admin/templates/sync")
def mini_templates_sync(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    try:
        items = notify_service.sync_templates(db, "mini")
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"items": items}


@router.get("/notifications/templates")
def list_templates(
    channel: str = "official",
    account_id: int = 0,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if channel == "official" and account_id:
        _account(db, current_user, account_id)
    return {"items": notify_service.list_templates(db, channel=channel, account_id=account_id)}


@router.post("/notifications/templates/sync")
def sync_templates(
    payload: TemplateSyncPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id) if payload.channel == "official" and payload.account_id else None
    if payload.channel == "official" and account is None:
        raise HTTPException(status_code=400, detail="请选择公众号")
    try:
        items = notify_service.sync_templates(db, payload.channel, account)
    except WechatError as exc:
        raise _fail(exc) from exc
    return {"items": items}


@router.post("/notifications/templates/{template_pk}/primary")
def set_template_primary(
    template_pk: int,
    payload: TemplatePrimaryPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        return notify_service.set_template_primary(db, template_pk, payload.is_primary)
    except WechatError as exc:
        raise _fail(exc) from exc


@router.get("/notifications/subscribers")
def list_subscribers(
    channel: str = "official",
    account_id: int = 0,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if channel == "official" and account_id:
        _account(db, current_user, account_id)
    return notify_service.list_subscribers(
        db,
        channel=channel,
        account_id=account_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@router.get("/notifications/tags")
def subscriber_tags(
    channel: str = "official",
    account_id: int = 0,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if channel == "official" and account_id:
        _account(db, current_user, account_id)
    return {"items": notify_service.subscriber_tags(db, channel=channel, account_id=account_id)}


@router.post("/notifications/preview")
def preview_notification(
    payload: NotificationPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id) if payload.channel == "official" and payload.account_id else None
    if payload.channel == "official" and account is None:
        raise HTTPException(status_code=400, detail="请选择公众号")
    try:
        rows = notify_service.resolve_audience(
            db,
            channel=payload.channel,
            account_id=account.id if account else 0,
            audience_type=payload.audience_type,
            audience=payload.audience,
            template_id=payload.template_id,
        )
    except WechatError as exc:
        raise _fail(exc) from exc
    return {
        "count": len(rows),
        "sample": [
            {
                "id": row.id,
                "nickname": row.nickname,
                "openid_masked": f"{row.openid[:6]}****{row.openid[-4:]}" if row.openid else "",
                "tags": row.tags or [],
            }
            for row in rows[:5]
        ],
    }


@router.post("/notifications")
def create_notification(
    payload: NotificationPayload,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, payload.account_id) if payload.channel == "official" and payload.account_id else None
    if payload.channel == "official" and account is None:
        raise HTTPException(status_code=400, detail="请选择公众号")
    try:
        return notify_service.send_notification(
            db,
            current_user,
            channel=payload.channel,
            account=account,
            template_id=payload.template_id,
            title=payload.title,
            audience_type=payload.audience_type,
            audience=payload.audience,
            data=payload.data,
            page=payload.page,
        )
    except WechatError as exc:
        raise _fail(exc) from exc


@router.get("/notifications")
def list_notifications(
    channel: str = "",
    source: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return notify_service.list_notifications(db, channel=channel, source=source, page=page, page_size=page_size)


@router.get("/notifications/{notification_id}")
def get_notification(
    notification_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    from backend.app.models import WechatNotification

    row = db.get(WechatNotification, notification_id)
    if row is None:
        raise HTTPException(status_code=404, detail="发送记录不存在")
    return notify_service.notification_detail(db, row)


@router.post("/accounts/{account_id}/subscribers/sync")
def sync_account_subscribers(
    account_id: int,
    limit: int = Query(2000, ge=1, le=10000),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    account = _account(db, current_user, account_id)
    try:
        return notify_service.sync_official_subscribers(db, account, limit=limit)
    except WechatError as exc:
        raise _fail(exc) from exc
