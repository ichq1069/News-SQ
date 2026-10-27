from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class UnifiedUser(Base):
    """微信观众的统一档案主键。"""

    __tablename__ = "unified_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uid: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(128), default="")
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    merged_into_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("unified_users.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class UnifiedUserLink(Base):
    """观众在单个渠道上的身份，external_id 为 UnionID 或渠道内 OpenID 哈希。"""

    __tablename__ = "unified_user_links"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_unified_user_link_identity"),
        Index("ix_unified_user_link_unified", "unified_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    unified_id: Mapped[int] = mapped_column(ForeignKey("unified_users.id"), index=True)
    source: Mapped[str] = mapped_column(String(16), index=True)
    external_id: Mapped[str] = mapped_column(String(191), index=True)
    username: Mapped[str] = mapped_column(String(128), default="")
    meta: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class UnifiedUserAction(Base):
    """统一观众的人工/自动操作审计。"""

    __tablename__ = "unified_user_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(16), index=True)
    source_uid: Mapped[str] = mapped_column(String(16), default="", index=True)
    target_uid: Mapped[str] = mapped_column(String(16), default="", index=True)
    payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)
