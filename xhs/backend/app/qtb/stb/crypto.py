"""移植 server/src/utils/crypto.js —— AES-256-GCM 对称加解密。

密钥取 AGENT_KEY_SECRET / JWT_SECRET / SECRET_KEY / 应用配置密钥，pad 到 32 字节。
输出格式 iv:authTag:cipher（十六进制），与 STB 保持一致，可互通历史密文。
"""

from __future__ import annotations

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _key() -> bytes:
    raw = os.getenv("AGENT_KEY_SECRET") or os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY")
    if not raw:
        try:
            from backend.app.core.config import get_settings

            raw = get_settings().secret_key
        except Exception:
            raw = "default-agent-key"
    return raw.ljust(32)[:32].encode("utf-8")


def encrypt_secret(text: str) -> str:
    if not text:
        return ""
    iv = os.urandom(16)
    aes = AESGCM(_key())
    ct = aes.encrypt(iv, text.encode("utf-8"), None)
    cipher, tag = ct[:-16], ct[-16:]
    return f"{iv.hex()}:{tag.hex()}:{cipher.hex()}"


def decrypt_secret(text: str) -> str:
    if not text:
        return ""
    parts = text.split(":")
    if len(parts) != 3 or not all(parts):
        return text
    iv_hex, tag_hex, cipher_hex = parts
    try:
        iv = bytes.fromhex(iv_hex)
        tag = bytes.fromhex(tag_hex)
        cipher = bytes.fromhex(cipher_hex)
        aes = AESGCM(_key())
        return aes.decrypt(iv, cipher + tag, None).decode("utf-8")
    except Exception:
        return text


def mask_secret(plain: str) -> str:
    if not plain:
        return ""
    if len(plain) <= 6:
        return "******"
    return f"{plain[:2]}***{plain[-2:]}"
