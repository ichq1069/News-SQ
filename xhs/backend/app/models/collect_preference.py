from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class CollectPreference(Base):
    """采集偏好学习：每个用户一份，记录规则学习结果、AI 偏好画像与开关。"""

    __tablename__ = "collect_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    rule_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # AI 判定匹配度低于该分数则跳过采集
    min_score: Mapped[int] = mapped_column(Integer, default=40)
    # 每次采集最多新增多少次 AI 判定（缓存命中不计），控制耗时与成本
    ai_max_calls_per_run: Mapped[int] = mapped_column(Integer, default=25)
    # AI 偏好画像
    profile_text: Mapped[str] = mapped_column(Text, default="")
    profile_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    profile_version: Mapped[int] = mapped_column(Integer, default=0)
    profile_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # 上次生成画像时的反馈计数，用于判断反馈是否有明显变化
    profile_feedback_mark: Mapped[int] = mapped_column(Integer, default=0)
    # 规则学习结果
    blocked_authors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    negative_terms: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    positive_terms: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # 手动规则
    manual_blocked_authors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    manual_negative_terms: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    manual_positive_terms: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    stats: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    rules_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class CollectPreferenceDecision(Base):
    """AI 判定缓存：同一笔记在同一画像版本下只判定一次。"""

    __tablename__ = "collect_preference_decisions"
    __table_args__ = (
        UniqueConstraint("user_id", "platform", "note_id", "profile_version", name="uq_collect_pref_decision"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32), default="xhs")
    note_id: Mapped[str] = mapped_column(String(128), index=True)
    profile_version: Mapped[int] = mapped_column(Integer, default=0)
    decision: Mapped[str] = mapped_column(String(16), default="keep")
    score: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str] = mapped_column(String(255), default="")
    source: Mapped[str] = mapped_column(String(16), default="ai")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
