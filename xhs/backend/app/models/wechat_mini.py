from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatMiniUser(Base):
    __tablename__ = "wechat_mini_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uid: Mapped[str] = mapped_column(String(16), default="", index=True)
    mini_openid_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    unionid_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    active_group_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    nickname: Mapped[str] = mapped_column(String(64), default="")
    avatar_url: Mapped[str] = mapped_column(String(512), default="")
    background_url: Mapped[str] = mapped_column(String(512), default="")
    avatar_frame_id: Mapped[int] = mapped_column(Integer, default=0)
    is_reviewer: Mapped[bool] = mapped_column(Boolean, default=False)
    login_count: Mapped[int] = mapped_column(Integer, default=0)
    last_ip_hash: Mapped[str] = mapped_column(String(64), default="")
    last_ua_hash: Mapped[str] = mapped_column(String(64), default="")
    # 用户端 App 登录：QQ 号 + 小程序资料侧设置的密码
    qq: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    prev_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class WechatMiniCaptureEvent(Base):
    """小程序截屏检测事件留痕。"""

    __tablename__ = "wechat_mini_capture_events"
    __table_args__ = (
        Index("ix_wechat_mini_capture_uid_time", "uid", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uid: Mapped[int] = mapped_column(Integer, default=0, index=True)
    page: Mapped[str] = mapped_column(String(128), default="")
    user_agent: Mapped[str] = mapped_column(String(255), default="")
    ip_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatUnionidBinding(Base):
    __tablename__ = "wechat_unionid_bindings"
    __table_args__ = (
        UniqueConstraint("unionid_hash", "account_id", name="uq_wechat_unionid_account"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    unionid_hash: Mapped[str] = mapped_column(String(64), index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    openid_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatBindCode(Base):
    __tablename__ = "wechat_bind_codes"
    __table_args__ = (
        Index("ix_wechat_bind_code_lookup", "code_hash", "used_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    openid_hash: Mapped[str] = mapped_column(String(64), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    service_account_id: Mapped[int] = mapped_column(Integer, default=0)
    unionid_hash: Mapped[str] = mapped_column(String(64), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniNonce(Base):
    __tablename__ = "wechat_mini_nonces"
    __table_args__ = (
        Index("ix_wechat_mini_nonce_subject", "subject_hash", "binding_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_hash: Mapped[str] = mapped_column(String(64), index=True)
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    nonce_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    day_key: Mapped[str] = mapped_column(String(10), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    clicked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    click_ip_hash: Mapped[str] = mapped_column(String(64), default="")
    click_ua_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUnlock(Base):
    __tablename__ = "wechat_mini_unlocks"
    __table_args__ = (
        UniqueConstraint("subject_hash", "binding_id", "day_key", name="uq_wechat_mini_unlock_day"),
        Index("ix_wechat_mini_unlock_subject_day", "subject_hash", "day_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_hash: Mapped[str] = mapped_column(String(64), index=True)
    unionid_hash: Mapped[str] = mapped_column(String(64), default="")
    mini_openid_hash: Mapped[str] = mapped_column(String(64), default="")
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    link_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    day_key: Mapped[str] = mapped_column(String(10), default="")
    ad_unit_id: Mapped[str] = mapped_column(String(64), default="")
    # 扫码来源归因：渠道二维码（为空表示非扫码入口）
    qrcode_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUnlockBonus(Base):
    __tablename__ = "wechat_mini_unlock_bonuses"
    __table_args__ = (
        UniqueConstraint("user_id", "day_key", name="uq_wechat_mini_unlock_bonus_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    day_key: Mapped[str] = mapped_column(String(10), default="")
    count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniAdView(Base):
    __tablename__ = "wechat_mini_ad_views"
    __table_args__ = (
        UniqueConstraint("user_id", "day_key", name="uq_wechat_mini_ad_view_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    day_key: Mapped[str] = mapped_column(String(10), default="")
    count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniAlbumStay(Base):
    __tablename__ = "wechat_mini_album_stays"
    __table_args__ = (
        UniqueConstraint("user_id", "binding_id", "channel", "day_key", name="uq_wechat_mini_album_stay_day"),
        Index("ix_wechat_mini_album_stay_user_day", "user_id", "day_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    channel: Mapped[str] = mapped_column(String(16), default="miniapp")
    day_key: Mapped[str] = mapped_column(String(10), default="")
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    visits: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniUpload(Base):
    __tablename__ = "wechat_mini_uploads"
    __table_args__ = (
        Index("ix_wechat_mini_upload_subject", "subject_hash", "created_at"),
        Index("ix_wechat_mini_upload_image", "album_id", "image_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_hash: Mapped[str] = mapped_column(String(64), index=True)
    mini_user_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    album_id: Mapped[str] = mapped_column(String(24), default="", index=True)
    album_name: Mapped[str] = mapped_column(String(128), default="")
    image_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    filename: Mapped[str] = mapped_column(String(255), default="")
    thumb: Mapped[str] = mapped_column(String(512), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    reason: Mapped[str] = mapped_column(String(255), default="")
    content_hash: Mapped[str] = mapped_column(String(32), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class WechatMiniAd(Base):
    __tablename__ = "wechat_mini_ads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    kind: Mapped[str] = mapped_column(String(16), default="rewarded", index=True)
    ad_unit_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    weight: Mapped[int] = mapped_column(Integer, default=10)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    remark: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniImageDownload(Base):
    """图片原图下载事件，用于按图片/相册/用户/群组统计。"""

    __tablename__ = "wechat_mini_image_downloads"
    __table_args__ = (
        Index("ix_wechat_mini_download_binding_time", "binding_id", "created_at"),
        Index("ix_wechat_mini_download_image_time", "image_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    binding_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    album_id: Mapped[str] = mapped_column(String(64), default="")
    album_name: Mapped[str] = mapped_column(String(128), default="")
    image_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    image_url: Mapped[str] = mapped_column(String(1024), default="")
    thumb: Mapped[str] = mapped_column(String(1024), default="")
    filename: Mapped[str] = mapped_column(String(255), default="")
    uid: Mapped[int] = mapped_column(Integer, default=0, index=True)
    group_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)

class WechatMiniAdFailCode(Base):
    """激励视频真实加载失败后签发的一次性免广告解锁码（公众号回复核销）。"""

    __tablename__ = "wechat_mini_ad_fail_codes"
    __table_args__ = (
        Index("ix_wechat_mini_ad_fail_subject_day", "subject_hash", "day_key"),
        Index("ix_wechat_mini_ad_fail_code_hash", "code_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_hash: Mapped[str] = mapped_column(String(64), index=True)
    unionid_hash: Mapped[str] = mapped_column(String(64), default="")
    mini_openid_hash: Mapped[str] = mapped_column(String(64), default="")
    binding_id: Mapped[int] = mapped_column(Integer, index=True)
    day_key: Mapped[str] = mapped_column(String(10), default="")
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    code_hint: Mapped[str] = mapped_column(String(8), default="")
    status: Mapped[str] = mapped_column(String(16), default="issued", index=True)
    ad_unit_id: Mapped[str] = mapped_column(String(64), default="")
    scene: Mapped[str] = mapped_column(String(32), default="")
    error: Mapped[str] = mapped_column(String(200), default="")
    ip_hash: Mapped[str] = mapped_column(String(64), default="")
    ua_hash: Mapped[str] = mapped_column(String(64), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    consumed_account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    consumed_openid_hash: Mapped[str] = mapped_column(String(64), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)

class WechatMiniFeedback(Base):
    """小程序报错与用户反馈上报，供管理后台查看与排查。"""

    __tablename__ = "wechat_mini_feedbacks"
    __table_args__ = (
        Index("ix_wechat_mini_feedback_created", "created_at"),
        Index("ix_wechat_mini_feedback_uid", "uid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, default=0)
    uid: Mapped[str] = mapped_column(String(32), default="", index=True)
    nickname: Mapped[str] = mapped_column(String(64), default="")
    subject_hash: Mapped[str] = mapped_column(String(64), default="")
    openid_hash: Mapped[str] = mapped_column(String(64), default="")
    unionid_hash: Mapped[str] = mapped_column(String(64), default="")
    page: Mapped[str] = mapped_column(String(128), default="")
    page_query: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    page_state: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    app_version: Mapped[str] = mapped_column(String(32), default="")
    scene: Mapped[str] = mapped_column(String(128), default="")
    launch_scene: Mapped[str] = mapped_column(String(32), default="")
    platform: Mapped[str] = mapped_column(String(32), default="")
    system: Mapped[str] = mapped_column(String(128), default="")
    network: Mapped[str] = mapped_column(String(16), default="")
    error_type: Mapped[str] = mapped_column(String(32), default="", index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    client_time: Mapped[str] = mapped_column(String(32), default="")
    ip_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
