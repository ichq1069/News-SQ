from __future__ import annotations

import hashlib
import re
import threading
import time
import xml.etree.ElementTree as ET
from typing import Any, Optional

from loguru import logger
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.models import User, WechatAccount, WechatKeyword, WechatMessage
from backend.app.services.unified import audience as audience_service
from backend.app.services.unified import links as identity
from backend.app.services.wechat.client import WechatClient
from backend.app.services.wechat.errors import WechatError


def _warm_wechat_imports() -> None:
    """进程启动即预热公众号子模块，避免首条消息回调因冷加载超出微信 5 秒被动回复窗口。"""
    try:
        from backend.app.services.wechat import mini as _mini  # noqa: F401
        from backend.app.services.wechat.bridge import handle_bridge_message as _hb  # noqa: F401
        from backend.app.services.wechat.album_menu import handle_album_message as _ha  # noqa: F401
    except Exception:  # noqa: BLE001
        pass


_warm_wechat_imports()


def verify_signature(token: str, signature: str, timestamp: str, nonce: str) -> bool:
    if not token:
        return False
    raw = "".join(sorted([str(token), str(timestamp), str(nonce)]))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest() == str(signature)


def parse_message_xml(body: bytes) -> dict[str, Any]:
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise WechatError(-1, "回调消息 XML 解析失败") from exc
    data = {child.tag: (child.text or "") for child in root}
    return data


def _first(data: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if value is not None:
            return str(value)
    return ""


def match_keyword(db: Session, account_id: int, content: str) -> Optional[WechatKeyword]:
    text = content.strip().lower()
    if not text:
        return None
    rules = db.scalars(
        select(WechatKeyword)
        .where(WechatKeyword.account_id == account_id, WechatKeyword.enabled.is_(True))
        .order_by(WechatKeyword.priority.desc(), WechatKeyword.id.desc())
    ).all()
    for rule in rules:
        keyword = (rule.keyword or "").strip().lower()
        if not keyword:
            continue
        if rule.match_type == "exact" and text == keyword:
            return rule
        if rule.match_type == "contains" and keyword in text:
            return rule
    return None


def record_inbound(db: Session, account: WechatAccount, data: dict[str, Any]) -> WechatMessage:
    msg_type = _first(data, "MsgType") or "text"
    msg_id = _first(data, "MsgId")
    content = _first(data, "Content", "EventKey", "MediaId")
    event = _first(data, "Event")
    openid = _first(data, "FromUserName")
    if msg_id:
        existing = db.scalar(
            select(WechatMessage).where(
                WechatMessage.account_id == account.id,
                WechatMessage.msg_id == msg_id,
                WechatMessage.direction == "in",
            )
        )
        if existing is not None:
            if openid and (event or "").lower() != "unsubscribe":
                from backend.app.services.wechat import notifications as notify_service

                notify_service.record_inbound_subscriber(db, account, openid)
            return existing
    message = WechatMessage(
        account_id=account.id,
        openid=openid,
        msg_id=msg_id,
        direction="in",
        msg_type=msg_type,
        content=content,
        event=event,
        status="received",
        raw_json=data,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    if openid and (event or "").lower() != "unsubscribe":
        from backend.app.services.wechat import notifications as notify_service

        notify_service.record_inbound_subscriber(db, account, openid)
    return message


GUIDE_PATH = "/wechat/guide"
SUBSCRIBE_QR_TIMEOUT_SECONDS = 2.5


def _cdata(value: str) -> str:
    return str(value or "").replace("]]>", "]]]]><![CDATA[>")


def build_text_reply(to_user: str, from_user: str, content: str) -> str:
    safe = _cdata(content)
    return (
        "<xml>"
        f"<ToUserName><![CDATA[{_cdata(to_user)}]]></ToUserName>"
        f"<FromUserName><![CDATA[{_cdata(from_user)}]]></FromUserName>"
        f"<CreateTime>{int(time.time())}</CreateTime>"
        "<MsgType><![CDATA[text]]></MsgType>"
        f"<Content><![CDATA[{safe}]]></Content>"
        "</xml>"
    )


def build_news_reply(
    to_user: str,
    from_user: str,
    *,
    title: str,
    description: str,
    pic_url: str = "",
    url: str = "",
) -> str:
    article = [
        f"<Title><![CDATA[{_cdata(title)}]]></Title>",
        f"<Description><![CDATA[{_cdata(description)}]]></Description>",
    ]
    if pic_url:
        article.append(f"<PicUrl><![CDATA[{_cdata(pic_url)}]]></PicUrl>")
    if url:
        article.append(f"<Url><![CDATA[{_cdata(url)}]]></Url>")
    return (
        "<xml>"
        f"<ToUserName><![CDATA[{_cdata(to_user)}]]></ToUserName>"
        f"<FromUserName><![CDATA[{_cdata(from_user)}]]></FromUserName>"
        f"<CreateTime>{int(time.time())}</CreateTime>"
        "<MsgType><![CDATA[news]]></MsgType>"
        "<ArticleCount>1</ArticleCount>"
        "<Articles><item>"
        + "".join(article)
        + "</item></Articles>"
        "</xml>"
    )


def build_image_reply(to_user: str, from_user: str, media_id: str) -> str:
    safe = (media_id or "").replace("]]>", "]]]]><![CDATA[>")
    return (
        "<xml>"
        f"<ToUserName><![CDATA[{to_user}]]></ToUserName>"
        f"<FromUserName><![CDATA[{from_user}]]></FromUserName>"
        f"<CreateTime>{int(time.time())}</CreateTime>"
        "<MsgType><![CDATA[image]]></MsgType>"
        f"<Image><MediaId><![CDATA[{safe}]]></MediaId></Image>"
        "</xml>"
    )


def _build_event_reply(account: WechatAccount, message: WechatMessage, data: dict[str, Any], content: str) -> str:
    if not content:
        return ""
    return build_text_reply(
        to_user=message.openid,
        from_user=_first(data, "ToUserName") or account.original_id,
        content=content,
    )


def _record_news_outbound(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
    code: str,
) -> None:
    try:
        outbound = WechatMessage(
            account_id=account.id,
            openid=message.openid,
            direction="out",
            msg_type="news",
            content=f"绑定二维码 {code}",
            status="sent",
            raw_json={"source_message_id": message.id, "bind_code": code},
        )
        db.add(outbound)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(
            f"绑定图文消息记录失败 account={account.id} message={message.id} "
            f"error={type(exc).__name__}"
        )


def _build_bind_news(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
    code: str,
    *,
    base: str,
) -> str:
    from backend.app.services.wechat.album_links import public_base
    from backend.app.services.wechat.bridge import bind_qr_url, service_account

    qr_url = ""
    service = service_account(db)
    if service is not None:
        try:
            qr_url = bind_qr_url(
                db,
                service,
                code,
                timeout=SUBSCRIBE_QR_TIMEOUT_SECONDS,
            )
        except Exception as exc:
            logger.warning(
                f"绑定二维码生成失败 account={account.id} message={message.id} "
                f"error={type(exc).__name__}"
            )
    title = f"绑定码 {code}"
    if qr_url:
        description = "长按识别二维码完成绑定，10 分钟内有效；也可在服务号内发送该绑定码"
        link = qr_url
    else:
        description = "二维码生成失败，点击查看绑定说明，或在服务号内发送该绑定码"
        root = (base or "").rstrip("/")
        if not root:
            try:
                root = public_base().rstrip("/")
            except Exception:
                root = ""
        link = f"{root}{GUIDE_PATH}" if root else ""
        logger.warning(
            f"绑定二维码降级为说明页 account={account.id} message={message.id}"
        )
    xml = build_news_reply(
        to_user=message.openid,
        from_user=_first(message.raw_json or {}, "ToUserName") or account.original_id,
        title=title,
        description=description,
        pic_url=qr_url,
        url=link,
    )
    _record_news_outbound(db, account, message, code)
    return xml


def _build_reply(
    db: Session,
    account: WechatAccount,
    message: WechatMessage,
    data: dict[str, Any],
    text: str,
    bind_code: str = "",
    *,
    base: str = "",
    image_url: str = "",
) -> str:
    to_user = message.openid
    from_user = _first(data, "ToUserName") or account.original_id
    if bind_code:
        if account.account_type == "service":
            from backend.app.services.wechat.image_reply import send_qrcode_message

            try:
                send_qrcode_message(account.id, message.openid, bind_code)
            except Exception as exc:
                logger.warning(
                    f"绑定二维码后台发送失败 account={account.id} message={message.id} "
                    f"error={type(exc).__name__}"
                )
            if not text:
                return ""
            return build_text_reply(to_user=to_user, from_user=from_user, content=text)
        return _build_bind_news(db, account, message, bind_code, base=base)
    image_url = (image_url or "").strip()
    if image_url:
        schedule_auto_image(account.id, message.openid or "", image_url, source_message_id=message.id)
    if not text:
        return ""
    return build_text_reply(to_user=to_user, from_user=from_user, content=text)


def schedule_auto_image(
    account_id: int,
    openid: str,
    image_url: str,
    *,
    source_message_id: Optional[int] = None,
) -> None:
    """关注/关键词图片走客服异步发送，不阻塞 5 秒被动回复。"""
    url = (image_url or "").strip()
    openid = (openid or "").strip()
    if not url or not openid or account_id <= 0:
        return

    def job() -> None:
        from backend.app.core.database import SessionLocal
        from backend.app.services.wechat.materials import upload_material_from_url

        db = SessionLocal()
        try:
            account = db.get(WechatAccount, account_id)
            if account is None:
                return
            user = db.get(User, account.user_id)
            if user is None:
                return
            material = upload_material_from_url(
                db,
                account,
                user,
                url=url,
                usage="reply",
                media_type="image",
            )
            if not material.media_id:
                return
            outbound = WechatMessage(
                account_id=account.id,
                openid=openid,
                direction="out",
                msg_type="image",
                content="自动回复图片",
                status="sending",
                raw_json={"source_message_id": source_message_id, "image_url": url},
            )
            db.add(outbound)
            db.commit()
            db.refresh(outbound)
            try:
                WechatClient(db, account).post(
                    "/cgi-bin/message/custom/send",
                    {
                        "touser": openid,
                        "msgtype": "image",
                        "image": {"media_id": material.media_id},
                    },
                    timeout=15,
                )
            except WechatError as exc:
                outbound.status = "failed"
                outbound.raw_json = {**(outbound.raw_json or {}), "error": exc.as_dict()}
                db.commit()
                logger.warning(
                    f"自动回复图片发送失败 account={account.id} openid={openid} error={exc.code}:{exc.message}"
                )
                return
            outbound.status = "sent"
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(
                f"自动回复图片任务失败 account={account_id} error={type(exc).__name__}: {exc}"
            )
        finally:
            db.close()

    threading.Thread(target=job, name=f"auto-image-{account_id}", daemon=True).start()


def handle_inbound(db: Session, account: WechatAccount, data: dict[str, Any], *, base: str = "") -> tuple[WechatMessage, Optional[WechatKeyword], str]:
    message = record_inbound(db, account, data)
    from backend.app.services.wechat.album_menu import handle_album_message
    from backend.app.services.wechat.bridge import handle_bridge_message
    from backend.app.services.wechat import mini as mini_service

    # 公众号普通消息默认不带 UnionID：码类消息（6 位登录码 / U 开头失败码）缺 UnionID 时回查 user/info 补全。
    # 部分号（如账号2）无客服消息权限，只能用被动 XML 回复，故这里同步回查并设 3s 上限，
    # 保证在微信 5 秒被动回复窗口内返回；重模块已在进程启动时预热，避免首条消息冷加载超时。
    if not data.get("UnionID"):
        _content = str(data.get("Content") or "").strip()
        _openid = str(data.get("FromUserName") or "")
        if _openid and (re.fullmatch(r"U[A-Za-z0-9]{6}", _content) or re.fullmatch(r"\d{6}", _content)):
            _unionid = mini_service.capture_unionid(db, account, _openid, timeout=3.0)
            if _unionid:
                data = {**data, "UnionID": _unionid}

    bridge_reply = handle_bridge_message(db, account, message, base=base)
    if bridge_reply:
        return message, None, _build_reply(
            db,
            account,
            message,
            data,
            bridge_reply.text,
            bridge_reply.bind_code,
            base=base,
        )
    ad_fail_reply = mini_service.handle_official_ad_fail_code(db, account, data)
    if ad_fail_reply is not None:
        card_sent, text = ad_fail_reply
        if card_sent:
            return message, None, ""
        if text:
            return message, None, _build_reply(db, account, message, data, text, base=base)
    # 用户端 APP 登录关键词须先于相册关键词，避免抢词
    if (message.msg_type or "").lower() == "text" and message.content:
        from backend.app.services.wechat import app_login as app_login_service

        oa_reply = app_login_service.handle_oa_keyword(
            db,
            content=message.content or "",
            unionid=str(data.get("UnionID") or ""),
            openid=message.openid or str(data.get("FromUserName") or ""),
        )
        if oa_reply:
            return message, None, _build_reply(db, account, message, data, oa_reply, base=base)
    album_reply = handle_album_message(db, account, data, base=base)
    if album_reply:
        return message, None, _build_event_reply(account, message, data, album_reply)
    if (message.msg_type or "").lower() == "event":
        event = (message.event or "").lower()
        if event in ("subscribe", "scan"):
            # 服务号扫码登录：scene=alogin:<public_id>，扫码即确认，不必回公众号打码
            from backend.app.services.wechat import app_login as app_login_service

            _login_qr_reply = app_login_service.handle_oa_qr_scan(
                db,
                account,
                event_key=message.content or "",
                unionid=str(data.get("UnionID") or ""),
                openid=message.openid or str(data.get("FromUserName") or ""),
            )
            if _login_qr_reply:
                return message, None, _build_reply(
                    db, account, message, data, _login_qr_reply, base=base
                )
            from backend.app.services.wechat.qrcodes import handle_scan_event

            _, qr_content = handle_scan_event(
                db,
                account,
                event=event,
                event_key=message.content,
                openid=message.openid,
                message_id=message.id,
            )
            content = (qr_content or "").strip()
            image_url = ""
            if event == "subscribe":
                if not content:
                    content = (account.subscribe_reply or "").strip()
                image_url = account.subscribe_image_url or ""
            if not content and not image_url:
                return message, None, ""
            return message, None, _build_reply(
                db,
                account,
                message,
                data,
                content,
                base=base,
                image_url=image_url,
            )
        return message, None, ""
    if message.msg_type != "text":
        return message, None, ""
    rule = match_keyword(db, account.id, message.content)
    if rule is None:
        return message, None, ""
    rule.hit_count = int(rule.hit_count or 0) + 1
    message.reply_keyword_id = rule.id
    db.commit()
    xml = _build_reply(
        db,
        account,
        message,
        data,
        rule.reply_content,
        base=base,
        image_url=rule.reply_image_url or "",
    )
    return message, rule, xml


def send_text_reply(
    db: Session,
    account: WechatAccount,
    *,
    openid: str,
    content: str,
    source_message_id: Optional[int] = None,
    timeout: float = 60,
) -> WechatMessage:
    if not openid.strip():
        raise WechatError(-1, "OpenID 不能为空")
    if not content.strip():
        raise WechatError(-1, "回复内容不能为空")
    outbound = WechatMessage(
        account_id=account.id,
        openid=openid.strip(),
        direction="out",
        msg_type="text",
        content=content.strip(),
        status="sending",
        raw_json={"source_message_id": source_message_id},
    )
    db.add(outbound)
    db.commit()
    db.refresh(outbound)
    try:
        WechatClient(db, account).post(
            "/cgi-bin/message/custom/send",
            {"touser": openid.strip(), "msgtype": "text", "text": {"content": content.strip()}},
            timeout=timeout,
        )
    except WechatError as exc:
        outbound.status = "failed"
        outbound.raw_json = {**(outbound.raw_json or {}), "error": exc.as_dict()}
        db.commit()
        raise
    outbound.status = "sent"
    db.commit()
    db.refresh(outbound)
    return outbound


def list_messages(
    db: Session,
    *,
    account_id: Optional[int] = None,
    account_ids: Optional[list[int]] = None,
    keyword: str = "",
    direction: str = "",
    msg_type: str = "",
    event: str = "",
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    statement = select(WechatMessage)
    if account_ids is not None:
        if not account_ids:
            return {"total": 0, "page": page, "page_size": page_size, "items": []}
        statement = statement.where(WechatMessage.account_id.in_(account_ids))
    if account_id:
        statement = statement.where(WechatMessage.account_id == account_id)
    if direction:
        statement = statement.where(WechatMessage.direction == direction)
    if msg_type:
        statement = statement.where(WechatMessage.msg_type.ilike(msg_type))
    if event:
        statement = statement.where(WechatMessage.event.ilike(event))
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(
            or_(
                WechatMessage.content.ilike(pattern),
                WechatMessage.openid.ilike(pattern),
                WechatMessage.event.ilike(pattern),
                WechatMessage.msg_type.ilike(pattern),
            )
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(WechatMessage.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    hashed_openids: dict[int, str] = {}
    for row in rows:
        if not row.openid:
            continue
        try:
            hashed_openids[row.id] = identity.openid_hash_for(identity.SOURCE_OFFICIAL, row.openid)
        except ValueError:
            continue
    uid_map: dict[tuple[int, str], str] = {}
    if hashed_openids:
        try:
            uid_map = audience_service.uids_for_official_openids(
                db,
                [(row.account_id, hashed_openids[row.id]) for row in rows if row.id in hashed_openids],
            )
        except Exception:  # 档案解析失败不影响消息列表
            logger.warning("消息列表解析统一 uid 失败", exc_info=True)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": row.id,
                "account_id": row.account_id,
                "openid": row.openid,
                "uid": uid_map.get((int(row.account_id or 0), hashed_openids.get(row.id, ""))),
                "msg_id": row.msg_id,
                "direction": row.direction,
                "msg_type": row.msg_type,
                "content": row.content,
                "event": row.event,
                "status": row.status,
                "reply_keyword_id": row.reply_keyword_id,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
    }
