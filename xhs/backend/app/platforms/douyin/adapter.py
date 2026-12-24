from __future__ import annotations

import re
import uuid
from typing import Any, Callable
from urllib.parse import urlsplit

from backend.app.platforms.douyin.loader import load_apis

_APIS = None


def _apis():
    global _APIS
    if _APIS is None:
        _APIS = load_apis()
    return _APIS


class DouyinAdapterError(RuntimeError):
    def __init__(self, message: str, *, risk: bool = False):
        super().__init__(message)
        self.risk = risk


_RISK_MARKERS = (
    "uifid not found",
    "argussecurity",
    "风控",
    "blocked by",
    "验证码错误",
    "频繁",
    "登录",
)


def _is_risk_message(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _RISK_MARKERS)


def _translate(exc: Exception) -> DouyinAdapterError:
    if isinstance(exc, DouyinAdapterError):
        return exc
    text = str(exc)
    return DouyinAdapterError(text, risk=_is_risk_message(text))


_SHORT_URL_RE = re.compile(r"v\.douyin\.com", re.I)
_AWEME_URL_RE = re.compile(r"/(?:video|note|slides)/(\d+)|modal_id=(\d+)")


def normalize_work_url(url: str) -> str:
    """Resolve short links and normalize to a full www.douyin.com work URL."""
    url = (url or "").strip()
    if not url:
        raise DouyinAdapterError("作品链接为空")
    if _SHORT_URL_RE.search(url):
        url = _resolve_short_url(url)
    match = _AWEME_URL_RE.search(url)
    if not match:
        raise DouyinAdapterError(f"无法从链接解析作品: {url}")
    aweme_id = match.group(1) or match.group(2)
    return f"https://www.douyin.com/video/{aweme_id}"


_DOUYIN_HOST_SUFFIXES = ("douyin.com", "iesdouyin.com")


def _is_douyin_host(url: str) -> bool:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in _DOUYIN_HOST_SUFFIXES)


def _resolve_short_url(url: str) -> str:
    if not _is_douyin_host(url):
        raise DouyinAdapterError("仅支持解析抖音域名短链")
    _, _, _, DouyinAuth = _apis()
    try:
        from utils import http_client as dy_requests
        resp = dy_requests.get(url, allow_redirects=True, verify=True, timeout=20)
        final_url = str(resp.url)
        if not _is_douyin_host(final_url):
            raise DouyinAdapterError("短链跳转到了非抖音域名")
        return final_url
    except Exception as exc:
        raise _translate(exc) from exc


def normalize_user_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise DouyinAdapterError("主页链接为空")
    match = re.search(r"/user/([A-Za-z0-9_\-]+)", url)
    if match:
        return f"https://www.douyin.com/user/{match.group(1)}"
    # Accept a bare sec_uid (the web API still needs a /user/ URL as referer).
    if re.fullmatch(r"[A-Za-z0-9_\-]{10,}", url):
        return f"https://www.douyin.com/user/{url}"
    raise DouyinAdapterError(f"无法从链接解析作者主页: {url}")


def bundle_from_auth(auth) -> dict[str, Any]:
    return {
        "cookie": auth.cookie_str,
        "ticket": getattr(auth, "ticket", None),
        "ts_sign": getattr(auth, "ts_sign", None),
        "client_cert": getattr(auth, "client_cert", None),
        "private_key": getattr(auth, "private_key", None),
        "dtrait_blob": getattr(auth, "dtrait_blob", None),
        "session_dtrait": getattr(auth, "session_dtrait", None),
    }


def auth_from_bundle(bundle: dict[str, Any]):
    _, _, DouyinAuth = _apis()
    try:
        return DouyinAuth.from_cookie(
            bundle.get("cookie") or "",
            ticket=bundle.get("ticket"),
            ts_sign=bundle.get("ts_sign"),
            client_cert=bundle.get("client_cert"),
            private_key=bundle.get("private_key"),
            dtrait_blob=bundle.get("dtrait_blob"),
            session_dtrait=bundle.get("session_dtrait"),
            bootstrap_creator=False,
        )
    except Exception as exc:
        raise _translate(exc) from exc


def _cookie_has_uifid(cookie_str: str) -> bool:
    return bool(re.search(r"(?:^|;\s*)UIFID=", cookie_str or "", re.I))


def verify_cookie(cookie_str: str) -> dict[str, Any]:
    """Validate a pasted cookie and return the owning account's profile info."""
    _, _, DouyinAuth = _apis()
    cookie_str = (cookie_str or "").strip()
    if not cookie_str:
        raise DouyinAdapterError("Cookie 为空")
    if not _cookie_has_uifid(cookie_str):
        raise DouyinAdapterError(
            "Cookie 缺少 UIFID 字段，请从已登录的 www.douyin.com 浏览器请求中完整复制"
        )
    DouyinAPI, _, _ = _apis()
    try:
        auth = DouyinAuth.from_cookie(cookie_str, bootstrap_creator=False)
        sec_uid = DouyinAPI.get_my_sec_uid(auth)
        user_url = f"https://www.douyin.com/user/{sec_uid}"
        info = DouyinAPI.get_user_info(auth, user_url).get("user") or {}
        return {
            "external_user_id": sec_uid,
            "nickname": str(info.get("nickname") or ""),
            "avatar_url": _first_url(info.get("avatar_thumb") or info.get("avatar_medium")),
            "follower_count": int(info.get("follower_count") or 0),
            "auth": auth,
        }
    except DouyinAdapterError:
        raise
    except Exception as exc:
        raise _translate(exc) from exc


def _first_url(value: Any) -> str:
    from backend.app.services.url_clean import clean_media_url

    if isinstance(value, str):
        return clean_media_url(value)
    if isinstance(value, list) and value:
        return _first_url(value[0])
    if isinstance(value, dict):
        for key in ("url_list", "url", "url_default", "url_pre", "src"):
            if value.get(key):
                return _first_url(value[key])
    return ""


def fetch_user_works(auth, user_url: str, max_cursor: str = "0") -> dict[str, Any]:
    DouyinAPI, _, _ = _apis()
    try:
        raw = DouyinAPI.get_user_work_info(auth, user_url, str(max_cursor))
    except Exception as exc:
        raise _translate(exc) from exc
    if not isinstance(raw, dict):
        raise DouyinAdapterError("主页采集返回结构异常")
    items = raw.get("aweme_list") or []
    has_more = 1 if raw.get("has_more") == 1 else 0
    return {
        "items": [item for item in items if isinstance(item, dict)],
        "max_cursor": str(raw.get("max_cursor") or "0"),
        "has_more": has_more,
    }


def fetch_work_detail(auth, url: str) -> dict[str, Any]:
    DouyinAPI, _, _ = _apis()
    work_url = normalize_work_url(url)
    try:
        raw = DouyinAPI.get_work_info(auth, work_url)
    except Exception as exc:
        raise _translate(exc) from exc
    if not isinstance(raw, dict):
        raise DouyinAdapterError("作品详情返回结构异常")
    # web aweme/detail returns the work under "aweme_detail"; keep "aweme" as a
    # fallback in case the endpoint shape differs.
    aweme = raw.get("aweme_detail") or raw.get("aweme")
    if not isinstance(aweme, dict):
        raise DouyinAdapterError("作品详情返回结构异常或作品不存在")
    return aweme


def search_works(
    auth,
    query: str,
    offset: str = "0",
    *,
    sort_type: str = "0",
    publish_time: str = "0",
    filter_duration: str = "",
    search_range: str = "",
    content_type: str = "",
) -> dict[str, Any]:
    DouyinAPI, _, _ = _apis()
    from backend.app.platforms.douyin.normalize import extract_aweme_from_search_item

    # First-page requests may send an empty offset; normalize so int() math below
    # and the vendor call both receive a valid cursor.
    offset = str(offset or "0").strip() or "0"

    try:
        raw = DouyinAPI.search_general_work(
            auth,
            query,
            sort_type=sort_type,
            publish_time=publish_time,
            offset=offset,
            filter_duration=filter_duration,
            search_range=search_range,
            content_type=content_type,
        )
    except Exception as exc:
        raise _translate(exc) from exc
    data = raw.get("data") or [] if isinstance(raw, dict) else []
    items: list[dict[str, Any]] = []
    for entry in data:
        aweme = extract_aweme_from_search_item(entry)
        if aweme:
            items.append(aweme)
    has_more = 1 if isinstance(raw, dict) and raw.get("has_more") == 1 else 0
    next_offset = str(int(offset) + len(data)) if data else str(offset)
    return {"items": items, "has_more": has_more, "offset": next_offset}


def resolve_work_media(auth, url: str) -> dict[str, Any]:
    aweme = fetch_work_detail(auth, url)
    video = aweme.get("video") or {}
    return {
        "video_url": _first_url(video.get("play_addr")),
        "cover_url": _first_url(video.get("cover") or video.get("origin_cover")),
    }


def run_qr_login(
    *,
    on_qrcode: Callable[[str], None],
    on_success: Callable[[Any, dict[str, Any]], None],
    on_error: Callable[[str], None],
    timeout: int = 300,
) -> None:
    _, _, DouyinAuth = _apis()
    try:
        auth = DouyinAuth.from_qrcode_login(
            timeout=timeout, show_qr=False, on_qrcode=on_qrcode,
            bootstrap_creator=False,
        )
    except Exception as exc:
        on_error(str(_translate(exc)))
        return
    on_success(auth, bundle_from_auth(auth))


def start_phone_login(phone: str):
    _, _, DouyinAuth = _apis()
    try:
        auth, response = DouyinAuth.start_phone_login(phone)
    except Exception as exc:
        raise _translate(exc) from exc
    return auth, response


def complete_phone_login(phone: str, code: str, auth):
    _, _, DouyinAuth = _apis()
    try:
        auth = DouyinAuth.from_phone_login(
            phone, code, auth=auth, bootstrap_creator=False,
        )
    except Exception as exc:
        raise _translate(exc) from exc
    return auth


def bootstrap_anonymous_auth():
    """Create an anonymous auth used for short-link resolution fallbacks."""
    _, DYLoginApi, _ = _apis()
    try:
        return DYLoginApi.bootstrap_auth(cookie_str="")
    except Exception as exc:
        raise _translate(exc) from exc
