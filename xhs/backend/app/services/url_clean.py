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
    stripped = _XHS_VARIANT_SUFFIX_RE.sub("", path)
    if stripped == path:
        return url
    # 签名 URL 形如 /<date>/<sig32>/<category>/<id> 或 /<date>/<sig32>/<id>，
    # ci 域只需最后一段媒体 id（如 1040g2sg...）。
    segs = [s for s in stripped.split("/") if s]
    if not segs or any(s.lower() == "avatar" for s in segs):
        return url
    media_id = segs[-1]
    if len(media_id) < 8:
        return url
    new_path = "/" + media_id
    return urlunsplit(("https", "ci.xiaohongshu.com", new_path, _XHS_CLEAN_QUERY, ""))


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
