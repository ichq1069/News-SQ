from __future__ import annotations

import json
import re
from html import unescape as html_unescape
from typing import Any, Optional
from urllib.parse import urlparse

import requests

from backend.app.platforms.ins.loader import load_apis
from backend.app.services import crawl_guard

_WEB_APP_ID = "936619743392459"
_SHORTCODE_RE = re.compile(r"instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]+)")
_USERNAME_RE = re.compile(r"instagram\.com/([A-Za-z0-9_.]+)/?")
_EMBED_KIND_RE = re.compile(r"instagram\.com/(p|reel|tv)/([A-Za-z0-9_-]+)")
_EMBED_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
_EMBED_IMG_TAG_RE = re.compile(r'<img[^>]+class="[^"]*EmbeddedMediaImage[^"]*"[^>]*>', re.I)
_EMBED_SRC_RE = re.compile(r'src="([^"]+)"', re.I)
_EMBED_VIDEO_RE = re.compile(r"<video[^>]*>.*?</video>", re.I | re.S)
_EMBED_POSTER_RE = re.compile(r'poster="([^"]+)"', re.I)
_EMBED_CAPTION_RE = re.compile(r'<div class="Caption">(.*?)</div>', re.I | re.S)
_EMBED_CAPTION_USER_RE = re.compile(r'class="CaptionUsername"[^>]*>([^<]+)<', re.I)
_EMBED_ALT_USER_RE = re.compile(r"shared by @([A-Za-z0-9_.]+)", re.I)
_EMBED_TAG_RE = re.compile(r"<[^>]+>")


class InsAdapterError(RuntimeError):
    pass


def build_proxies(proxy: str | None) -> dict[str, str] | None:
    value = (proxy or "").strip()
    if not value:
        return None
    return {"http": value, "https": value}


def parse_username(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if text.startswith("@"):
        text = text[1:]
    if "instagram.com" in text:
        match = _USERNAME_RE.search(text)
        if match:
            candidate = match.group(1)
            if candidate not in ("p", "reel", "tv", "explore"):
                return candidate.strip(".")
    return text.strip().strip("/")


def parse_shortcode(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    match = _SHORTCODE_RE.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{5,}", text):
        return text
    try:
        parsed = urlparse(text)
        parts = [part for part in parsed.path.split("/") if part]
        if parts:
            return parts[-1]
    except Exception:
        pass
    return ""


def canonical_work_url(shortcode: str) -> str:
    return f"https://www.instagram.com/p/{shortcode}/"


def _cookies(cookies_str: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for item in (cookies_str or "").split(";"):
        item = item.strip()
        if not item or "=" not in item:
            continue
        key, value = item.split("=", 1)
        if key:
            cookies[key] = value
    return cookies


def _embed_url(url: str) -> tuple[str, str]:
    """返回 (embed 地址, shortcode)。公开嵌入页无需登录即可取到图片/视频直链。"""
    match = _EMBED_KIND_RE.search(url or "")
    if match:
        kind, shortcode = match.group(1), match.group(2)
    else:
        shortcode = parse_shortcode(url)
        kind = "p"
    if not shortcode:
        return "", ""
    return f"https://www.instagram.com/{kind}/{shortcode}/embed/captioned/", shortcode


def _node_dimensions(node: dict[str, Any], key: str = "dimensions") -> dict[str, int]:
    dims = node.get(key) if isinstance(node.get(key), dict) else {}
    return {
        "width": int(dims.get("width") or 0),
        "height": int(dims.get("height") or 0),
    }


def _embed_media_node(node: dict[str, Any]) -> dict[str, Any]:
    dims = _node_dimensions(node)
    image_url = str(node.get("display_url") or node.get("display_src") or "")
    video_url = str(node.get("video_url") or "")
    return {
        "image_versions2": {
            "candidates": [
                {"url": image_url, "width": dims["width"], "height": dims["height"]}
            ]
            if image_url
            else []
        },
        "video_versions": [
            {"url": video_url, "width": dims["width"], "height": dims["height"]}
        ]
        if video_url
        else [],
    }


def _count(value: Any) -> int:
    if isinstance(value, dict):
        return int(value.get("count") or 0)
    try:
        return int(value or 0)
    except Exception:
        return 0


def _parse_embed_fallback(html: str, shortcode: str) -> dict[str, Any]:
    """部分作品（已删除/受限/新版嵌入页）contextJSON 为 null，改从嵌入页 DOM 取首图。"""
    text = html or ""
    image_url = ""
    tag = _EMBED_IMG_TAG_RE.search(text)
    if tag:
        src = _EMBED_SRC_RE.search(tag.group(0))
        image_url = html_unescape(src.group(1)).replace("\\u0026", "&") if src else ""
    video_url = ""
    video_tag = _EMBED_VIDEO_RE.search(text)
    if video_tag:
        src = _EMBED_SRC_RE.search(video_tag.group(0))
        video_url = html_unescape(src.group(1)).replace("\\u0026", "&") if src else ""
    if not image_url and video_tag:
        poster = _EMBED_POSTER_RE.search(video_tag.group(0))
        image_url = html_unescape(poster.group(1)).replace("\\u0026", "&") if poster else ""
    username = ""
    caption_text = ""
    caption = _EMBED_CAPTION_RE.search(text)
    if caption:
        user = _EMBED_CAPTION_USER_RE.search(caption.group(1))
        username = html_unescape(user.group(1)).strip() if user else ""
        body = _EMBED_TAG_RE.sub(" ", caption.group(1))
        body = html_unescape(body)
        if username and body.lstrip().startswith(username):
            body = body.lstrip()[len(username):]
        caption_text = " ".join(body.split())[:2200]
    if not username and tag:
        alt = re.search(r'alt="([^"]*)"', tag.group(0), re.I)
        alt_user = _EMBED_ALT_USER_RE.search(html_unescape(alt.group(1))) if alt else None
        username = alt_user.group(1) if alt_user else ""
    if not image_url and not video_url:
        raise InsAdapterError("嵌入页作品数据为空（可能需要登录或内容受限）")
    return {
        "code": shortcode,
        "media_type": 2 if video_url else 1,
        "taken_at": 0,
        "like_count": 0,
        "comment_count": 0,
        "play_count": 0,
        "user": {"username": username, "pk": "", "profile_pic_url": ""},
        "caption": {"text": caption_text},
        "image_versions2": {"candidates": [{"url": image_url, "width": 0, "height": 0}]} if image_url else {"candidates": []},
        "video_versions": [{"url": video_url, "width": 0, "height": 0}] if video_url else [],
    }


def parse_embed_html(html: str, shortcode: str = "") -> dict[str, Any]:
    """把公开嵌入页中的 gql_data 转成 get_inswork_info 的等价结构。"""
    match = re.search(r"contextJSON\":", html or "")
    if not match:
        raise InsAdapterError("嵌入页未包含作品数据")
    try:
        raw, _ = json.JSONDecoder().raw_decode(html, match.end())
        if isinstance(raw, str):
            payload = json.loads(raw)
        elif isinstance(raw, dict):
            payload = raw
        else:
            payload = None
    except Exception as exc:
        raise InsAdapterError(f"嵌入页数据解析失败: {exc}") from exc
    gql = payload.get("gql_data") if isinstance(payload, dict) else None
    media = (gql or {}).get("shortcode_media") if isinstance(gql, dict) else None
    if not isinstance(media, dict):
        return _parse_embed_fallback(html, shortcode)

    owner = media.get("owner") if isinstance(media.get("owner"), dict) else {}
    username = str(media.get("owner_username") or owner.get("username") or "")
    caption_edges = ((media.get("edge_media_to_caption") or {}).get("edges") or [])
    caption_text = ""
    if caption_edges and isinstance(caption_edges[0], dict):
        caption_text = str(((caption_edges[0].get("node") or {}).get("text")) or "")
    like_count = _count(media.get("edge_media_preview_like") or media.get("edge_liked_by"))
    comment_count = _count(media.get("edge_media_to_parent_comment"))
    view_count = _count(media.get("video_view_count"))

    children = ((media.get("edge_sidecar_to_children") or {}).get("edges") or [])
    carousel_media = [
        _embed_media_node(edge["node"])
        for edge in children
        if isinstance(edge, dict) and isinstance(edge.get("node"), dict)
    ]
    media_type = 8 if carousel_media else (2 if media.get("is_video") else 1)
    result: dict[str, Any] = {
        "code": str(media.get("shortcode") or shortcode),
        "media_type": media_type,
        "taken_at": media.get("taken_at_timestamp") or media.get("taken_at"),
        "like_count": like_count,
        "comment_count": comment_count,
        "play_count": view_count,
        "user": {
            "username": username,
            "pk": str(media.get("owner_id") or owner.get("id") or ""),
            "profile_pic_url": str(owner.get("profile_pic_url") or ""),
        },
        "caption": {"text": caption_text},
    }
    if carousel_media:
        result["carousel_media"] = carousel_media
    else:
        result.update(_embed_media_node(media))
    return result


class InsApiAdapter:
    def __init__(self, cookies_str: str, proxy: str | None = None):
        self.cookies_str = cookies_str or ""
        self.cookies = _cookies(self.cookies_str)
        self.proxies = build_proxies(proxy)
        self.apis = load_apis()()
        self._guard_key = crawl_guard.key_for_cookie("ins", self.cookies_str)

    def get_self_info(self) -> dict[str, Any]:
        """Return the logged-in account profile from the web session cookie."""
        crawl_guard.pace("ins", self._guard_key)
        if not self.cookies:
            raise InsAdapterError("Cookie 为空")
        headers = {
            "accept": "*/*",
            "referer": "https://www.instagram.com/",
            "user-agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 "
                "Mobile/15E148 Safari/604.1"
            ),
            "x-ig-app-id": _WEB_APP_ID,
            "x-asbd-id": "359341",
            "x-requested-with": "XMLHttpRequest",
        }
        try:
            response = requests.get(
                "https://www.instagram.com/api/v1/accounts/current_user/",
                headers=headers,
                cookies=self.cookies,
                proxies=self.proxies,
                timeout=30,
                allow_redirects=False,
            )
        except Exception as exc:
            raise InsAdapterError(f"获取当前账号失败: {exc}") from exc
        if response.status_code in (301, 302, 303, 307, 308):
            raise InsAdapterError("Cookie 已失效或未登录")
        if response.status_code == 429:
            raise InsAdapterError("Instagram 请求被限流（429），请稍后重试或配置代理")
        if response.status_code in (401, 403):
            raise InsAdapterError("Cookie 已失效或未登录")
        if response.status_code == 400:
            try:
                data = response.json()
            except ValueError:
                data = {}
            if not isinstance(data, dict):
                data = {}
            if data.get("checkpoint") or data.get("message") == "checkpoint_required":
                raise InsAdapterError(
                    f"Instagram 要求完成人机校验或账号受限: {data.get('checkpoint', '')}"
                )
            if data.get("spam"):
                probe_data: dict = {}
                try:
                    probe = requests.get(
                        "https://www.instagram.com/api/v1/accounts/edit/web_form_data/",
                        headers={**headers, "referer": "https://www.instagram.com/accounts/edit/"},
                        cookies=self.cookies,
                        proxies=self.proxies,
                        timeout=30,
                        allow_redirects=False,
                    )
                    if probe.status_code == 400:
                        body = probe.json()
                        if isinstance(body, dict):
                            probe_data = body
                except Exception:
                    probe_data = {}
                if probe_data.get("checkpoint") or probe_data.get("message") == "checkpoint_required":
                    raise InsAdapterError(
                        f"Instagram 要求完成人机校验或账号受限: {probe_data.get('checkpoint', '')}"
                    )
                raise InsAdapterError("请求被 Instagram 判定为异常（spam），请稍后重试或更换网络")
        if response.status_code != 200:
            raise InsAdapterError(f"获取当前账号失败: HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise InsAdapterError("获取当前账号失败: 返回非 JSON") from exc
        user = payload.get("user") if isinstance(payload, dict) else None
        if not isinstance(user, dict) or not user.get("pk"):
            raise InsAdapterError("Cookie 无效：未返回登录用户")
        username = str(user.get("username") or "")
        return {
            "external_user_id": str(user.get("pk") or ""),
            "nickname": str(user.get("full_name") or username or ""),
            "avatar_url": str(user.get("profile_pic_url") or ""),
            "username": username,
        }

    def get_info(self, username: str) -> dict[str, Any]:
        crawl_guard.pace("ins", self._guard_key)
        success, msg, info = self.apis.get_info(parse_username(username), proxies=self.proxies)
        if not success or not info:
            raise InsAdapterError(f"解析用户失败: {msg}")
        return info

    def get_user_info(self, username: str, x_ig_app_id: str) -> dict[str, Any]:
        crawl_guard.pace("ins", self._guard_key)
        success, msg, data = self.apis.get_user_info(
            parse_username(username), x_ig_app_id, self.cookies_str, proxies=self.proxies
        )
        if not success or not isinstance(data, dict):
            raise InsAdapterError(f"获取用户信息失败: {msg}")
        return data

    def get_all_work_urls(self, user_id: str, doc_id: str, limit: Optional[int] = None) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        after = ""
        for _ in range(crawl_guard.max_list_pages()):
            crawl_guard.pace("ins", self._guard_key)
            success, msg, page = self.apis.get_user_videos(
                str(user_id),
                str(doc_id),
                after,
                self.cookies_str,
                proxies=self.proxies,
            )
            if not success or not isinstance(page, dict):
                raise InsAdapterError(f"获取作品列表失败（可能是 Cookie 失效或触发风控）: {msg}")
            for url in page.get("urls") or []:
                text = str(url or "")
                if not text or text in seen:
                    continue
                seen.add(text)
                result.append(text)
                if limit and len(result) >= limit:
                    return result
            if not page.get("has_next_page"):
                break
            after = str(page.get("end_cursor") or "")
            if not after:
                break
        return result

    def _get_embed_work_info(self, url: str) -> dict[str, Any]:
        embed_url, shortcode = _embed_url(url)
        if not embed_url:
            raise InsAdapterError(f"无法识别 Instagram 作品链接: {url}")
        headers = {
            "User-Agent": _EMBED_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        attempts = [self.proxies, None] if self.proxies else [None]
        last: Exception | None = None
        for proxies in attempts:
            try:
                resp = requests.get(
                    embed_url,
                    headers=headers,
                    proxies=proxies,
                    timeout=(10, 25),
                    allow_redirects=True,
                )
                if resp.status_code >= 400:
                    raise InsAdapterError(f"嵌入页返回 HTTP {resp.status_code}")
                return parse_embed_html(resp.text, shortcode)
            except Exception as exc:
                last = exc
                continue
        raise InsAdapterError(f"公开嵌入页解析失败: {last}")

    def get_work_info(self, url: str) -> dict[str, Any]:
        crawl_guard.pace("ins", self._guard_key)
        data: Any = None
        embed_error: Exception | None = None
        try:
            data = self._get_embed_work_info(url)
        except Exception as exc:
            embed_error = exc
        if not isinstance(data, dict) or not data.get("code"):
            success, msg, private_data = self.apis.get_inswork_info(
                url, self.cookies_str, proxies=self.proxies
            )
            if not success and self.proxies and re.search(r"407|proxy", str(msg), re.I):
                # 代理需要认证或不可用时，退回直连再试一次
                success, retry_msg, private_data = self.apis.get_inswork_info(
                    url, self.cookies_str, proxies=None
                )
                msg = retry_msg
            if success and isinstance(private_data, dict):
                return private_data
            reason = str(embed_error or msg)
            if not success:
                reason = f"{reason}；私有接口: {msg}"
            raise InsAdapterError(f"获取作品详情失败: {reason}")
        return data
