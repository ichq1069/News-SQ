from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class StbIntermediateImage(Base):
    __tablename__ = "stb_intermediate_images"
    __table_args__ = (
        Index("ix_stb_intermediate_status_album", "status", "album_id"),
        Index("ix_stb_intermediate_note", "album_id", "note_id"),
        Index("ix_stb_intermediate_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    note_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    asset_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    media_type: Mapped[str] = mapped_column(String(16), default="image")
    local_path: Mapped[str] = mapped_column(String(512), default="")
    source_url: Mapped[str] = mapped_column(Text, default="")
    cover_url: Mapped[str] = mapped_column(Text, default="")
    note_url: Mapped[str] = mapped_column(String(512), default="")
    title: Mapped[str] = mapped_column(String(255), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    author_name: Mapped[str] = mapped_column(String(128), default="")
    tags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    album_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    album_name: Mapped[str] = mapped_column(String(128), default="")
    # pending：待补入；published：已补入；failed：补入失败
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    scheduled_day: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, index=True)
    stb_image_id: Mapped[str] = mapped_column(String(64), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(String(500), default="")
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class StbIntermediateSetting(Base):
    __tablename__ = "stb_intermediate_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    publish_hour: Mapped[int] = mapped_column(Integer, default=3)
    publish_minute: Mapped[int] = mapped_column(Integer, default=0)
    batch_size: Mapped[int] = mapped_column(Integer, default=30)
    # 1=每日补入前自动规划未来7天；0=仅手动规划
    auto_plan_enabled: Mapped[int] = mapped_column(Integer, default=1, nullable=False, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
