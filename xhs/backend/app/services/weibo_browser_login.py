from __future__ import annotations

from typing import Any

from backend.app.adapters.weibo.weibo_adapter import WeiboAdapterError, WeiboApiAdapter
from backend.app.services.browser_login import (
    BrowserLoginConfig,
    BrowserLoginManager,
)

LOGIN_URL = "https://passport.weibo.com/sso/signin?entry=miniblog&source=miniblog"


def _load_weibo_user(page, cookie_string: str, proxy: str) -> dict[str, Any]:
    try:
        return WeiboApiAdapter(cookie_string).get_self_info()
    except WeiboAdapterError as exc:
        raise RuntimeError(str(exc)) from exc


CONFIG = BrowserLoginConfig(
    key="weibo",
    login_url=LOGIN_URL,
    home_url="https://weibo.com/",
    home_host="weibo.com",
    allowed_hosts=(
        "weibo.com",
        "weibo.cn",
        "sina.com",
        "sina.com.cn",
        "sinaimg.cn",
        "weiboimg.cn",
        "t.cn",
    ),
    cookie_domains=("weibo.com", "weibo.cn", "sina.com.cn"),
    required_cookie="SUB",
    user_loader=_load_weibo_user,
    proxy_required=False,
)

manager = BrowserLoginManager(CONFIG)
