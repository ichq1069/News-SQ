from __future__ import annotations

import re
import secrets

# Crockford Base32：去掉 I/L/O/U，避免与 1/0 混淆。
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
UID_LENGTH = 8
UID_RE = re.compile(r"^U[0-9A-HJKMNPQRSTVWXYZ]{8}$")

# 新规则：两位大写渠道前缀 + 五位数字，例如 XM12345 / GZ54321。
CHANNEL_PREFIXES = {
    "wechat_mini": "XM",
    "wechat_official": "GZ",
}
DEFAULT_PREFIX = "U"
UID_DIGITS = 5
CHANNEL_UID_RE = re.compile(r"^[A-Z]{2}\d{5}$")


def prefix_for_source(source: str) -> str:
    return CHANNEL_PREFIXES.get((source or "").strip(), DEFAULT_PREFIX)


def generate_uid(source: str = "") -> str:
    """生成两位渠道前缀 + 五位数字的统一观众 ID。"""
    prefix = prefix_for_source(source)
    if prefix == DEFAULT_PREFIX:
        body = "".join(secrets.choice(CROCKFORD_ALPHABET) for _ in range(UID_LENGTH))
        return f"U{body}"
    digits = "".join(secrets.choice("0123456789") for _ in range(UID_DIGITS))
    return f"{prefix}{digits}"


def is_valid_uid(value: str) -> bool:
    if not value:
        return False
    return UID_RE.fullmatch(value) is not None or CHANNEL_UID_RE.fullmatch(value) is not None
