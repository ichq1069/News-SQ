from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatMiniPage(Base):
    __tablename__ = "wechat_mini_pages"
    __table_args__ = (
        UniqueConstraint("account_id", "page_key", name="uq_wechat_mini_page"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    page_key: Mapped[str] = mapped_column(String(32), default="home", index=True)
    title: Mapped[str] = mapped_column(String(64), default="首页")
    access_mode: Mapped[str] = mapped_column(String(16), default="public")
    access_code_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    access_groups: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    draft_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    published_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    published_version: Mapped[int] = mapped_column(Integer, default=0)
    draft_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniPageGrant(Base):
    __tablename__ = "wechat_mini_page_grants"
    __table_args__ = (
        UniqueConstraint("account_id", "page_key", "user_id", name="uq_wechat_mini_page_grant"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    page_key: Mapped[str] = mapped_column(String(32), default="home", index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniPageVersion(Base):
    __tablename__ = "wechat_mini_page_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_id: Mapped[int] = mapped_column(Integer, index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    page_key: Mapped[str] = mapped_column(String(32), default="home")
    version: Mapped[int] = mapped_column(Integer, default=1)
    config: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str] = mapped_column(String(255), default="")
    created_by: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUiConfig(Base):
    __tablename__ = "wechat_mini_ui_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniTabConfig(Base):
    __tablename__ = "wechat_mini_tab_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniCapturePolicy(Base):
    __tablename__ = "wechat_mini_capture_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    allow_reviewer: Mapped[bool] = mapped_column(Boolean, default=True)
    group_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    uids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniImageDetailConfig(Base):
    """图片详情字段的账号级默认配置。"""

    __tablename__ = "wechat_mini_image_detail_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniAlbumDetailOverride(Base):
    """单个相册对图片详情字段的覆盖配置（仅存被覆盖的字段）。"""

    __tablename__ = "wechat_mini_album_detail_overrides"
    __table_args__ = (
        UniqueConstraint("account_id", "binding_id", name="uq_wechat_mini_album_detail"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
