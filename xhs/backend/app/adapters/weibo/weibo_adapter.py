from __future__ import annotations

import re
from typing import Any

from backend.app.services import crawl_guard
from backend.app.services.cookie_health import is_auth_failure

# 登录态首页现代结构兜底（$CONFIG 不存在时的替代提取）。
_UID_RE = re.compile(r'"(?:uid|id)"\s*:\s*"(\d{5,})"')
_NICK_RE = re.compile(r'"screen_name"\s*:\s*"([^"]+)"')
_AVATAR_RE = re.compile(r'"avatar_(?:large|hd)"\s*:\s*"(https?://[^"]+)"')


class WeiboAdapterError(RuntimeError):
    """Input/verification failures that should surface as 400-level errors."""


def trans_cookies(cookies_str: str) -> dict[str, str]:
    from backend.vendor.weibo_apis.weibo_utils import trans_cookies as _trans

    return _trans(cookies_str or "")


class WeiboApiAdapter:
    def __init__(self, cookies: str) -> None:
        self.cookies = cookies or ""
        self._guard_key = crawl_guard.key_for_cookie("weibo", self.cookies)

    def _apis(self):
        from backend.app.platforms.weibo.loader import load_apis

        WeiboApis, _WeiboCreaterApis = load_apis()
        return WeiboApis()

    def verify_cookies(self) -> dict[str, str]:
        cookies = trans_cookies(self.cookies)
        if not cookies.get("SUB"):
            raise WeiboAdapterError("Cookie 缺少 SUB 字段，请粘贴完整的微博登录 Cookie")
        if not cookies.get("XSRF-TOKEN"):
            raise WeiboAdapterError("Cookie 缺少 XSRF-TOKEN 字段（发布与写操作必需），请重新复制完整 Cookie")
        return cookies

    def get_self_info(self) -> dict[str, Any]:
        cookies = self.verify_cookies()
        crawl_guard.pace("weibo", self._guard_key)
        import requests

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Referer": "https://weibo.com/",
        }
        try:
            response = requests.get(
                "https://weibo.com/", headers=headers, cookies=cookies, timeout=30
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(str(exc)) from exc

        html = response.text
        uid, nick = self._parse_legacy_config(html)
        if not uid:
            uid_match = _UID_RE.search(html)
            nick_match = _NICK_RE.search(html)
            if uid_match:
                uid = uid_match.group(1)
                nick = nick_match.group(1) if nick_match else ""
        if not uid:
            raise RuntimeError("无法从微博响应解析登录态用户信息（Cookie 可能已失效）")

        avatar_match = _AVATAR_RE.search(html)
        return {
            "external_user_id": uid,
            "nickname": nick or "",
            "avatar_url": avatar_match.group(1) if avatar_match else "",
            "profile": {"uid": uid, "nickname": nick or ""},
        }

    @staticmethod
    def _parse_legacy_config(html: str) -> tuple[str, str]:
        match = re.search(
            r"try\{window\.\$CONFIG = (.*?);\}catch\(e\)\{window\.\$CONFIG", html
        )
        if not match:
            return "", ""
        import json

        try:
            config = json.loads(match.group(1))
            user = config.get("user") or {}
            uid = str(user.get("id") or "")
            nick = ((user.get("watermark") or {}).get("nick")) or ""
            return uid, nick
        except (ValueError, AttributeError, TypeError):
            return "", ""

    def check_health(self, account_id: int | None = None) -> dict[str, Any]:
        """连通性测试：分类为 active / expired / transient（R2.5）。"""
        try:
            self.verify_cookies()
        except WeiboAdapterError as exc:
            return {"ok": False, "state": "invalid", "message": str(exc)}

        from backend.app.services.cookie_health import register_transient_failure, reset_failures

        try:
            apis = self._apis()
            info = self.get_self_info()
            uid = info["external_user_id"]
            success, msg, res_json = apis.getUserInfo(uid, self.cookies)
            if not success:
                raise RuntimeError(msg)
            if not isinstance(res_json, dict):
                raise RuntimeError("empty profile response")
            if res_json.get("ok") != 1:
                reason = str(res_json.get("reason") or res_json.get("msg") or "profile check failed")
                raise RuntimeError(reason)

            if account_id is not None:
                reset_failures(account_id)
            data = res_json.get("data") or {}
            user = data.get("user") or {}
            return {
                "ok": True,
                "state": "active",
                "message": "",
                "uid": uid,
                "nickname": user.get("screen_name") or info.get("nickname") or "",
                "avatar_url": user.get("avatar_large") or info.get("avatar_url") or "",
            }
        except WeiboAdapterError as exc:
            return {"ok": False, "state": "invalid", "message": str(exc)}
        except Exception as exc:
            if is_auth_failure(exc):
                return {"ok": False, "state": "expired", "message": str(exc)}
            if account_id is not None:
                register_transient_failure(account_id)
            return {"ok": False, "state": "transient", "message": str(exc)}
