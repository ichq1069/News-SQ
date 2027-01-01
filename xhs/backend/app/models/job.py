from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class PushRecord(Base):
    """XHS -> STB 推送记录，便于核查链路。"""
    __tablename__ = "push_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_url: Mapped[str] = mapped_column(String(256), default="")
    note_ids: Mapped[list] = mapped_column(JSON, default=list)
    album_id: Mapped[str] = mapped_column(String(64), default="")
    created: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)


class DownloadJob(Base):
    """图片/视频下载队列任务。"""
    __tablename__ = "download_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id"), index=True)
    # pending / running / done / partial / failed / interrupted
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    total_assets: Mapped[int] = mapped_column(Integer, default=0)
    downloaded: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    # 自动/手动重试累计次数；成功或人工重试后归零，用于避免死循环
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class KeywordCollectTask(Base):
    """关键词定期采集任务。"""
    __tablename__ = "keyword_collect_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    platform_account_id: Mapped[int] = mapped_column(ForeignKey("platform_accounts.id"), index=True)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    # 采集来源：keyword=关键词搜索；homefeed=账号首页推荐；both=两者都采
    collect_mode: Mapped[str] = mapped_column(String(16), default="keyword")
    # 首页推荐频道 id：homefeed_recommend=推荐，或 homefeed.fitness_v3 等垂类频道
    homefeed_category: Mapped[str] = mapped_column(String(64), default="homefeed_recommend")
    interval_minutes: Mapped[int] = mapped_column(Integer, default=60)
    max_notes_per_keyword: Mapped[int] = mapped_column(Integer, default=20)
    fetch_comments: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[int] = mapped_column(Integer, default=1)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class KeywordCollectRun(Base):
    """关键词采集单轮/单词执行记录。"""
    __tablename__ = "keyword_collect_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("keyword_collect_tasks.id"), index=True)
    keyword: Mapped[str] = mapped_column(String(128), default="")
    added: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 本轮诊断信息：抓取条数、跳过原因分布、样例、停止原因等
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)


class TrackedUser(Base):
    """采集到的作者追踪（自动保存新作者）。"""
    __tablename__ = "tracked_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(16), default="xhs", server_default="xhs", index=True)
    author_name: Mapped[str] = mapped_column(String(128), default="", index=True)
    author_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    note_count: Mapped[int] = mapped_column(Integer, default=0)
    home_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    home_total_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    auto_track: Mapped[int] = mapped_column(Integer, default=0)
    auto_track_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("platform_accounts.id"), nullable=True
    )
    last_auto_pickup_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_auto_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class IgnoredNote(Base):
    """用户在主页抓取列表中忽略的笔记（跨次抓取持久隐藏）。"""
    __tablename__ = "ignored_notes"
    __table_args__ = (UniqueConstraint("user_id", "note_id", name="uq_ignored_user_note"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    note_id: Mapped[str] = mapped_column(String(128), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
