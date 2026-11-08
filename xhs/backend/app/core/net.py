from __future__ import annotations

import socket
import uuid

_OPENSESSION_NS = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")


def build_openai_headers(base_url: str, api_key: str) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if "opencode.ai" in (base_url or ""):
        headers["x-opencode-session"] = str(uuid.uuid5(_OPENSESSION_NS, f"opencode:{api_key}"))
        headers["User-Agent"] = "monkeyCode-xhs/1.0"
    return headers


def prefer_ipv4() -> None:
    """优先使用 IPv4 出站，规避部分机房 IPv6 首连超时。"""
    try:
        import urllib3.util.connection as connection

        connection.allowed_gai_family = lambda: socket.AF_INET
    except Exception:
        return
