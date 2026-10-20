from __future__ import annotations

from typing import Any

from backend.app.platforms.x.adapter import XAdapterError, XApiAdapter
from backend.app.services.browser_login import (
    BrowserLoginConfig,
    BrowserLoginManager,
)

LOGIN_URL = "https://x.com/i/flow/login"


def _load_x_user(page, cookie_string: str, proxy: str) -> dict[str, Any]:
    try:
        info = XApiAdapter(cookie_string, proxy=proxy or None).get_self_info()
    except XAdapterError as exc:
        raise RuntimeError(str(exc)) from exc
    if not info.get("profile"):
        info["profile"] = {"username": info.get("username", "")}
    return info


CONFIG = BrowserLoginConfig(
    key="x",
    login_url=LOGIN_URL,
    home_url="https://x.com/home",
    home_host="x.com",
    allowed_hosts=(
        "x.com",
        "twitter.com",
        "twimg.com",
        "t.co",
        "apple.com",
        "cdn-apple.com",
        "google.com",
        "gstatic.com",
        "recaptcha.net",
        "arkoselabs.com",
    ),
    cookie_domains=("x.com", "twitter.com"),
    required_cookie="auth_token",
    user_loader=_load_x_user,
    proxy_required=False,
)

manager = BrowserLoginManager(CONFIG)
