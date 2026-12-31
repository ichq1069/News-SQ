from __future__ import annotations

import logging
import threading
import time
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
QRCODE_HINT = "已发送相册二维码，长按识别即可进入相册。"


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
        response = requests.get(url, timeout=6)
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
            timeout=12,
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
    # 客服消息卡片仅认证服务号可用，订阅号调用会返回 api unauthorized
    if (account.account_type or "") != "service":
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


def _post_miniapp_card(
    db: Session,
    account: WechatAccount,
    binding: WechatAlbumBinding,
    openid: str,
    media_id: str,
) -> bool:
    appid = mini_appid(db)
    if not appid:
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


def _send_miniapp_card_async(account_id: int, binding_id: int, openid: str) -> None:
    """后台线程：首次回复时上传封面缩略图并发送卡片，避免阻塞微信 5 秒被动回复窗口。"""

    def job() -> None:
        from backend.app.core.database import SessionLocal

        session = SessionLocal()
        try:
            account = session.get(WechatAccount, int(account_id or 0))
            binding = session.get(WechatAlbumBinding, int(binding_id or 0))
            if account is None or binding is None:
                return
            media_id = thumb_media_id(session, account, binding)
            if not media_id:
                return
            ok = _post_miniapp_card(session, account, binding, openid, media_id)
            logger.info(f"后台发送小程序卡片 binding={binding_id} ok={ok}")
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"后台发送小程序卡片失败 binding={binding_id}: {exc}")
        finally:
            session.close()

    threading.Thread(target=job, name=f"mini-card-{binding_id}", daemon=True).start()


def send_miniapp_card(
    db: Session,
    account: WechatAccount,
    binding: WechatAlbumBinding,
    openid: str,
    *,
    force: bool = False,
) -> bool:
    """公众号关键词/菜单触发后改发小程序卡片，失败返回 False 由调用方回落文本回复。

    首次回复（reply_thumb_media_id 为空）需要下载相册封面并上传为微信素材，耗时可能超过
    微信 5 秒被动回复窗口：此时改为后台发送卡片并立即返回 False，让调用方先回文字链接。
    """
    if not force and not binding.miniapp_reply:
        return False
    if not str(openid or "").strip():
        return False
    if (account.account_type or "") != "service":
        return False
    appid = mini_appid(db)
    if not appid:
        return False
    if not (binding.reply_thumb_media_id or "").strip():
        _send_miniapp_card_async(account.id, binding.id, openid)
        return False
    media_id = thumb_media_id(db, account, binding)
    if not media_id:
        return False
    return _post_miniapp_card(db, account, binding, openid, media_id)


# 临时素材有效期 3 天，本地缓存 2 天，避免每次回复都重新上传二维码图片
_QR_MEDIA_CACHE: dict[tuple[int, str], tuple[str, float]] = {}
_QR_MEDIA_TTL = 2 * 24 * 3600


def _qr_media_id(db: Session, account: WechatAccount, binding: WechatAlbumBinding) -> str:
    from backend.app.models import WechatQrcode

    qr = db.scalar(
        select(WechatQrcode)
        .where(
            WechatQrcode.binding_id == binding.id,
            WechatQrcode.enabled.is_(True),
        )
        .order_by(WechatQrcode.id.desc())
    )
    if qr is None or not qr.qr_url:
        return ""
    url = str(qr.qr_url)
    cache_key = (int(qr.id), str(qr.ticket or ""))
    now = time.time()
    cached = _QR_MEDIA_CACHE.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]
    try:
        response = requests.get(url, timeout=10)
    except requests.RequestException as exc:
        logger.warning(f"下载相册二维码失败 binding={binding.id}: {exc}")
        return ""
    if response.status_code != 200 or not response.content:
        return ""
    content_type = response.headers.get("Content-Type") or "image/jpeg"
    try:
        result = WechatClient(db, account).upload(
            "/cgi-bin/media/upload",
            filename="album-qrcode.jpg",
            content=response.content,
            content_type=content_type,
            params={"type": "image"},
            timeout=30,
        )
    except WechatError as exc:
        logger.warning(f"上传相册二维码素材失败 binding={binding.id}: {exc}")
        return ""
    media_id = str(result.get("media_id") or "")
    if media_id:
        _QR_MEDIA_CACHE[cache_key] = (media_id, now + _QR_MEDIA_TTL)
    return media_id


def send_qrcode_image(
    db: Session,
    account: WechatAccount,
    binding: WechatAlbumBinding,
    openid: str,
) -> bool:
    """仅二维码入口的相册：直接回复渠道二维码图片，失败由调用方回落文字提示。"""
    if not str(openid or "").strip():
        return False
    media_id = _qr_media_id(db, account, binding)
    if not media_id:
        return False
    body = {
        "touser": str(openid).strip(),
        "msgtype": "image",
        "image": {"media_id": media_id},
    }
    try:
        WechatClient(db, account).post("/cgi-bin/message/custom/send", body, timeout=30)
    except WechatError as exc:
        logger.warning(f"发送相册二维码失败 binding={binding.id}: {exc}")
        return False
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"发送相册二维码异常 binding={binding.id}: {exc}")
        return False
    return True
