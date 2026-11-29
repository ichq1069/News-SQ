from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class MatrixAccount(Base):
    __tablename__ = "matrix_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    avatar_url: Mapped[str] = mapped_column(Text, default="")
    home_url: Mapped[str] = mapped_column(Text, default="")
    qr_url: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    external_id: Mapped[str] = mapped_column(String(64), default="")
    meta: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class MatrixBinding(Base):
    __tablename__ = "matrix_bindings"
    __table_args__ = (UniqueConstraint("a_platform", "a_ref_id", "b_platform", "b_ref_id", name="uq_matrix_binding_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    a_platform: Mapped[str] = mapped_column(String(32), index=True)
    a_ref_id: Mapped[str] = mapped_column(String(64), index=True)
    a_label: Mapped[str] = mapped_column(String(128), default="")
    b_platform: Mapped[str] = mapped_column(String(32), index=True)
    b_ref_id: Mapped[str] = mapped_column(String(64), index=True)
    b_label: Mapped[str] = mapped_column(String(128), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class MatrixEvent(Base):
    __tablename__ = "matrix_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("matrix_accounts.id"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(32), index=True)
    visitor_key: Mapped[str] = mapped_column(String(64), default="", index=True)
    qrcode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wechat_qrcodes.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)


class UnifiedPublishJob(Base):
    __tablename__ = "unified_publish_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(32), default="manual")
    source_id: Mapped[str] = mapped_column(String(64), default="")
    title: Mapped[str] = mapped_column(String(256), default="")
    body_markdown: Mapped[str] = mapped_column(Text, default="")
    body_html: Mapped[str] = mapped_column(Text, default="")
    media_urls: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class UnifiedPublishTarget(Base):
    __tablename__ = "unified_publish_targets"
    __table_args__ = (UniqueConstraint("job_id", "platform", "account_ref", name="uq_unified_target"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("unified_publish_jobs.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    adapter: Mapped[str] = mapped_column(String(32), default="")
    account_ref: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    error: Mapped[str] = mapped_column(Text, default="")
    external_id: Mapped[str] = mapped_column(String(128), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
