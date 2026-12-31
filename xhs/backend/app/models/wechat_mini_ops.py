from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatMiniSegmentRule(Base):
    __tablename__ = "wechat_mini_segment_rules"
    __table_args__ = (
        Index("ix_wechat_mini_segment_rule_mode", "account_id", "trigger_mode", "enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    segments: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    trigger_mode: Mapped[str] = mapped_column(String(16), default="login", index=True)
    reward_type: Mapped[str] = mapped_column(String(16), default="points")
    reward_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    return_days: Mapped[int] = mapped_column(Integer, default=7)
    cooldown_days: Mapped[int] = mapped_column(Integer, default=0)
    daily_cap: Mapped[int] = mapped_column(Integer, default=0)
    notify_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_button_key: Mapped[str] = mapped_column(String(32), default="")
    start_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    end_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=shanghai_now, onupdate=shanghai_now
    )


class WechatMiniSegmentGrant(Base):
    __tablename__ = "wechat_mini_segment_grants"
    __table_args__ = (
        UniqueConstraint("rule_id", "user_id", "grant_date", name="uq_wechat_mini_segment_grant_day"),
        Index("ix_wechat_mini_segment_grant_user_time", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    segment: Mapped[str] = mapped_column(String(16), default="")
    grant_date: Mapped[str] = mapped_column(String(10), index=True)
    reward_type: Mapped[str] = mapped_column(String(16), default="")
    reward_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="granted", index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniSegmentRun(Base):
    __tablename__ = "wechat_mini_segment_runs"
    __table_args__ = (
        UniqueConstraint("run_date", name="uq_wechat_mini_segment_run_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_date: Mapped[str] = mapped_column(String(10), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    scanned: Mapped[int] = mapped_column(Integer, default=0)
    granted: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)


class WechatMiniNotifyBinding(Base):
    __tablename__ = "wechat_mini_notify_bindings"
    __table_args__ = (
        UniqueConstraint("account_id", "button_key", name="uq_wechat_mini_notify_binding_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    button_key: Mapped[str] = mapped_column(String(32), default="", index=True)
    label: Mapped[str] = mapped_column(String(64), default="")
    channel: Mapped[str] = mapped_column(String(16), default="mini")
    mini_template_id: Mapped[str] = mapped_column(String(128), default="")
    official_template_id: Mapped[str] = mapped_column(String(128), default="")
    page: Mapped[str] = mapped_column(String(255), default="")
    title: Mapped[str] = mapped_column(String(128), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    data_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=shanghai_now, onupdate=shanghai_now
    )


class WechatMiniAlbumUnlockCode(Base):
    __tablename__ = "wechat_mini_album_unlock_codes"
    __table_args__ = (
        UniqueConstraint("code", name="uq_wechat_mini_album_unlock_code"),
        Index("ix_wechat_mini_album_code_user", "user_id", "used_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), default="", index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    rule_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    used_subject_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)

class WechatMiniSegmentCampaign(Base):
    """分群奖励持续补发活动：发放后今天后续进入分群的用户登录时自动补发。"""

    __tablename__ = "wechat_mini_segment_campaigns"
    __table_args__ = (
        Index("ix_wechat_mini_campaign_segment_active", "segment", "enabled", "end_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment: Mapped[str] = mapped_column(String(32), default="", index=True)
    payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    end_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniSegmentCampaignGrant(Base):
    __tablename__ = "wechat_mini_segment_campaign_grants"
    __table_args__ = (
        UniqueConstraint("campaign_id", "user_id", name="uq_wechat_mini_campaign_grant_user"),
        Index("ix_wechat_mini_campaign_grant_user_time", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(16), default="granted", index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)

class WechatMiniActivity(Base):
    """小程序运营活动（限时权益，如元旦 3 天公共相册免广告）。"""

    __tablename__ = "wechat_mini_activities"
    __table_args__ = (
        Index("ix_wechat_mini_activity_enabled_time", "enabled", "start_at", "end_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    effect: Mapped[str] = mapped_column(String(16), default="ad_free")
    album_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    album_names: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    banner_text: Mapped[str] = mapped_column(String(128), default="")
    start_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    end_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=shanghai_now, onupdate=shanghai_now
    )

