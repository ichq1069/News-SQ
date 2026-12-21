from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class TelegramSetting(Base):
    __tablename__ = "telegram_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    video_auto_sync: Mapped[bool] = mapped_column(Boolean, default=True)
    ins_auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    x_auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    bot_token_encrypted: Mapped[str] = mapped_column(Text, default="")
    bot_token_masked: Mapped[str] = mapped_column(String(64), default="")
    chat_id: Mapped[str] = mapped_column(String(64), default="", server_default="")
    chat_id_xhs: Mapped[str] = mapped_column(String(64), default="", server_default="")
    chat_id_douyin: Mapped[str] = mapped_column(String(64), default="", server_default="")
    chat_id_ins: Mapped[str] = mapped_column(String(64), default="", server_default="")
    chat_id_x: Mapped[str] = mapped_column(String(64), default="", server_default="")
    chat_id_weibo: Mapped[str] = mapped_column(String(64), default="", server_default="")
    proxy: Mapped[str] = mapped_column(Text, default="")
    timeout: Mapped[int] = mapped_column(Integer, default=30)
    base_api_url: Mapped[str] = mapped_column(String(256), default="https://api.telegram.org")
    file_proxy_url: Mapped[str] = mapped_column(Text, default="")
    # 机器人群消息入库（getUpdates 轮询，链接提取后走 quick_save）
    ingest_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # MySQL TEXT 无 DEFAULT；读写侧对 None 按空串处理
    ingest_chat_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="")
    ingest_offset: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class TelegramSyncBatch(Base):
    __tablename__ = "telegram_sync_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    trigger: Mapped[str] = mapped_column(String(16), default="manual")
    total: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class TelegramSyncItem(Base):
    __tablename__ = "telegram_sync_items"
    __table_args__ = (
        Index("ix_telegram_sync_items_status_created_at", "status", "created_at"),
        Index("ix_telegram_sync_items_asset_status", "asset_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("telegram_sync_batches.id"), index=True)
    asset_id: Mapped[int] = mapped_column(Integer, index=True)
    note_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="failed")
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    message_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    file_id: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
