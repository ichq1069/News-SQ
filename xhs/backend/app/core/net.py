from __future__ import annotations

import socket


def prefer_ipv4() -> None:
    """优先使用 IPv4 出站，规避部分机房 IPv6 首连超时。"""
    try:
        import urllib3.util.connection as connection

        connection.allowed_gai_family = lambda: socket.AF_INET
    except Exception:
        return
