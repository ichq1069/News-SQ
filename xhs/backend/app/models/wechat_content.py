from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatReaderDoc(Base):
    """APP 专区在线阅读内容：PDF 文档或图文文章。"""

    __tablename__ = "wechat_reader_docs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="article", index=True)
    title: Mapped[str] = mapped_column(String(128), default="")
    summary: Mapped[str] = mapped_column(String(500), default="")
    cover_url: Mapped[str] = mapped_column(String(512), default="")
    category: Mapped[str] = mapped_column(String(64), default="", index=True)
    content_html: Mapped[str] = mapped_column(Text, default="")
    file_url: Mapped[str] = mapped_column(String(512), default="")
    file_name: Mapped[str] = mapped_column(String(255), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniPickupItem(Base):
    """小程序在线取件条目：文件 / 链接 / 提取码。"""

    __tablename__ = "wechat_mini_pickup_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    cover_url: Mapped[str] = mapped_column(String(512), default="")
    delivery_type: Mapped[str] = mapped_column(String(16), default="file", index=True)
    file_url: Mapped[str] = mapped_column(String(512), default="")
    file_name: Mapped[str] = mapped_column(String(255), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    link_url: Mapped[str] = mapped_column(String(512), default="")
    extract_code: Mapped[str] = mapped_column(String(128), default="")
    pickup_tip: Mapped[str] = mapped_column(String(500), default="")
    ad_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    points_cost: Mapped[int] = mapped_column(Integer, default=0)
    # 付费取件预留字段：当前版本暂不接支付通道
    pay_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    price_fen: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMiniPickupUnlock(Base):
    """用户取件解锁记录（永久生效，同一身份同一条目只记一次）。"""

    __tablename__ = "wechat_mini_pickup_unlocks"
    __table_args__ = (
        UniqueConstraint("subject_hash", "item_id", name="uq_wechat_pickup_unlock"),
        Index("ix_wechat_pickup_unlock_item_created", "item_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_hash: Mapped[str] = mapped_column(String(64), index=True)
    unionid_hash: Mapped[str] = mapped_column(String(64), default="")
    mini_openid_hash: Mapped[str] = mapped_column(String(64), default="")
    user_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    method: Mapped[str] = mapped_column(String(16), default="ad")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatMiniPickupNonce(Base):
    """在线取件激励视频一次性凭证。"""

    __tablename__ = "wechat_mini_pickup_nonces"
    __table_args__ = (
        Index("ix_wechat_pickup_nonce_subject_item", "subject_hash", "item_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_hash: Mapped[str] = mapped_column(String(64), index=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    nonce_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
