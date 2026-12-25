from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatMiniMedal(Base):
    __tablename__ = "wechat_mini_medals"
    __table_args__ = (
        UniqueConstraint("account_id", "code", name="uq_wechat_mini_medal_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(128), default="")
    icon: Mapped[str] = mapped_column(String(32), default="medalfill")
    image_url: Mapped[str] = mapped_column(String(512), default="")
    color: Mapped[str] = mapped_column(String(16), default="#1878f3")
    rule_type: Mapped[str] = mapped_column(String(24), default="manual")
    rule_value: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUserMedal(Base):
    __tablename__ = "wechat_mini_user_medals"
    __table_args__ = (
        UniqueConstraint("user_id", "medal_id", name="uq_wechat_mini_user_medal"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    medal_id: Mapped[int] = mapped_column(Integer, index=True)
    source: Mapped[str] = mapped_column(String(16), default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniFrame(Base):
    __tablename__ = "wechat_mini_frames"
    __table_args__ = (
        UniqueConstraint("account_id", "code", name="uq_wechat_mini_frame_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(8), default="css")
    css_class: Mapped[str] = mapped_column(String(32), default="")
    image_url: Mapped[str] = mapped_column(String(512), default="")
    style_params: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    price_points: Mapped[int] = mapped_column(Integer, default=0)
    unlock_type: Mapped[str] = mapped_column(String(8), default="free")
    unlock_medal_id: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUserFrame(Base):
    __tablename__ = "wechat_mini_user_frames"
    __table_args__ = (
        UniqueConstraint("user_id", "frame_id", name="uq_wechat_mini_user_frame"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    frame_id: Mapped[int] = mapped_column(Integer, index=True)
    source: Mapped[str] = mapped_column(String(16), default="points")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
