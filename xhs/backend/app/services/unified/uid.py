from __future__ import annotations

import re
import secrets

# Crockford Base32：去掉 I/L/O/U，避免与 1/0 混淆。
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
UID_LENGTH = 8
UID_RE = re.compile(r"^U[0-9A-HJKMNPQRSTVWXYZ]{8}$")


def generate_uid() -> str:
    """生成 U + 8 位 Crockford Base32 的统一观众 ID。"""
    body = "".join(secrets.choice(CROCKFORD_ALPHABET) for _ in range(UID_LENGTH))
    return f"U{body}"


def is_valid_uid(value: str) -> bool:
    return bool(value) and UID_RE.fullmatch(value) is not None
