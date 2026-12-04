from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatSubscriber(Base):
    __tablename__ = "wechat_subscribers"
    __table_args__ = (
        UniqueConstraint("channel", "account_id", "openid_hash", name="uq_wechat_subscriber_identity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel: Mapped[str] = mapped_column(String(16), default="official", index=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    openid: Mapped[str] = mapped_column(Text, default="")
    openid_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    unionid_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    nickname: Mapped[str] = mapped_column(String(128), default="")
    avatar: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    subscribed: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(32), default="")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatSubscribeTemplate(Base):
    __tablename__ = "wechat_subscribe_templates"
    __table_args__ = (
        UniqueConstraint("channel", "account_id", "template_id", name="uq_wechat_subscribe_template"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel: Mapped[str] = mapped_column(String(16), default="official", index=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    source: Mapped[str] = mapped_column(String(16), default="manual", index=True)
    template_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    title: Mapped[str] = mapped_column(String(128), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    example: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(32), default="")
    fields: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatSubscribeConsent(Base):
    __tablename__ = "wechat_subscribe_consents"
    __table_args__ = (
        UniqueConstraint("subscriber_id", "template_id", name="uq_wechat_subscribe_consent"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel: Mapped[str] = mapped_column(String(16), default="mini", index=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("wechat_subscribers.id"), index=True)
    template_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    status: Mapped[str] = mapped_column(String(16), default="accept")
    quota: Mapped[int] = mapped_column(Integer, default=0)
    page: Mapped[str] = mapped_column(String(255), default="")
    button_key: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatNotification(Base):
    __tablename__ = "wechat_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel: Mapped[str] = mapped_column(String(16), default="official", index=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    source: Mapped[str] = mapped_column(String(16), default="manual", index=True)
    template_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    title: Mapped[str] = mapped_column(String(128), default="")
    audience_type: Mapped[str] = mapped_column(String(32), default="all")
    audience_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    data_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    page: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(16), default="sending", index=True)
    total: Mapped[int] = mapped_column(Integer, default=0)
    sent: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class WechatNotificationDelivery(Base):
    __tablename__ = "wechat_notification_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("wechat_notifications.id"), index=True)
    subscriber_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    openid_masked: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="sent")
    errcode: Mapped[int] = mapped_column(Integer, default=0)
    errmsg: Mapped[str] = mapped_column(Text, default="")
    msgid: Mapped[str] = mapped_column(String(128), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
