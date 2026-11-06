from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatMiniNotice(Base):
    __tablename__ = "wechat_mini_notices"
    __table_args__ = (
        Index("ix_wechat_mini_notice_live", "enabled", "scope", "binding_id"),
        Index("ix_wechat_mini_notice_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    level: Mapped[str] = mapped_column(String(16), default="info")
    # all：全体；group：用户组；users：指定用户；album：指定相册
    scope: Mapped[str] = mapped_column(String(16), default="all")
    target_group_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    target_user_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    binding_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    show_inbox: Mapped[bool] = mapped_column(Boolean, default=True)
    show_popup: Mapped[bool] = mapped_column(Boolean, default=False)
    show_banner: Mapped[bool] = mapped_column(Boolean, default=False)
    # once：关闭/已读后不再弹；until_read：已读前每次打开都弹；always：每次打开都弹
    popup_policy: Mapped[str] = mapped_column(String(16), default="once")
    # none：无跳转；album：跳转相册详情；url：跳转网页；inbox：打开消息中心
    action_type: Mapped[str] = mapped_column(String(16), default="none")
    action_value: Mapped[str] = mapped_column(String(512), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    start_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    end_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniNoticeRead(Base):
    __tablename__ = "wechat_mini_notice_reads"
    __table_args__ = (
        UniqueConstraint("notice_id", "user_id", name="uq_wechat_mini_notice_read"),
        Index("ix_wechat_mini_notice_read_user", "user_id", "read_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    notice_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    dismissed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
