from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class AppEvent(Base):
    __tablename__ = "app_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    app_id: Mapped[str] = mapped_column(String(64), index=True)
    app_name: Mapped[str] = mapped_column(String(128), default="")
    event_name: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(32), default="other", index=True)
    person_key: Mapped[str] = mapped_column(String(128), default="", index=True)
    device_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    app_version: Mapped[str] = mapped_column(String(32), default="")
    props: Mapped[str] = mapped_column(Text, default="{}")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, index=True, default=shanghai_now)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, default=shanghai_now)
    is_registered: Mapped[int] = mapped_column(Integer, default=1)
    day_key: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, index=True)
