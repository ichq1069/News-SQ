from __future__ import annotations

import re
from typing import Any

import requests
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import decrypt_text
from backend.app.models import AccountCookieVersion, PlatformAccount, User
from backend.app.services.weibo_visitor import VisitorSessionExpired, visitor_manager

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
SHOW_URL = "https://weibo.com/ajax/statuses/show"
SEARCH_URL = "https://weibo.com/ajax/statuses/search"

_M_DETAIL_RE = re.compile(r"m\.weibo\.cn/(?:status|detail)/(\d+)")
_PC_STATUS_RE = re.compile(r"weibo\.com/(?:\d+/|detail/)([0-9A-Za-z]{5,})")
_UID_RE = re.compile(r"weibo\.com/(?:u/)?(\d{5,})")


def owned_weibo_account(db: Session, current_user: User, account_id: int) -> PlatformAccount:
    account = db.get(PlatformAccount, account_id)
    if (
        account is None
        or account.user_id != current_user.id
        or account.platform != "weibo"
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


def load_account_cookie(db: Session, account: PlatformAccount) -> str:
    cookie_version = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.created_at.desc())
    ).first()
    if cookie_version is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account has no cookies")
    try:
        return decrypt_text(cookie_version.encrypted_cookies)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Stored cookies are corrupted"
        ) from exc


def serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: row.get(key) for key in (
        "note_id", "title", "content", "author_name", "author_id", "author_avatar",
        "user_url", "work_url", "work_type", "cover_url", "video_url", "image_urls",
        "topics", "create_time", "digg_count", "comment_count", "repost_count",
        "follower_count", "is_long_text", "retweeted_note_id",
    )}


def parse_uid(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if text.isdigit():
        return text
    match = _UID_RE.search(text)
    if match:
        return match.group(1)
    return ""


def parse_status_id(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if text.isdigit():
        return text
    match = _M_DETAIL_RE.search(text)
    if match:
        return match.group(1)
    match = _PC_STATUS_RE.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[0-9A-Za-z]{5,}", text):
        return text
    return ""


def _get_show(url: str, params: dict[str, str], cookie_str: str | None) -> dict[str, Any]:
    headers = {"User-Agent": USER_AGENT, "Referer": "https://weibo.com/"}
    cookies = None
    if cookie_str:
        from backend.vendor.weibo_apis.weibo_utils import trans_cookies

        cookies = trans_cookies(cookie_str)
    response = requests.get(url, headers=headers, cookies=cookies, params=params, timeout=30)
    if response.status_code in (401, 403):
        raise RuntimeError(f"HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"non-JSON response (HTTP {response.status_code})") from exc
    return payload


def fetch_status_json(status_id: str, cookie_str: str | None = None) -> dict[str, Any]:
    """Fetch one status via login cookie first, falling back to the guest session (R5.2)."""
    login_error: str | None = None
    if cookie_str:
        try:
            payload = _get_show(SHOW_URL, {"id": status_id}, cookie_str)
            if payload.get("ok") == 1:
                return payload
            login_error = str(
                payload.get("reason")
                or payload.get("msg")
                or payload.get("message")
                or "login fetch failed"
            )
        except Exception as exc:
            login_error = str(exc)

    try:
        session = visitor_manager.get_session()
        response = session.get(
            SHOW_URL,
            params={"id": status_id},
            headers={"Referer": "https://weibo.com/"},
            timeout=30,
        )
        payload = response.json()
        if payload.get("ok") == 1:
            return payload
        guest_reason = str(
            payload.get("reason")
            or payload.get("msg")
            or payload.get("message")
            or "guest fetch failed"
        )
    except VisitorSessionExpired as exc:
        guest_reason = str(exc)
    except Exception as exc:
        guest_reason = str(exc)

    if login_error:
        raise RuntimeError(f"登录态: {login_error}；访客态: {guest_reason}")
    raise RuntimeError(guest_reason)


def search_statuses(cookie_str: str, keyword: str, page: int) -> tuple[list[dict[str, Any]], str]:
    """Login-only keyword search. Returns (mblog list, empty_result_warning)."""
    from backend.vendor.weibo_apis.weibo_utils import trans_cookies

    cookies = trans_cookies(cookie_str)
    xsrf = cookies.get("XSRF-TOKEN", "")
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": "https://s.weibo.com/",
        "X-Requested-With": "XMLHttpRequest",
    }
    if xsrf:
        headers["x-xsrf-token"] = xsrf
    response = requests.get(
        SEARCH_URL,
        headers=headers,
        cookies=cookies,
        params={"keyword": keyword, "page": page, "filter_page": "1", "sval": "weibo_0"},
        timeout=30,
    )
    if response.status_code in (401, 403):
        raise RuntimeError(f"HTTP {response.status_code}（Cookie 可能失效或触发风控）")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"non-JSON response (HTTP {response.status_code})") from exc
    if payload.get("ok") != 1:
        reason = str(payload.get("reason") or payload.get("msg") or "search failed")
        raise RuntimeError(reason)

    data = payload.get("data") or {}
    mblogs: list[dict[str, Any]] = []

    def _collect(items: Any) -> None:
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            mblog = item.get("mblog") if isinstance(item.get("mblog"), dict) else item
            if isinstance(mblog, dict) and (mblog.get("idstr") or mblog.get("id")):
                mblogs.append(mblog)

    _collect(data.get("cards"))
    _collect(data.get("list"))
    _collect(data.get("statuses"))
    if not mblogs and isinstance(data.get("card_group"), list):
        _collect(data.get("card_group"))

    warning = ""
    if not mblogs:
        warning = "搜索返回空结果：账号可能触发风控，建议稍后重试或更换账号"
    return mblogs, warning
