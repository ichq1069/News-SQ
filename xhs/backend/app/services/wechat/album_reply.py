from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import WechatAccount, WechatAlbumBinding, WechatMiniPage
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError

logger = logging.getLogger(__name__)

CARD_HINT = "已发送小程序卡片，点击卡片进入相册解锁。"


def mini_appid(db: Session) -> str:
    from backend.app.services.wechat import mini as mini_service

    try:
        return mini_service.appid(db) or ""
    except Exception:  # noqa: BLE001
        logger.warning("读取小程序 AppID 失败，跳过小程序卡片回复")
        return ""


def _cover_bytes(binding: WechatAlbumBinding) -> tuple[bytes, str]:
    from backend.app.services.wechat import sources

    try:
        data = sources.list_stb_images(
            album_id=binding.album_id, page=1, page_size=1, media_type="image"
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"获取相册封面失败 binding={binding.id}: {exc}")
        return b"", ""
    items = data.get("items") or []
    if not items:
        return b"", ""
    url = str(items[0].get("thumb") or items[0].get("url") or "")
    if not url:
        return b"", ""
    try:
        response = requests.get(url, timeout=15)
    except requests.RequestException as exc:
        logger.warning(f"下载相册封面失败 binding={binding.id}: {exc}")
        return b"", ""
    if response.status_code != 200 or not response.content:
        return b"", ""
    content_type = response.headers.get("Content-Type") or "image/jpeg"
    return response.content, content_type


def _default_cover_bytes() -> tuple[bytes, str]:
    """相册没有可用图片时使用站点默认图，保证小程序卡片始终有缩略图。"""
    here = Path(__file__).resolve()
    candidates = [
        parent / "frontend" / "public" / "logo.jpg" for parent in here.parents
    ] + [parent / "frontend" / "dist" / "logo.jpg" for parent in here.parents]
    for candidate in candidates:
        try:
            content = candidate.read_bytes()
        except OSError:
            continue
        if content:
            logger.info("使用默认封面缩略图 %s", candidate)
            return content, "image/jpeg"
    return b"", ""


def thumb_media_id(db: Session, account: WechatAccount, binding: WechatAlbumBinding) -> str:
    if binding.reply_thumb_media_id:
        return binding.reply_thumb_media_id
    content, content_type = _cover_bytes(binding)
    if not content:
        content, content_type = _default_cover_bytes()
    if not content:
        return ""
    try:
        result = WechatClient(db, account).upload(
            "/cgi-bin/material/add_material",
            filename="album-cover.jpg",
            content=content,
            content_type=content_type,
            params={"type": "image"},
            timeout=40,
        )
    except WechatError as exc:
        logger.warning(f"上传小程序卡片缩略图失败 binding={binding.id}: {exc}")
        return ""
    media_id = str(result.get("media_id") or "")
    if media_id:
        binding.reply_thumb_media_id = media_id
        db.commit()
    return media_id


def mini_page_path(page_key: str) -> str:
    key = (page_key or "home").strip() or "home"
    if key == "home":
        return "pages/index/index"
    return f"pages/diy/diy?pageKey={quote(key)}"


def page_card_title(db: Session, page_key: str) -> str:
    from backend.app.services.wechat import mini as mini_service

    key = (page_key or "home").strip() or "home"
    try:
        mini_account = mini_service.runtime_account(db)
        if mini_account is not None:
            row = db.scalar(
                select(WechatMiniPage).where(
                    WechatMiniPage.account_id == mini_account.id,
                    WechatMiniPage.page_key == key,
                )
            )
            if row is not None and row.title:
                return row.title
    except Exception:  # noqa: BLE001
        logger.warning("读取小程序页面标题失败 page_key=%s", key)
    return "小程序页面" if key != "home" else "小程序首页"


def send_page_card(
    db: Session,
    account: WechatAccount,
    openid: str,
    page_key: str,
    *,
    media_id: str = "",
) -> tuple[bool, str]:
    """发送打开指定小程序页面的卡片，返回 (是否成功, 缩略图 media_id)。"""
    if not str(openid or "").strip():
        return False, media_id
    appid = mini_appid(db)
    if not appid:
        return False, media_id
    if not media_id:
        content, content_type = _default_cover_bytes()
        if not content:
            return False, media_id
        try:
            result = WechatClient(db, account).upload(
                "/cgi-bin/material/add_material",
                filename="mini-page-cover.jpg",
                content=content,
                content_type=content_type,
                params={"type": "image"},
                timeout=40,
            )
        except WechatError as exc:
            logger.warning("上传小程序页面卡片缩略图失败: %s", exc)
            return False, media_id
        media_id = str(result.get("media_id") or "")
        if not media_id:
            return False, media_id
    body = {
        "touser": str(openid).strip(),
        "msgtype": "miniprogrampage",
        "miniprogrampage": {
            "title": page_card_title(db, page_key)[:40],
            "appid": appid,
            "pagepath": mini_page_path(page_key),
            "thumb_media_id": media_id,
        },
    }
    try:
        WechatClient(db, account).post("/cgi-bin/message/custom/send", body, timeout=30)
    except WechatError as exc:
        logger.warning("发送小程序页面卡片失败: %s", exc)
        return False, media_id
    except Exception as exc:  # noqa: BLE001
        logger.warning("发送小程序页面卡片异常: %s", exc)
        return False, media_id
    return True, media_id


def send_miniapp_card(
    db: Session,
    account: WechatAccount,
    binding: WechatAlbumBinding,
    openid: str,
    *,
    force: bool = False,
) -> bool:
    """公众号关键词/菜单触发后改发小程序卡片，失败返回 False 由调用方回落文本回复。"""
    if not force and not binding.miniapp_reply:
        return False
    if not str(openid or "").strip():
        return False
    appid = mini_appid(db)
    if not appid:
        return False
    media_id = thumb_media_id(db, account, binding)
    if not media_id:
        return False
    name = quote(binding.album_name or "相册")
    page = f"pages/unlock/unlock?bindingId={binding.id}&name={name}"
    body = {
        "touser": str(openid).strip(),
        "msgtype": "miniprogrampage",
        "miniprogrampage": {
            "title": (binding.album_name or "查看相册")[:40],
            "appid": appid,
            "pagepath": page,
            "thumb_media_id": media_id,
        },
    }
    try:
        WechatClient(db, account).post("/cgi-bin/message/custom/send", body, timeout=30)
    except WechatError as exc:
        logger.warning(f"发送小程序卡片失败 binding={binding.id}: {exc}")
        return False
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"发送小程序卡片异常 binding={binding.id}: {exc}")
        return False
    return True
