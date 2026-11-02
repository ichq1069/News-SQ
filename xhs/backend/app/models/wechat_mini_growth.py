from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatMiniUserGroup(Base):
    __tablename__ = "wechat_mini_user_groups"
    __table_args__ = (
        UniqueConstraint("account_id", "name", name="uq_wechat_mini_group_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(64))
    remark: Mapped[str] = mapped_column(String(255), default="")
    privileges: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    default_duration: Mapped[str] = mapped_column(String(16), default="permanent")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUserGroupMember(Base):
    __tablename__ = "wechat_mini_user_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_wechat_mini_group_member"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniGroupCode(Base):
    __tablename__ = "wechat_mini_group_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniPointAccount(Base):
    __tablename__ = "wechat_mini_point_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    balance: Mapped[int] = mapped_column(Integer, default=0)
    total_earned: Mapped[int] = mapped_column(Integer, default=0)
    makeup_cards: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniPointLog(Base):
    __tablename__ = "wechat_mini_point_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    delta: Mapped[int] = mapped_column(Integer, default=0)
    balance_after: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniCheckin(Base):
    __tablename__ = "wechat_mini_checkins"
    __table_args__ = (
        UniqueConstraint("user_id", "checkin_date", name="uq_wechat_mini_checkin"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    checkin_date: Mapped[str] = mapped_column(String(10), index=True)
    points: Mapped[int] = mapped_column(Integer, default=1)
    makeup: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniGrowthConfig(Base):
    __tablename__ = "wechat_mini_growth_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniInvite(Base):
    __tablename__ = "wechat_mini_invites"
    __table_args__ = (
        UniqueConstraint("invitee_id", name="uq_wechat_mini_invite_invitee"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inviter_id: Mapped[int] = mapped_column(Integer, index=True)
    invitee_id: Mapped[int] = mapped_column(Integer, index=True)
    points: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniTaskProgress(Base):
    __tablename__ = "wechat_mini_task_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "task_date", "task_id", name="uq_wechat_mini_task_progress"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    task_date: Mapped[str] = mapped_column(String(10), index=True)
    task_id: Mapped[str] = mapped_column(String(32))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    claimed: Mapped[bool] = mapped_column(Boolean, default=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniProfileField(Base):
    __tablename__ = "wechat_mini_profile_fields"
    __table_args__ = (
        UniqueConstraint("account_id", "field_key", name="uq_wechat_mini_profile_field_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    field_key: Mapped[str] = mapped_column(String(32))
    label: Mapped[str] = mapped_column(String(32), default="")
    field_type: Mapped[str] = mapped_column(String(16), default="text")
    options: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniProfileValue(Base):
    __tablename__ = "wechat_mini_profile_values"
    __table_args__ = (
        UniqueConstraint("user_id", "field_id", name="uq_wechat_mini_profile_value"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    field_id: Mapped[int] = mapped_column(Integer, index=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
