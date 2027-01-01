from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class OpenApiKey(Base):
    __tablename__ = "openapi_keys"
    __table_args__ = (
        Index("ix_openapi_keys_prefix", "key_prefix", unique=True),
        Index("ix_openapi_keys_enabled", "enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    key_prefix: Mapped[str] = mapped_column(String(24), default="")
    key_hash: Mapped[str] = mapped_column(String(128), default="")
    scopes: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    quota_daily: Mapped[int] = mapped_column(Integer, default=1000)
    rate_limit_per_min: Mapped[int] = mapped_column(Integer, default=60)
    used_today: Mapped[int] = mapped_column(Integer, default=0)
    used_day: Mapped[str] = mapped_column(String(10), default="")
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=shanghai_now, onupdate=shanghai_now
    )


class OpenApiUsageLog(Base):
    __tablename__ = "openapi_usage_logs"
    __table_args__ = (
        Index("ix_openapi_usage_key_time", "key_id", "created_at"),
        Index("ix_openapi_usage_time", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key_id: Mapped[int] = mapped_column(Integer, default=0)
    endpoint: Mapped[str] = mapped_column(String(160), default="")
    method: Mapped[str] = mapped_column(String(8), default="")
    status_code: Mapped[int] = mapped_column(Integer, default=0)
    bytes_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
