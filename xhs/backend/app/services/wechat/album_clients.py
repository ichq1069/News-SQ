from __future__ import annotations

from typing import Any

# 相册绑定的可见端：mini 公众号/小程序入口，app 用户 App，link H5/网页专属链接
CLIENT_OPTIONS: list[dict[str, str]] = [
    {"value": "mini", "label": "公众号 / 小程序"},
    {"value": "app", "label": "用户 App"},
    {"value": "link", "label": "H5 / 网页链接"},
]

_ALLOWED = {item["value"] for item in CLIENT_OPTIONS}
_LABELS = {item["value"]: item["label"] for item in CLIENT_OPTIONS}


def normalize_clients(raw: Any) -> str:
    """把可见端列表规范为逗号分隔字符串；空值表示全部端可见。"""
    if isinstance(raw, str):
        values = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, (list, tuple, set)):
        values = [str(part).strip() for part in raw]
    else:
        values = []
    cleaned: list[str] = []
    for value in values:
        if not value or value in cleaned:
            continue
        if value not in _ALLOWED:
            raise ValueError(f"不支持的可见端：{value}")
        cleaned.append(value)
    return ",".join(cleaned)


def client_list(raw: Any) -> list[str]:
    return [part for part in str(raw or "").split(",") if part]


def client_allowed(clients: Any, client: str) -> bool:
    """clients 为空表示全部端可见；否则要求命中目标端。"""
    allowed = client_list(clients)
    if not allowed:
        return True
    return str(client or "") in allowed


def client_labels(raw: Any) -> list[str]:
    return [_LABELS.get(part, part) for part in client_list(raw)]
