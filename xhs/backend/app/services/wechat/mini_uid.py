from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import WechatMiniUser

MINI_PREFIXES = ("XM", "GZ")
_UID_RETRY = 30


def build_mini_uid(has_unionid: bool) -> str:
    prefix = "GZ" if has_unionid else "XM"
    digits = "".join(secrets.choice("0123456789") for _ in range(5))
    return f"{prefix}{digits}"


def generate_mini_uid(db: Session, *, has_unionid: bool) -> str:
    for _ in range(_UID_RETRY):
        uid = build_mini_uid(has_unionid)
        if db.scalar(select(WechatMiniUser.id).where(WechatMiniUser.uid == uid)) is None:
            return uid
    raise RuntimeError("无法生成唯一的小程序用户 UID")
