from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class YikeSyncSetting(Base):
    __tablename__ = "yike_sync_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, unique=True, index=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_stb: Mapped[bool] = mapped_column(Boolean, default=True)
    sync_sq: Mapped[bool] = mapped_column(Boolean, default=True)
    cookie_encrypted: Mapped[str] = mapped_column(Text, default="")
    cookie_masked: Mapped[str] = mapped_column(String(64), default="")
    album_id: Mapped[str] = mapped_column(
        String(64), default="3633993379688873735", server_default="3633993379688873735"
    )
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=shanghai_now, onupdate=shanghai_now
    )


class YikeSyncItem(Base):
    __tablename__ = "yike_sync_items"
    __table_args__ = (
        UniqueConstraint("setting_id", "source_type", "source_key", name="uq_yike_item_src"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    setting_id: Mapped[int] = mapped_column(
        ForeignKey("yike_sync_settings.id"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(16), default="note")
    source_key: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    fsid: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=shanghai_now, onupdate=shanghai_now
    )
