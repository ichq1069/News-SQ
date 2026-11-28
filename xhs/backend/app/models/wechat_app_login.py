from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from backend.app.core.time import shanghai_now


class WechatAppLoginChallenge(Base):
    """用户端 APP 小程序码 / 公众号验证码登录挑战。"""

    __tablename__ = "wechat_app_login_challenges"
    __table_args__ = (
        Index("ix_wechat_app_login_token_hash", "token_hash"),
        Index("ix_wechat_app_login_public_id", "public_id"),
        Index("ix_wechat_app_login_status", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    method: Mapped[str] = mapped_column(String(16), default="qrcode")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    token_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    public_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    bound_uid: Mapped[int] = mapped_column(Integer, default=0, index=True)
    subject_hash: Mapped[str] = mapped_column(String(64), default="")
    code_hash: Mapped[str] = mapped_column(String(64), default="")
    code_prev_hash: Mapped[str] = mapped_column(String(64), default="")
    code_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    code_prev_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    code_attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_ip: Mapped[str] = mapped_column(String(64), default="")
    ua_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shanghai_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
