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


def _user_from_payload(body: dict[str, Any]) -> dict[str, Any] | None:
    user = body.get("user") if isinstance(body, dict) else None
    if not isinstance(user, dict) or not user.get("pk"):
        return None
    username = str(user.get("username") or "")
    return {
        "external_user_id": str(user.get("pk") or ""),
        "nickname": str(user.get("full_name") or username or ""),
        "avatar_url": str(user.get("profile_pic_url") or ""),
        "profile": {"username": username},
    }


def _verify_logged_in_session(page, cookie_string: str) -> dict[str, Any] | None:
    """Cookie 已存在但页面内 fetch 被重定向到登录页时，用编辑页做一次真实登录态校验。"""
    ds_user_id = _cookie_value(cookie_string, "ds_user_id")
    session_id = _cookie_value(cookie_string, "sessionid")
    if not ds_user_id or not session_id:
        return None
    try:
        page.goto(
            "https://www.instagram.com/accounts/edit/",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        page.wait_for_timeout(1500)
        current = page.url or ""
        if "/accounts/login" in current or "/challenge" in current:
            return None
        username = ""
        try:
            username = str(
                page.evaluate(
                    """() => {
                      const input = document.querySelector('input[name="username"]');
                      if (input && input.value) return input.value;
                      const meta = document.querySelector('meta[property="og:title"]');
                      return meta ? (meta.getAttribute('content') || '') : '';
                    }"""
                )
                or ""
            )
        except Exception:
            username = ""
        return {
            "external_user_id": ds_user_id,
            "nickname": username or f"Instagram {ds_user_id}",
            "avatar_url": "",
            "profile": {"username": username, "verified_via_cookie": True},
        }
    except Exception:
        return None


def _load_ins_user(page, cookie_string: str, proxy: str) -> dict[str, Any]:
    result = page.evaluate(_CURRENT_USER_JS)
    status = int(result.get("status") or 0)
    body = result.get("body") if isinstance(result.get("body"), dict) else {}
    user = _user_from_payload(body)
    if user:
        return user

    # 页面内 fetch 有时会被 IG 重定向到登录 HTML（HTTP 200），改用 Playwright 请求上下文
    try:
        response = page.context.request.get(
            "https://www.instagram.com/api/v1/accounts/current_user/",
            headers={
                "x-ig-app-id": "936619743392459",
                "x-requested-with": "XMLHttpRequest",
            },
            timeout=30000,
        )
        if response.ok:
            payload = response.json()
            user = _user_from_payload(payload if isinstance(payload, dict) else {})
            if user:
                return user
    except Exception:
        pass

    if body.get("checkpoint") or body.get("message") == "checkpoint_required":
        raise RuntimeError(
            f"Instagram 要求完成人机校验或账号受限: {body.get('checkpoint', '')}"
        )

    if "/accounts/login" not in (page.url or ""):
        verified = _verify_logged_in_session(page, cookie_string)
        if verified:
            return verified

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
    raw_text = str(result.get("text") or "")
    if raw_text.lstrip().startswith("<"):
        raise RuntimeError(
            "Instagram 返回了登录页 HTML，浏览器内可能尚未完成登录或触发了风控。"
            "请确认页面已进入首页（能看到推荐内容）后再点「我已完成登录」。"
        )
    message = str(body.get("message") or raw_text or "")[:160]
    raise RuntimeError(f"未检测到有效登录态（HTTP {status}）：{message}")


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
