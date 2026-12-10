from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Integer, String, Text, DateTime, JSON
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now

QTB_MODES = ("legacy", "shadow", "primary")


class QtbModeConfig(Base):
    """QTB 运行模式单行配置（id 固定为 1）。"""

    __tablename__ = "qtb_mode_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    mode: Mapped[str] = mapped_column(String(16), default="legacy")
    updated_by: Mapped[Optional[str]] = mapped_column(String(128), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    note: Mapped[str] = mapped_column(Text, default="")


class QtbCutoverLog(Base):
    __tablename__ = "qtb_cutover_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str] = mapped_column(String(128), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class FusionShadowLog(Base):
    """影子运行差异记录（P2 写入，P0 仅建表与查询骨架）。"""

    __tablename__ = "fusion_shadow_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(64), default="", index=True)
    object_key: Mapped[str] = mapped_column(String(256), default="", index=True)
    expected: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    actual: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    ok: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)
