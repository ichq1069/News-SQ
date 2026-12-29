from __future__ import annotations

import time
from pathlib import Path
from uuid import uuid4

from loguru import logger

from backend.app.core.config import get_settings

_MAX_ATTEMPTS = 3
_RETRY_BACKOFF_SECONDS = (1.0, 3.0)
_CHUNK_SIZE = 64 * 1024
_MIN_BYTES = 100


def download_asset_to_local(
    url: str,
    user_id: int,
    asset_type: str,
    extra_headers: dict[str, str] | None = None,
    platform: str = "xhs",
) -> str | None:
    if not url or not url.startswith(("http://", "https://")):
        return None
    # 历史数据里存在 ci.xiaohongshu.com 裸 token（缺品类目录）链接，会 404；
    # 逐候选探测，取第一个可下载的地址。
    from backend.app.services.url_clean import xhs_ci_fallback_urls

    candidates = xhs_ci_fallback_urls(url)
    last_exc: Exception | None = None
    for candidate in candidates:
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                file_name = _stream_download_once(
                    candidate,
                    user_id=user_id,
                    asset_type=asset_type,
                    extra_headers=extra_headers,
                    platform=platform,
                )
                # 返回 None 表示响应过小/为空，重试同样结果
                return file_name
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    f"Asset download attempt {attempt}/{_MAX_ATTEMPTS} failed for {candidate[:80]}: {exc}"
                )
                if attempt < _MAX_ATTEMPTS:
                    time.sleep(_RETRY_BACKOFF_SECONDS[attempt - 1])
        # 该候选彻底失败：候选多于一个时继续下一个品类前缀
        if len(candidates) == 1:
            break
    logger.warning(f"Asset download gave up for {url[:80]}: {last_exc}")
    # 源图彻底拉不到 → 一刻相册回读兜底（已同步过的素材）
    if asset_type == "image":
        try:
            from backend.app.services.yike_sync import fetch_backup_bytes_for_url

            backup = fetch_backup_bytes_for_url(url)
            if backup is not None:
                content, content_type = backup
                ext = _guess_extension(url, content_type, asset_type)
                file_name = save_asset_bytes(
                    content, user_id, asset_type, ext=ext, platform=platform
                )
                if file_name:
                    logger.info(f"yike backup served asset for {url[:80]} -> {file_name}")
                    return file_name
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"yike backup fallback failed for {url[:80]}: {exc}")
    return None



def save_asset_bytes(content: bytes, user_id: int, asset_type: str, ext: str = "", platform: str = "telegram") -> str | None:
    """把已下载的字节写入素材目录，返回 local_path 文件名。"""
    if not content or len(content) < _MIN_BYTES:
        return None
    safe_platform = (platform or "telegram").strip().lower() or "telegram"
    suffix = ext if str(ext or "").startswith(".") else (f".{ext}" if ext else "")
    if not suffix:
        suffix = ".mp4" if asset_type == "video" else ".jpg"
    file_name = f"{safe_platform}-asset-u{user_id}-{uuid4().hex}{suffix}"
    media_dir = Path(get_settings().storage_dir) / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    target = media_dir / file_name
    part = media_dir / f"{file_name}.part"
    try:
        with open(part, "wb") as fh:
            fh.write(content)
        part.replace(target)
        return file_name
    except Exception:
        part.unlink(missing_ok=True)
        raise


def _proxy_for_platform(platform: str) -> dict[str, str] | None:
    """Instagram/X CDN may only be reachable through the configured global proxy."""
    key = (platform or "").strip().lower()
    if key not in ("ins", "x"):
        return None
    try:
        from sqlalchemy import select

        from backend.app.core.database import SessionLocal

        db = SessionLocal()
        try:
            if key == "ins":
                from backend.app.models import InsSetting

                row = db.scalars(select(InsSetting).order_by(InsSetting.id.asc())).first()
            else:
                from backend.app.models import XSetting

                row = db.scalars(select(XSetting).order_by(XSetting.id.asc())).first()
            proxy = (row.proxy if row else "") or ""
            proxy = proxy.strip()
            return {"http": proxy, "https": proxy} if proxy else None
        finally:
            db.close()
    except Exception:
        return None

def _stream_download_once(
    url: str,
    *,
    user_id: int,
    asset_type: str,
    extra_headers: dict[str, str] | None,
    platform: str,
) -> str | None:
    import requests

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
    }
    host = (url.split("/")[2] if "//" in url else "").lower()
    if "mmbiz.qpic." in host:
        headers["Referer"] = "https://mp.weixin.qq.com/"
        headers["User-Agent"] = (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        )
    # 微博视频/图片 CDN 校验来源页，缺 Referer 会返回 403 HTML（视频下载必带）
    if any(host == suffix or host.endswith("." + suffix) for suffix in ("weibocdn.com", "weibo.com", "weibo.cn", "sinaimg.cn", "sinaimg.com")):
        headers.setdefault("Referer", "https://weibo.com/")
    if asset_type == "video":
        headers["Accept"] = "video/*,*/*;q=0.8"
    if extra_headers:
        headers.update(extra_headers)
    # (connect, read)：连接快速失败；读超时是"两次数据块之间"的间隔，非总时长
    timeout = (15, 30) if asset_type == "video" else (10, 30)
    # 单素材总时长上限：避免 CDN 持续慢速传输导致任务长时间"看起来卡住"
    deadline = 900 if asset_type == "video" else 120
    started = time.monotonic()
    with requests.get(
        url,
        timeout=timeout,
        headers=headers,
        proxies=_proxy_for_platform(platform),
        allow_redirects=True,
        stream=True,
    ) as resp:
        resp.raise_for_status()
        ext = _guess_extension(url, resp.headers.get("content-type", ""), asset_type)
        safe_platform = (platform or "xhs").strip().lower() or "xhs"
        file_name = f"{safe_platform}-asset-u{user_id}-{uuid4().hex}{ext}"
        media_dir = Path(get_settings().storage_dir) / "media"
        media_dir.mkdir(parents=True, exist_ok=True)
        target = media_dir / file_name
        part = media_dir / f"{file_name}.part"
        written = 0
        try:
            with open(part, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=_CHUNK_SIZE):
                    if not chunk:
                        continue
                    if time.monotonic() - started > deadline:
                        raise TimeoutError(f"asset download exceeded {deadline}s")
                    fh.write(chunk)
                    written += len(chunk)
            if written < _MIN_BYTES:
                part.unlink(missing_ok=True)
                return None
            part.replace(target)
            return file_name
        except Exception:
            part.unlink(missing_ok=True)
            raise


def _guess_extension(url: str, content_type: str, asset_type: str) -> str:
    ct = content_type.lower()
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
