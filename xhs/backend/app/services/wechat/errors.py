from __future__ import annotations

from typing import Any


_ACTIONS = {
    40001: ("access_token 无效，已尝试自动刷新，请重试", True),
    40007: ("素材 media_id 无效，请重新上传素材", False),
    40164: ("当前服务器 IP 不在公众号白名单，请在公众平台配置 IP 白名单", False),
    42001: ("access_token 已过期，已尝试自动刷新，请重试", True),
    45002: ("正文内容超长，请精简后重试", False),
    45003: ("标题超长，请缩短标题", False),
    45004: ("摘要超长，请缩短摘要", False),
    45005: ("原文链接不合法，请检查 URL", False),
    45009: ("微信接口调用频率受限，请稍后重试", True),
    45028: ("素材数量超过限制，请清理素材库", False),
    48001: ("公众号未获得该接口权限，请确认账号类型与接口权限", False),
    48002: ("公众号未授权该接口，请检查权限配置", False),
}


class WechatError(RuntimeError):
    def __init__(
        self,
        code: int,
        message: str,
        *,
        action: str = "",
        retryable: bool = False,
        extra: dict[str, Any] | None = None,
    ):
        super().__init__(message or f"微信接口错误 {code}")
        self.code = code
        self.message = message or f"微信接口错误 {code}"
        default_action, default_retryable = _ACTIONS.get(code, ("", False))
        self.action = action or default_action
        self.retryable = retryable or default_retryable
        self.extra = dict(extra or {})

    def as_dict(self) -> dict[str, Any]:
        data = {
            "code": self.code,
            "message": self.message,
            "action": self.action,
            "retryable": self.retryable,
        }
        data.update(self.extra)
        return data


def raise_for_payload(payload: dict[str, Any]) -> dict[str, Any]:
    code = payload.get("errcode")
    if code not in (None, 0, "0"):
        raise WechatError(int(code), str(payload.get("errmsg") or ""))
    return payload
