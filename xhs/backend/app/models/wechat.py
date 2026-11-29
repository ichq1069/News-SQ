from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatAccount(Base):
    __tablename__ = "wechat_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    app_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    app_secret_enc: Mapped[str] = mapped_column(Text, default="")
    account_type: Mapped[str] = mapped_column(String(16), default="service")
    original_id: Mapped[str] = mapped_column(String(64), default="")
    mini_private_key_path: Mapped[str] = mapped_column(String(255), default="")
    follow_qr_url: Mapped[str] = mapped_column(Text, default="")
    subscribe_reply: Mapped[str] = mapped_column(Text, default="")
    subscribe_image_url: Mapped[str] = mapped_column(Text, default="")
    access_token_enc: Mapped[str] = mapped_column(Text, default="")
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    review_version: Mapped[str] = mapped_column(String(32), default="")
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMaterial(Base):
    __tablename__ = "wechat_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    media_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    media_type: Mapped[str] = mapped_column(String(16), default="image")
    usage: Mapped[str] = mapped_column(String(16), default="cover")
    source_url: Mapped[str] = mapped_column(Text, default="")
    wx_url: Mapped[str] = mapped_column(Text, default="")
    filename: Mapped[str] = mapped_column(String(255), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatDraft(Base):
    __tablename__ = "wechat_drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    media_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    article_type: Mapped[str] = mapped_column(String(16), default="news")
    title: Mapped[str] = mapped_column(String(128), default="")
    digest: Mapped[str] = mapped_column(String(255), default="")
    article_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="local", index=True)
    layout: Mapped[str] = mapped_column(String(16), default="")
    tracking_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    is_adopted: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_status: Mapped[str] = mapped_column(String(16), default="")
    payload_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    source_note_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    wx_error_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    wx_error_message: Mapped[str] = mapped_column(Text, default="")
    published_url: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatDraftArticle(Base):
    __tablename__ = "wechat_draft_articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draft_id: Mapped[int] = mapped_column(ForeignKey("wechat_drafts.id"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(128), default="")
    author: Mapped[str] = mapped_column(String(64), default="")
    digest: Mapped[str] = mapped_column(String(255), default="")
    content_html: Mapped[str] = mapped_column(Text, default="")
    thumb_media_id: Mapped[str] = mapped_column(String(128), default="")
    content_source_url: Mapped[str] = mapped_column(Text, default="")
    need_open_comment: Mapped[bool] = mapped_column(Boolean, default=False)
    only_fans_can_comment: Mapped[bool] = mapped_column(Boolean, default=False)
    image_media_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    image_urls: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    blocks_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)


class WechatPublishRecord(Base):
    __tablename__ = "wechat_publish_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draft_id: Mapped[int] = mapped_column(ForeignKey("wechat_drafts.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    publish_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    status: Mapped[str] = mapped_column(String(16), default="submitted")
    article_url: Mapped[str] = mapped_column(Text, default="")
    wx_error_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    wx_error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatCallbackConfig(Base):
    __tablename__ = "wechat_callback_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), unique=True, index=True)
    token: Mapped[str] = mapped_column(String(128), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatKeyword(Base):
    __tablename__ = "wechat_keywords"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    keyword: Mapped[str] = mapped_column(String(128), default="", index=True)
    match_type: Mapped[str] = mapped_column(String(16), default="exact")
    reply_content: Mapped[str] = mapped_column(Text, default="")
    reply_image_url: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatMessage(Base):
    __tablename__ = "wechat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    openid: Mapped[str] = mapped_column(String(128), default="", index=True)
    msg_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    direction: Mapped[str] = mapped_column(String(8), default="in", index=True)
    msg_type: Mapped[str] = mapped_column(String(32), default="text")
    content: Mapped[str] = mapped_column(Text, default="")
    event: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(16), default="received")
    reply_keyword_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)


class WechatQrcode(Base):
    __tablename__ = "wechat_qrcodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    channel: Mapped[str] = mapped_column(String(64), index=True)
    scene_str: Mapped[str] = mapped_column(String(64), index=True)
    ticket: Mapped[str] = mapped_column(String(256), default="")
    qr_url: Mapped[str] = mapped_column(Text, default="")
    subscribe_reply: Mapped[str] = mapped_column(Text, default="")
    scan_reply: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    scan_count: Mapped[int] = mapped_column(Integer, default=0)
    subscribe_count: Mapped[int] = mapped_column(Integer, default=0)
    binding_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_album_bindings.id"), nullable=True, index=True
    )
    action_type: Mapped[str] = mapped_column(String(24), default="album")
    action_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatPathMap(Base):
    """路径生成器 path↔scene 映射库：小程序码 scene 只带 scene_key。"""

    __tablename__ = "wechat_path_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scene_key: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    path: Mapped[str] = mapped_column(String(512), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="custom")
    binding_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_album_bindings.id"), nullable=True, index=True
    )
    qrcode_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_qrcodes.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatQrcodeEvent(Base):
    __tablename__ = "wechat_qrcode_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    qrcode_id: Mapped[int] = mapped_column(ForeignKey("wechat_qrcodes.id"), index=True)
    openid_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    openid_masked: Mapped[str] = mapped_column(String(32), default="")
    uid: Mapped[str] = mapped_column(String(32), default="", index=True)
    subject_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    event_type: Mapped[str] = mapped_column(String(16), default="scan", index=True)
    source_message_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, unique=True, index=True)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)


class WechatDraftConfig(Base):
    __tablename__ = "wechat_draft_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), unique=True, index=True)
    strategy: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    default_author: Mapped[str] = mapped_column(String(64), default="")
    default_digest: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatDraftImage(Base):
    __tablename__ = "wechat_draft_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draft_id: Mapped[int] = mapped_column(ForeignKey("wechat_drafts.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    asset_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    source_url: Mapped[str] = mapped_column(Text, default="")
    preview_url: Mapped[str] = mapped_column(Text, default="")
    wx_url: Mapped[str] = mapped_column(Text, default="")
    media_id: Mapped[str] = mapped_column(String(128), default="")
    used_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)


class WechatDraftTemplate(Base):
    __tablename__ = "wechat_draft_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    layout: Mapped[str] = mapped_column(String(16), default="big_multi")
    columns: Mapped[int] = mapped_column(Integer, default=3)
    title_template: Mapped[str] = mapped_column(String(128), default="")
    blocks: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatDraftSchedule(Base):
    __tablename__ = "wechat_draft_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    generate_time: Mapped[str] = mapped_column(String(5), default="09:00")
    layout: Mapped[str] = mapped_column(String(16), default="big_multi")
    columns: Mapped[int] = mapped_column(Integer, default=3)
    min_images: Mapped[int] = mapped_column(Integer, default=8)
    max_images: Mapped[int] = mapped_column(Integer, default=9)
    source: Mapped[str] = mapped_column(String(16), default="auto")
    platform: Mapped[str] = mapped_column(String(32), default="")
    album_id: Mapped[str] = mapped_column(String(64), default="")
    title_template: Mapped[str] = mapped_column(String(128), default="")
    submit: Mapped[bool] = mapped_column(Boolean, default=False)
    qrcode_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_qrcodes.id"), nullable=True, index=True
    )
    template_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_draft_templates.id"), nullable=True, index=True
    )
    qr_mode: Mapped[str] = mapped_column(String(16), default="auto")
    qr_material_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_materials.id"), nullable=True, index=True
    )
    token: Mapped[str] = mapped_column(String(64), default="", unique=True, index=True)
    last_run_date: Mapped[str] = mapped_column(String(10), default="")
    last_status: Mapped[str] = mapped_column(String(16), default="")
    last_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, onupdate=shanghai_now)


class WechatDraftTaskLog(Base):
    __tablename__ = "wechat_draft_task_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), index=True)
    task_name: Mapped[str] = mapped_column(String(64), default="generate_draft")
    status: Mapped[str] = mapped_column(String(16), default="success")
    message: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    draft_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("wechat_drafts.id"), nullable=True, index=True
    )
    execution_time: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now, index=True)
