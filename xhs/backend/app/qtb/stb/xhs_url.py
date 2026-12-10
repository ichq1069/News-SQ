"""对齐 server/src/utils/xhsUrl.js：小红书 CDN 图片 URL 清洗与标识提取。"""

from __future__ import annotations

import re
from urllib.parse import urlparse, parse_qsl, urlencode

_SENSITIVE_PARAM_RE = re.compile(
    r"^(sign|sig|token|timestamp|expires|auth|key|signature|policy|security-token)$", re.I)
# ci.xiaohongshu.com 需完整品类目录：notes_pre_post / note_pre_post_uhdr / spectrum。
# 只拼裸 /<id> 会 404。
_XHS_CATEGORY_SEGMENTS = ("notes_pre_post", "note_pre_post_uhdr", "spectrum")
_XHS_CATEGORY_RE = "|".join(_XHS_CATEGORY_SEGMENTS)
_XHS_CDN_SEGMENT_RE = re.compile(r"/(%s)/([A-Za-z0-9]+(?:![^/?#]*)?)" % _XHS_CATEGORY_RE)
_XHS_CDN_HOST_RE = re.compile(r"(^|\.)xhscdn\.com$|(^|\.)xiaohongshu\.com$")
_XHS_IMAGE_ID_RE = re.compile(r"/(%s)/([A-Za-z0-9]+)" % _XHS_CATEGORY_RE)
_IMAGE_ID_SEG_RE = re.compile(r"^1040g[A-Za-z0-9]{11,}$")
_XHS_CI_BARE_RE = re.compile(
    r"^https://ci\.xiaohongshu\.com/([A-Za-z0-9]{16,80})(?:\?.*)?$", re.I)
# 裸 token 下载探测顺序：notes_pre_post 优先，其次 spectrum，最后 uhdr。
_XHS_CI_CATEGORY_PREFIXES = ("notes_pre_post", "spectrum", "note_pre_post_uhdr")


def sanitize_image_url(raw) -> str:
    url = str(raw or "").strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
    except Exception:
        return url
    if parsed.scheme not in ("http", "https"):
        return url
    kept = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if not _SENSITIVE_PARAM_RE.match(k)]
    query = ("?" + urlencode(kept)) if kept else ""
    segment = _XHS_CDN_SEGMENT_RE.search(parsed.path)
    if segment and _XHS_CDN_HOST_RE.search(parsed.hostname or ""):
        return f"https://ci.xiaohongshu.com{segment.group(0)}{query}"
    base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    return f"{base}{query}" if query else base


def extract_xhs_user_id(raw) -> str:
    try:
        parsed = urlparse(str(raw or "").strip())
        parts = [p for p in parsed.path.split("/") if p]
        return parts[-1] if parts else ""
    except Exception:
        return ""


def classify_xhs_url(raw) -> str:
    url = str(raw or "").strip()
    try:
        p = urlparse(url).path
        if "/user/profile/" in p or "/user/" in p:
            return "user"
        if "/explore/" in p or "/discovery/item/" in p:
            return "note"
    except Exception:
        pass
    return ""


def extract_xhs_image_id(raw) -> str:
    url = str(raw or "").strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        m = _XHS_IMAGE_ID_RE.search(parsed.path)
        if m:
            return m.group(2)
        seg = parsed.path.rstrip("/").split("/")[-1].split("!")[0]
        if _IMAGE_ID_SEG_RE.match(seg):
            return seg
    except Exception:
        pass
    return ""


def xhs_ci_candidates(raw) -> list[str]:
    """对齐 server/src/utils/xhsUrl.js 的 xhsCiCandidates。

    裸 token 形态 `https://ci.xiaohongshu.com/<token>` 会 404，真实原图在特定品类
    目录下。对裸 token 返回带品类目录的候选下载地址；非裸 token 原样返回单元素。
    """
    url = str(raw or "").strip()
    if not url:
        return []
    m = _XHS_CI_BARE_RE.match(url)
    if not m:
        return [url]
    token = m.group(1)
    query_index = url.find("?")
    query = url[query_index:] if query_index >= 0 else ""
    return [
        f"https://ci.xiaohongshu.com/{prefix}/{token}{query}"
        for prefix in _XHS_CI_CATEGORY_PREFIXES
    ]
