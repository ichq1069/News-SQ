from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class BloggerNote(Base):
    __tablename__ = "blogger_notes"
    __table_args__ = (UniqueConstraint("user_id", "blogger_note_id", name="uq_blogger_user_note"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    platform_account_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    platform: Mapped[str] = mapped_column(String(32), default="xhs")
    blogger_note_id: Mapped[str] = mapped_column(String(128), index=True)
    author_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    author_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    cover_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    image_urls: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    video_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    note_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    in_content_library: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
