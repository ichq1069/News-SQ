from __future__ import annotations

from typing import Any

from backend.app.services.browser_login import (
    VIEWPORT_HEIGHT,
    VIEWPORT_WIDTH,
    BrowserLoginConfig,
    BrowserLoginManager,
)

LOGIN_URL = "https://www.instagram.com/accounts/login/"

_PROFILE_USERNAME_JS = """
() => {
  const nodes = document.querySelectorAll('a[aria-label="Profile"], a[aria-label="个人主页"]');
  for (const node of nodes) {
    const match = (node.getAttribute('href') || '').match(/^\/([A-Za-z0-9._]+)\/?$/);
    if (match) return match[1];
  }
  return '';
}
"""


def _cookie_value(cookie_string: str, name: str) -> str:
    for part in (cookie_string or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key.strip() == name:
            return value.strip()
    return ""


def _is_throttled(status: int, text: str) -> bool:
    lowered = (text or "").lower()
    return status in (400, 401, 403) and (
        "spam" in lowered
        or "wait a few minutes" in lowered
        or "rate limit" in lowered
        or status in (401, 403)
    )

_CURRENT_USER_JS = """
async () => {
  const res = await fetch('https://www.instagram.com/api/v1/accounts/current_user/', {
    headers: {
      'x-ig-app-id': '936619743392459',
      'x-requested-with': 'XMLHttpRequest',
    },
    credentials: 'include',
  });
  const text = await res.text();
  let body = null;
  try { body = JSON.parse(text); } catch (err) { body = null; }
  return { status: res.status, body, text: text.slice(0, 300) };
}
"""


def _load_ins_user(page, cookie_string: str, proxy: str) -> dict[str, Any]:
    result = page.evaluate(_CURRENT_USER_JS)
    status = int(result.get("status") or 0)
    body = result.get("body") if isinstance(result.get("body"), dict) else {}
    if status == 200 and isinstance(body.get("user"), dict) and body["user"].get("pk"):
        user = body["user"]
        username = str(user.get("username") or "")
        return {
            "external_user_id": str(user.get("pk") or ""),
            "nickname": str(user.get("full_name") or username or ""),
            "avatar_url": str(user.get("profile_pic_url") or ""),
            "profile": {"username": username},
        }
    if body.get("checkpoint") or body.get("message") == "checkpoint_required":
        raise RuntimeError(
            f"Instagram 要求完成人机校验或账号受限: {body.get('checkpoint', '')}"
        )
    if _is_throttled(status, str(result.get("text") or "")) and "/accounts/login" not in (
        page.url or ""
    ):
        ds_user_id = _cookie_value(cookie_string, "ds_user_id")
        if ds_user_id:
            username = ""
            try:
                username = str(page.evaluate(_PROFILE_USERNAME_JS) or "")
            except Exception:
                username = ""
            return {
                "external_user_id": ds_user_id,
                "nickname": username or f"Instagram {ds_user_id}",
                "avatar_url": "",
                "profile": {"username": username, "throttled": True},
            }
    message = str(body.get("message") or result.get("text") or "")[:160]
    raise RuntimeError(f"未检测到有效登录态（HTTP {status}）: {message}")


CONFIG = BrowserLoginConfig(
    key="ins",
    login_url=LOGIN_URL,
    home_url="https://www.instagram.com/",
    home_host="instagram.com",
    allowed_hosts=(
        "instagram.com",
        "cdninstagram.com",
        "fbcdn.net",
        "facebook.com",
        "facebook.net",
        "fb.com",
        "fbsbx.com",
        "google.com",
        "gstatic.com",
        "recaptcha.net",
        "arkoselabs.com",
        "hcaptcha.com",
    ),
    cookie_domains=("instagram.com",),
    required_cookie="sessionid",
    user_loader=_load_ins_user,
    dismiss_button="Decline optional cookies",
    proxy_required=True,
)

manager = BrowserLoginManager(CONFIG)
