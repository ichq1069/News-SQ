from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatAlbumBinding(Base):
    __tablename__ = "wechat_album_bindings"
    __table_args__ = (
        UniqueConstraint("account_id", "album_id", name="uq_wechat_album_binding"),
        Index("ix_wechat_album_binding_scope", "account_id", "enabled", "priority"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    album_id: Mapped[str] = mapped_column(String(24), index=True)
    album_name: Mapped[str] = mapped_column(String(128), default="")
    album_base_url: Mapped[str] = mapped_column(String(255), default="")
    keyword: Mapped[str] = mapped_column(String(64), default="相册")
    match_type: Mapped[str] = mapped_column(String(16), default="exact")
    menu_key: Mapped[str] = mapped_column(String(64), default="")
    priority: Mapped[int] = mapped_column(Integer, default=0)
    link_mode: Mapped[str] = mapped_column(String(32), default="per_user_daily")
    date_mode: Mapped[str] = mapped_column(String(32), default="before_today_keep")
    date_field: Mapped[str] = mapped_column(String(16), default="created_at")
    link_ttl_seconds: Mapped[int] = mapped_column(Integer, default=86400)
    code_ttl_seconds: Mapped[int] = mapped_column(Integer, default=600)
    session_ttl_seconds: Mapped[int] = mapped_column(Integer, default=7200)
    in_wechat_browsing: Mapped[bool] = mapped_column(Boolean, default=True)
    unlock_open_mode: Mapped[str] = mapped_column(String(16), default="miniapp")
    searchable: Mapped[bool] = mapped_column(Boolean, default=True)
    search_visible: Mapped[bool] = mapped_column(Boolean, default=True)
    # single：仅本公众号生效；all：所有公众号与服务号通用
    account_scope: Mapped[str] = mapped_column(String(16), default="single")
    # 允许进入的微信场景值，逗号分隔；空串表示全部场景；link 表示专属链接
    entry_scenes: Mapped[str] = mapped_column(String(255), default="")
    # 可见端：mini 公众号/小程序、app 用户 App、link H5/网页链接，逗号分隔；空串表示全部端
    clients: Mapped[str] = mapped_column(String(64), default="")
    # 访问模式：any 全部入口；qr_only 仅渠道二维码/带参小程序码（需有效扫码凭证）
    access_mode: Mapped[str] = mapped_column(String(16), default="any")
    # 仅 App 可见/可看图；小程序列表可提示「请用 App 打开」
    app_only: Mapped[bool] = mapped_column(Boolean, default=False)
    # 图片源接口：空表示沿用 STB 原始地址；proxy=?url= 前缀；album=?albumId=+&img=
    photo_api_base: Mapped[str] = mapped_column(String(255), default="")
    photo_api_mode: Mapped[str] = mapped_column(String(16), default="off")
    # 公众号关键词回复是否改为发送小程序卡片
    miniapp_reply: Mapped[bool] = mapped_column(Boolean, default=False)
    reply_thumb_media_id: Mapped[str] = mapped_column(String(128), default="")
    group_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # 免广告/免验证码的指定用户组
    ad_exempt_group_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # 文章小程序码可见范围：off 沿用 date_mode；issue_day 按场景业务日当日结束截止
    scene_cutoff_mode: Mapped[str] = mapped_column(String(16), default="off")
    # 打开旧文章码时的弹窗文案；空串表示使用后端默认文案
    stale_notice: Mapped[str] = mapped_column(Text, default="")
    # 是否启用激励广告解锁、是否启用验证码解锁
    ad_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    code_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    code_max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatAlbumLink(Base):
    __tablename__ = "wechat_album_links"
    __table_args__ = (
        UniqueConstraint("binding_id", "period_key", "subject_hash", name="uq_wechat_album_link_subject"),
        Index("ix_wechat_album_link_binding_created", "binding_id", "created_at"),
        Index("ix_wechat_album_link_status_expire", "status", "short_expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    binding_id: Mapped[int] = mapped_column(ForeignKey("wechat_album_bindings.id"), index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    album_id: Mapped[str] = mapped_column(String(24), index=True)
    link_mode: Mapped[str] = mapped_column(String(32), default="")
    date_mode: Mapped[str] = mapped_column(String(32), default="")
    period_key: Mapped[str] = mapped_column(String(16), default="")
    subject_hash: Mapped[str] = mapped_column(String(64), default="")
    short_token_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    openid_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    openid_masked: Mapped[str] = mapped_column(String(32), default="")
    cutoff_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    code_hash: Mapped[str] = mapped_column(String(64), default="")
    code_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    code_prev_hash: Mapped[str] = mapped_column(String(64), default="")
    code_prev_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    code_attempts: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="issued", index=True)
    short_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    authorized_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    first_open_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_open_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    open_count: Mapped[int] = mapped_column(Integer, default=0)
    auth_level: Mapped[str] = mapped_column(String(16), default="")
    viewer_cookie_hash: Mapped[str] = mapped_column(String(64), default="")
    # 最近一次签发该链接的渠道码，用于扫码来源归因
    qrcode_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatAlbumBrowserTicket(Base):
    __tablename__ = "wechat_album_browser_tickets"
    __table_args__ = (
        Index("ix_wechat_album_ticket_link_created", "link_id", "created_at"),
        Index("ix_wechat_album_ticket_expire", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    link_id: Mapped[int] = mapped_column(ForeignKey("wechat_album_links.id"), index=True)
    ticket_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    openid_hash: Mapped[str] = mapped_column(String(64), default="")
    viewer_cookie_hash: Mapped[str] = mapped_column(String(64), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatAlbumLinkEvent(Base):
    __tablename__ = "wechat_album_link_events"
    __table_args__ = (
        Index("ix_wechat_album_event_link_created", "link_id", "created_at"),
        Index("ix_wechat_album_event_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    link_id: Mapped[int] = mapped_column(ForeignKey("wechat_album_links.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(24), default="", index=True)
    viewer_hash: Mapped[str] = mapped_column(String(64), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    ip_hash: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(512), default="")
    detail_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatAlbumPendingSelection(Base):
    __tablename__ = "wechat_album_pending_selections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    openid_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    options_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatAlbumShareSetting(Base):
    """相册级分享设置：按 STB album_id 控制该相册所有公众号绑定是否允许分享。"""

    __tablename__ = "wechat_album_share_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    album_id: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    share_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
