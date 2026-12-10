from __future__ import annotations

import re

# 小红书 CDN 图片处理管道：query 中 "|watermark/3/image/<b64>/position/right/bottom" 段会渲染右下角站娘水印。
# 去掉该段后 CDN 返回无水印原图。
_WATERMARK_TAIL_RE = re.compile(r"\|watermark[^\s]*$", re.IGNORECASE)

# 抖音旧版播放地址 /playwm 带官方水印，/play 为无水印。
_DOUYIN_PLAYWM_RE = re.compile(r"/playwm(\?|/)", re.IGNORECASE)

# 小红书 CDN 变体后缀：!nc_n_webp_mw_1（叠加"小红书"右下角水印）、!nc_n_webp_prv_1（预览小图）等。
_XHS_VARIANT_SUFFIX_RE = re.compile(r"![A-Za-z0-9_]+$")

# 小红书 CDN 家族域名；ci.xiaohongshu.com 支持无签名 path 直接拼处理 query。
_XHS_CDN_HOST_RE = re.compile(r"(^|\.)(xhscdn\.com|xiaohongshu\.com)$", re.IGNORECASE)

# 用户验证过的无水印高质量形态：imageView2/0/q/100!/format/jpg
_XHS_CLEAN_QUERY = "imageView2/0/q/100!/format/jpg"

# ci.xiaohongshu.com 需要完整品类目录才能取到原图：
#   notes_pre_post/<id>、spectrum/<id>、note_pre_post_uhdr/<id> 等。
# 只拼 /<id>（裸 token）会 404，因此必须从原始签名 URL 保留品类目录段。
_XHS_CATEGORY_SEGMENTS = ("notes_pre_post", "note_pre_post_uhdr", "spectrum")


def _xhs_ci_path(path: str) -> str:
    """从原始 xhscdn 签名路径提取 ci 域可用的目录+id 段。

    签名 URL 形如 /<date>/<sig32>/<category>/<id>!variant
    或 /<date>/<sig32>/<id>!variant（无品类时）。
    spectrum 等品类可能带多级，优先匹配已知品类名并保留其后直到 id 的部分。
    """
    stripped = _XHS_VARIANT_SUFFIX_RE.sub("", path)
    segs = [s for s in stripped.split("/") if s]
    if not segs or any(s.lower() == "avatar" for s in segs):
        return ""
    for category in _XHS_CATEGORY_SEGMENTS:
        if category in segs:
            idx = segs.index(category)
            tail = segs[idx:]
            if len(tail) >= 2 and len(tail[-1]) >= 8:
                return "/".join(tail)
            return ""
    media_id = segs[-1]
    if len(media_id) < 8:
        return ""
    return media_id


def _rewrite_xhs_cdn(url: str) -> str:
    """把带 !变体后缀的小红书图片 URL 重写为无水印源文件形态。

    例：sns-webpic-qc.xhscdn.com/<date>/<sig>/notes_pre_post/<id>!nc_n_webp_mw_1
      -> ci.xiaohongshu.com/notes_pre_post/<id>?imageView2/0/q/100!/format/jpg
    """
    try:
        from urllib.parse import urlsplit, urlunsplit
    except ImportError:  # pragma: no cover
        return url
    parts = urlsplit(url)
    host = parts.hostname or ""
    if not _XHS_CDN_HOST_RE.search(host):
        return url
    path = parts.path
    if "!" not in path:
        return url
    new_path = _xhs_ci_path(path)
    if not new_path:
        return url
    return urlunsplit(("https", "ci.xiaohongshu.com", "/" + new_path, _XHS_CLEAN_QUERY, ""))


# xhs 媒体 token：16-80 位字母数字（如 1040g2sg31...），是原图在 CDN 的稳定 key。
_XHS_TOKEN_RE = re.compile(r"^[A-Za-z0-9]{16,80}$")


def extract_xhs_token(url: str) -> str:
    """从任意形态的小红书图片 URL 中抽出稳定媒体 token。

    支持 sns-webpic-*、sns-img-*、ci.xiaohongshu.com 等家族的签名链与公开链。
    抽不出合法 token 时返回空串。
    """
    if not url:
        return ""
    try:
        from urllib.parse import urlsplit
    except ImportError:  # pragma: no cover
        return ""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not _XHS_CDN_HOST_RE.search(host):
        return ""
    segs = [s for s in parts.path.split("/") if s]
    if not segs:
        return ""
    last = _XHS_VARIANT_SUFFIX_RE.sub("", segs[-1])
    if _XHS_TOKEN_RE.match(last):
        return last
    return ""


def clean_media_url(url: str) -> str:
    """平台媒体 URL 通用清洗：去小红书 |watermark 管道与 !变体后缀、抖音 playwm。"""
    if not url:
        return url
    cleaned = _WATERMARK_TAIL_RE.sub("", url)
    cleaned = _DOUYIN_PLAYWM_RE.sub(r"/play\1", cleaned)
    cleaned = _rewrite_xhs_cdn(cleaned)
    return cleaned


def clean_media_urls(urls: list[str]) -> list[str]:
    return [clean_media_url(u) for u in urls]


# ci.xiaohongshu.com 裸 token（/<id>）会 404，真实原图在特定品类目录下。
# 对历史已存的裸 ci 链接，下载时按下列前缀逐个探测，取第一个可用者。
_CI_BARE_RE = re.compile(
    r"^https://ci\.xiaohongshu\.com/([A-Za-z0-9]{16,80})(?:\?.*)?$", re.IGNORECASE
)
_XHS_CI_CATEGORY_PREFIXES = ("notes_pre_post", "spectrum", "note_pre_post_uhdr")


def xhs_ci_fallback_urls(url: str, query: str = _XHS_CLEAN_QUERY) -> list[str]:
    """对裸 token 形态的 ci 链接，返回带品类目录的候选下载地址。

    非裸 token 形态原样返回单元素列表，保持调用方无感。
    ```
    https://ci.xiaohongshu.com/1040g...?imageView2/0/q/100!/format/jpg
      -> [ .../notes_pre_post/1040g...?..., .../spectrum/1040g...?..., ... ]
    ```
    """
    if not url:
        return [url] if url else []
    match = _CI_BARE_RE.match(url)
    if not match:
        return [url]
    token = match.group(1)
    q = query or _XHS_CLEAN_QUERY
    return [
        f"https://ci.xiaohongshu.com/{prefix}/{token}?{q}"
        for prefix in _XHS_CI_CATEGORY_PREFIXES
    ]
