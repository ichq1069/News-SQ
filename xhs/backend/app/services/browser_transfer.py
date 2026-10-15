from __future__ import annotations

import time
from pathlib import Path
from threading import Lock
from uuid import uuid4

from loguru import logger

from backend.app.core.config import get_settings

# Global URL-level in-flight/download dedup: url -> local file_name (or None while in-flight)
_URL_LOCK = Lock()
_URL_ACTIVE: dict[str, str | None] = {}
_URL_DONE: dict[str, str] = {}

_MAX_DONE = 5000


def _remember_done(url: str, name: str) -> None:
    with _URL_LOCK:
        _URL_DONE[url] = name
        if len(_URL_DONE) > _MAX_DONE:
            for k in list(_URL_DONE.keys())[: _MAX_DONE // 10]:
                _URL_DONE.pop(k, None)


def lookup_completed_local(url: str) -> str | None:
    with _URL_LOCK:
        return _URL_DONE.get(url)


def download_asset_to_local(url: str, user_id: int, asset_type: str) -> str | None:
    if not url or not url.startswith(("http://", "https://")):
        return None

    with _URL_LOCK:
        if url in _URL_DONE:
            return _URL_DONE[url]
        if url in _URL_ACTIVE:
            # another worker is downloading the same URL — wait briefly then reuse
            for _ in range(60):
                time.sleep(0.5)
                if url in _URL_DONE:
                    return _URL_DONE[url]
                if url not in _URL_ACTIVE:
                    break
            if url in _URL_DONE:
                return _URL_DONE[url]
            return None
        _URL_ACTIVE[url] = None

    try:
        result = _http_download(url, user_id, asset_type)
        if result:
            _remember_done(url, result)
        return result
    except Exception as exc:
        logger.warning(f"Asset download failed for {url[:80]}: {exc}")
        return None
    finally:
        with _URL_LOCK:
            _URL_ACTIVE.pop(url, None)


def _http_download(url: str, user_id: int, asset_type: str) -> str | None:
    import requests

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Referer": "https://www.xiaohongshu.com/",
    }
    timeout = 600 if asset_type == "video" else 30
    resp = requests.get(url, timeout=timeout, headers=headers, allow_redirects=True)
    resp.raise_for_status()
    content = resp.content
    if len(content) < 100:
        return None
    return save_media_bytes(content, url, user_id, asset_type, resp.headers.get("content-type", ""))


def fetch_bytes_via_browser(url: str, timeout: int = 60) -> bytes | None:
    """STB-style local browser fetch: Playwright first, then httpx with browser fingerprint."""
    # 1) Playwright request context (same machine egress, browser-like)
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                ctx = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    extra_http_headers={"Referer": "https://www.xiaohongshu.com/"},
                )
                resp = ctx.request.get(url, timeout=timeout * 1000)
                if resp.ok:
                    body = resp.body()
                    if body and len(body) >= 100:
                        return body
            finally:
                browser.close()
    except Exception as exc:
        logger.info(f"Playwright fetch fallback for {url[:60]}: {exc}")

    # 2) httpx/requests fallback
    try:
        import requests

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            "Referer": "https://www.xiaohongshu.com/",
        }
        resp = requests.get(url, timeout=timeout, headers=headers, allow_redirects=True)
        resp.raise_for_status()
        if len(resp.content) >= 100:
            return resp.content
    except Exception as exc:
        logger.warning(f"Browser-transfer fallback failed {url[:60]}: {exc}")
    return None


def save_media_bytes(content: bytes, source_url: str, user_id: int, asset_type: str, content_type: str = "") -> str | None:
    if not content or len(content) < 50:
        return None
    ext = _guess_extension(source_url, content_type, asset_type)
    file_name = f"xhs-asset-u{user_id}-{uuid4().hex}{ext}"
    media_dir = Path(get_settings().storage_dir) / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / file_name).write_bytes(content)
    return file_name


def _guess_extension(url: str, content_type: str, asset_type: str) -> str:
    ct = (content_type or "").lower()
    if "jpeg" in ct or "jpg" in ct:
        return ".jpg"
    if "png" in ct:
        return ".png"
    if "gif" in ct:
        return ".gif"
    if "webp" in ct:
        return ".webp"
    if "mp4" in ct:
        return ".mp4"
    if "quicktime" in ct or "mov" in ct:
        return ".mov"
    lower_url = url.lower().split("?")[0]
    for ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".mov"):
        if lower_url.endswith(ext):
            return ext
    return ".mp4" if asset_type == "video" else ".jpg"
