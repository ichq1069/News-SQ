from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urlparse

from backend.app.platforms.x.loader import load_apis
from backend.app.services import crawl_guard

_X_HOST = "https://x.com"
_TWEET_ID_RE = re.compile(r"(?:x|twitter)\.com/[^/]+/status/(\d+)")
_SCREEN_NAME_RE = re.compile(r"(?:x|twitter)\.com/([A-Za-z0-9_]+)")


class XAdapterError(RuntimeError):
    pass


def build_proxies(proxy: str | None) -> dict[str, str] | None:
    value = (proxy or "").strip()
    if not value:
        return None
    return {"http": value, "https": value}


def parse_screen_name(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if "x.com" in text or "twitter.com" in text:
        match = _SCREEN_NAME_RE.search(text)
        if match:
            candidate = match.group(1)
            if candidate not in ("i", "home", "search", "explore"):
                return candidate
    return text.lstrip("@").strip().strip("/")


def parse_tweet_id(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    match = _TWEET_ID_RE.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"\d{5,}", text):
        return text
    try:
        parsed = urlparse(text)
        parts = [part for part in parsed.path.split("/") if part]
        if parts and parts[-1].isdigit():
            return parts[-1]
    except Exception:
        pass
    return ""


def canonical_work_url(screen_name: str, tweet_id: str) -> str:
    if screen_name:
        return f"{_X_HOST}/{screen_name}/status/{tweet_id}"
    return f"{_X_HOST}/i/status/{tweet_id}"


def _user_result(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    data = payload.get("data") or {}
    for key in ("user", "viewer"):
        node = data.get(key)
        if isinstance(node, dict):
            result = (node.get("user_results") or {}).get("result") or node.get("result")
            if isinstance(result, dict):
                return _unwrap_user(result)
    return {}


def _unwrap_user(result: dict[str, Any]) -> dict[str, Any]:
    if result.get("__typename") == "UserWithVisibilityResults":
        return result.get("user") or result
    return result


def _user_profile(result: dict[str, Any]) -> dict[str, Any]:
    result = _unwrap_user(result)
    core = result.get("core") or {}
    legacy = result.get("legacy") or {}
    avatar = result.get("avatar") or {}
    screen_name = str(core.get("screen_name") or legacy.get("screen_name") or "")
    name = str(core.get("name") or legacy.get("name") or screen_name)
    avatar_url = str(avatar.get("image_url") or legacy.get("profile_image_url_https") or "")
    return {
        "external_user_id": str(result.get("rest_id") or ""),
        "nickname": name,
        "avatar_url": avatar_url,
        "username": screen_name,
    }


def _tweet_result(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract a tweet result from TweetResultByRestId or TweetDetail payloads."""
    stack: list[Any] = [(payload or {}).get("data")]
    seen = 0
    while stack and seen < 20000:
        node = stack.pop()
        seen += 1
        if isinstance(node, dict):
            for key in ("tweetResult", "tweet_result"):
                holder = node.get(key)
                if isinstance(holder, dict):
                    result = holder.get("result")
                    if isinstance(result, dict):
                        return result
            for key in ("result", "tweet_results", "tweet"):
                child = node.get(key)
                if isinstance(child, (dict, list)):
                    stack.append(child)
        elif isinstance(node, list):
            stack.extend(item for item in node if isinstance(item, (dict, list)))
    return {}


class XApiAdapter:
    def __init__(self, cookies_str: str, proxy: str | None = None):
        self.cookies_str = cookies_str or ""
        if not self.cookies_str.strip():
            raise XAdapterError("Cookie 为空")
        self.proxies = build_proxies(proxy)
        self._guard_key = crawl_guard.key_for_cookie("x", self.cookies_str)
        (
            XAPI,
            XAuth,
            handle_work_info,
            extract_tweet_entries,
            extract_cursor,
        ) = load_apis()
        self._xapi = XAPI
        self._handle_work_info = handle_work_info
        self._extract_tweet_entries = extract_tweet_entries
        self._extract_cursor = extract_cursor
        try:
            self.auth = XAuth(proxies=self.proxies).prepare_auth(self.cookies_str)
        except ValueError as exc:
            raise XAdapterError(str(exc)) from exc
        if not self.auth.is_logged_in:
            raise XAdapterError("Cookie 缺少 auth_token，请粘贴已登录会话的完整 Cookie")

    def get_self_info(self) -> dict[str, Any]:
        crawl_guard.pace("x", self._guard_key)
        try:
            payload = self._xapi.get_viewer(self.auth)
        except Exception as exc:
            raise XAdapterError(f"获取当前账号失败: {exc}") from exc
        result = _user_result(payload)
        if not result.get("rest_id"):
            raise XAdapterError("Cookie 已失效或未登录")
        return _user_profile(result)

    def get_info(self, username: str) -> dict[str, Any]:
        crawl_guard.pace("x", self._guard_key)
        name = parse_screen_name(username)
        if not name:
            raise XAdapterError("请输入 X 用户名或主页链接")
        try:
            payload = self._xapi.get_user_info(self.auth, name)
        except Exception as exc:
            raise XAdapterError(f"解析用户失败: {exc}") from exc
        result = _user_result(payload)
        if not result.get("rest_id"):
            raise XAdapterError(f"用户不存在或不可见: {name}")
        return _user_profile(result)

    def get_user_posts(self, username: str, limit: Optional[int] = None) -> list[dict[str, Any]]:
        profile = self.get_info(username)
        user_id = profile["external_user_id"]
        pages: list[dict[str, Any]] = []
        cursor = None
        for _ in range(crawl_guard.max_list_pages()):
            crawl_guard.pace("x", self._guard_key)
            try:
                page = self._xapi.get_user_post_note(self.auth, user_id, cursor=cursor)
            except Exception as exc:
                raise XAdapterError(
                    f"获取作品列表失败（可能是 Cookie 失效或触发风控）: {exc}"
                ) from exc
            pages.append(page)
            next_cursor = self._extract_cursor(page, "Bottom")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for page in pages:
            for entry in self._extract_tweet_entries(page):
                row = self._handle_work_info(entry)
                work_id = str(row.get("work_id") or "")
                if not work_id or work_id in seen:
                    continue
                seen.add(work_id)
                rows.append(row)
                if limit and len(rows) >= limit:
                    return rows
        return rows

    def get_work_info(self, url: str) -> dict[str, Any]:
        crawl_guard.pace("x", self._guard_key)
        tweet_id = parse_tweet_id(url)
        if not tweet_id:
            raise XAdapterError(f"无法识别推文链接: {url}")
        try:
            payload = self._xapi.get_work_result(self.auth, tweet_id)
        except Exception as exc:
            raise XAdapterError(f"获取作品详情失败: {exc}") from exc
        result = _tweet_result(payload)
        if not result:
            entries = self._extract_tweet_entries(payload)
            if entries:
                result = entries[0]
        if not result:
            raise XAdapterError(f"作品不存在或不可见: {tweet_id}")
        return self._handle_work_info(result)
