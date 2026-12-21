from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Table, Text, Column, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


note_tags = Table(
    "note_tags",
    Base.metadata,
    Column("note_id", ForeignKey("notes.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
)


class Note(Base):
    __tablename__ = "notes"
    __table_args__ = (
        Index("ix_notes_user_deleted_created", "user_id", "deleted_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, default=0)
    platform_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("platform_accounts.id"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    note_id: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(512), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    author_name: Mapped[str] = mapped_column(String(128), default="", index=True)
    author_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    source: Mapped[str] = mapped_column(String(32), default="", index=True)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    cloud_marked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    stb_pushed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class NoteAsset(Base):
    __tablename__ = "note_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id"), index=True)
    asset_type: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(Text)
    local_path: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    cloud_marked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    telegram_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    md5: Mapped[str] = mapped_column(String(64), default="", index=True)
    sha1: Mapped[str] = mapped_column(String(64), default="", index=True)
    sha256: Mapped[str] = mapped_column(String(64), default="", index=True)
    xhs_token: Mapped[str] = mapped_column(String(80), default="", index=True)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    private_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    tidied_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)


@event.listens_for(NoteAsset, "before_insert")
@event.listens_for(NoteAsset, "before_update")
def _fill_note_asset_xhs_token(mapper, connection, target: NoteAsset) -> None:
    """入库/更新时若 xhs_token 为空，从当前 url 自动抽取并固化。

    覆盖所有 ORM 创建路径，无需逐个调用点手工传 token。
    注意 R2 化会改写 url，那条路径在 cloud_poller 里另行从旧 url 抽取兜底。
    """
    if (target.xhs_token or "").strip():
        return
    try:
        from backend.app.services.url_clean import extract_xhs_token

        token = extract_xhs_token(target.url or "")
    except Exception:
        token = ""
    if token:
        target.xhs_token = token


class NoteExclusion(Base):
    """用户主动删除的笔记排除记录，阻止后台抓取把同一笔记重新拉回。"""

    __tablename__ = "note_exclusions"
    __table_args__ = (
        UniqueConstraint("user_id", "platform", "note_id", name="uq_note_exclusion"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32), default="", index=True)
    note_id: Mapped[str] = mapped_column(String(128), index=True)
    reason: Mapped[str] = mapped_column(String(32), default="deleted")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class NoteComment(Base):
    __tablename__ = "note_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id"), index=True)
    comment_id: Mapped[str] = mapped_column(String(128), index=True)
    user_name: Mapped[str] = mapped_column(String(128), default="")
    user_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    content: Mapped[str] = mapped_column(Text, default="")
    like_count: Mapped[int] = mapped_column(Integer, default=0)
    parent_comment_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at_remote: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    color: Mapped[str] = mapped_column(String(24), default="#111111")
