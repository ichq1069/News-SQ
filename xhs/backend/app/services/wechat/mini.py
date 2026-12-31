from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Optional
from urllib.parse import quote, urlparse
from uuid import uuid4

import httpx
from loguru import logger
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.security import decrypt_text
from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import (
    Note,
    UnifiedUser,
    User,
    UnifiedUserAction,
    UnifiedUserLink,
    NoteAsset,
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniAdFailCode,
    WechatMiniFeedback,
    WechatMiniNonce,
    WechatMiniPointAccount,
    WechatMiniPointLog,
    WechatMiniUnlock,
    WechatMiniUpload,
    WechatMiniUser,
    WechatMiniUserGroup,
    WechatMiniUserGroupMember,
    WechatQrcode,
    WechatQrcodeEvent,
    WechatSubscribeConsent,
    WechatSubscriber,
    WechatUnionidBinding,
)
from backend.app.core.signed_url import sign_media_url, sign_remote_image_url
from backend.app.services.unified import links as identity
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import album_scenes
from backend.app.services.wechat import album_clients
from backend.app.services.wechat import album_share
from backend.app.services.wechat import mini_client
from backend.app.services.wechat import qrcodes as qrcode_service
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.errors import WechatError

MINI_SUB = "mini"
MINI_BIND_SCENE = "minibind"
_BIND_QR_CACHE: dict[int, tuple[float, str]] = {}
NONCE_TTL_SECONDS = 600
_URL_LINK_CACHE: dict[str, tuple[str, float]] = {}
_URL_LINK_FAIL_UNTIL: dict[int, float] = {}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name) or default)
    except ValueError:
        return default


def _candidate_account(db: Optional[Session], app_id: str = "") -> Optional[WechatAccount]:
    if db is None:
        return None
    statement = select(WechatAccount).where(WechatAccount.account_type == "mini")
    app_id = (app_id or "").strip()
    if app_id:
        statement = statement.where(WechatAccount.app_id == app_id)
    return db.scalar(statement.order_by(WechatAccount.id))


def resolve_account(db: Session, app_id: str = "") -> Optional[WechatAccount]:
    account = _candidate_account(db, app_id)
    if account is None or not account.enabled:
        return None
    return account


def runtime_account(db: Session, app_id: str = "") -> Optional[WechatAccount]:
    account = _candidate_account(db, app_id)
    if account is not None and not account.enabled:
        raise WechatError(-1, "小程序账号已停用")
    return account


def _db_credentials(db: Optional[Session], app_id: str = "") -> tuple[str, str, Optional[WechatAccount]]:
    account = _candidate_account(db, app_id)
    if account is None:
        return "", "", None
    if not account.enabled:
        raise WechatError(-1, "小程序账号已停用")
    try:
        secret_value = decrypt_text(account.app_secret_enc)
    except Exception as exc:
        raise WechatError(-1, "小程序 AppSecret 解密失败，请重新保存账号") from exc
    return account.app_id, secret_value, account


def appid(db: Optional[Session] = None, app_id: str = "") -> str:
    account = _candidate_account(db, app_id)
    if account is not None:
        return account.app_id
    return (os.getenv("WECHAT_MINI_APPID") or "").strip()


def secret(db: Optional[Session] = None, app_id: str = "") -> str:
    _, db_secret, _ = _db_credentials(db, app_id)
    return db_secret or (os.getenv("WECHAT_MINI_SECRET") or "").strip()


def ad_unit_id() -> str:
    return (os.getenv("WECHAT_MINI_AD_UNIT_ID") or "").strip()


def ad_units(db: Session, kind: str = "rewarded") -> list[dict[str, Any]]:
    from backend.app.services.wechat import mini_ads

    return mini_ads.ad_units(db, kind)


def primary_ad_unit(db: Session) -> str:
    units = ad_units(db, "rewarded")
    if units:
        return str(units[0].get("ad_unit_id") or "")
    return ad_unit_id()


def enabled(db: Optional[Session] = None, app_id: str = "") -> bool:
    if db is not None:
        account = _candidate_account(db, app_id)
        if account is not None:
            return bool(account.enabled)
    flag = (os.getenv("WECHAT_MINI_ENABLED") or "").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    return bool(
        (os.getenv("WECHAT_MINI_APPID") or "").strip()
        and (os.getenv("WECHAT_MINI_SECRET") or "").strip()
    )


def _config(db: Optional[Session] = None, app_id: str = "") -> tuple[str, str]:
    account = _candidate_account(db, app_id)
    if account is not None:
        if not account.enabled:
            raise WechatError(-1, "小程序账号已停用")
        try:
            secret_value = decrypt_text(account.app_secret_enc)
        except Exception as exc:
            raise WechatError(-1, "小程序 AppSecret 解密失败，请重新保存账号") from exc
        if not account.app_id or not secret_value:
            raise WechatError(-1, "小程序账号未配置 AppID/AppSecret")
        return account.app_id, secret_value
    if not enabled(db, app_id):
        raise WechatError(-1, "小程序未启用或未配置 AppID/AppSecret")
    return appid(db, app_id), secret(db, app_id)


def _session_ttl() -> int:
    return max(300, _env_int("WECHAT_MINI_SESSION_TTL", 7200))


def _daily_limit() -> int:
    return max(1, _env_int("WECHAT_MINI_DAILY_LIMIT", 10))


def _hourly_nonce_limit() -> int:
    return max(1, _env_int("WECHAT_MINI_NONCE_HOURLY", 20))


def _require_ad_click() -> bool:
    flag = (os.getenv("WECHAT_MINI_REQUIRE_CLICK") or "1").strip().lower()
    return flag not in ("0", "false", "no", "off")


def _account_whitelist() -> set[int]:
    raw = (os.getenv("WECHAT_MINI_ACCOUNT_IDS") or "").strip()
    result: set[int] = set()
    for item in raw.split(","):
        item = item.strip()
        if item.isdigit():
            result.add(int(item))
    return result


def code2session(db: Optional[Session], code: str, app_id: str = "") -> dict[str, str]:
    app_id, app_secret = _config(db, app_id)
    try:
        response = httpx.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={
                "appid": app_id,
                "secret": app_secret,
                "js_code": code,
                "grant_type": "authorization_code",
            },
            timeout=httpx.Timeout(9.0, connect=4.0),
        )
        payload = response.json()
    except Exception as exc:
        raise WechatError(-1, f"小程序登录失败: {exc}", retryable=True) from exc
    if payload.get("errcode"):
        raise WechatError(int(payload.get("errcode")), str(payload.get("errmsg") or "小程序登录失败"))
    openid = str(payload.get("openid") or "")
    if not openid:
        raise WechatError(-1, "微信未返回小程序 openid")
    return {
        "openid": openid,
        "unionid": str(payload.get("unionid") or ""),
        "session_key": str(payload.get("session_key") or ""),
    }


def unionid_account_ids(db: Session, unionid_hash: str) -> list[int]:
    if not unionid_hash:
        return []
    rows = db.scalars(
        select(WechatUnionidBinding).where(WechatUnionidBinding.unionid_hash == unionid_hash)
    ).all()
    return sorted({row.account_id for row in rows})


def record_unionid(db: Session, account_id: int, unionid: str, openid: str) -> None:
    if not unionid:
        return
    unionid_hash = link_service.hmac_hex(unionid, "unionid")
    openid_hash = link_service.hmac_hex(openid, "openid") if openid else ""
    row = db.scalar(
        select(WechatUnionidBinding).where(
            WechatUnionidBinding.unionid_hash == unionid_hash,
            WechatUnionidBinding.account_id == account_id,
        )
    )
    if row is None:
        db.add(
            WechatUnionidBinding(
                unionid_hash=unionid_hash,
                account_id=account_id,
                openid_hash=openid_hash,
            )
        )
    elif openid_hash:
        row.openid_hash = openid_hash
    db.execute(
        update(WechatMiniUser)
        .where(WechatMiniUser.unionid_hash == unionid_hash)
        .values(account_id=account_id)
    )
    db.commit()


def capture_unionid(
    db: Session,
    account: WechatAccount,
    openid: str,
    timeout: float = 10.0,
    *,
    record: bool = True,
) -> str:
    """公众号侧拿到 openid 后尽力补 unionid，失败不影响主流程。"""
    if not openid:
        return ""
    try:
        from backend.app.services.wechat.token import get_access_token

        token = get_access_token(db, account)
        response = httpx.get(
            "https://api.weixin.qq.com/cgi-bin/user/info",
            params={"access_token": token, "openid": openid, "lang": "zh_CN"},
            timeout=timeout,
        )
        payload = response.json()
        unionid = str(payload.get("unionid") or "")
        if unionid and record:
            record_unionid(db, account.id, unionid, openid)
        return unionid
    except Exception:
        db.rollback()
        return ""


def _official_bind_qr(db: Session, account: WechatAccount) -> str:
    now = time.time()
    cached = _BIND_QR_CACHE.get(account.id)
    if cached is not None and cached[0] > now:
        return cached[1]
    try:
        from backend.app.services.wechat.client import WechatClient

        payload = WechatClient(db, account).post(
            "/cgi-bin/qrcode/create",
            {
                "action_name": "QR_LIMIT_STR_SCENE",
                "action_info": {"scene": {"scene_str": MINI_BIND_SCENE}},
            },
            timeout=8.0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"公众号绑定二维码生成失败 account={account.id} error={exc}")
        return ""
    ticket = str(payload.get("ticket") or "")
    if not ticket:
        return ""
    url = f"https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket={quote(ticket, safe='')}"
    _BIND_QR_CACHE[account.id] = (now + 12 * 3600, url)
    return url


def official_bind_info(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    from backend.app.services.wechat import bridge

    uid = int(session.get("uid") or 0)
    user = db.get(WechatMiniUser, uid) if uid else None
    unionid_hash = (user.unionid_hash if user else "") or str(session.get("uh") or "")
    account_ids = unionid_account_ids(db, unionid_hash)
    accounts: list[dict[str, Any]] = []
    if account_ids:
        accounts = [
            {"id": row.id, "name": row.name}
            for row in db.scalars(
                select(WechatAccount).where(WechatAccount.id.in_(account_ids))
            ).all()
        ]
    service = bridge.service_account(db)
    subscription = db.scalar(
        select(WechatAccount)
        .where(
            WechatAccount.account_type == "subscription",
            WechatAccount.enabled.is_(True),
        )
        .order_by(WechatAccount.id)
    )
    qrs: list[dict[str, Any]] = []
    from backend.app.services.wechat import mini_growth

    follows = mini_growth.official_follows(db, user) if user is not None else []
    subscribed_ids = {
        int(item.get("id") or 0)
        for item in follows
        if item.get("subscribed")
    }
    for account, account_type in ((service, "service"), (subscription, "subscription")):
        if account is None or int(account.id) in subscribed_ids or int(account.id) in account_ids:
            continue
        url = _official_bind_qr(db, account)
        static = False
        if not url:
            url = (account.follow_qr_url or "").strip()
            static = bool(url)
        if not url:
            continue
        direct = account_type == "service"
        if static and not direct:
            tip = "长按识别关注后发送「绑定」获取绑定码"
        elif direct and accounts:
            tip = "长按识别关注后自动恢复关联"
        elif direct:
            tip = "长按识别关注后自动关联"
        else:
            tip = "长按识别关注，按公众号提示回复绑定码完成关联"
        qrs.append(
            {
                "id": account.id,
                "name": account.name,
                "type": account_type,
                "qr_url": url,
                "direct": direct,
                "static": static,
                "tip": tip,
            }
        )
    primary = qrs[0] if qrs else None
    return {
        "bound": bool(accounts),
        "accounts": accounts,
        "follows": follows,
        "service": {"id": service.id, "name": service.name} if service is not None else None,
        "qr_url": primary["qr_url"] if primary else "",
        "qrs": qrs,
    }


def _issue_session(payload: dict[str, Any]) -> str:
    now = shanghai_now()
    body = dict(payload)
    body["sub"] = MINI_SUB
    body["exp"] = int((now.replace(tzinfo=SHANGHAI_TZ) + timedelta(seconds=_session_ttl())).timestamp())
    return link_service.sign_state(body)


def read_session(token: str) -> Optional[dict[str, Any]]:
    payload = link_service.parse_state(token)
    if not payload or payload.get("sub") != MINI_SUB:
        return None
    return payload


def _session_subject(session: dict[str, Any]) -> str:
    return str(session.get("sh") or "")


def login(
    db: Session,
    code: str,
    *,
    ip: str = "",
    user_agent: str = "",
    app_id: str = "",
    scene: str = "",
    launch_scene: str = "",
) -> dict[str, Any]:
    info = code2session(db, code, app_id)
    now = shanghai_now()
    mini_openid_hash = link_service.hmac_hex(info["openid"], "mini_openid")
    unionid_hash = link_service.hmac_hex(info["unionid"], "unionid") if info["unionid"] else ""
    account_ids = unionid_account_ids(db, unionid_hash)
    subject = unionid_hash or mini_openid_hash

    user = db.scalar(
        select(WechatMiniUser).where(WechatMiniUser.mini_openid_hash == mini_openid_hash)
    )
    if user is None and unionid_hash:
        # 公众号/历史建号仅有 unionid 时，小程序首次登录并入同一行
        user = db.scalar(select(WechatMiniUser).where(WechatMiniUser.unionid_hash == unionid_hash))
        if user is not None:
            user.mini_openid_hash = mini_openid_hash
    if user is None:
        from backend.app.services.wechat.mini_uid import generate_mini_uid

        user = WechatMiniUser(
            uid=generate_mini_uid(db, has_unionid=bool(unionid_hash)),
            mini_openid_hash=mini_openid_hash,
            unionid_hash=unionid_hash,
            account_id=account_ids[0] if account_ids else None,
            login_count=1,
            last_ip_hash=link_service.hmac_hex(ip, "ip") if ip else "",
            last_ua_hash=link_service.hmac_hex(user_agent, "ua") if user_agent else "",
            last_login_at=now,
        )
        db.add(user)
    else:
        user.login_count = (user.login_count or 0) + 1
        if user.last_login_at:
            user.prev_login_at = user.last_login_at
        user.last_login_at = now
        if unionid_hash:
            user.unionid_hash = unionid_hash
        if account_ids:
            user.account_id = account_ids[0]
        if ip:
            user.last_ip_hash = link_service.hmac_hex(ip, "ip")
        if user_agent:
            user.last_ua_hash = link_service.hmac_hex(user_agent, "ua")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        user = db.scalar(
            select(WechatMiniUser).where(WechatMiniUser.mini_openid_hash == mini_openid_hash)
        )
        if user is None:
            raise
    db.refresh(user)

    try:
        from backend.app.services.wechat import mini_growth

        mini_account = _candidate_account(db, app_id)
        if mini_account is not None:
            bound = mini_growth.apply_entry_group(
                db,
                int(mini_account.id),
                int(user.id),
                scene=scene,
                launch_scene=launch_scene,
            )
            if not bound:
                mini_growth.ensure_default_member(db, int(mini_account.id), int(user.id))
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning(f"默认用户组加入失败 user={user.id}: {exc}")

    from backend.app.services.wechat import notifications as notify_service

    try:
        notify_service.ensure_subscriber(
            db,
            channel="mini",
            account_id=0,
            openid=info["openid"],
            unionid_hash=unionid_hash,
            source="mini_login",
        )
    except Exception:
        db.rollback()

    try:
        from backend.app.services.unified import links as unified_links

        # ensure_subscriber 已覆盖常见路径；这里兜底订阅者写入失败时仍能给登录用户建档。
        unified_links.ensure_identity(
            db,
            source=unified_links.SOURCE_MINI,
            account_id=0,
            openid_hash=mini_openid_hash,
            unionid_hash=unionid_hash,
            last_seen_at=now,
            meta={"account_id": 0, "openid_masked": unified_links.mask_identity(mini_openid_hash)},
        )
    except Exception as exc:
        # 统一观众建档失败不能影响小程序登录；用户记录此前已提交。
        logger.warning(f"unified identity hook failed for mini login: {exc}")
        db.rollback()

    try:
        from backend.app.services.wechat import mini_ops as mini_ops_service

        mini_ops_service.evaluate_login(db, user)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning(f"分群自动奖励判定失败 user={user.id}: {exc}")
    try:
        from backend.app.services.wechat import mini_segments as mini_segments_service

        mini_segments_service.apply_login_campaigns(db, user)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning(f"分群补发判定失败 user={user.id}: {exc}")

    session = {
        "uid": user.id,
        "moh": mini_openid_hash,
        "uh": unionid_hash,
        "sh": subject,
    }
    notification_templates = notify_service.mini_notification_templates(db)
    return {
        "token": _issue_session(session),
        "expires_in": _session_ttl(),
        "unionid_bound": bool(account_ids),
        "account_ids": account_ids,
        "ad_unit_id": primary_ad_unit(db),
        "ad_units": ad_units(db, "rewarded"),
        "subscribe_template_ids": notify_service.mini_template_ids(db),
        "notification_templates": notification_templates,
        "review_template_id": notification_templates.get("review") or "",
        "subscribe_consents": notify_service.mini_consents_for_session(db, session),
        "profile": _profile_payload(db, user),
        "is_reviewer": bool(user and user.is_reviewer),
        "albums": list_albums(db, session),
    }


def _group_allowed(db: Session, binding: WechatAlbumBinding, session: dict[str, Any]) -> bool:
    required = set(binding.group_ids or [])
    if not required:
        return True
    user_id = int(session.get("uid") or 0)
    if not user_id:
        return False
    from backend.app.services.wechat import mini_growth

    current = mini_growth.active_group(db, user_id)
    if current is None:
        return False
    return int(current[0].id) in required


def _require_group(db: Session, binding: WechatAlbumBinding, session: dict[str, Any]) -> None:
    if not _group_allowed(db, binding, session):
        raise WechatError(-1, "该相册仅限指定用户组访问")


def _in_groups(db: Session, binding: WechatAlbumBinding, session: dict[str, Any], group_ids: Any) -> bool:
    required = {int(value) for value in (group_ids or []) if int(value) > 0}
    if not required:
        return False
    user_id = int(session.get("uid") or 0)
    if not user_id:
        return False
    from backend.app.services.wechat import mini_growth

    current = mini_growth.active_group(db, user_id)
    if current is None:
        return False
    return int(current[0].id) in required


def _ad_exempt(db: Session, binding: WechatAlbumBinding, session: dict[str, Any]) -> bool:
    return _in_groups(db, binding, session, binding.ad_exempt_group_ids)


def _activity_ad_free(db: Session, binding: WechatAlbumBinding, now=None) -> Optional[Any]:
    """限时活动免广告：命中进行中的活动时返回活动行，否则 None。"""
    from backend.app.services.wechat import mini_activities

    try:
        return mini_activities.active_for_binding(db, binding, now=now)
    except Exception as exc:  # noqa: BLE001 - 活动查询异常不影响正常解锁
        logger.warning(f"mini activity lookup failed binding={binding.id}: {exc}")
        return None


def _direct_access(db: Session, binding: WechatAlbumBinding, session: dict[str, Any]) -> bool:
    """免广告直通：指定用户组、限时活动免广告，或后台关闭广告（含仅开验证码/全部关闭）。"""
    if _ad_exempt(db, binding, session) or not bool(binding.ad_enabled):
        return True
    return _activity_ad_free(db, binding) is not None


def _visible_bindings(db: Session, session: dict[str, Any], *, client: str = "mini") -> list[WechatAlbumBinding]:
    statement = (
        select(WechatAlbumBinding)
        .join(WechatAccount, WechatAccount.id == WechatAlbumBinding.account_id)
        .where(
            WechatAlbumBinding.enabled.is_(True),
            WechatAccount.enabled.is_(True),
            or_(
                WechatAlbumBinding.access_mode.is_(None),
                WechatAlbumBinding.access_mode != "qr_only",
            ),
        )
    )
    if client == "app":
        rows = list(
            db.scalars(
                statement.order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
            ).all()
        )
        return [
            row
            for row in rows
            if _group_allowed(db, row, session)
            and album_clients.client_allowed(row.clients or "", "app")
        ]
    shared = WechatAlbumBinding.account_scope == "all"
    account_ids = unionid_account_ids(db, str(session.get("uh") or ""))
    if account_ids:
        statement = statement.where(
            or_(WechatAlbumBinding.account_id.in_(account_ids), shared)
        )
    else:
        whitelist = _account_whitelist()
        if whitelist:
            statement = statement.where(
                or_(WechatAlbumBinding.account_id.in_(whitelist), shared)
            )
    rows = list(
        db.scalars(
            statement.order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
        ).all()
    )
    return [
        row
        for row in rows
        if _group_allowed(db, row, session)
        and album_clients.client_allowed(row.clients or "", client or "mini")
    ]


def list_albums(db: Session, session: dict[str, Any], *, client: str = "mini") -> list[dict[str, Any]]:
    subject = _session_subject(session)
    day = link_service.day_key()
    bindings = _visible_bindings(db, session, client=client)
    if not bindings:
        return []
    account_ids = {binding.account_id for binding in bindings}
    accounts = {
        account.id: account
        for account in db.scalars(
            select(WechatAccount).where(WechatAccount.id.in_(account_ids))
        ).all()
    }
    unlocks = {
        unlock.binding_id: unlock
        for unlock in db.scalars(
            select(WechatMiniUnlock).where(
                WechatMiniUnlock.subject_hash == subject,
                WechatMiniUnlock.day_key == day,
            )
        ).all()
    }
    has_channel = bool(primary_ad_unit(db))
    share_map = album_share.share_enabled_map(db, [binding.album_id for binding in bindings])
    from backend.app.services.wechat import mini_activities

    order: list[str] = []
    ranked: dict[str, tuple[tuple[bool, bool, bool], dict[str, Any]]] = {}
    for binding in bindings:
        activity_row = _activity_ad_free(db, binding)
        activity_payload = mini_activities.public_payload(activity_row) if activity_row is not None else None
        direct = _direct_access(db, binding, session)
        item = {
            "id": binding.id,
            "account_id": binding.account_id,
            "account_name": accounts[binding.account_id].name if binding.account_id in accounts else "",
            "album_id": binding.album_id,
            "album_name": binding.album_name,
            "keyword": binding.keyword,
            "date_mode": binding.date_mode,
            "unlock_open_mode": binding.unlock_open_mode or "miniapp",
            "ad_enabled": bool(binding.ad_enabled),
            "code_enabled": bool(binding.code_enabled),
            "direct": direct,
            "activity": activity_payload,
            "searchable": bool(binding.searchable),
            "search_visible": bool(binding.search_visible),
            "account_scope": binding.account_scope or "single",
            "share_enabled": share_map.get(binding.album_id, True),
            "entry_scenes": binding.entry_scenes or "",
            "clients": binding.clients or "",
            "app_only": bool(binding.app_only),
            "app_notice": "请用 App 打开" if binding.app_only else "",
            "unlocked": binding.id in unlocks,
            "unlock_label": (
                "请用 App 打开"
                if binding.app_only
                else (
                    "今日已解锁"
                    if binding.id in unlocks
                    else (
                        (activity_payload.get("banner_text") or "活动免广告")
                        if activity_payload
                        else ("直接进入" if direct else ("观看广告解锁" if has_channel else "暂未配置解锁渠道"))
                    )
                )
            ),
        }
        key = binding.album_id or f"binding:{binding.id}"
        score = (bool(item["unlocked"]), not (binding.entry_scenes or ""), binding.account_scope == "all")
        if key not in ranked:
            order.append(key)
            ranked[key] = (score, item)
        elif score > ranked[key][0]:
            ranked[key] = (score, item)
    return [ranked[key][1] for key in order]


_APP_SCENE_RE = re.compile(r"^a(\d{1,10})\.(\d{8})$")


def app_scene_binding_id(scene: str) -> int:
    """App 专属小程序码 scene：a{bindingId}.{YYYYMMDD}；匹配时返回 bindingId，否则 0。"""
    match = _APP_SCENE_RE.match((scene or "").strip())
    return int(match.group(1)) if match else 0


def _binding_id_from_scene(scene: str) -> int:
    """从扫码 scene 解析 bindingId：{id}.{YYYYMMDD}[.{token}] / {id}.{nonce} / a{id}.{YYYYMMDD}；渠道/纯日期返回 0。"""
    value = (scene or "").strip()
    if not value:
        return 0
    match = re.match(r"^(\d{1,10})\.(\d{8})$", value)
    if match:
        return int(match.group(1))
    match = re.match(r"^(\d{1,10})\.(\d{8})\.[A-Za-z0-9]{1,12}$", value)
    if match:
        return int(match.group(1))
    match = re.match(r"^(\d{1,10})\.([A-Za-z0-9_-]{16,})$", value)
    if match:
        return int(match.group(1))
    return app_scene_binding_id(value)


def _default_public_binding_id(db: Session) -> int:
    """默认公共分享绑定；兼容旧包 bindingId=0 时的回落。"""
    from backend.app.services.stb_intermediate import PUBLIC_ALBUM_NAME

    public = db.scalar(
        select(WechatAlbumBinding)
        .where(
            WechatAlbumBinding.enabled.is_(True),
            WechatAlbumBinding.album_name == PUBLIC_ALBUM_NAME,
            WechatAlbumBinding.account_scope == "all",
        )
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    )
    if public is not None:
        return int(public.id)
    public = db.scalar(
        select(WechatAlbumBinding)
        .where(
            WechatAlbumBinding.enabled.is_(True),
            WechatAlbumBinding.album_name == PUBLIC_ALBUM_NAME,
        )
        .order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
    )
    return int(public.id) if public is not None else 0


def _resolve_binding_id(db: Session, binding_id: int, scene: str = "") -> int:
    """旧包 bindingId=0 时用 scene 回填；渠道/纯日期 scene 回落公共分享。"""
    try:
        bid = int(binding_id or 0)
    except (TypeError, ValueError):
        bid = 0
    if bid > 0:
        return bid
    from_scene = _binding_id_from_scene(scene)
    if from_scene > 0:
        return from_scene
    return _default_public_binding_id(db)


SHARE_ENTRY_SCENES = frozenset(
    {"1005", "1006", "1007", "1008", "1022", "1023", "1036", "1037", "1044"}
)


def _binding(db: Session, binding_id: int, *, scene: str = "", allow_app_only: bool = False, client: str = "") -> WechatAlbumBinding:
    if int(binding_id or 0) <= 0:
        binding_id = _resolve_binding_id(db, 0, scene)
    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None or not binding.enabled:
        raise WechatError(-1, "相册绑定不存在或已停用")
    if (
        binding.app_only
        and not allow_app_only
        and app_scene_binding_id(scene) != binding.id
    ):
        raise WechatError(-1, "该相册仅限 App 查看，请打开 App")
    if client and not album_clients.client_allowed(binding.clients or "", client):
        raise WechatError(-1, "该相册未对当前入口开放，请更换入口重试")
    account = db.get(WechatAccount, binding.account_id)
    if account is None or not account.enabled:
        raise WechatError(-1, "公众号账号已停用")
    if str(scene or "").strip() in SHARE_ENTRY_SCENES and not album_share.is_share_enabled(
        db, binding.album_id
    ):
        raise WechatError(-1, "该相册已关闭分享，请从公众号、小程序内正常进入或扫码查看")
    return binding


def _check_entry_scene(binding: WechatAlbumBinding, scene: str) -> None:
    if app_scene_binding_id(scene) == binding.id:
        # App 内生成的小程序码不受公众号/链接入口限制
        return
    if not album_scenes.scene_allowed(binding.entry_scenes or "", scene):
        raise WechatError(-1, "该相册仅支持指定入口进入，请回到公众号或对应二维码重新打开")


def _qr_matches_binding(db: Session, row: WechatQrcode, binding: WechatAlbumBinding) -> bool:
    """渠道码是否适用于当前绑定：同账号，或不同账号但指向同一个公共相册。"""
    if row.account_id == binding.account_id:
        return True
    if not row.binding_id:
        return False
    qr_binding = db.get(WechatAlbumBinding, int(row.binding_id))
    if qr_binding is None:
        return False
    return bool(
        str(qr_binding.album_id or "").strip()
        and str(qr_binding.album_id or "").strip() == str(binding.album_id or "").strip()
    )


def _resolve_qr_source(
    db: Session,
    binding: WechatAlbumBinding,
    *,
    link_token: str = "",
    qrcode_id: int = 0,
    scene: str = "",
    subject_hash: str = "",
) -> tuple[Optional[Any], int, str]:
    """解析本次访问的扫码来源，返回 (链接记录, 渠道码 id, 渠道标识)。

    链接 token 由服务端签发，优先作为扫码凭证；qrcode_id、scene、最近扫码事件依次兜底。
    """
    link = None
    token = (link_token or "").strip()
    if token:
        candidate = link_service.find_short_link(db, token)
        if candidate is not None:
            account = db.get(WechatAccount, binding.account_id)
            if (
                candidate.binding_id == binding.id
                and account is not None
                and not link_service.link_state_error(candidate, binding, account)
            ):
                link = candidate
    link_qid = int(getattr(link, "qrcode_id", 0) or 0) if link is not None else 0
    qid = link_qid
    channel = str(getattr(link, "channel", "") or "")
    if not qid:
        candidate_qid = int(qrcode_id or 0)
        if candidate_qid:
            row = db.get(WechatQrcode, candidate_qid)
            if row is not None and _qr_matches_binding(db, row, binding):
                qid = candidate_qid
                channel = row.channel or ""
    if not qid:
        clean_scene = (scene or "").strip()
        if clean_scene.startswith("qrscene_"):
            clean_scene = clean_scene[len("qrscene_"):]
        if clean_scene:
            row = db.scalar(
                select(WechatQrcode).where(
                    WechatQrcode.account_id == binding.account_id,
                    WechatQrcode.scene_str == clean_scene,
                    WechatQrcode.enabled.is_(True),
                )
            )
            if row is None:
                candidate = db.scalar(
                    select(WechatQrcode).where(
                        WechatQrcode.scene_str == clean_scene,
                        WechatQrcode.enabled.is_(True),
                    )
                )
                if candidate is not None and _qr_matches_binding(db, candidate, binding):
                    row = candidate
            if row is not None:
                qid = int(row.id)
                channel = str(row.channel or "")
    if not qid:
        subject = str(subject_hash or "").strip()
        if subject:
            since = shanghai_now() - timedelta(hours=24)
            events = db.scalars(
                select(WechatQrcodeEvent)
                .where(
                    WechatQrcodeEvent.subject_hash == subject,
                    WechatQrcodeEvent.event_type == "scan",
                    WechatQrcodeEvent.created_at >= since,
                )
                .order_by(WechatQrcodeEvent.created_at.desc(), WechatQrcodeEvent.id.desc())
                .limit(12)
            ).all()
            for event in events:
                row = db.get(WechatQrcode, int(event.qrcode_id or 0))
                if row is None or not row.enabled:
                    continue
                if _qr_matches_binding(db, row, binding):
                    qid = int(row.id)
                    channel = str(row.channel or "")
                    break
    if qid and not channel:
        row = db.get(WechatQrcode, qid)
        if row is not None:
            channel = row.channel or ""
    return link, qid, channel


def _unlocked_by_qr_today(
    db: Session, session: dict[str, Any], binding_id: int
) -> bool:
    row = db.scalar(
        select(WechatMiniUnlock.id).where(
            WechatMiniUnlock.subject_hash == _session_subject(session),
            WechatMiniUnlock.binding_id == binding_id,
            WechatMiniUnlock.day_key == link_service.day_key(),
            WechatMiniUnlock.qrcode_id.is_not(None),
        )
    )
    return row is not None


def _check_access_mode(
    db: Session,
    binding: WechatAlbumBinding,
    *,
    link_token: str = "",
    qrcode_id: int = 0,
    session: Optional[dict[str, Any]] = None,
    scene: str = "",
) -> tuple[Optional[Any], int, str]:
    subject_hash = _session_subject(session) if session else ""
    link, qid, channel = _resolve_qr_source(
        db,
        binding,
        link_token=link_token,
        qrcode_id=qrcode_id,
        scene=scene,
        subject_hash=subject_hash,
    )
    if (binding.access_mode or "any") == "qr_only" and link is None:
        if session is None or not _unlocked_by_qr_today(db, session, binding.id):
            raise WechatError(-1, "该相册仅支持扫码进入，请扫描渠道二维码或小程序码重新打开")
    return link, qid, channel


def _unlock_rules(
    binding: WechatAlbumBinding,
    *,
    has_channel: bool,
    base_limit: int = 0,
    bonus: int = 0,
    bonus_today: int = 0,
    bonus_permanent: int = 0,
    ad_view_limit: int = 0,
    ad_reached: bool = False,
    unlock_reached: bool = False,
    keyword: str = "",
) -> list[str]:
    if binding.date_mode == "same_day_only":
        cutoff_rule = "仅可查看当天上传的内容"
    elif binding.date_mode == "before_issue_keep":
        cutoff_rule = "仅可查看解锁之前上传的内容"
    else:
        cutoff_rule = "仅可查看今天之前上传的内容"
    base = max(1, int(base_limit or _daily_limit()))
    rules = [cutoff_rule, f"每日最多解锁 {base} 个相册（跨相册累计），解锁后当日可反复访问"]
    if ad_view_limit > 0:
        rules.append(f"每日可看激励广告 {ad_view_limit} 次（相册解锁、签到双倍、补签共用）")
    if unlock_reached:
        rules.append("今日免费解锁次数已用完，可用积分兑换解锁次数")
    elif ad_reached:
        if keyword:
            rules.append(f"今日看广告次数已用完，到公众号回复关键词「{keyword}」可获取相册访问链接")
        else:
            rules.append("今日看广告次数已用完，明天可继续观看")
        rules.append("也可用积分兑换解锁次数，兑换后直接进入相册")
    if bonus > 0:
        if bonus_permanent > 0 and bonus_today > 0:
            rules.append(
                f"可用解锁次数 {bonus} 次可直接解锁（永久 {bonus_permanent} 次、仅限当日 {bonus_today} 次），不占用广告次数"
            )
        elif bonus_permanent > 0:
            rules.append(f"可用永久解锁次数 {bonus} 次，不占用广告次数")
        else:
            rules.append(f"已兑换的 {bonus} 次今日解锁次数可直接解锁，不占用广告次数，次日失效")
    if not ad_reached and not unlock_reached:
        if has_channel:
            rules.append("观看完整激励视频即可解锁全部相册内容")
        else:
            rules.append("当前暂无可用解锁渠道，请联系相册管理员")
    rules.append("次日访问需要重新解锁")
    return rules


def create_nonce(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    scene: str = "",
    link_token: str = "",
    qrcode_id: int = 0,
) -> dict[str, Any]:
    binding = _binding(db, binding_id, scene=scene)
    _check_entry_scene(binding, scene)
    _require_group(db, binding, session)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    now = shanghai_now()
    recent = db.scalar(
        select(func.count())
        .select_from(WechatMiniNonce)
        .where(
            WechatMiniNonce.subject_hash == subject,
            WechatMiniNonce.created_at > now - timedelta(hours=1),
        )
    )
    if int(recent or 0) >= _hourly_nonce_limit():
        raise WechatError(45009, "操作过于频繁，请稍后再试")
    nonce = secrets.token_urlsafe(24)
    db.add(
        WechatMiniNonce(
            subject_hash=subject,
            binding_id=binding.id,
            nonce_hash=link_service.hmac_hex(nonce, "mini_nonce"),
            day_key=link_service.day_key(now),
            expires_at=now + timedelta(seconds=NONCE_TTL_SECONDS),
        )
    )
    db.commit()

    from backend.app.services.wechat import mini_ads, mini_growth

    uid = int(session.get("uid") or 0)
    bonus_balance = mini_growth.unlock_bonus_balance(db, uid)
    bonus = int(bonus_balance["total"])
    bonus_today = int(bonus_balance["day"])
    bonus_permanent = int(bonus_balance["permanent"])
    base_limit = _daily_limit()
    ad_used = db.scalar(
        select(func.count())
        .select_from(WechatMiniUnlock)
        .where(
            WechatMiniUnlock.subject_hash == subject,
            WechatMiniUnlock.day_key == link_service.day_key(now),
            WechatMiniUnlock.ad_unit_id.notin_(("privilege", "bonus", "direct")),
        )
    )
    ad_used = int(ad_used or 0)
    unlock_remaining = max(0, base_limit - ad_used)
    unlock_reached = unlock_remaining <= 0
    ad_state = mini_ads.ad_view_state(db, uid)
    keyword = str(binding.keyword or "")
    return {
        "nonce": nonce,
        "expires_in": NONCE_TTL_SECONDS,
        "binding_id": binding.id,
        "album_name": binding.album_name or "",
        "album_keyword": keyword,
        "rules": _unlock_rules(
            binding,
            has_channel=bool(primary_ad_unit(db)),
            base_limit=base_limit,
            bonus=bonus,
            bonus_today=bonus_today,
            bonus_permanent=bonus_permanent,
            ad_view_limit=int(ad_state["ad_view_limit"]),
            ad_reached=bool(ad_state["ad_reached"]),
            unlock_reached=unlock_reached,
            keyword=keyword,
        ),
        "quota": {
            "base_limit": base_limit,
            "unlock_limit": base_limit,
            "unlock_used": ad_used,
            "unlock_remaining": unlock_remaining,
            "unlock_reached": unlock_reached,
            "bonus": bonus,
            "bonus_day": bonus_today,
            "bonus_permanent": bonus_permanent,
            "ad_used": ad_used,
            "ad_remaining": unlock_remaining,
            "remaining": unlock_remaining + bonus,
            "ad_view_limit": ad_state["ad_view_limit"],
            "ad_views_used": ad_state["ad_views_used"],
            "ad_views_remaining": ad_state["ad_views_remaining"],
            "ad_reached": ad_state["ad_reached"],
        },
    }


def mark_ad_click(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    nonce: str,
    *,
    ip: str = "",
    user_agent: str = "",
    scene: str = "",
) -> dict[str, Any]:
    subject = _session_subject(session)
    now = shanghai_now()
    nonce_hash = link_service.hmac_hex(nonce, "mini_nonce")
    if int(binding_id or 0) <= 0:
        # 旧包不解析 scene 时 bindingId=0：用 nonce 反查真实绑定
        nonce_row = db.scalar(
            select(WechatMiniNonce).where(
                WechatMiniNonce.subject_hash == subject,
                WechatMiniNonce.nonce_hash == nonce_hash,
                WechatMiniNonce.used_at.is_(None),
                WechatMiniNonce.expires_at > now,
            )
        )
        if nonce_row is None:
            raise WechatError(-1, "解锁凭证无效或已过期，请重新进入")
        binding_id = int(nonce_row.binding_id or 0)
    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    nonce_row = db.scalar(
        select(WechatMiniNonce).where(
            WechatMiniNonce.subject_hash == subject,
            WechatMiniNonce.binding_id == binding.id,
            WechatMiniNonce.nonce_hash == nonce_hash,
            WechatMiniNonce.used_at.is_(None),
            WechatMiniNonce.expires_at > now,
        )
    )
    if nonce_row is None:
        raise WechatError(-1, "解锁凭证无效或已过期，请重新进入")
    if nonce_row.clicked_at is None:
        nonce_row.clicked_at = now
        nonce_row.click_ip_hash = link_service.hmac_hex(ip, "ip") if ip else ""
        nonce_row.click_ua_hash = link_service.hmac_hex(user_agent, "ua") if user_agent else ""
        db.commit()
    return {
        "ok": True,
        "binding_id": binding.id,
        "clicked_at": nonce_row.clicked_at.isoformat() if nonce_row.clicked_at else None,
        "require_click": _require_ad_click(),
    }


def _today_unlock(db: Session, subject: str, binding_id: int) -> Optional[WechatMiniUnlock]:
    return db.scalar(
        select(WechatMiniUnlock).where(
            WechatMiniUnlock.subject_hash == subject,
            WechatMiniUnlock.binding_id == binding_id,
            WechatMiniUnlock.day_key == link_service.day_key(),
        )
    )


_ALBUM_SESSION_CACHE: dict[tuple[Any, ...], tuple[str, float]] = {}

DEFAULT_STALE_NOTICE = "如需查看最新图片，请前往微信公众号获取最新一期文章的小程序码扫码查看。"


@dataclass
class AlbumVisibility:
    date_mode: str
    cutoff: Optional[datetime]
    day_start: Optional[datetime]
    day_end: Optional[datetime]
    scene_day: Optional[date]
    stale_notice: str


def _iso_sh(moment: Any) -> Optional[str]:
    if moment is None:
        return None
    if getattr(moment, "tzinfo", None) is None:
        moment = moment.replace(tzinfo=SHANGHAI_TZ)
    return moment.isoformat()


def resolve_visibility(
    binding: WechatAlbumBinding,
    scene: str = "",
    *,
    anchor: Optional[datetime] = None,
    now: Optional[datetime] = None,
) -> AlbumVisibility:
    """计算本次请求的可见范围：文章码场景日优先，否则沿用绑定 date_mode。"""
    moment = now or shanghai_now()
    scene_day = album_scenes.parse_scene_day(scene)
    mode = str(getattr(binding, "scene_cutoff_mode", "off") or "off")
    if mode == "issue_day":
        # 开启按文章日截止的绑定统一按「零点」切日：
        # 文章码取业务日当天结束（次日 00:00），其它入口取今天结束，避免用解锁时刻把当天新图锁死。
        day = scene_day or moment.date()
        cutoff, day_start, day_end = album_scenes.issue_day_cutoff(day, now=moment)
        notice = ""
        if scene_day is not None and moment.date() > scene_day:
            notice = str(getattr(binding, "stale_notice", "") or "").strip() or DEFAULT_STALE_NOTICE
        return AlbumVisibility(
            date_mode="before_issue_keep",
            cutoff=cutoff,
            day_start=day_start,
            day_end=day_end,
            scene_day=scene_day,
            stale_notice=notice,
        )
    cutoff, day_start, day_end = link_service.compute_cutoff(binding.date_mode, now=anchor or moment)
    return AlbumVisibility(
        date_mode=binding.date_mode,
        cutoff=cutoff,
        day_start=day_start,
        day_end=day_end,
        scene_day=scene_day,
        stale_notice="",
    )


def _album_access_token(
    db: Session,
    binding: WechatAlbumBinding,
    unlock: WechatMiniUnlock,
    subject: str,
    visibility: Optional[AlbumVisibility] = None,
) -> str:
    """按可见范围生成 STB 相册会话，确保与网页相册的截止逻辑一致。"""
    from backend.app.services.wechat import sources as stb_sources

    anchor = unlock.created_at or shanghai_now()
    if visibility is None:
        visibility = resolve_visibility(binding, anchor=anchor)
    cutoff, day_start, day_end = visibility.cutoff, visibility.day_start, visibility.day_end
    day = unlock.day_key or link_service.day_key(anchor)
    scene_day_key = visibility.scene_day.isoformat() if visibility.scene_day else ""
    cutoff_key = cutoff.isoformat() if cutoff else ""
    cache_key = (binding.id, subject, day, visibility.date_mode, scene_day_key, cutoff_key)
    now_mono = time.time()
    cached = _ALBUM_SESSION_CACHE.get(cache_key)
    if cached and cached[1] > now_mono:
        return cached[0]
    payload = {
        "sub": "album-entry",
        "aud": "stb-album",
        "albumId": binding.album_id,
        "bindingId": binding.id,
        "linkId": int(unlock.link_id or 0),
        "viewerHash": subject,
        "dateMode": visibility.date_mode,
        "sessionTtl": int(binding.session_ttl_seconds or 7200),
        "cutoff": _iso_sh(cutoff),
        "dayStart": _iso_sh(day_start),
        "dayEnd": _iso_sh(day_end),
        "jti": secrets.token_urlsafe(24),
        "iat": int(shanghai_now().replace(tzinfo=SHANGHAI_TZ).timestamp()),
        "exp": int((shanghai_now().replace(tzinfo=SHANGHAI_TZ) + timedelta(minutes=5)).timestamp()),
    }
    entry_token = link_service.sign_entry_token(payload)
    session = stb_sources.stb_album_session(binding.album_id, entry_token)
    token = str(session.get("token") or "")
    if not token:
        return ""
    ttl = max(300, int(binding.session_ttl_seconds or 7200))
    if len(_ALBUM_SESSION_CACHE) > 2048:
        _ALBUM_SESSION_CACHE.clear()
    _ALBUM_SESSION_CACHE[cache_key] = (token, now_mono + min(1800, ttl - 60))
    return token


def _link_for(
    db: Session,
    binding: WechatAlbumBinding,
    subject: str,
    *,
    qrcode_id: int = 0,
    channel: str = "",
) -> tuple[Any, str]:
    identity = f"mini:{subject}"
    link, _, _ = link_service.issue_link(
        db,
        binding,
        openid=identity,
        viewer_hash=subject,
        qrcode_id=qrcode_id or None,
        channel=channel,
    )
    link_service.refresh_open(db, link)
    token = link_service.create_entry(db, binding, link, subject)
    return link, token


def access(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    link_token: str = "",
    qrcode_id: int = 0,
    scene: str = "",
) -> dict[str, Any]:
    if int(binding_id or 0) <= 0 and not (scene or "").strip():
        # 旧包 access 不带 scene：用最近 nonce 反查真实绑定，避免误落到公共分享
        subject = _session_subject(session)
        nonce_row = db.scalar(
            select(WechatMiniNonce)
            .where(WechatMiniNonce.subject_hash == subject)
            .order_by(WechatMiniNonce.id.desc())
        )
        if nonce_row is not None and int(nonce_row.binding_id or 0) > 0:
            binding_id = int(nonce_row.binding_id)
    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    if unlock is None and _direct_access(db, binding, session):
        db.add(
            WechatMiniUnlock(
                subject_hash=subject,
                unionid_hash=str(session.get("uh") or ""),
                mini_openid_hash=str(session.get("moh") or ""),
                binding_id=binding.id,
                link_id=source_link.id if source_link is not None else None,
                day_key=link_service.day_key(),
                ad_unit_id="direct",
                qrcode_id=source_qrcode_id or None,
                channel=source_channel or "",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        unlock = _today_unlock(db, subject, binding.id)
    if unlock is None:
        raise WechatError(-1, "今日尚未解锁该相册")
    link, token = _link_for(
        db, binding, subject, qrcode_id=source_qrcode_id, channel=source_channel
    )
    if unlock.link_id != link.id:
        unlock.link_id = link.id
        db.commit()
    return {
        "binding_id": binding.id,
        "album_name": binding.album_name,
        "link_id": link.id,
        "url": link_service.album_url(binding, token),
        "expires_in": 300,
        "open_mode": binding.unlock_open_mode or "miniapp",
        "share_enabled": album_share.is_share_enabled(db, binding.album_id),
    }


UPLOAD_MAX_BYTES = 20 * 1024 * 1024
_UPLOAD_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp"}
_UPLOAD_TYPE_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/x-png": "image/png",
}
_UPLOAD_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
_UPLOAD_EXT_BY_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
}
_UPLOAD_REJECT_MESSAGE = "仅支持 JPG、PNG、WebP、GIF、BMP 图片"


def _sniff_image_type(content: bytes) -> str:
    """按文件头识别图片类型，兼容小程序上传时的 application/octet-stream。"""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if content.startswith(b"BM"):
        return "image/bmp"
    return ""


def _absolute_asset(value: str) -> str:
    """把 STB 返回的相对地址补成小程序可访问的绝对地址，并重新签发过期签名。"""
    raw = str(value or "").strip()
    if not raw:
        return raw
    if raw.startswith("/api/files/remote-image"):
        from urllib.parse import parse_qs, urlparse

        from backend.app.services.wechat import sources as stb_sources

        inner = parse_qs(urlparse(raw).query).get("url", [""])[0]
        target = stb_sources.sign_remote_image_url(inner) if inner else raw
        base = link_service.public_base()
        return f"{base}{target}" if base and target.startswith("/") else target
    if not raw.startswith("/"):
        return raw
    base = link_service.public_base()
    return f"{base}{raw}" if base else raw


def _stb_album_duplicate(album_id: str, content_hash: str) -> Optional[dict[str, Any]]:
    """按 MD5 在 STB 目标相册内查找同名素材，实现 R2 直传与图床素材统一查重。"""
    from backend.app.api import stb_admin

    if not album_id or not content_hash:
        return None
    try:
        data = stb_admin._call(
            "POST",
            "/api/admin/images/check-md5",
            json={"albumId": str(album_id), "md5": content_hash},
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("album dedup check-md5 failed album={} err={}", album_id, exc)
        return None
    image = data.get("image") if isinstance(data, dict) else None
    if isinstance(image, dict) and str(image.get("md5") or "").lower() == content_hash:
        return image
    return None


def _duplicate_upload_result(
    binding_id: int, image_id: str, thumb: str, status: str
) -> dict[str, Any]:
    return {
        "ok": True,
        "duplicate": True,
        "binding_id": binding_id,
        "image_id": image_id,
        "status": status,
        "review": status == "pending",
        "url": thumb,
        "thumb": thumb,
        "r2_url": thumb,
        "message": "该图片已在相册中，已跳过重复上传",
    }


def upload_album_image(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    filename: str,
    content: bytes,
    content_type: str,
    client_ip: str = "",
    qq: str = "",
) -> dict[str, Any]:
    from backend.app.services.b2_direct import b2_direct_enabled, put_bytes

    binding = _binding(db, binding_id)
    _require_group(db, binding, session)
    subject = _session_subject(session)
    visible_ids = {item.id for item in _visible_bindings(db, session)}
    if binding.id not in visible_ids:
        raise WechatError(-1, "无权访问该相册")
    if _today_unlock(db, subject, binding.id) is None:
        raise WechatError(-1, "今日尚未解锁该相册")
    if not content:
        raise WechatError(-1, "图片文件为空")
    if len(content) > UPLOAD_MAX_BYTES:
        raise WechatError(-1, "单张图片不能超过 20MB")
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    kind = _UPLOAD_TYPE_ALIASES.get(kind, kind)
    # wx.uploadFile 可能不携带图片 MIME，优先用文件头判定真实类型
    detected = _sniff_image_type(content)
    if detected:
        kind = detected
    if kind not in _UPLOAD_TYPES:
        raise WechatError(-1, _UPLOAD_REJECT_MESSAGE)
    ext = os.path.splitext(filename or "")[1].lower()
    if ext and ext not in _UPLOAD_EXTS:
        raise WechatError(-1, "图片格式不受支持")
    raw_name = os.path.basename(filename or "").strip()
    default_name = f"mini-{binding.id}"
    if not ext:
        # 小程序临时文件名可能没有扩展名，补一个可识别的扩展名
        ext = _UPLOAD_EXT_BY_TYPE.get(kind, ".jpg")
        raw_name = f"{raw_name or default_name}{ext}"

    if not b2_direct_enabled():
        raise WechatError(-1, "上传服务暂不可用，请稍后重试")

    uid = int(session.get("uid") or 0)
    content_hash = hashlib.md5(content).hexdigest()
    existing = db.scalars(
        select(WechatMiniUpload)
        .where(
            WechatMiniUpload.binding_id == binding.id,
            WechatMiniUpload.content_hash == content_hash,
            WechatMiniUpload.status != "rejected",
        )
        .order_by(WechatMiniUpload.id.desc())
        .limit(1)
    ).first()
    if existing is not None:
        logger.info(
            "mini upload local duplicate binding={} existing={}",
            binding.id,
            existing.image_id,
        )
        return _duplicate_upload_result(
            binding.id,
            existing.image_id,
            existing.thumb,
            existing.status,
        )
    stb_duplicate = _stb_album_duplicate(str(binding.album_id), content_hash)
    if stb_duplicate is not None:
        thumb = _absolute_asset(
            str(stb_duplicate.get("thumb") or stb_duplicate.get("url") or "")
        )
        logger.info(
            "mini upload album duplicate binding={} album={} image={}",
            binding.id,
            binding.album_id,
            stb_duplicate.get("_id"),
        )
        return _duplicate_upload_result(
            binding.id,
            str(stb_duplicate.get("_id") or ""),
            thumb,
            "approved",
        )

    image_id = f"r2-{uuid4().hex}"
    object_key = f"mini/upload/{binding.album_id or binding.id}/{image_id}{ext}"
    try:
        r2_url = put_bytes(object_key, content, kind)
    except Exception:
        raise WechatError(-1, "上传失败，请稍后重试")

    record = WechatMiniUpload(
        subject_hash=subject,
        mini_user_id=uid,
        binding_id=binding.id,
        album_id=str(binding.album_id),
        album_name=binding.album_name or "",
        image_id=image_id,
        filename=raw_name or f"{default_name}{ext}",
        thumb=r2_url,
        status="pending",
        content_hash=content_hash,
    )
    db.add(record)
    db.commit()
    return {
        "ok": True,
        "duplicate": False,
        "binding_id": binding.id,
        "image_id": image_id,
        "status": "pending",
        "review": True,
        "url": r2_url,
        "thumb": r2_url,
        "r2_url": r2_url,
    }


def _local_r2_uploads(
    db: Session, binding: Any, subject: str, day: str = ""
) -> list[dict[str, Any]]:
    """读取直传 R2 的小程序上传记录，合并进相册列表。仅返回已通过审核的图片。"""
    rows = db.scalars(
        select(WechatMiniUpload)
        .where(
            WechatMiniUpload.binding_id == binding.id,
            WechatMiniUpload.subject_hash == subject,
            WechatMiniUpload.status == "approved",
            WechatMiniUpload.image_id.like("r2-%"),
        )
        .order_by(WechatMiniUpload.id.desc())
        .limit(200)
    ).all()
    from backend.app.services.wechat.sources import _thumb_proxy_url

    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    items: list[dict[str, Any]] = []
    for row in rows:
        url = _absolute_asset(row.thumb)
        if not url:
            continue
        created = row.created_at
        created_iso: Optional[str] = None
        if created is not None:
            if created.tzinfo is None:
                created = created.replace(tzinfo=SHANGHAI_TZ)
            created_iso = created.isoformat()
            if day and created.strftime("%Y-%m-%d") != day:
                continue
        items.append(
            {
                "id": row.image_id,
                "image_id": row.image_id,
                "name": row.filename,
                "filename": row.filename,
                "url": url,
                "thumb": _thumb_proxy_url(url, api_base) or url,
                "status": "approved",
                "media_type": "image",
                "source": "mini_r2",
                "created_at": created_iso,
                "captured_at": None,
            }
        )
    return items


_THUMB_WARM_TTL_SECONDS = 300
_THUMB_WARMED: dict[tuple[Any, ...], float] = {}
_THUMB_WARM_LOCK = threading.Lock()


def _thumb_warm_pairs(items: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """从列表项里取出（缩略图源地址, 代理地址），只处理走 /api/notes/assets/thumb 的图片。"""
    from urllib.parse import parse_qs, urlsplit

    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in items or []:
        if str(item.get("media_type") or "") == "video":
            continue
        proxy = str(item.get("thumb") or "").strip()
        if "/api/notes/assets/thumb" not in proxy:
            continue
        inner = (parse_qs(urlsplit(proxy).query).get("url") or [""])[0]
        if not inner or inner in seen:
            continue
        seen.add(inner)
        pairs.append((inner, proxy))
    return pairs


def _warm_thumb_pairs(pairs: list[tuple[str, str]]) -> None:
    """先在源站生成缩略图缓存，再经 EdgeOne 访问一次把边缘缓存填上。"""
    if not pairs:
        return
    try:
        from backend.app.api.notes import warm_thumbs
        from backend.app.services.thumb_settings import load_thumb_settings

        settings = load_thumb_settings()
        if not settings.get("enabled", True):
            return
        warm_thumbs(
            [pair[0] for pair in pairs],
            width=int(settings.get("listWidth") or 480),
            platform="x",
            workers=4,
        )
        import urllib.request

        for _inner, proxy in pairs:
            try:
                request = urllib.request.Request(proxy, headers={"User-Agent": "mini-thumb-warm"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    response.read(1024)
            except Exception:  # noqa: BLE001 - 预热失败不影响主流程
                continue
    except Exception:  # noqa: BLE001
        pass


def _warm_thumb_urls_async(items: list[dict[str, Any]], key: tuple[Any, ...]) -> None:
    """后台预热当前页缩略图，访客打开列表时边缘缓存已就绪。"""
    pairs = _thumb_warm_pairs(items)
    if not pairs:
        return
    now = time.time()
    with _THUMB_WARM_LOCK:
        if now - _THUMB_WARMED.get(key, 0.0) < _THUMB_WARM_TTL_SECONDS:
            return
        _THUMB_WARMED[key] = now
        if len(_THUMB_WARMED) > 512:
            _THUMB_WARMED.clear()
    threading.Thread(
        target=_warm_thumb_pairs, args=(pairs,), daemon=True, name="mini-thumb-warm"
    ).start()


def _warm_album_page_async(
    binding: Any,
    page: int,
    page_size: int,
    access_token: str,
    *,
    kind: str,
    sort: str,
    sort_field: str,
) -> None:
    """后台预热下一页缩略图，用户继续下滑时列表已就绪。"""
    if page < 1:
        return
    key = (int(getattr(binding, "id", 0) or 0), page, "next")
    now = time.time()
    with _THUMB_WARM_LOCK:
        if now - _THUMB_WARMED.get(key, 0.0) < _THUMB_WARM_TTL_SECONDS:
            return
        _THUMB_WARMED[key] = now
        if len(_THUMB_WARMED) > 512:
            _THUMB_WARMED.clear()

    album_id = str(getattr(binding, "album_id", "") or "")

    def run() -> None:
        try:
            time.sleep(1.5)
            from backend.app.services.wechat.sources import list_stb_media

            data = list_stb_media(
                album_id=album_id,
                page=page,
                page_size=page_size,
                media_type=kind,
                access_token=access_token,
                sort=sort,
                sort_field=sort_field,
            )
            _warm_thumb_pairs(_thumb_warm_pairs(data.get("items") or []))
        except Exception:
            pass

    threading.Thread(target=run, daemon=True, name="mini-thumb-warm-next").start()


def list_album_images(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    page: int = 1,
    page_size: int = 40,
    media_type: str = "image",
    scene: str = "",
    sort: str = "desc",
    sort_field: str = "capturedAt",
    link_token: str = "",
    qrcode_id: int = 0,
    day: str = "",
    client: str = "mini",
) -> dict[str, Any]:
    from backend.app.services.wechat.sources import list_stb_images, stb_album_stats

    binding = _binding(db, binding_id, scene=scene, allow_app_only=(client == "app"), client=client)
    _require_group(db, binding, session)
    if client != "app":
        _check_entry_scene(binding, scene)
        source_link, source_qrcode_id, source_channel = _check_access_mode(
            db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
        )
    else:
        source_link, source_qrcode_id, source_channel = None, 0, ""
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    if unlock is None and _direct_access(db, binding, session):
        db.add(
            WechatMiniUnlock(
                subject_hash=subject,
                unionid_hash=str(session.get("uh") or ""),
                mini_openid_hash=str(session.get("moh") or ""),
                binding_id=binding.id,
                link_id=source_link.id if source_link is not None else None,
                day_key=link_service.day_key(),
                ad_unit_id="direct",
                qrcode_id=source_qrcode_id or None,
                channel=source_channel or "",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        unlock = _today_unlock(db, subject, binding.id)
    if unlock is None:
        raise WechatError(
            -1,
            "今日尚未解锁该相册",
            extra={"open_mode": binding.unlock_open_mode or "miniapp"},
        )
    kind = media_type if media_type in ("image", "video", "all") else "image"
    day_key = str(day or "").strip()
    if day_key and len(day_key) != 10:
        day_key = ""
    visibility = resolve_visibility(binding, scene, anchor=unlock.created_at or shanghai_now())
    access_token = _album_access_token(db, binding, unlock, subject, visibility=visibility)
    data = list_stb_images(
        album_id=binding.album_id,
        page=page,
        page_size=page_size,
        media_type=kind,
        access_token=access_token,
        sort=sort,
        sort_field=sort_field,
        day=day_key,
    )
    base = link_service.public_base()
    items = []
    for item in data.get("items", []):
        record = dict(item)
        for key in ("url", "thumb"):
            value = str(record.get(key) or "")
            if value.startswith("/") and base:
                record[key] = f"{base}{value}"
        items.append(record)
    photo_mode = str(getattr(binding, "photo_api_mode", "off") or "off").lower()
    if photo_mode not in ("", "off"):
        from backend.app.services.wechat.sources import rewrite_items_photo_api

        items = rewrite_items_photo_api(
            items,
            photo_api_base=str(getattr(binding, "photo_api_base", "") or ""),
            photo_api_mode=photo_mode,
            album_id=str(binding.album_id or ""),
        )
    # 本地直传图片不进 STB 分页，只在首页合并一次，避免翻页时重复出现
    local_count = 0
    if page == 1 and kind != "video":
        local_items = _local_r2_uploads(db, binding, subject, day_key)
        local_count = len(local_items)
        items.extend(local_items)
    _warm_thumb_urls_async(items, (int(getattr(binding, "id", 0) or 0), page, "cur"))
    try:
        from backend.app.services.wechat.sources import enrich_source_page_urls

        enrich_source_page_urls(db, items)
    except Exception:  # noqa: BLE001
        logger.exception("mini enrich source page url failed")
    detail_enabled = True
    try:
        from backend.app.services.wechat import image_detail as image_detail_service

        viewer_id = int(session.get("uid") or 0)
        viewer = db.get(WechatMiniUser, viewer_id) if viewer_id else None
        group_ids: list[int] = []
        if viewer_id:
            try:
                from backend.app.services.wechat import mini_growth

                group_ids = [
                    int(group.id)
                    for group, _member in mini_growth.active_memberships(db, viewer_id)
                ]
            except Exception:  # noqa: BLE001
                group_ids = []
        detail_enabled = image_detail_service.attach_detail_fields(
            db,
            items,
            account_id=int(binding.account_id or 0),
            binding_id=int(binding.id),
            user_id=viewer_id,
            user_uid=getattr(viewer, "uid", "") if viewer else "",
            group_ids=group_ids,
        )
    except Exception:  # noqa: BLE001
        logger.exception("小程序相册详情字段附加失败 binding_id={}", getattr(binding, "id", 0))
        detail_enabled = True
        for item in items:
            item.setdefault("detail_fields", [])
    total = int(data.get("total") or 0) + local_count
    if kind != "video" and not day_key and page * page_size < total:
        _warm_album_page_async(
            binding,
            page + 1,
            page_size,
            access_token,
            kind=kind,
            sort=sort,
            sort_field=sort_field,
        )
    stats = None
    if page == 1:
        raw_stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
        if raw_stats:
            stats = {
                "photos": int(raw_stats.get("photos") or 0),
                "videos": int(raw_stats.get("videos") or 0),
                "view_count": int(raw_stats.get("viewCount") or raw_stats.get("view_count") or 0),
            }
        else:
            # 列表接口未带回 stats 时才单独补一次，避免首屏重复请求 STB
            stats = stb_album_stats(album_id=binding.album_id, access_token=access_token)
        try:
            _touch_album_view(db, session, binding.id)
        except Exception:  # noqa: BLE001
            db.rollback()
        if not isinstance(stats, dict):
            stats = {"photos": 0, "videos": 0, "view_count": 0}
        stats = dict(stats)
        stats["mini_view_count"] = _mini_view_count(db, binding.id)
    # 可见范围截止提示：开启按文章日截止时统一按零点切日（文章码显示业务日，其它入口显示次日 00:00）
    cutoff = visibility.cutoff
    scene_mode = str(getattr(binding, "scene_cutoff_mode", "off") or "off")
    if scene_mode == "issue_day":
        if visibility.scene_day is not None:
            cutoff_label = f"仅可查看 {visibility.scene_day.isoformat()} 及之前的内容"
        else:
            cutoff_label = f"当前可见：截至 {cutoff.strftime('%m-%d %H:%M')}" if cutoff else ""
    elif binding.date_mode == "same_day_only":
        cutoff_label = "仅可查看当天上传的照片"
    elif binding.date_mode == "before_issue_keep":
        cutoff_label = f"当前可见：截至 {cutoff.strftime('%m-%d %H:%M')}" if cutoff else ""
    else:
        cutoff_label = "仅可查看今天之前上传的照片"
    return {
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": items,
        "detail_enabled": detail_enabled,
        "media_type": kind,
        "stats": stats,
        "share_enabled": album_share.is_share_enabled(db, binding.album_id),
        # 解锁按自然日生效，今日解锁今日有效
        "valid_until": shanghai_now().strftime("%Y-%m-%d"),
        "cutoff": _iso_sh(cutoff),
        "cutoff_label": cutoff_label,
        "scene_day": visibility.scene_day.isoformat() if visibility.scene_day else "",
        "stale_article": bool(visibility.stale_notice),
        "stale_notice": visibility.stale_notice,
    }


def album_daily_counts(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    month: str = "",
    sort_field: str = "capturedAt",
    media_type: str = "image",
    scene: str = "",
    link_token: str = "",
    qrcode_id: int = 0,
) -> dict[str, Any]:
    """日期视图日历：返回可见内容按自然日的数量统计（含本地直传图片）。"""
    from backend.app.services.wechat.sources import stb_daily_counts

    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    _check_entry_scene(binding, scene)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    if unlock is None and _direct_access(db, binding, session):
        db.add(
            WechatMiniUnlock(
                subject_hash=subject,
                unionid_hash=str(session.get("uh") or ""),
                mini_openid_hash=str(session.get("moh") or ""),
                binding_id=binding.id,
                link_id=source_link.id if source_link is not None else None,
                day_key=link_service.day_key(),
                ad_unit_id="direct",
                qrcode_id=source_qrcode_id or None,
                channel=source_channel or "",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        unlock = _today_unlock(db, subject, binding.id)
    if unlock is None:
        raise WechatError(
            -1,
            "今日尚未解锁该相册",
            extra={"open_mode": binding.unlock_open_mode or "miniapp"},
        )
    kind = media_type if media_type in ("image", "video", "all") else "image"
    visibility = resolve_visibility(binding, scene, anchor=unlock.created_at or shanghai_now())
    access_token = _album_access_token(db, binding, unlock, subject, visibility=visibility)
    field = "createdAt" if sort_field == "createdAt" else "capturedAt"
    data = stb_daily_counts(
        binding.album_id,
        access_token=access_token,
        sort_field=field,
        media_type="video" if kind == "video" else ("all" if kind == "all" else "image"),
    )
    counts: dict[str, int] = {}
    for row in data.get("days") or []:
        if not isinstance(row, dict):
            continue
        day = str(row.get("day") or "")
        if not day:
            continue
        counts[day] = counts.get(day, 0) + int(row.get("count") or 0)
    # 本地直传图片不在 STB 统计内，按上传日期补进同日计数
    if kind != "video":
        rows = db.scalars(
            select(WechatMiniUpload)
            .where(
                WechatMiniUpload.binding_id == binding.id,
                WechatMiniUpload.subject_hash == subject,
                WechatMiniUpload.status == "approved",
                WechatMiniUpload.image_id.like("r2-%"),
            )
            .order_by(WechatMiniUpload.id.desc())
            .limit(500)
        ).all()
        for row in rows:
            moment = row.created_at
            if moment is None:
                continue
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=SHANGHAI_TZ)
            day = (moment.astimezone(SHANGHAI_TZ)).strftime("%Y-%m-%d")
            counts[day] = counts.get(day, 0) + 1
    prefix = str(month or "").strip()[:7]
    days = [
        {"day": day, "count": count}
        for day, count in sorted(counts.items(), reverse=True)
        if not prefix or day.startswith(prefix)
    ]
    return {
        "binding_id": binding.id,
        "month": prefix,
        "days": days,
        "total": sum(item["count"] for item in days),
    }


def list_album_notes(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    page: int = 1,
    page_size: int = 20,
    scene: str = "",
    link_token: str = "",
    qrcode_id: int = 0,
) -> dict[str, Any]:
    from backend.app.services.wechat.sources import list_stb_notes

    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    _check_entry_scene(binding, scene)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    if unlock is None and _direct_access(db, binding, session):
        db.add(
            WechatMiniUnlock(
                subject_hash=subject,
                unionid_hash=str(session.get("uh") or ""),
                mini_openid_hash=str(session.get("moh") or ""),
                binding_id=binding.id,
                link_id=source_link.id if source_link is not None else None,
                day_key=link_service.day_key(),
                ad_unit_id="direct",
                qrcode_id=source_qrcode_id or None,
                channel=source_channel or "",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        unlock = _today_unlock(db, subject, binding.id)
    if unlock is None:
        raise WechatError(
            -1,
            "今日尚未解锁该相册",
            extra={"open_mode": binding.unlock_open_mode or "miniapp"},
        )
    visibility = resolve_visibility(binding, scene, anchor=unlock.created_at or shanghai_now())
    access_token = _album_access_token(db, binding, unlock, subject, visibility=visibility)
    data = list_stb_notes(
        album_id=binding.album_id,
        page=page,
        page_size=page_size,
        access_token=access_token,
    )
    base = link_service.public_base()
    items = []
    for item in data.get("items", []):
        record = dict(item)
        for key in ("url", "thumb"):
            value = str(record.get(key) or "")
            if value.startswith("/") and base:
                record[key] = f"{base}{value}"
        items.append(record)
    return {
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "page": page,
        "page_size": page_size,
        "total": data.get("total", 0),
        "items": items,
        "stats": data.get("stats"),
    }


def unlock(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    nonce: str,
    *,
    ad_unit_id_value: str = "",
    scene: str = "",
    link_token: str = "",
    qrcode_id: int = 0,
) -> dict[str, Any]:
    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    _check_entry_scene(binding, scene)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    now = shanghai_now()
    day = link_service.day_key(now)

    nonce_row = db.scalar(
        select(WechatMiniNonce).where(
            WechatMiniNonce.subject_hash == subject,
            WechatMiniNonce.binding_id == binding.id,
            WechatMiniNonce.nonce_hash == link_service.hmac_hex(nonce, "mini_nonce"),
        )
    )
    if nonce_row is None or (nonce_row.used_at is None and nonce_row.expires_at <= now):
        raise WechatError(-1, "解锁凭证无效或已过期，请重新观看广告")
    if nonce_row.used_at is not None:
        # 幂等重放：上次请求已写入解锁记录但响应丢失（超时/502 等），客户端重试时直接返回结果
        if _today_unlock(db, subject, binding.id) is not None:
            return {
                "already": True,
                **access(
                    db,
                    session,
                    binding.id,
                    link_token=link_token,
                    qrcode_id=qrcode_id,
                    scene=scene,
                ),
            }
        raise WechatError(-1, "解锁凭证已使用，请重新观看广告")
    if _require_ad_click() and nonce_row.clicked_at is None:
        raise WechatError(-1, "请先点击并看完激励视频后再解锁")

    from backend.app.services.wechat import mini_ads

    uid = int(session.get("uid") or 0)
    # 先原子占用当日激励广告额度，避免「先查后记」并发超限
    ad_consumed = False
    if uid:
        if not mini_ads.record_ad_view(db, uid):
            raise WechatError(45009, "今日看激励广告次数已达上限，可用积分兑换解锁次数或到公众号获取访问链接")
        ad_consumed = True
    consumed = db.execute(
        update(WechatMiniNonce)
        .where(WechatMiniNonce.id == nonce_row.id, WechatMiniNonce.used_at.is_(None))
        .values(used_at=now)
    )
    if consumed.rowcount != 1:
        db.rollback()
        if ad_consumed:
            mini_ads.release_ad_view(db, uid)
        # 并发重试：另一请求已消费同一 nonce 并完成当日解锁时，同样按幂等成功返回
        if _today_unlock(db, subject, binding.id) is not None:
            return {
                "already": True,
                **access(
                    db,
                    session,
                    binding.id,
                    link_token=link_token,
                    qrcode_id=qrcode_id,
                    scene=scene,
                ),
            }
        raise WechatError(-1, "解锁凭证已使用，请重新观看广告")

    existing = _today_unlock(db, subject, binding.id)
    if existing is not None:
        if source_link is not None and not existing.link_id:
            existing.link_id = source_link.id
        db.commit()
        if ad_consumed:
            mini_ads.release_ad_view(db, uid)
        return {
            "already": True,
            **access(
                db,
                session,
                binding.id,
                link_token=link_token,
                qrcode_id=qrcode_id,
                scene=scene,
            ),
        }

    total = db.scalar(
        select(func.count())
        .select_from(WechatMiniUnlock)
        .where(
            WechatMiniUnlock.subject_hash == subject,
            WechatMiniUnlock.day_key == day,
            WechatMiniUnlock.ad_unit_id.notin_(("privilege", "bonus", "direct")),
        )
    )
    if int(total or 0) >= _daily_limit():
        db.commit()
        if ad_consumed:
            mini_ads.release_ad_view(db, uid)
        raise WechatError(45009, "今日解锁次数已达上限，请明天再来")

    allowed = mini_ads.allowed_unit_ids(db, "rewarded")
    selected_ad = (ad_unit_id_value or "").strip()
    if selected_ad and allowed and selected_ad not in allowed:
        db.commit()
        if ad_consumed:
            mini_ads.release_ad_view(db, uid)
        raise WechatError(-1, "广告位配置不匹配")
    configured_ad = primary_ad_unit(db)

    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            unionid_hash=str(session.get("uh") or ""),
            mini_openid_hash=str(session.get("moh") or ""),
            binding_id=binding.id,
            link_id=source_link.id if source_link is not None else None,
            day_key=day,
            ad_unit_id=selected_ad or configured_ad,
            qrcode_id=source_qrcode_id or None,
            channel=source_channel or "",
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if ad_consumed:
            mini_ads.release_ad_view(db, uid)
        raise WechatError(-1, "解锁记录冲突，请重试")
    return {
        "already": False,
        **access(
            db,
            session,
            binding.id,
            link_token=link_token,
            qrcode_id=qrcode_id,
            scene=scene,
        ),
    }


_AD_FAIL_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_AD_FAIL_CODE_PATTERN = re.compile(r"^U[A-Z0-9]{6}$")


def _ad_fail_code_ttl() -> int:
    # 默认 30 分钟，足以覆盖「复制→切到公众号→粘贴发送→回来」；可用 env 覆盖
    return max(60, _env_int("WECHAT_MINI_AD_FAIL_CODE_TTL", 1800))


def _ad_fail_code_daily_limit() -> int:
    return max(1, _env_int("WECHAT_MINI_AD_FAIL_CODE_DAILY", 2))


def _gen_ad_fail_code() -> str:
    body = "".join(secrets.choice(_AD_FAIL_CODE_ALPHABET) for _ in range(6))
    return f"U{body}"


def _ad_fail_code_hint(code: str) -> str:
    value = (code or "").strip()
    if len(value) <= 2:
        return value
    return f"{value[0]}····{value[-2:]}"


def issue_ad_fail_code(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    nonce: str,
    *,
    ad_unit_id_value: str = "",
    scene: str = "",
    error: str = "",
    ip: str = "",
    user_agent: str = "",
) -> dict[str, Any]:
    """激励视频真实加载失败或看完广告后解锁请求失败时签发一次性免广告解锁码。

    仅当客户端确实持有未使用的 nonce（即已走完 nonce 流程、准备播放/已播放广告）时才能签发，
    并结合每日次数/额度上限约束，避免被用来绕过广告。
    """
    binding = _binding(db, binding_id, scene=scene)
    _check_entry_scene(binding, scene)
    _require_group(db, binding, session)
    _check_access_mode(db, binding, session=session, scene=scene)
    subject = _session_subject(session)
    now = shanghai_now()
    day = link_service.day_key(now)

    if _today_unlock(db, subject, binding.id) is not None:
        return {
            "already": True,
            "binding_id": binding.id,
            "album_name": binding.album_name or "",
        }

    nonce_row = db.scalar(
        select(WechatMiniNonce).where(
            WechatMiniNonce.subject_hash == subject,
            WechatMiniNonce.binding_id == binding.id,
            WechatMiniNonce.nonce_hash == link_service.hmac_hex(nonce, "mini_nonce"),
            WechatMiniNonce.used_at.is_(None),
            WechatMiniNonce.expires_at > now,
        )
    )
    if nonce_row is None:
        raise WechatError(-1, "解锁凭证无效或已过期，请重新打开页面后再试")

    from backend.app.services.wechat import mini_ads

    uid = int(session.get("uid") or 0)
    if uid and mini_ads.ad_views_remaining(db, uid) <= 0:
        raise WechatError(45009, "今日看激励广告次数已达上限，请到公众号获取访问链接")
    used_today = db.scalar(
        select(func.count())
        .select_from(WechatMiniUnlock)
        .where(
            WechatMiniUnlock.subject_hash == subject,
            WechatMiniUnlock.day_key == day,
            WechatMiniUnlock.ad_unit_id.notin_(("privilege", "bonus", "direct")),
        )
    )
    if int(used_today or 0) >= _daily_limit():
        raise WechatError(45009, "今日解锁次数已达上限，请明天再来")

    issued_today = db.scalar(
        select(func.count())
        .select_from(WechatMiniAdFailCode)
        .where(
            WechatMiniAdFailCode.subject_hash == subject,
            WechatMiniAdFailCode.day_key == day,
        )
    )
    if int(issued_today or 0) >= _ad_fail_code_daily_limit():
        raise WechatError(45009, "今日获取解锁码次数已达上限，请明天再试")

    consumed = db.execute(
        update(WechatMiniNonce)
        .where(WechatMiniNonce.id == nonce_row.id, WechatMiniNonce.used_at.is_(None))
        .values(used_at=now)
    )
    if consumed.rowcount != 1:
        db.rollback()
        raise WechatError(-1, "解锁凭证已使用，请重新打开页面后再试")

    code = _gen_ad_fail_code()
    db.add(
        WechatMiniAdFailCode(
            subject_hash=subject,
            unionid_hash=str(session.get("uh") or ""),
            mini_openid_hash=str(session.get("moh") or ""),
            binding_id=binding.id,
            day_key=day,
            code_hash=link_service.hmac_hex(code, "ad_fail_code"),
            code_hint=_ad_fail_code_hint(code),
            status="issued",
            ad_unit_id=(ad_unit_id_value or "").strip()[:64],
            scene=(scene or "").strip()[:32],
            error=(error or "").strip()[:200],
            ip_hash=link_service.hmac_hex(ip, "ip") if ip else "",
            ua_hash=link_service.hmac_hex(user_agent, "ua") if user_agent else "",
            expires_at=now + timedelta(seconds=_ad_fail_code_ttl()),
        )
    )
    db.commit()
    logger.info(
        f"签发广告失败码 subject={subject[:10]} binding={binding.id} uid={uid} "
        f"code_hint={_ad_fail_code_hint(code)} err={error[:80]}"
    )
    return {
        "already": False,
        "code": code,
        "expires_in": _ad_fail_code_ttl(),
        "binding_id": binding.id,
        "album_name": binding.album_name or "",
        "instructions": "在小程序广告加载失败或解锁请求失败时，复制该解锁码发送到公众号，即可收到免广告进入相册的卡片。",
    }


def handle_official_ad_fail_code(
    db: Session, account: WechatAccount, data: dict[str, Any]
) -> Optional[tuple[bool, str]]:
    """公众号文本消息核销广告失败码。

    返回 (是否已发送小程序卡片, 文字提示)；未命中失败码格式返回 None。
    """
    msg_type = str(data.get("MsgType") or "").lower()
    content = str(data.get("Content") or "").strip().upper()
    if msg_type != "text" or not _AD_FAIL_CODE_PATTERN.match(content):
        return None
    code = content
    openid = str(data.get("FromUserName") or "")
    unionid = str(data.get("UnionID") or "")
    sender_unionid_hash = link_service.hmac_hex(unionid, "unionid") if unionid else ""
    code_hash = link_service.hmac_hex(code, "ad_fail_code")
    now = shanghai_now()

    # 解锁码是仅在生成者小程序里可见的一次性凭证（30 分钟内有效、每日限额），
    # 订阅号拿不到 UnionID（user/info 48001，消息 XML 也不带 UnionID），
    # 因此直接按 code_hash 核销，再用码记录里的 subject/unionid 给对应小程序用户解锁。
    row = db.scalar(
        select(WechatMiniAdFailCode).where(WechatMiniAdFailCode.code_hash == code_hash)
    )
    if row is None:
        logger.info(
            f"广告失败码核销失败(未找到) openid={openid[:10]} unionid={sender_unionid_hash[:10]} "
            f"code_hint={_ad_fail_code_hint(code)}"
        )
        return False, "解锁码无效，请在小程序重新获取后再试。"
    subject_hash = str(row.subject_hash or row.unionid_hash or row.mini_openid_hash or "")
    owner_unionid_hash = str(row.unionid_hash or "")
    if row.status != "issued":
        logger.info(f"广告失败码核销失败(已使用) id={row.id} subject={subject_hash[:10]}")
        return False, "该解锁码已使用，请在小程序重新获取。"
    if row.expires_at <= now:
        logger.info(f"广告失败码核销失败(过期) id={row.id} subject={subject_hash[:10]}")
        return False, "解锁码已过期，请在小程序重新获取。"

    binding = db.get(WechatAlbumBinding, int(row.binding_id or 0))
    if binding is None:
        return False, "相册不存在或已下线，请稍后再试。"

    mini_user = None
    if owner_unionid_hash:
        mini_user = db.scalar(
            select(WechatMiniUser).where(WechatMiniUser.unionid_hash == owner_unionid_hash)
        )
    if mini_user is None and row.mini_openid_hash:
        mini_user = db.scalar(
            select(WechatMiniUser).where(
                WechatMiniUser.mini_openid_hash == str(row.mini_openid_hash or "")
            )
        )
    uid = int(mini_user.id) if mini_user is not None else 0
    day = link_service.day_key(now)

    from backend.app.services.wechat import mini_ads

    if mini_user is not None:
        if mini_ads.ad_views_remaining(db, uid) <= 0:
            return False, "今日看激励广告次数已达上限，请明天再试。"
    used_today = db.scalar(
        select(func.count())
        .select_from(WechatMiniUnlock)
        .where(
            WechatMiniUnlock.subject_hash == subject_hash,
            WechatMiniUnlock.day_key == day,
            WechatMiniUnlock.ad_unit_id.notin_(("privilege", "bonus", "direct")),
        )
    )
    existing = _today_unlock(db, subject_hash, binding.id)
    if existing is None and int(used_today or 0) >= _daily_limit():
        return False, "今日解锁次数已达上限，请明天再试。"

    ad_consumed = False
    if mini_user is not None:
        if not mini_ads.record_ad_view(db, uid):
            return False, "今日看激励广告次数已达上限，请明天再试。"
        ad_consumed = True

    consumed = db.execute(
        update(WechatMiniAdFailCode)
        .where(
            WechatMiniAdFailCode.id == row.id,
            WechatMiniAdFailCode.status == "issued",
        )
        .values(
            status="consumed",
            consumed_at=now,
            consumed_account_id=account.id,
            consumed_openid_hash=link_service.hmac_hex(openid, "openid") if openid else "",
        )
    )
    if consumed.rowcount != 1:
        db.rollback()
        if ad_consumed:
            mini_ads.release_ad_view(db, uid)
        return False, "该解锁码已使用，请在小程序重新获取。"

    if existing is None:
        db.add(
            WechatMiniUnlock(
                subject_hash=subject_hash,
                unionid_hash=owner_unionid_hash,
                mini_openid_hash=str(row.mini_openid_hash or ""),
                binding_id=binding.id,
                day_key=day,
                ad_unit_id="ad_fail_code",
                channel="ad_fail_code",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if ad_consumed:
                mini_ads.release_ad_view(db, uid)
    else:
        db.commit()

    logger.info(
        f"广告失败码核销成功 id={row.id} binding={binding.id} subject={subject_hash[:10]} "
        f"uid={uid} account={account.id} sender_unionid={sender_unionid_hash[:10]}"
    )

    from backend.app.services.wechat import album_reply

    card_sent = False
    try:
        card_sent = album_reply.send_miniapp_card(
            db, account, binding, openid, force=True
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"广告失败码发送小程序卡片异常 id={row.id}: {exc}")
        card_sent = False
    if card_sent:
        return True, ""
    name = binding.album_name or "该相册"
    return False, f"已解锁，请回到小程序首页进入相册「{name}」查看。"


def list_ad_fail_codes(
    db: Session,
    account_id: int,
    *,
    day_key: str = "",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """管理端查看广告失败码签发/核销记录（仅暴露掩码，不含明文码）。"""
    statement = (
        select(WechatMiniAdFailCode)
        .join(WechatAlbumBinding, WechatAlbumBinding.id == WechatMiniAdFailCode.binding_id)
        .where(WechatAlbumBinding.account_id == account_id)
    )
    if day_key:
        statement = statement.where(WechatMiniAdFailCode.day_key == day_key)
    statement = statement.order_by(WechatMiniAdFailCode.id.desc()).limit(max(1, min(int(limit or 100), 500)))
    rows = list(db.scalars(statement).all())
    subject_hashes = {str(row.subject_hash or "") for row in rows if row.subject_hash}
    user_by_subject: dict[str, WechatMiniUser] = {}
    if subject_hashes:
        for user in db.scalars(
            select(WechatMiniUser).where(
                or_(
                    WechatMiniUser.mini_openid_hash.in_(list(subject_hashes)),
                    WechatMiniUser.unionid_hash.in_(list(subject_hashes)),
                )
            )
        ).all():
            if user.mini_openid_hash:
                user_by_subject.setdefault(str(user.mini_openid_hash), user)
            if user.unionid_hash:
                user_by_subject.setdefault(str(user.unionid_hash), user)
    items: list[dict[str, Any]] = []
    for row in rows:
        binding = db.get(WechatAlbumBinding, int(row.binding_id or 0))
        user = user_by_subject.get(str(row.subject_hash or ""))
        items.append(
            {
                "id": row.id,
                "code_hint": row.code_hint,
                "status": row.status,
                "binding_id": row.binding_id,
                "album_name": (binding.album_name if binding is not None else "") or "",
                "day_key": row.day_key,
                "ad_unit_id": row.ad_unit_id,
                "scene": row.scene,
                "error": row.error,
                "subject": (row.subject_hash or "")[:10],
                "user_uid": str(user.uid or "") if user is not None else "",
                "user_nickname": str(user.nickname or "") if user is not None else "",
                "expires_at": row.expires_at.strftime("%Y-%m-%d %H:%M:%S") if row.expires_at else "",
                "consumed_at": row.consumed_at.strftime("%Y-%m-%d %H:%M:%S") if row.consumed_at else "",
                "created_at": row.created_at.strftime("%Y-%m-%d %H:%M:%S") if row.created_at else "",
            }
        )
    return items


def _touch_album_view(db: Session, session: dict[str, Any], binding_id: int) -> None:
    """小程序打开相册记一次浏览（用户×相册×日去重，visits 累加）。"""
    from backend.app.models import WechatMiniAlbumStay

    uid = int(session.get("uid") or 0)
    if not uid:
        return
    day = link_service.day_key()
    row = db.scalar(
        select(WechatMiniAlbumStay).where(
            WechatMiniAlbumStay.user_id == uid,
            WechatMiniAlbumStay.binding_id == binding_id,
            WechatMiniAlbumStay.channel == "miniapp",
            WechatMiniAlbumStay.day_key == day,
        )
    )
    if row is None:
        db.add(
            WechatMiniAlbumStay(
                user_id=uid,
                binding_id=binding_id,
                channel="miniapp",
                day_key=day,
                seconds=0,
                visits=1,
            )
        )
    else:
        row.visits = int(row.visits or 0) + 1
    db.commit()


def _mini_view_count(db: Session, binding_id: int) -> int:
    from backend.app.models import WechatMiniAlbumStay

    # 同一相册可能绑定到多个入口（小程序/浏览器），浏览次数需按相册合并，避免被拆分。
    album_id = db.scalar(
        select(WechatAlbumBinding.album_id).where(WechatAlbumBinding.id == binding_id)
    )
    binding_id_stmt = select(WechatAlbumBinding.id)
    if album_id:
        binding_id_stmt = binding_id_stmt.where(WechatAlbumBinding.album_id == album_id)
    else:
        binding_id_stmt = binding_id_stmt.where(WechatAlbumBinding.id == binding_id)
    total = db.scalar(
        select(func.coalesce(func.sum(WechatMiniAlbumStay.visits), 0)).where(
            WechatMiniAlbumStay.binding_id.in_(binding_id_stmt),
            WechatMiniAlbumStay.channel == "miniapp",
        )
    )
    return int(total or 0)


def heartbeat(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    uid = int(session.get("uid") or 0)
    if not uid:
        return {"ok": True, "online": False}
    db.execute(
        update(WechatMiniUser)
        .where(WechatMiniUser.id == uid)
        .values(last_seen_at=shanghai_now())
    )
    db.commit()
    return {"ok": True, "online": True, "last_seen_at": shanghai_now().isoformat()}


def live_status(db: Session) -> dict[str, Any]:
    """小程序实时状态与今日累计（在线 5 分钟心跳窗口）。"""
    from backend.app.models import WechatMiniAdView, WechatMiniAlbumStay

    now = shanghai_now()
    online_cutoff = now - timedelta(minutes=5)
    today = link_service.day_key()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)

    online_users = (
        db.scalar(
            select(func.count(func.distinct(WechatMiniUser.id))).where(
                WechatMiniUser.last_seen_at.is_not(None),
                WechatMiniUser.last_seen_at >= online_cutoff,
            )
        )
        or 0
    )
    album_view_users = (
        db.scalar(
            select(func.count(func.distinct(WechatMiniAlbumStay.user_id))).where(
                WechatMiniAlbumStay.day_key == today,
                WechatMiniAlbumStay.channel == "miniapp",
            )
        )
        or 0
    )
    ad_play_users = (
        db.scalar(
            select(func.count()).select_from(WechatMiniAdView).where(
                WechatMiniAdView.day_key == today
            )
        )
        or 0
    )
    ad_play_today = (
        db.scalar(
            select(func.coalesce(func.sum(WechatMiniAdView.count), 0)).where(
                WechatMiniAdView.day_key == today
            )
        )
        or 0
    )
    ad_play_total = (
        db.scalar(select(func.coalesce(func.sum(WechatMiniAdView.count), 0))) or 0
    )
    ad_users_total = (
        db.scalar(
            select(func.count(func.distinct(WechatMiniAdView.user_id)))
        )
        or 0
    )
    nonces_created = (
        db.scalar(
            select(func.count()).select_from(WechatMiniNonce).where(
                WechatMiniNonce.created_at >= day_start,
                WechatMiniNonce.created_at < day_end,
            )
        )
        or 0
    )
    nonces_used = (
        db.scalar(
            select(func.count()).select_from(WechatMiniNonce).where(
                WechatMiniNonce.used_at >= day_start,
                WechatMiniNonce.used_at < day_end,
            )
        )
        or 0
    )
    nonces_clicked = (
        db.scalar(
            select(func.count()).select_from(WechatMiniNonce).where(
                WechatMiniNonce.clicked_at >= day_start,
                WechatMiniNonce.clicked_at < day_end,
            )
        )
        or 0
    )
    completion_rate = round(nonces_used / nonces_created * 100, 1) if nonces_created else 0.0
    ad_ctr = round(nonces_clicked / nonces_created * 100, 1) if nonces_created else 0.0
    return {
        "online_users": int(online_users),
        "today_album_view_users": int(album_view_users),
        "today_ad_play_users": int(ad_play_users),
        "today_ad_play_count": int(ad_play_today),
        "total_ad_play_count": int(ad_play_total),
        "total_ad_play_users": int(ad_users_total),
        "today_completion_rate": completion_rate,
        "today_ad_ctr": ad_ctr,
        "refreshed_at": now.isoformat(),
    }


def record_album_stay(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    seconds: int,
    *,
    channel: str = "miniapp",
    scene: str = "",
) -> dict[str, Any]:
    from backend.app.models import WechatMiniAlbumStay

    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    uid = int(session.get("uid") or 0)
    if not uid:
        raise WechatError(-1, "登录状态已失效")
    amount = max(0, min(int(seconds or 0), 3600))
    if amount < 5:
        return {"ok": True, "seconds": 0}
    day = link_service.day_key()
    channel_key = "web" if str(channel) == "web" else "miniapp"
    row = db.scalar(
        select(WechatMiniAlbumStay).where(
            WechatMiniAlbumStay.user_id == uid,
            WechatMiniAlbumStay.binding_id == binding.id,
            WechatMiniAlbumStay.channel == channel_key,
            WechatMiniAlbumStay.day_key == day,
        )
    )
    if row is None:
        row = WechatMiniAlbumStay(
            user_id=uid,
            binding_id=binding.id,
            channel=channel_key,
            day_key=day,
            seconds=amount,
            visits=1,
        )
        db.add(row)
    else:
        row.seconds = int(row.seconds or 0) + amount
        row.visits = int(row.visits or 0) + 1
    db.commit()
    return {"ok": True, "seconds": amount, "channel": channel_key, "day_key": day}


def privileged_unlock(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    scene: str = "",
    link_token: str = "",
    qrcode_id: int = 0,
) -> dict[str, Any]:
    """用户组特权免广告解锁：按天限制次数，免观看激励视频。"""
    from backend.app.services.wechat import mini_growth

    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    _check_entry_scene(binding, scene)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    user_id = int(session.get("uid") or 0)
    now = shanghai_now()
    day = link_service.day_key(now)
    existing = _today_unlock(db, subject, binding.id)
    if existing is not None:
        db.commit()
        return {
            "already": True,
            "privilege": True,
            "source": "existing",
            **access(
                db,
                session,
                binding.id,
                link_token=link_token,
                qrcode_id=qrcode_id,
                scene=scene,
            ),
        }
    privileges = mini_growth.user_privileges(db, user_id)
    skip_ad = bool(privileges.get("skip_ad"))
    source = "privilege" if skip_ad else "bonus"
    remaining = -1
    if not skip_ad:
        bonus = mini_growth.unlock_bonus_total(db, user_id)
        if bonus <= 0:
            raise WechatError(-1, "没有可用的解锁次数，请观看广告解锁")
        remaining = bonus - 1
    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            unionid_hash=str(session.get("uh") or ""),
            mini_openid_hash=str(session.get("moh") or ""),
            binding_id=binding.id,
            link_id=source_link.id if source_link is not None else None,
            day_key=day,
            ad_unit_id=source,
            qrcode_id=source_qrcode_id or None,
            channel=source_channel or "",
        )
    )
    if source == "bonus" and not mini_growth.consume_unlock_bonus(db, user_id, 1):
        db.rollback()
        raise WechatError(-1, "解锁次数不足，请重新进入")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return {
            "already": True,
            "privilege": skip_ad,
            "source": source,
            **access(
                db,
                session,
                binding.id,
                link_token=link_token,
                qrcode_id=qrcode_id,
                scene=scene,
            ),
        }
    return {
        "already": False,
        "privilege": skip_ad,
        "source": source,
        "remaining": remaining,
        **access(
            db, session, binding.id, link_token=link_token, qrcode_id=qrcode_id
        ),
    }


def generate_unlock_url(
    db: Session,
    binding_id: int,
    *,
    force: bool = False,
    link_token: str = "",
    qrcode_id: int = 0,
    app: bool = False,
) -> str:
    binding = _binding(db, binding_id, allow_app_only=app)
    now = time.time()
    token = (link_token or "").strip()
    cache_key = (
        f"app:{binding.id}"
        if app
        else f"{binding.id}:{token}:{int(qrcode_id or 0)}"
    )
    cached = _URL_LINK_CACHE.get(cache_key)
    if not force and cached and cached[1] > now:
        return cached[0]
    if not force and _URL_LINK_FAIL_UNTIL.get(binding.id, 0) > now:
        raise WechatError(-1, "小程序链接生成失败，请稍后重试")
    account = resolve_account(db)
    if account is None:
        raise WechatError(-1, "小程序未启用或未配置")
    if app:
        day = link_service.day_key().replace("-", "")
        app_scene = f"a{binding.id}.{day}"
        query = (
            f"bindingId={binding.id}"
            f"&name={quote(binding.album_name or '', safe='')}"
            f"&scene={quote(app_scene, safe='')}"
            f"&from=app"
        )
    else:
        query = f"bindingId={binding.id}&name={quote(binding.album_name or '', safe='')}&scene=link"
        if token:
            query += f"&lt={quote(token, safe='')}"
        if qrcode_id:
            query += f"&qid={int(qrcode_id)}"
    try:
        payload = mini_client.request(
            "POST",
            "/wxa/generate_urllink",
            json_body={
                "path": "pages/unlock/unlock",
                "query": query,
                "expire_type": 0,
                "expire_interval": 86400,
                "env_version": "release",
            },
            account=account,
        )
    except Exception:
        _URL_LINK_FAIL_UNTIL[binding.id] = now + 300
        raise
    url = str(payload.get("url_link") or "")
    if not url:
        _URL_LINK_FAIL_UNTIL[binding.id] = now + 300
        raise WechatError(-1, "微信未返回小程序链接")
    _URL_LINK_FAIL_UNTIL.pop(binding.id, None)
    _URL_LINK_CACHE[cache_key] = (url, now + 3500)
    return url


_HOME_URL_CACHE: dict[str, tuple[str, float]] = {}
_HOME_URL_FAIL_UNTIL: dict[str, float] = {}
_PAGE_URL_LINK_CACHE: dict[str, tuple[str, float]] = {}
_PAGE_URL_LINK_FAIL_UNTIL: dict[str, float] = {}


def page_url_link(db: Session, path: str, query: str = "", app_id: str = "") -> str:
    """生成指定小程序页面的 URL Link，缓存 1 小时；失败返回空串。"""
    if not enabled(db, app_id):
        return ""
    account_id = appid(db, app_id)
    clean_path = (path or "").strip().lstrip("/")
    if not clean_path or "?" in clean_path:
        return ""
    clean_query = (query or "").strip()
    cache_key = f"{account_id}:{clean_path}:{clean_query}"
    now = time.time()
    cached = _PAGE_URL_LINK_CACHE.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]
    if _PAGE_URL_LINK_FAIL_UNTIL.get(cache_key, 0) > now:
        return ""
    try:
        payload = mini_client.request(
            "POST",
            "/wxa/generate_urllink",
            json_body={
                "path": clean_path,
                "query": clean_query,
                "expire_type": 0,
                "env_version": "release",
            },
            account=_candidate_account(db, app_id),
        )
    except Exception:
        _PAGE_URL_LINK_FAIL_UNTIL[cache_key] = now + 600
        logger.warning(f"小程序页面链接生成失败 path={clean_path}")
        return ""
    url = str(payload.get("url_link") or "")
    if not url:
        _PAGE_URL_LINK_FAIL_UNTIL[cache_key] = now + 600
        return ""
    _PAGE_URL_LINK_FAIL_UNTIL.pop(cache_key, None)
    _PAGE_URL_LINK_CACHE[cache_key] = (url, now + 3600)
    return url


def home_url(db: Session) -> str:
    """生成打开小程序首页的 URL Link，缓存 1 小时；未配置小程序时返回空串。"""
    if not enabled(db):
        return ""
    app_id = appid(db)
    now = time.time()
    cached = _HOME_URL_CACHE.get(app_id)
    if cached and cached[1] > now:
        return cached[0]
    if _HOME_URL_FAIL_UNTIL.get(app_id, 0) > now:
        return ""
    account = _candidate_account(db)
    try:
        payload = mini_client.request(
            "POST",
            "/wxa/generate_urllink",
            json_body={
                "path": "pages/index/index",
                "query": "",
                "expire_type": 0,
                "env_version": "release",
            },
            account=account,
        )
    except Exception:
        _HOME_URL_FAIL_UNTIL[app_id] = now + 3600
        logger.warning(f"小程序首页链接生成失败 app_id={app_id}")
        return ""
    url = str(payload.get("url_link") or "")
    if not url:
        _HOME_URL_FAIL_UNTIL[app_id] = now + 3600
        return ""
    _HOME_URL_FAIL_UNTIL.pop(app_id, None)
    _HOME_URL_CACHE[app_id] = (url, now + 3600)
    return url


def status(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    from backend.app.services.wechat import notifications as notify_service

    user = db.get(WechatMiniUser, int(session.get("uid") or 0))
    notification_templates = notify_service.mini_notification_templates(db)
    account_ids = unionid_account_ids(db, str(session.get("uh") or ""))
    return {
        "unionid_bound": bool(account_ids),
        "account_ids": account_ids,
        "notification_templates": notification_templates,
        "review_template_id": notification_templates.get("review") or "",
        "subscribe_consents": notify_service.mini_consents_for_session(db, session),
        "profile": _profile_payload(db, user),
        "is_reviewer": bool(user and user.is_reviewer),
        "albums": list_albums(db, session),
    }


PROFILE_NICKNAME_MAX = 32


def _profile_payload(db: Session, user: Optional[WechatMiniUser]) -> dict[str, Any]:
    if user is None:
        return {
            "nickname": "",
            "avatar_url": "",
            "background_url": "",
            "uid": "",
            "created_at": "",
            "birth_days": 0,
            "groups": [],
            "active_group": None,
            "official_follow": [],
            "custom_fields": [],
            "profile_complete": False,
            "privileges": {
                "skip_ad": False,
                "daily_extra": 0,
                "point_multiplier": 1.0,
                "badge": "",
                "badges": [],
            },
            "avatar_frame": None,
            "medal_count": 0,
        }
    created_at = user.created_at
    birth_days = 0
    created_label = ""
    if created_at is not None:
        if created_at.tzinfo is not None:
            created_at = created_at.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
        created_label = created_at.strftime("%Y-%m-%d %H:%M")
        birth_days = max(0, (shanghai_now() - created_at).days)
    from backend.app.services.wechat import mini_growth, mini_profile, mini_style

    privileges = mini_growth.user_privileges(db, user.id)
    groups = privileges.pop("groups", [])
    active_group = next((group for group in groups if group.get("active")), None)
    try:
        avatar_frame = mini_style.frame_for_profile(db, user)
        medal_count = len(mini_style.evaluate_medals(db, user))
    except Exception:
        db.rollback()
        avatar_frame = None
        medal_count = 0
    return {
        "nickname": user.nickname or _default_nickname(db, user),
        "avatar_url": user.avatar_url or "",
        "background_url": user.background_url or "",
        "uid": user.uid or "",
        "qq": user.qq or "",
        "has_password": bool(user.password_hash),
        "created_at": created_label,
        "birth_days": birth_days,
        "groups": groups,
        "active_group": active_group,
        "official_follow": mini_growth.official_follows(db, user),
        "custom_fields": mini_profile.user_custom_fields(db, user),
        "profile_complete": mini_profile.profile_complete(db, user.id),
        "privileges": privileges,
        "avatar_frame": avatar_frame,
        "medal_count": medal_count,
    }


def _default_nickname(db: Session, user: WechatMiniUser) -> str:
    """用户未自定义昵称时，回落到后台备注或公众号/小程序侧昵称。"""
    externals: list[str] = []
    if user.unionid_hash:
        externals.append(identity.unionid_external(user.unionid_hash))
    if user.mini_openid_hash:
        externals.append(
            identity.channel_external(identity.SOURCE_MINI, 0, user.mini_openid_hash)
        )
    if externals:
        remark = db.execute(
            select(UnifiedUser.display_name)
            .join(UnifiedUserLink, UnifiedUserLink.unified_id == UnifiedUser.id)
            .join(UnifiedUserAction, UnifiedUserAction.source_uid == UnifiedUser.uid)
            .where(
                UnifiedUserLink.external_id.in_(externals),
                UnifiedUserAction.action == "rename",
                UnifiedUser.display_name.is_not(None),
                UnifiedUser.display_name != "",
            )
            .limit(1)
        ).scalar()
        if remark:
            return str(remark)

    conditions = []
    if user.mini_openid_hash:
        conditions.append(WechatSubscriber.openid_hash == user.mini_openid_hash)
    if user.unionid_hash:
        conditions.append(WechatSubscriber.unionid_hash == user.unionid_hash)
    if not conditions:
        return ""
    rows = list(
        db.scalars(
            select(WechatSubscriber).where(
                or_(*conditions),
                WechatSubscriber.nickname.is_not(None),
                WechatSubscriber.nickname != "",
            )
        ).all()
    )
    if not rows:
        return ""
    ordered = sorted(
        rows,
        key=lambda row: (
            row.channel != "official",
            -(row.last_seen_at.timestamp() if row.last_seen_at else 0.0),
        ),
    )
    return (ordered[0].nickname or "").strip()


def _require_mini_user(db: Session, session: dict[str, Any]) -> WechatMiniUser:
    user = db.get(WechatMiniUser, int(session.get("uid") or 0))
    if user is None:
        raise WechatError(-1, "请重新登录")
    return user


def _sync_subscriber_profile(db: Session, user: WechatMiniUser) -> None:
    if not user.mini_openid_hash:
        return
    row = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == user.mini_openid_hash,
        )
    )
    if row is None:
        return
    # 昵称以小程序资料为准，允许清空；头像只在有新地址时覆盖。
    row.nickname = (user.nickname or "")[:128]
    if user.avatar_url:
        row.avatar = user.avatar_url


def profile(db: Session, session: dict[str, Any]) -> dict[str, str]:
    return _profile_payload(db, _require_mini_user(db, session))


def update_profile(
    db: Session,
    session: dict[str, Any],
    nickname: Optional[str] = None,
    custom_fields: Optional[dict[str, Any]] = None,
    qq: Optional[str] = None,
    password: Optional[str] = None,
    old_password: Optional[str] = None,
) -> dict[str, Any]:
    from backend.app.core.security import hash_password, verify_password
    from backend.app.services.wechat import mini_profile

    user = _require_mini_user(db, session)
    if nickname is not None:
        user.nickname = (nickname or "").strip()[:PROFILE_NICKNAME_MAX]
        _sync_subscriber_profile(db, user)
    if qq is not None:
        qq_value = re.sub(r"\s+", "", qq or "").strip()[:32]
        if qq_value and not re.fullmatch(r"\d{5,20}", qq_value):
            raise WechatError(-1, "QQ 号须为 5-20 位数字")
        if qq_value:
            taken = db.scalar(
                select(WechatMiniUser.id).where(
                    WechatMiniUser.qq == qq_value,
                    WechatMiniUser.id != user.id,
                )
            )
            if taken is not None:
                raise WechatError(-1, "该 QQ 号已被其他账号使用")
        user.qq = qq_value or None
    if password is not None:
        password_value = password or ""
        if password_value and len(password_value) < 6:
            raise WechatError(-1, "密码至少 6 位")
        if password_value:
            if user.password_hash:
                if not old_password or not verify_password(old_password, user.password_hash):
                    raise WechatError(-1, "原密码不正确")
            user.password_hash = hash_password(password_value)
        elif old_password is not None:
            if user.password_hash and not verify_password(old_password, user.password_hash):
                raise WechatError(-1, "原密码不正确")
            user.password_hash = ""
    if custom_fields is not None:
        try:
            mini_profile.save_values(db, user, custom_fields)
        except ValueError as exc:
            db.rollback()
            raise WechatError(-1, str(exc))
    db.commit()
    db.refresh(user)
    return _profile_payload(db, user)


def update_avatar(db: Session, session: dict[str, Any], content: bytes) -> dict[str, str]:
    from backend.app.services.b2_direct import b2_direct_enabled, put_bytes
    from backend.app.services.wechat import mini_assets

    user = _require_mini_user(db, session)
    try:
        # 先用既有校验逻辑检查图片合法性与规范格式（不落本地盘）
        saved = mini_assets.validate_image(content)
    except mini_assets.AssetError as exc:
        raise WechatError(-1, str(exc)) from exc
    if not b2_direct_enabled():
        raise WechatError(-1, "上传服务暂不可用，请稍后重试")
    file_name = saved["file_name"]
    object_key = f"mini/avatar/{user.id}/{file_name}"
    try:
        url = put_bytes(object_key, saved["content"], saved["content_type"])
    except Exception:
        raise WechatError(-1, "头像上传失败，请稍后重试")
    user.avatar_url = url
    _sync_subscriber_profile(db, user)
    db.commit()
    db.refresh(user)
    return {"avatar_url": user.avatar_url}


def update_background(db: Session, session: dict[str, Any], content: bytes) -> dict[str, str]:
    from backend.app.services.b2_direct import b2_direct_enabled, put_bytes
    from backend.app.services.wechat import mini_assets

    user = _require_mini_user(db, session)
    try:
        saved = mini_assets.validate_image(content)
    except mini_assets.AssetError as exc:
        raise WechatError(-1, str(exc)) from exc
    if not b2_direct_enabled():
        raise WechatError(-1, "上传服务暂不可用，请稍后重试")
    object_key = f"mini/background/{user.id}/{saved['file_name']}"
    try:
        url = put_bytes(object_key, saved["content"], saved["content_type"])
    except Exception:
        raise WechatError(-1, "背景上传失败，请稍后重试")
    user.background_url = url
    db.commit()
    db.refresh(user)
    return {"background_url": user.background_url}


def clear_background(db: Session, session: dict[str, Any]) -> dict[str, str]:
    user = _require_mini_user(db, session)
    user.background_url = ""
    db.commit()
    return {"background_url": ""}


_REVIEW_EMAIL_RE = re.compile(r"^mini-(\d+)(?:-(\d+))?@wechat\.local$")


def review_callback(
    db: Session,
    *,
    album_id: str = "",
    image_id: str = "",
    image_name: str = "",
    status: str = "",
    reason: str = "",
    uploader_email: str = "",
) -> dict[str, Any]:
    """STB 审核完成后回传：按上传邮箱定位小程序用户，已授权时发送审核结果。"""
    from backend.app.services.wechat import notifications as notify_service

    match = _REVIEW_EMAIL_RE.match((uploader_email or "").strip())
    if match is None:
        return {"ok": True, "sent": False, "reason": "legacy_upload"}
    binding_id = int(match.group(1))
    user_id = int(match.group(2) or 0)
    if not user_id:
        return {"ok": True, "sent": False, "reason": "legacy_upload"}
    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None:
        return {"ok": True, "sent": False, "reason": "binding_missing"}
    if album_id and str(binding.album_id) != str(album_id):
        return {"ok": True, "sent": False, "reason": "binding_mismatch"}
    record = None
    if image_id:
        record = db.scalar(
            select(WechatMiniUpload).where(
                WechatMiniUpload.album_id == str(binding.album_id),
                WechatMiniUpload.image_id == str(image_id),
            )
        )
    if record is not None:
        record.status = "approved" if status == "approved" else "rejected"
        record.reason = (reason or "")[:255]
        record.reviewed_at = shanghai_now()
        db.commit()
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return {"ok": True, "sent": False, "reason": "user_missing"}
    subscriber = db.scalar(
        select(WechatSubscriber).where(
            WechatSubscriber.channel == "mini",
            WechatSubscriber.account_id == 0,
            WechatSubscriber.openid_hash == user.mini_openid_hash,
        )
    )
    if subscriber is None:
        return {"ok": True, "sent": False, "reason": "subscriber_missing"}
    template_id = notify_service.mini_review_template_id(db)
    if not template_id:
        return {"ok": True, "sent": False, "reason": "template_missing"}
    consent = db.scalar(
        select(WechatSubscribeConsent).where(
            WechatSubscribeConsent.subscriber_id == subscriber.id,
            WechatSubscribeConsent.template_id == template_id,
            WechatSubscribeConsent.status == "accept",
            WechatSubscribeConsent.quota > 0,
        )
    )
    if consent is None:
        return {"ok": True, "sent": False, "reason": "not_consented"}
    result = notify_service.send_mini_review_result(
        db,
        subscriber=subscriber,
        binding=binding,
        template_id=template_id,
        status=status,
        image_name=image_name,
        reason=reason,
    )
    return {"ok": True, **result}


_HOTLINK_SUFFIXES = (".sinaimg.cn", ".sinaimg.com", ".weibo.com", ".weibocdn.com", ".mwfb.cn")


def _absolute(value: str, base: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if raw.startswith("/") and base:
        return f"{base}{raw}"
    return raw


def _asset_display(asset: NoteAsset) -> str:
    if asset.local_path:
        return sign_media_url(asset.local_path)
    host = (urlparse(asset.url or "").hostname or "").lower()
    if asset.url and any(host.endswith(suffix) for suffix in _HOTLINK_SUFFIXES):
        return sign_remote_image_url(asset.url)
    return asset.url or ""


def _thumb_url(base: str, url: str, platform: str, width: int = 1080) -> str:
    if not base or not url:
        return url
    return f"{base}/api/notes/assets/thumb?url={quote(url, safe='')}&w={width}&platform={quote(platform or '')}"


def _raw_cover(note: Note) -> str:
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    value = raw.get("cover_url") or raw.get("cover") or ""
    if isinstance(value, dict):
        value = value.get("url") or value.get("url_default") or ""
    return str(value or "")


def note_detail(
    db: Session,
    session: dict[str, Any],
    note_id: int,
    *,
    app_id: str = "",
) -> dict[str, Any]:
    user = db.get(WechatMiniUser, int(session.get("uid") or 0))
    account = db.get(WechatAccount, user.account_id) if user and user.account_id else resolve_account(db, app_id)
    if account is None:
        raise WechatError(-1, "小程序账号未配置")
    note = db.scalar(
        select(Note).where(
            Note.id == int(note_id),
            Note.user_id == account.user_id,
            Note.deleted_at.is_(None),
        )
    )
    if note is None:
        raise WechatError(-1, "笔记不存在或已删除")
    assets = db.scalars(
        select(NoteAsset)
        .where(
            NoteAsset.note_id == note.id,
            NoteAsset.deleted_at.is_(None),
            NoteAsset.private_at.is_(None),
        )
        .order_by(NoteAsset.sort_order.asc(), NoteAsset.id.asc())
    ).all()
    base = link_service.public_base()
    images: list[dict[str, str]] = []
    video = ""
    video_poster = ""
    for asset in assets:
        display = _asset_display(asset)
        if not display:
            continue
        absolute = _absolute(display, base)
        if not absolute:
            continue
        if asset.asset_type == "video" and not video:
            video = absolute
            continue
        if asset.asset_type != "image":
            continue
        images.append({
            "url": absolute,
            "thumb": _thumb_url(base, absolute, note.platform, 1080),
        })
    cover = _raw_cover(note)
    if video:
        video_poster = _thumb_url(base, _absolute(cover, base), note.platform, 1080) if cover else ""
    raw = note.raw_json if isinstance(note.raw_json, dict) else {}
    tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    return {
        "id": note.id,
        "title": note.title or "",
        "content": note.content or "",
        "author_name": note.author_name or "",
        "platform": note.platform or "",
        "note_url": str(raw.get("note_url") or ""),
        "images": images,
        "video": video,
        "video_poster": video_poster,
        "cover": images[0]["url"] if images else (_thumb_url(base, _absolute(cover, base), note.platform, 1080) if cover else ""),
        "tags": [str(tag) for tag in tags if tag],
    }


def my_uploads(db: Session, session: dict[str, Any], limit: int = 50) -> dict[str, Any]:
    """返回当前用户通过小程序提交的上传记录与审核状态。"""
    subject = _session_subject(session)
    rows = db.scalars(
        select(WechatMiniUpload)
        .where(WechatMiniUpload.subject_hash == subject)
        .order_by(WechatMiniUpload.id.desc())
        .limit(max(1, min(100, limit)))
    ).all()
    from backend.app.services.wechat.sources import _thumb_proxy_url

    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/") or link_service.public_base()
    items = []
    for row in rows:
        absolute_thumb = _absolute_asset(row.thumb)
        items.append({
            "id": row.id,
            "album_id": row.album_id,
            "album_name": row.album_name,
            "image_id": row.image_id,
            "filename": row.filename,
            "thumb": _thumb_proxy_url(absolute_thumb, api_base) or absolute_thumb,
            "status": row.status,
            "reason": row.reason,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        })
    pending = sum(1 for item in items if item["status"] == "pending")
    return {"items": items, "pending": pending, "total": len(items)}


APP_ADMIN_SESSION: dict[str, Any] = {"uid": 0, "sh": "", "uh": "", "app_admin": True}


def admin_guard(db: Session, session: dict[str, Any]) -> Optional[WechatMiniUser]:
    """小程序审核员由后台显式授权，绑定账号本身不授予审核权限。

    APP 管理端使用独立的 JWT 管理员鉴权，传入 APP_ADMIN_SESSION 跳过小程序审核员校验。
    """
    if session.get("app_admin"):
        return None
    user = db.get(WechatMiniUser, int(session.get("uid") or 0))
    if user is None or not user.is_reviewer:
        raise WechatError(-1, "当前账号无审核权限")
    return user


def admin_review_mode_info(
    db: Session, session: dict[str, Any], *, app_id: str = ""
) -> dict[str, Any]:
    """查询审核模式状态（仅管理员）。"""
    admin_guard(db, session)
    account = resolve_account(db, app_id)
    if account is None:
        raise WechatError(-1, "小程序账号不存在")
    review_version = str(account.review_version or "")
    return {
        "review_version": review_version,
        "active": bool(review_version),
        "account_name": account.name or "",
    }


def admin_review_mode_set(
    db: Session, session: dict[str, Any], *, app_id: str = "", review_version: str = ""
) -> dict[str, Any]:
    """开启/关闭审核模式（仅管理员）：写入当前客户端版本或清空。"""
    admin_guard(db, session)
    account = resolve_account(db, app_id)
    if account is None:
        raise WechatError(-1, "小程序账号不存在")
    value = str(review_version or "").strip()[:32]
    if value and not re.fullmatch(r"[0-9A-Za-z._-]{1,32}", value):
        raise WechatError(-1, "版本号格式不正确")
    account.review_version = value
    db.commit()
    db.refresh(account)
    return {
        "review_version": value,
        "active": bool(value),
        "account_name": account.name or "",
    }


def _local_r2_review_items(db: Session, status: str, limit: int) -> list[dict[str, Any]]:
    """直传 R2 的上传记录不进 STB 审核队列，从本地表读取。"""
    from backend.app.services.wechat.sources import _thumb_proxy_url

    rows = db.scalars(
        select(WechatMiniUpload)
        .where(
            WechatMiniUpload.status == status,
            WechatMiniUpload.image_id.like("r2-%"),
        )
        .order_by(WechatMiniUpload.id.desc())
        .limit(limit)
    ).all()
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/") or link_service.public_base()
    items: list[dict[str, Any]] = []
    for row in rows:
        absolute_thumb = _absolute_asset(row.thumb)
        thumb = _thumb_proxy_url(absolute_thumb, api_base) or absolute_thumb
        items.append(
            {
                "album_id": row.album_id,
                "album_name": row.album_name,
                "image_id": row.image_id,
                "name": row.filename,
                "thumb": thumb,
                "url": thumb,
                "status": row.status,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "source": "mini_r2",
            }
        )
    return items


def _admin_review_raw(
    db: Session, subject: str, status: str, limit: int = 100
) -> tuple[list[dict[str, Any]], int]:
    """拉取某状态下的审核记录（STB + 本地 R2），返回 (items, STB 总数)。"""
    from backend.app.api.stb_admin import tourist_uploads

    from backend.app.services.wechat import sources as stb_sources

    limit = max(1, min(100, limit))
    data = tourist_uploads(status=status, page=1, limit=limit)
    images = data.get("images") if isinstance(data, dict) else []
    base = stb_sources.stb_public_base()
    own_image_ids = set(
        db.scalars(
            select(WechatMiniUpload.image_id).where(
                WechatMiniUpload.subject_hash == subject,
                WechatMiniUpload.image_id != "",
            )
        ).all()
    )
    items = _local_r2_review_items(db, status, limit)
    for image in images or []:
        uploader = str(image.get("uploaderEmail") or "")
        if not uploader.startswith("mini-"):
            continue
        image_id = str(image.get("_id") or "")
        if status == "pending" and image_id in own_image_ids:
            continue
        album = image.get("album") or {}
        thumb = _absolute_asset(stb_sources._stb_display_url(image.get("thumb"), base)[0])
        url = _absolute_asset(stb_sources._stb_display_url(image.get("url"), base)[0])
        items.append(
            {
                "album_id": str(album.get("_id") or ""),
                "album_name": str(album.get("name") or ""),
                "image_id": image_id,
                "name": str(image.get("name") or ""),
                "thumb": thumb,
                "url": url,
                "status": str(image.get("status") or ""),
                "created_at": image.get("createdAt"),
            }
        )
    remote_total = int(data.get("total") or 0) if isinstance(data, dict) else 0
    return items, remote_total


def _review_match(
    item: dict[str, Any],
    *,
    keyword: str,
    album_id: str,
    date_from: str,
    date_to: str,
) -> bool:
    if album_id and str(item.get("album_id") or "") != album_id:
        return False
    if keyword:
        haystack = " ".join(
            str(item.get(field) or "")
            for field in ("name", "album_name", "album_id", "image_id")
        ).lower()
        if keyword.strip().lower() not in haystack:
            return False
    day = str(item.get("created_at") or "")[:10]
    if date_from and (not day or day < date_from):
        return False
    if date_to and (not day or day > date_to):
        return False
    return True


def admin_review_queue(
    db: Session,
    session: dict[str, Any],
    *,
    status: str = "pending",
    page: int = 1,
    limit: int = 20,
    album_id: str = "",
    keyword: str = "",
    date_from: str = "",
    date_to: str = "",
) -> dict[str, Any]:
    admin_guard(db, session)
    subject = _session_subject(session)
    items, remote_total = _admin_review_raw(db, subject, status, 100)
    albums: dict[str, str] = {}
    for row in items:
        aid = str(row.get("album_id") or "")
        if aid and aid not in albums:
            albums[aid] = str(row.get("album_name") or aid)
    filtered = [
        row
        for row in items
        if _review_match(
            row,
            keyword=keyword,
            album_id=album_id,
            date_from=date_from,
            date_to=date_to,
        )
    ]
    filtering = bool(album_id or keyword or date_from or date_to)
    if filtering:
        total = len(filtered)
    else:
        total = remote_total + len(_local_r2_review_items(db, status, 100))
        total = max(total, len(items))
    start = (max(1, page) - 1) * max(1, limit)
    return {
        "items": filtered[start : start + max(1, limit)],
        "total": total,
        "albums": [{"id": key, "name": name} for key, name in albums.items()],
    }


def admin_review_stats(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    admin_guard(db, session)
    subject = _session_subject(session)
    counts: dict[str, int] = {}
    for status in ("pending", "approved", "rejected"):
        items, remote_total = _admin_review_raw(db, subject, status, 100)
        local_count = len(_local_r2_review_items(db, status, 100))
        counts[status] = max(remote_total + local_count, len(items))
    return counts


def admin_review_batch(
    db: Session,
    session: dict[str, Any],
    *,
    items: list[dict[str, Any]],
    action: str,
    reason: str = "",
) -> dict[str, Any]:
    admin_guard(db, session)
    if action not in ("approve", "reject"):
        raise WechatError(-1, "无效的审核动作")
    success = 0
    failed: list[dict[str, Any]] = []
    for raw in items or []:
        album_id = str(raw.get("album_id") or "")
        image_id = str(raw.get("image_id") or "")
        if not album_id or not image_id:
            failed.append({"album_id": album_id, "image_id": image_id, "error": "缺少相册或图片"})
            continue
        try:
            admin_review_upload(
                db,
                session,
                album_id=album_id,
                image_id=image_id,
                action=action,
                reason=reason,
            )
            success += 1
        except WechatError as exc:
            failed.append({"album_id": album_id, "image_id": image_id, "error": exc.message})
        except Exception as exc:  # noqa: BLE001
            failed.append({"album_id": album_id, "image_id": image_id, "error": str(exc)})
    return {"ok": True, "success": success, "failed": failed, "action": action}


def admin_review_upload(
    db: Session,
    session: dict[str, Any],
    *,
    album_id: str,
    image_id: str,
    action: str,
    reason: str = "",
) -> dict[str, Any]:
    from backend.app.api.stb_admin import review_tourist_upload

    admin_guard(db, session)
    if action not in ("approve", "reject"):
        raise WechatError(-1, "无效的审核动作")
    if not album_id or not image_id:
        raise WechatError(-1, "缺少相册或图片")
    record = db.scalar(
        select(WechatMiniUpload).where(
            WechatMiniUpload.album_id == str(album_id),
            WechatMiniUpload.image_id == str(image_id),
        )
    )
    if record is not None and record.subject_hash == _session_subject(session):
        raise WechatError(-1, "不能审核自己上传的图片")
    is_r2_local = str(image_id).startswith("r2-")
    if is_r2_local:
        if record is None:
            raise WechatError(-1, "未找到该上传记录")
        result: dict[str, Any] = {}
    else:
        payload = {"reason": reason} if action == "reject" and reason else {}
        result = review_tourist_upload(album_id=album_id, image_id=image_id, action=action, payload=payload)
    notification: dict[str, Any] = {}
    if record is not None:
        previous = record.status
        record.status = "approved" if action == "approve" else "rejected"
        record.reason = (reason or "")[:255]
        record.reviewed_at = shanghai_now()
        if action == "approve" and previous != "approved" and record.mini_user_id:
            from backend.app.services.wechat import mini_growth

            user = db.get(WechatMiniUser, record.mini_user_id)
            config = mini_growth.get_config(db, user.account_id if user else 0)
            awarded = mini_growth.apply_point_multiplier(
                db, record.mini_user_id, int(config.get("upload_points") or 0)
            )
            if awarded > 0:
                mini_growth.add_points(db, record.mini_user_id, awarded, "上传通过奖励")
        db.commit()
        if is_r2_local and record.mini_user_id and record.status != previous:
            try:
                from backend.app.services.wechat import notifications as notify_service

                uploader = db.get(WechatMiniUser, record.mini_user_id)
                binding = db.get(WechatAlbumBinding, record.binding_id)
                if uploader is not None and binding is not None:
                    notification = notify_service.notify_mini_review_result_for_user(
                        db,
                        user=uploader,
                        binding=binding,
                        status=record.status,
                        image_name=record.filename or "",
                        reason=reason or "",
                    )
            except Exception as exc:  # noqa: BLE001 - 通知失败不能影响审核结果
                logger.warning("mini review notify failed upload={} err={}", record.id, exc)
    return {
        "ok": True,
        "action": action,
        "result": result if isinstance(result, dict) else {},
        "notified": bool(notification.get("sent")),
        "notify": notification,
    }


# ---------------------------------------------------------------------------
# 小程序管理后台：相册共享设置与属主管理
# ---------------------------------------------------------------------------

_ALBUM_OBJECT_ID = re.compile(r"^[0-9a-fA-F]{24}$")


def _admin_binding(
    db: Session, session: dict[str, Any], binding_id: int
) -> WechatAlbumBinding:
    admin_guard(db, session)
    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None:
        raise WechatError(-1, "相册绑定不存在")
    return binding


def _binding_admin_item(binding: WechatAlbumBinding, share_enabled: bool = True) -> dict[str, Any]:
    return {
        "id": binding.id,
        "account_id": binding.account_id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "keyword": binding.keyword,
        "match_type": binding.match_type,
        "priority": binding.priority,
        "link_mode": binding.link_mode,
        "date_mode": binding.date_mode,
        "enabled": bool(binding.enabled),
        "searchable": bool(binding.searchable),
        "search_visible": bool(binding.search_visible),
        "in_wechat_browsing": bool(binding.in_wechat_browsing),
        "unlock_open_mode": binding.unlock_open_mode or "miniapp",
        "account_scope": binding.account_scope or "single",
        "group_ids": list(binding.group_ids or []),
        "ad_exempt_group_ids": list(binding.ad_exempt_group_ids or []),
        "ad_enabled": bool(binding.ad_enabled),
        "code_enabled": bool(binding.code_enabled),
        "entry_scenes": binding.entry_scenes or "",
        "clients": binding.clients or "",
        "access_mode": binding.access_mode or "any",
        "app_only": bool(binding.app_only),
        "photo_api_base": getattr(binding, "photo_api_base", "") or "",
        "photo_api_mode": getattr(binding, "photo_api_mode", "off") or "off",
        "share_enabled": bool(share_enabled),
        "share_url": link_service.album_base(binding),
    }


def _stb_album_info(binding: WechatAlbumBinding) -> dict[str, Any]:
    from backend.app.api.stb_admin import _call

    try:
        data = _call(
            "POST",
            "/api/admin/albums",
            json={"page": 1, "limit": 100, "name": binding.album_name or ""},
        )
    except Exception:  # noqa: BLE001
        return {}
    albums = data.get("albums") if isinstance(data, dict) else []
    match: Optional[dict[str, Any]] = None
    for album in albums or []:
        if isinstance(album, dict) and str(album.get("_id") or "") == binding.album_id:
            match = album
            break
    if not isinstance(match, dict):
        return {}
    cover = match.get("coverImage") if isinstance(match.get("coverImage"), dict) else {}
    fallback = match.get("coverFallback") if isinstance(match.get("coverFallback"), dict) else {}
    cover_src = (cover or {}).get("thumb") or (cover or {}).get("url") or (fallback or {}).get("thumb") or (fallback or {}).get("url") or ""
    return {
        "name": str(match.get("name") or ""),
        "permission": str(match.get("permission") or "public"),
        "allow_tourist_upload": bool(match.get("allowTouristUpload")),
        "domain_slug": str(match.get("domainSlug") or ""),
        "cover_url": _absolute_asset(cover_src),
        "image_count": int(match.get("imageCount") or 0),
    }


def admin_bindings(
    db: Session, session: dict[str, Any], *, keyword: str = ""
) -> dict[str, Any]:
    admin_guard(db, session)
    statement = select(WechatAlbumBinding).order_by(
        WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id.desc()
    )
    kw = (keyword or "").strip()
    if kw:
        like = f"%{kw}%"
        statement = statement.where(
            or_(
                WechatAlbumBinding.album_name.like(like),
                WechatAlbumBinding.album_id.like(like),
                WechatAlbumBinding.keyword.like(like),
            )
        )
    rows = db.scalars(statement.limit(200)).all()
    share_map = album_share.share_enabled_map(db, [row.album_id for row in rows])
    return {"items": [_binding_admin_item(row, share_map.get(row.album_id, True)) for row in rows]}


def admin_binding_detail(
    db: Session, session: dict[str, Any], binding_id: int
) -> dict[str, Any]:
    binding = _admin_binding(db, session, binding_id)
    item = _binding_admin_item(binding, album_share.is_share_enabled(db, binding.album_id))
    item["album"] = _stb_album_info(binding)
    return item


def admin_binding_update(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    binding = _admin_binding(db, session, binding_id)
    data = dict(payload or {})
    share_enabled = data.pop("share_enabled", None)
    if data.get("album_name") is not None:
        binding.album_name = str(data["album_name"]).strip()[:128]
    if data.get("keyword") is not None:
        binding.keyword = str(data["keyword"]).strip()[:64]
    if data.get("match_type") in ("exact", "contains"):
        binding.match_type = data["match_type"]
    if data.get("priority") is not None:
        try:
            binding.priority = int(data["priority"])
        except (TypeError, ValueError):
            pass
    for field in ("enabled", "searchable", "search_visible", "in_wechat_browsing", "ad_enabled", "code_enabled", "app_only"):
        if data.get(field) is not None:
            setattr(binding, field, bool(data[field]))
    if data.get("photo_api_base") is not None:
        binding.photo_api_base = str(data["photo_api_base"]).strip()[:255]
    if data.get("photo_api_mode") in ("off", "proxy", "album"):
        binding.photo_api_mode = data["photo_api_mode"]
    if data.get("unlock_open_mode") in ("miniapp", "browser", "both"):
        binding.unlock_open_mode = data["unlock_open_mode"]
    if data.get("account_scope") in ("single", "all"):
        binding.account_scope = data["account_scope"]
    if data.get("group_ids") is not None:
        values = []
        for raw in data.get("group_ids") or []:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value > 0:
                values.append(value)
        binding.group_ids = sorted(set(values))
    if data.get("ad_exempt_group_ids") is not None:
        values = []
        for raw in data.get("ad_exempt_group_ids") or []:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value > 0:
                values.append(value)
        binding.ad_exempt_group_ids = sorted(set(values))
    if data.get("entry_scenes") is not None:
        try:
            binding.entry_scenes = album_scenes.normalize_scenes(data["entry_scenes"])
        except ValueError as exc:
            raise WechatError(-1, str(exc)) from exc
    if data.get("clients") is not None:
        try:
            binding.clients = album_clients.normalize_clients(data["clients"])
        except ValueError as exc:
            raise WechatError(-1, str(exc)) from exc
    if data.get("access_mode") in ("any", "qr_only"):
        binding.access_mode = data["access_mode"]
    link_mode = str(data.get("link_mode") or binding.link_mode)
    date_mode = str(data.get("date_mode") or binding.date_mode)
    try:
        link_service.validate_modes(link_mode, date_mode)
    except ValueError as exc:
        raise WechatError(-1, str(exc)) from exc
    binding.link_mode = link_mode
    binding.date_mode = date_mode
    if share_enabled is not None:
        album_share.set_share_enabled(db, binding.album_id, bool(share_enabled))
    db.commit()
    db.refresh(binding)
    return admin_binding_detail(db, session, binding_id)


def admin_album_update(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    from backend.app.api.stb_admin import _call

    binding = _admin_binding(db, session, binding_id)
    data = dict(payload or {})
    body: dict[str, Any] = {}
    if data.get("name") is not None:
        name = str(data["name"]).strip()
        if not name:
            raise WechatError(-1, "相册名称不能为空")
        body["name"] = name[:128]
    if data.get("permission") in ("public", "private", "restricted"):
        body["permission"] = data["permission"]
    if data.get("access_password") is not None:
        body["accessPassword"] = str(data["access_password"]).strip() or None
    if data.get("cover_image") is not None:
        body["coverImage"] = str(data["cover_image"]).strip() or None
    if data.get("allow_tourist_upload") is not None:
        body["allowTouristUpload"] = bool(data["allow_tourist_upload"])
    if data.get("domain_slug") is not None:
        body["domainSlug"] = str(data["domain_slug"]).strip()
    if not body:
        raise WechatError(-1, "没有需要更新的设置")
    try:
        _call("PUT", f"/api/admin/albums/{binding.album_id}", json=body)
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"保存相册设置失败: {exc}") from exc
    if body.get("name"):
        binding.album_name = body["name"]
        db.commit()
    return {"album": _stb_album_info(binding)}


def admin_album_note_merge(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    image_ids: list[str],
    text: str,
) -> dict[str, Any]:
    from backend.app.api.stb_admin import _call

    binding = _admin_binding(db, session, binding_id)
    merged = str(text or "").strip()
    if len(merged) > 2000:
        raise WechatError(-1, "手记不能超过 2000 个字符")
    candidates: list[str] = []
    for raw in image_ids or []:
        value = str(raw or "").strip()
        if _ALBUM_OBJECT_ID.match(value) and value not in candidates:
            candidates.append(value)
    if not candidates:
        raise WechatError(-1, "该事件暂不支持编辑手记")
    data = _call(
        "POST",
        "/api/admin/images/album-check",
        json={"albumId": binding.album_id, "ids": candidates},
    )
    allowed = {str(value) for value in (data.get("ids") or [])} if isinstance(data, dict) else set()
    ids = [value for value in candidates if value in allowed]
    if not ids:
        raise WechatError(-1, "该事件暂不支持编辑手记")
    replica = ids[0]
    for image_id in ids:
        _call(
            "PATCH",
            f"/api/admin/images/{image_id}",
            json={"remarks": merged if image_id == replica else ""},
        )
    return {
        "remarks": merged,
        "replica_image_id": replica,
        "updated": len(ids),
    }


def _delete_r2_upload_object(binding: Any, record: WechatMiniUpload) -> None:
    """尽力清理直传 R2 的对象存储文件，失败不影响删除结果。"""
    try:
        from backend.app.services.b2_direct import delete_object

        filename = str(record.filename or "")
        ext = os.path.splitext(filename)[1].lower() or ".jpg"
        object_key = f"mini/upload/{binding.album_id or binding.id}/{record.image_id}{ext}"
        delete_object(object_key)
    except Exception:
        logger.exception(
            "r2 upload object cleanup failed binding={} image={}",
            binding.id,
            record.image_id,
        )


def admin_album_delete_image(
    db: Session, session: dict[str, Any], binding_id: int, image_id: str
) -> dict[str, Any]:
    from backend.app.api.stb_admin import _call

    binding = _admin_binding(db, session, binding_id)
    target = str(image_id or "").strip()
    if target.startswith("r2-"):
        # 小程序直传 R2 的记录不进 STB：标记为已拒绝后从相册隐藏，并尽力清理对象存储
        record = db.scalar(
            select(WechatMiniUpload).where(
                WechatMiniUpload.binding_id == binding.id,
                WechatMiniUpload.image_id == target,
            )
        )
        if record is None:
            raise WechatError(-1, "未找到该上传记录")
        record.status = "rejected"
        record.reason = "管理员在相册中删除"
        record.reviewed_at = shanghai_now()
        db.commit()
        _delete_r2_upload_object(binding, record)
        return {"ok": True, "image_id": target}
    if not _ALBUM_OBJECT_ID.match(target):
        raise WechatError(-1, "图片ID无效")
    # 归属校验下推到 STB 单图查询：分页拉取整相册 ID 集合在大相册（数千张）会截断，
    # 导致老图/未来内容被误判为「图片不属于该相册」
    _call(
        "DELETE",
        f"/api/admin/images/{target}",
        params={"albumId": binding.album_id},
    )
    return {"ok": True, "image_id": target}


def _appear_offset(date_mode: str) -> int:
    """与 STB 口径一致：今天之前可看的模式，内容次日才会出现在相册。"""
    return 1 if date_mode in ("before_today_keep", "before_today_expire") else 0


def _day_label(day: str, today: str) -> str:
    if day == today:
        return "今天"
    try:
        current = datetime.strptime(day, "%Y-%m-%d").date()
        base = datetime.strptime(today, "%Y-%m-%d").date()
    except ValueError:
        return day
    delta = (current - base).days
    if delta == 1:
        return "明天"
    if delta == 2:
        return "后天"
    return f"{current.month}月{current.day}日"


def _upcoming_item(record: dict[str, Any], *, album_id: str, day: str) -> dict[str, Any]:
    from backend.app.services.wechat.sources import (
        _stb_display_url,
        _thumb_proxy_url,
        stb_public_base,
    )

    base = stb_public_base()
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    url, raw_url = _stb_display_url(record.get("r2Url") or record.get("url"), base)
    thumb, thumb_raw = _stb_display_url(record.get("thumb"), base)
    if not thumb:
        thumb, thumb_raw = url, raw_url
    is_video = record.get("mediaType") == "video"
    if not is_video:
        proxy_thumb = _thumb_proxy_url(thumb_raw or raw_url, api_base)
        if proxy_thumb:
            thumb = proxy_thumb
    return {
        "id": str(record.get("_id") or ""),
        "url": url,
        "thumb": thumb,
        "raw_url": raw_url,
        "media_type": "video" if is_video else "image",
        "filename": str(record.get("name") or record.get("filename") or ""),
        "album_id": album_id,
        "appear_day": day,
        "width": int(record.get("width") or 0),
        "height": int(record.get("height") or 0),
        "created_at": _js_time(record.get("createdAt") or record.get("date")),
        "scheduled": bool(record.get("publishAt")),
    }


def admin_album_upcoming(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    days: int = 7,
) -> dict[str, Any]:
    """未来内容与 PC 管理端中间库排期一致：按计划日期分组。"""
    from backend.app.models import StbIntermediateImage
    from backend.app.services import stb_intermediate

    binding = _admin_binding(db, session, binding_id)
    span = max(1, min(int(days or 7), 14))
    today_date = shanghai_now().date()
    window = [(today_date + timedelta(days=i)).isoformat() for i in range(span)]
    today = window[0]

    rows = db.scalars(
        select(StbIntermediateImage).where(
            StbIntermediateImage.album_id == binding.album_id,
            StbIntermediateImage.status == "pending",
        )
    ).all()
    by_day: dict[str, list[StbIntermediateImage]] = {day: [] for day in window}
    unscheduled: list[StbIntermediateImage] = []
    later_count = 0
    for row in rows:
        day = str(row.scheduled_day or "")
        if day in by_day:
            by_day[day].append(row)
        elif day:
            later_count += 1
        else:
            unscheduled.append(row)

    def to_item(row: StbIntermediateImage, day: str) -> dict[str, Any]:
        item = stb_intermediate.serialize(row, absolute=True)
        return {
            "id": f"mid:{row.id}",
            "db_id": row.id,
            "url": item.get("url") or "",
            "thumb": item.get("thumb") or item.get("url") or "",
            "media_type": item.get("media_type") or "image",
            "filename": "",
            "album_id": binding.album_id,
            "created_at": item.get("created_at"),
            "scheduled": bool(day),
            "scheduled_day": day,
            "intermediate": True,
        }

    groups: list[dict[str, Any]] = []
    total = 0
    for day in window:
        day_rows = sorted(
            by_day[day],
            key=lambda row: (str(row.created_at or ""), row.id),
        )
        items = [to_item(row, day) for row in day_rows[:60]]
        groups.append(
            {
                "day": day,
                "label": _day_label(day, today),
                "count": len(day_rows),
                "items": items,
            }
        )
        total += len(day_rows)

    unscheduled_items = [to_item(row, "") for row in unscheduled[:60]]
    return {
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "date_mode": binding.date_mode,
        "today": today,
        "days": groups,
        "total": total,
        "later_count": later_count,
        "intermediate": {
            "count": len(unscheduled),
            "items": unscheduled_items,
        },
    }


def admin_album_intermediate_schedule(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    ids: list[int],
    day: str,
) -> dict[str, Any]:
    from backend.app.services import stb_intermediate

    binding = _admin_binding(db, session, binding_id)
    target_text = str(day or "").strip()
    if target_text:
        try:
            target = datetime.strptime(target_text, "%Y-%m-%d").date()
        except ValueError as exc:
            raise WechatError(-1, "请选择正确的日期") from exc
        today = shanghai_now().date()
        if target < today:
            raise WechatError(-1, "只能调整到今天或之后的日期")
        if (target - today).days > 60:
            raise WechatError(-1, "最多调整到 60 天以内")
    clean: list[int] = []
    for value in ids or []:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number not in clean:
            clean.append(number)
    if not clean:
        raise WechatError(-1, "请选择要调整的图片")
    affected = stb_intermediate.update_schedule(
        db, album_id=binding.album_id, ids=clean, day=target_text
    )
    return {"affected": affected, "day": target_text, "reset": not target_text}


def admin_album_intermediate_delete(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    ids: list[int],
) -> dict[str, Any]:
    from backend.app.services import stb_intermediate

    binding = _admin_binding(db, session, binding_id)
    clean: list[int] = []
    for value in ids or []:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number not in clean:
            clean.append(number)
    deleted = stb_intermediate.delete_pending(db, album_id=binding.album_id, ids=clean)
    return {"deleted": deleted}


def admin_album_schedule(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    image_ids: list[str],
    day: str,
) -> dict[str, Any]:
    """把选中图片调整到指定日期出现在相册。"""
    from backend.app.api.stb_admin import _call

    binding = _admin_binding(db, session, binding_id)
    target_text = str(day or "").strip()
    if target_text:
        try:
            target = datetime.strptime(target_text, "%Y-%m-%d").date()
        except ValueError as exc:
            raise WechatError(-1, "请选择正确的日期") from exc
        today = shanghai_now().date()
        if target < today:
            raise WechatError(-1, "只能调整到今天或之后的日期")
        if (target - today).days > 60:
            raise WechatError(-1, "最多调整到 60 天以内")
    ids: list[str] = []
    for raw in image_ids or []:
        value = str(raw or "").strip()
        if _ALBUM_OBJECT_ID.match(value) and value not in ids:
            ids.append(value)
    if not ids:
        raise WechatError(-1, "请选择要调整的图片")
    if target_text:
        visible_day = target - timedelta(days=_appear_offset(binding.date_mode))
        publish_at: Optional[str] = f"{visible_day.isoformat()}T00:00:00+08:00"
    else:
        # 空日期表示清除排期，恢复按上传时间计算
        publish_at = None
    try:
        data = _call(
            "POST",
            "/api/admin/images/publish",
            json={"albumId": binding.album_id, "ids": ids, "publishAt": publish_at},
        )
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"日期调整失败: {exc}") from exc
    affected = int((data or {}).get("affected") or 0) if isinstance(data, dict) else 0
    return {
        "affected": affected,
        "day": target_text,
        "reset": not target_text,
        "requested": len(ids),
    }


# ---------------------------------------------------------------------------
# 小程序管理后台：统计 / 用户 / 邀请码 / 上传日志
# ---------------------------------------------------------------------------


def _js_time(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e11:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, SHANGHAI_TZ).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    return _iso_sh(value)


def admin_overview(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    admin_guard(db, session)
    from backend.app.api.stb_admin import _call

    try:
        data = _call("POST", "/api/admin/stats", json={})
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"统计读取失败: {exc}") from exc
    items: list[dict[str, str]] = []
    rows = data.get("stats") if isinstance(data, dict) else []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        value = row.get("value")
        items.append(
            {
                "name": str(row.get("name") or ""),
                "value": "" if value is None else str(value),
            }
        )
    yesterday = (shanghai_now() - timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        yesterday_data = _call(
            "POST",
            "/api/admin/images",
            json={
                "page": 1,
                "limit": 1,
                "dateFrom": yesterday,
                "dateTo": yesterday,
            },
        )
        yesterday_total = int(yesterday_data.get("total") or 0) if isinstance(yesterday_data, dict) else 0
    except Exception:  # noqa: BLE001
        yesterday_total = None
    if yesterday_total is not None:
        insert_at = len(items)
        for index, item in enumerate(items):
            if item["name"] == "今日上传":
                insert_at = index + 1
                break
        items.insert(insert_at, {"name": "昨日上传", "value": str(yesterday_total)})
    return {"stats": items}


def admin_users(
    db: Session,
    session: dict[str, Any],
    *,
    page: int = 1,
    limit: int = 20,
    keyword: str = "",
) -> dict[str, Any]:
    admin_guard(db, session)
    from backend.app.api.stb_admin import _call

    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    try:
        data = _call(
            "POST",
            "/api/admin/users",
            json={"page": page, "limit": limit, "username": (keyword or "").strip()},
        )
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"用户读取失败: {exc}") from exc
    items: list[dict[str, Any]] = []
    rows = data.get("users") if isinstance(data, dict) else []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        items.append(
            {
                "id": str(row.get("_id") or row.get("id") or ""),
                "username": str(row.get("username") or ""),
                "email": str(row.get("email") or ""),
                "role": str(row.get("role") or ""),
                "status": str(row.get("status") or ""),
                "created_at": _js_time(row.get("createdAt")),
            }
        )
    total = int(data.get("total") or 0) if isinstance(data, dict) else 0
    return {"items": items, "total": total, "page": page, "limit": limit}


def admin_invite_codes(
    db: Session, session: dict[str, Any], *, page: int = 1, limit: int = 20
) -> dict[str, Any]:
    admin_guard(db, session)
    from backend.app.api.stb_admin import _call

    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    try:
        data = _call(
            "POST", "/api/admin/invite-codes", json={"page": page, "limit": limit}
        )
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"邀请码读取失败: {exc}") from exc
    items: list[dict[str, Any]] = []
    rows = data.get("codes") if isinstance(data, dict) else []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        used_by = row.get("usedBy") if isinstance(row.get("usedBy"), dict) else {}
        items.append(
            {
                "id": str(row.get("_id") or row.get("id") or ""),
                "code": str(row.get("code") or ""),
                "used": bool(row.get("used") or used_by),
                "used_by": str(used_by.get("username") or ""),
                "created_at": _js_time(row.get("createdAt")),
            }
        )
    total = int(data.get("total") or 0) if isinstance(data, dict) else 0
    return {"items": items, "total": total, "page": page, "limit": limit}


def admin_upload_logs(
    db: Session,
    session: dict[str, Any],
    *,
    page: int = 1,
    limit: int = 20,
    keyword: str = "",
    date_from: str = "",
    date_to: str = "",
) -> dict[str, Any]:
    admin_guard(db, session)
    from backend.app.api.stb_admin import _call

    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    body: dict[str, Any] = {"page": page, "limit": limit}
    kw = (keyword or "").strip()
    if kw:
        body["username"] = kw
    if date_from:
        body["startDate"] = f"{date_from} 00:00:00"
    if date_to:
        body["endDate"] = f"{date_to} 23:59:59"
    try:
        data = _call("POST", "/api/admin/logs", json=body)
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"日志读取失败: {exc}") from exc
    items: list[dict[str, Any]] = []
    rows = data.get("logs") if isinstance(data, dict) else []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        user = row.get("user") if isinstance(row.get("user"), dict) else {}
        image = row.get("image") if isinstance(row.get("image"), dict) else {}
        items.append(
            {
                "id": str(row.get("_id") or row.get("id") or ""),
                "username": str(user.get("username") or ""),
                "ip": str(row.get("ip") or ""),
                "file_name": str(image.get("name") or image.get("originalName") or ""),
                "created_at": _js_time(row.get("createdAt")),
            }
        )
    total = int(data.get("total") or 0) if isinstance(data, dict) else 0
    return {"items": items, "total": total, "page": page, "limit": limit}


def admin_album_images(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    page: int = 1,
    limit: int = 30,
) -> dict[str, Any]:
    from backend.app.api.stb_admin import _call
    from backend.app.services.wechat import sources as stb_sources

    binding = _admin_binding(db, session, binding_id)
    page = max(1, int(page or 1))
    limit = min(60, max(1, int(limit or 30)))
    try:
        data = _call(
            "POST",
            "/api/admin/images",
            json={"page": page, "limit": limit, "albumId": binding.album_id},
        )
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"图片读取失败: {exc}") from exc
    base = stb_sources.stb_public_base()
    items: list[dict[str, Any]] = []
    rows = data.get("images") if isinstance(data, dict) else []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        image_id = str(row.get("_id") or "")
        if not image_id:
            continue
        thumb = _absolute_asset(stb_sources._stb_display_url(row.get("thumb"), base)[0])
        url = _absolute_asset(stb_sources._stb_display_url(row.get("url"), base)[0])
        items.append(
            {
                "id": image_id,
                "name": str(row.get("name") or row.get("filename") or ""),
                "thumb": thumb,
                "url": url,
                "remarks": str(row.get("remarks") or ""),
                "status": str(row.get("status") or ""),
                "created_at": _js_time(row.get("createdAt")),
            }
        )
    total = int(data.get("total") or 0) if isinstance(data, dict) else 0
    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "album_name": binding.album_name or binding.album_id,
    }


SQ_OFFICIAL_TYPES = ("service", "subscription")


def _sq_account_ids(db: Session, session: dict[str, Any]) -> list[int]:
    admin_guard(db, session)
    rows = db.scalars(
        select(WechatAccount.id).where(
            WechatAccount.account_type.in_(SQ_OFFICIAL_TYPES),
            WechatAccount.enabled.is_(True),
        )
    ).all()
    return [int(row) for row in rows]


def admin_sq_overview(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    account_ids = _sq_account_ids(db, session)
    day_start = shanghai_now().replace(hour=0, minute=0, second=0, microsecond=0)

    user_total = db.scalar(select(func.count()).select_from(WechatMiniUser)) or 0
    user_today = (
        db.scalar(
            select(func.count())
            .select_from(WechatMiniUser)
            .where(WechatMiniUser.created_at >= day_start)
        )
        or 0
    )
    return_cutoff = shanghai_now() - timedelta(days=7)
    user_returning_today = (
        db.scalar(
            select(func.count())
            .select_from(WechatMiniUser)
            .where(
                WechatMiniUser.last_login_at >= day_start,
                WechatMiniUser.prev_login_at.is_not(None),
                WechatMiniUser.prev_login_at <= return_cutoff,
            )
        )
        or 0
    )
    user_active_today = (
        db.scalar(
            select(func.count())
            .select_from(WechatMiniUser)
            .where(
                WechatMiniUser.last_login_at >= day_start,
                WechatMiniUser.created_at < day_start,
                or_(
                    WechatMiniUser.prev_login_at.is_(None),
                    WechatMiniUser.prev_login_at > return_cutoff,
                ),
            )
        )
        or 0
    )

    subs_query = select(func.count()).select_from(WechatSubscriber)
    subs_today_query = select(func.count()).select_from(WechatSubscriber).where(
        WechatSubscriber.first_seen_at >= day_start
    )
    qr_query = select(func.count()).select_from(WechatQrcode)
    scan_total_query = select(func.coalesce(func.sum(WechatQrcode.scan_count), 0))
    scan_today_query = select(func.count()).select_from(WechatQrcodeEvent).where(
        WechatQrcodeEvent.created_at >= day_start
    )
    if account_ids:
        subs_query = subs_query.where(WechatSubscriber.account_id.in_(account_ids))
        subs_today_query = subs_today_query.where(WechatSubscriber.account_id.in_(account_ids))
        qr_query = qr_query.where(WechatQrcode.account_id.in_(account_ids))
        scan_total_query = scan_total_query.where(WechatQrcode.account_id.in_(account_ids))
        scan_today_query = scan_today_query.where(WechatQrcodeEvent.account_id.in_(account_ids))

    subs_total = db.scalar(subs_query) or 0
    subs_today = db.scalar(subs_today_query) or 0
    qr_total = db.scalar(qr_query) or 0
    scan_total = int(db.scalar(scan_total_query) or 0)
    scan_today = db.scalar(scan_today_query) or 0

    points_total = db.scalar(select(func.coalesce(func.sum(WechatMiniPointAccount.balance), 0))) or 0
    points_today = (
        db.scalar(
            select(func.coalesce(func.sum(WechatMiniPointLog.delta), 0)).where(
                WechatMiniPointLog.created_at >= day_start,
                WechatMiniPointLog.delta > 0,
            )
        )
        or 0
    )

    items = [
        {"name": "小程序用户", "value": str(user_total)},
        {"name": "今日新增用户", "value": str(user_today)},
        {"name": "今日回流用户", "value": str(user_returning_today)},
        {"name": "今日活跃用户", "value": str(user_active_today)},
        {"name": "公众号粉丝", "value": str(subs_total)},
        {"name": "今日新增粉丝", "value": str(subs_today)},
        {"name": "渠道码", "value": str(qr_total)},
        {"name": "累计扫码", "value": str(scan_total)},
        {"name": "今日扫码", "value": str(scan_today)},
        {"name": "积分总量", "value": str(points_total)},
        {"name": "今日发放积分", "value": str(points_today)},
    ]
    return {"stats": items, "accountIds": account_ids}


def admin_sq_users(
    db: Session,
    session: dict[str, Any],
    *,
    page: int = 1,
    limit: int = 20,
    keyword: str = "",
) -> dict[str, Any]:
    _sq_account_ids(db, session)
    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    query = select(WechatMiniUser, WechatMiniPointAccount).outerjoin(
        WechatMiniPointAccount, WechatMiniPointAccount.user_id == WechatMiniUser.id
    )
    count_query = select(func.count()).select_from(WechatMiniUser)
    keyword = (keyword or "").strip()
    if keyword:
        like = f"%{keyword}%"
        condition = or_(WechatMiniUser.uid.ilike(like), WechatMiniUser.nickname.ilike(like))
        query = query.where(condition)
        count_query = count_query.where(condition)
    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(WechatMiniUser.id.desc()).offset((page - 1) * limit).limit(limit)
    ).all()
    users = []
    for user, points in rows:
        users.append(
            {
                "id": user.id,
                "uid": user.uid,
                "nickname": user.nickname,
                "avatarUrl": user.avatar_url,
                "accountId": user.account_id,
                "isReviewer": bool(user.is_reviewer),
                "loginCount": user.login_count,
                "balance": points.balance if points else 0,
                "totalEarned": points.total_earned if points else 0,
                "createdAt": _iso_sh(user.created_at),
                "lastLoginAt": _iso_sh(user.last_login_at),
            }
        )
    return {"users": users, "total": int(total), "page": page, "limit": limit}


def admin_sq_qrcodes(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    account_ids = _sq_account_ids(db, session)
    if not account_ids:
        return {"qrcodes": [], "total": 0}
    day_start = shanghai_now().replace(hour=0, minute=0, second=0, microsecond=0)
    accounts = {
        row.id: row.name
        for row in db.scalars(select(WechatAccount).where(WechatAccount.id.in_(account_ids))).all()
    }
    rows = db.scalars(
        select(WechatQrcode)
        .where(WechatQrcode.account_id.in_(account_ids))
        .order_by(WechatQrcode.id.desc())
    ).all()
    today_rows = db.execute(
        select(WechatQrcodeEvent.qrcode_id, func.count())
        .where(
            WechatQrcodeEvent.account_id.in_(account_ids),
            WechatQrcodeEvent.created_at >= day_start,
        )
        .group_by(WechatQrcodeEvent.qrcode_id)
    ).all()
    today_map = {int(qid): int(count) for qid, count in today_rows}
    binding_ids = {int(row.binding_id) for row in rows if row.binding_id}
    bindings = (
        {
            int(row.id): row
            for row in db.scalars(
                select(WechatAlbumBinding).where(
                    WechatAlbumBinding.id.in_(binding_ids)
                )
            ).all()
        }
        if binding_ids
        else {}
    )
    unlock_rows = db.execute(
        select(WechatMiniUnlock.qrcode_id, func.count())
        .where(WechatMiniUnlock.qrcode_id.is_not(None))
        .group_by(WechatMiniUnlock.qrcode_id)
    ).all()
    unlock_map = {int(qid): int(count) for qid, count in unlock_rows if qid}
    items = []
    for row in rows:
        config = row.action_config if isinstance(row.action_config, dict) else {}
        code_type = str(config.get("code_type") or "official")
        items.append(
            {
                "id": row.id,
                "name": row.name or row.channel,
                "channel": row.channel,
                "accountId": row.account_id,
                "accountName": accounts.get(row.account_id, ""),
                "enabled": bool(row.enabled),
                "scanCount": row.scan_count,
                "subscribeCount": row.subscribe_count,
                "todayScan": today_map.get(row.id, 0),
                "unlockCount": unlock_map.get(row.id, 0),
                "qrUrl": row.qr_url,
                "codeType": code_type,
                "page": str(config.get("page") or ""),
                "bindingId": int(row.binding_id) if row.binding_id else 0,
                "bindingName": (
                    bindings[int(row.binding_id)].album_name
                    if row.binding_id and int(row.binding_id) in bindings
                    else ""
                ),
                "createdAt": _iso_sh(row.created_at),
            }
        )
    return {"qrcodes": items, "total": len(items)}


def admin_sq_points(
    db: Session,
    session: dict[str, Any],
    *,
    page: int = 1,
    limit: int = 20,
    keyword: str = "",
) -> dict[str, Any]:
    _sq_account_ids(db, session)
    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    query = select(WechatMiniPointAccount, WechatMiniUser).outerjoin(
        WechatMiniUser, WechatMiniUser.id == WechatMiniPointAccount.user_id
    )
    count_query = select(func.count()).select_from(WechatMiniPointAccount)
    keyword = (keyword or "").strip()
    if keyword:
        like = f"%{keyword}%"
        condition = or_(WechatMiniUser.uid.ilike(like), WechatMiniUser.nickname.ilike(like))
        query = query.where(condition)
        count_query = (
            count_query.select_from(WechatMiniPointAccount)
            .outerjoin(WechatMiniUser, WechatMiniUser.id == WechatMiniPointAccount.user_id)
            .where(condition)
        )
    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(WechatMiniPointAccount.balance.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    ).all()
    items = []
    for points, user in rows:
        items.append(
            {
                "id": points.id,
                "userId": points.user_id,
                "uid": user.uid if user else "",
                "nickname": user.nickname if user else "",
                "balance": points.balance,
                "totalEarned": points.total_earned,
                "updatedAt": _iso_sh(points.updated_at),
            }
        )
    return {"points": items, "total": int(total), "page": page, "limit": limit}


def admin_sq_point_logs(
    db: Session,
    session: dict[str, Any],
    *,
    page: int = 1,
    limit: int = 20,
    keyword: str = "",
) -> dict[str, Any]:
    _sq_account_ids(db, session)
    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    query = select(WechatMiniPointLog, WechatMiniUser).outerjoin(
        WechatMiniUser, WechatMiniUser.id == WechatMiniPointLog.user_id
    )
    count_query = select(func.count()).select_from(WechatMiniPointLog)
    keyword = (keyword or "").strip()
    if keyword:
        like = f"%{keyword}%"
        condition = or_(WechatMiniUser.uid.ilike(like), WechatMiniUser.nickname.ilike(like))
        query = query.where(condition)
        count_query = (
            count_query.select_from(WechatMiniPointLog)
            .outerjoin(WechatMiniUser, WechatMiniUser.id == WechatMiniPointLog.user_id)
            .where(condition)
        )
    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(WechatMiniPointLog.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    ).all()
    items = []
    for log, user in rows:
        items.append(
            {
                "id": log.id,
                "userId": log.user_id,
                "uid": user.uid if user else "",
                "nickname": user.nickname if user else "",
                "delta": log.delta,
                "balanceAfter": log.balance_after,
                "reason": log.reason,
                "createdAt": _iso_sh(log.created_at),
            }
        )
    return {"logs": items, "total": int(total), "page": page, "limit": limit}


def admin_sq_adjust_points(
    db: Session,
    session: dict[str, Any],
    *,
    user_id: int,
    delta: int,
    reason: str = "",
) -> dict[str, Any]:
    _sq_account_ids(db, session)
    from backend.app.services.wechat import mini_growth

    change = int(delta)
    if change <= 0:
        raise WechatError(-1, "请输入正整数积分")
    if change > 10000:
        raise WechatError(-1, "单次最多调整 10000 积分")
    try:
        return mini_growth.adjust_points(db, int(user_id), change, reason)
    except ValueError as exc:
        db.rollback()
        raise WechatError(-1, str(exc)) from exc


def _sq_user_brief(db: Session, user: WechatMiniUser) -> dict[str, Any]:
    points = db.scalar(
        select(WechatMiniPointAccount).where(WechatMiniPointAccount.user_id == user.id)
    )
    return {
        "id": user.id,
        "uid": user.uid,
        "nickname": user.nickname,
        "avatarUrl": user.avatar_url,
        "accountId": user.account_id,
        "isReviewer": bool(user.is_reviewer),
        "loginCount": user.login_count,
        "balance": points.balance if points else 0,
        "totalEarned": points.total_earned if points else 0,
        "createdAt": _iso_sh(user.created_at),
        "lastLoginAt": _iso_sh(user.last_login_at),
    }


def admin_sq_user_detail(db: Session, session: dict[str, Any], *, user_id: int) -> dict[str, Any]:
    _sq_account_ids(db, session)
    user = db.get(WechatMiniUser, int(user_id))
    if user is None:
        raise WechatError(-1, "用户不存在")
    unlock_count = 0
    ad_unlock_count = 0
    if user.mini_openid_hash:
        unlock_count = (
            db.scalar(
                select(func.count())
                .select_from(WechatMiniUnlock)
                .where(WechatMiniUnlock.mini_openid_hash == user.mini_openid_hash)
            )
            or 0
        )
        ad_unlock_count = (
            db.scalar(
                select(func.count())
                .select_from(WechatMiniUnlock)
                .where(
                    WechatMiniUnlock.mini_openid_hash == user.mini_openid_hash,
                    WechatMiniUnlock.ad_unit_id.notin_(("privilege", "bonus", "direct", "app")),
                )
            )
            or 0
        )
    upload_count = (
        db.scalar(
            select(func.count())
            .select_from(WechatMiniUpload)
            .where(WechatMiniUpload.mini_user_id == user.id)
        )
        or 0
    )
    logs = db.scalars(
        select(WechatMiniPointLog)
        .where(WechatMiniPointLog.user_id == user.id)
        .order_by(WechatMiniPointLog.id.desc())
        .limit(20)
    ).all()
    detail = _sq_user_brief(db, user)
    detail.update(
        {
            "uploadCount": int(upload_count),
            "unlockCount": int(unlock_count),
            "adUnlockCount": int(ad_unlock_count),
        }
    )
    return {
        "user": detail,
        "logs": [
            {
                "id": row.id,
                "delta": row.delta,
                "balanceAfter": row.balance_after,
                "reason": row.reason or "",
                "createdAt": _iso_sh(row.created_at),
            }
            for row in logs
        ],
    }


def admin_sq_update_user(
    db: Session,
    session: dict[str, Any],
    *,
    user_id: int,
    nickname: Optional[str] = None,
    is_reviewer: Optional[bool] = None,
) -> dict[str, Any]:
    _sq_account_ids(db, session)
    user = db.get(WechatMiniUser, int(user_id))
    if user is None:
        raise WechatError(-1, "用户不存在")
    if nickname is not None:
        user.nickname = (nickname or "").strip()[:64]
    if is_reviewer is not None:
        user.is_reviewer = bool(is_reviewer)
    db.commit()
    db.refresh(user)
    return {"user": _sq_user_brief(db, user)}


def _sq_admin_user(db: Session) -> Optional[User]:
    return db.scalar(select(User).where(User.role == "admin").order_by(User.id.asc()))


def _sq_pick_account(db: Session, account_ids: list[int], account_id: Optional[int]) -> WechatAccount:
    account = None
    if account_id:
        account = db.scalar(
            select(WechatAccount).where(
                WechatAccount.id == int(account_id),
                WechatAccount.id.in_(account_ids),
            )
        )
    if account is None:
        account = db.scalar(
            select(WechatAccount)
            .where(WechatAccount.id.in_(account_ids))
            .order_by(WechatAccount.id.asc())
        )
    if account is None:
        raise WechatError(-1, "没有可用的公众号账号")
    return account


MINI_CHANNEL_PAGE = "pages/index/index"
_CHANNEL_CODE_TYPES = ("auto", "official", "miniprogram")


def _mini_channel_qr_url(channel: str, page: str) -> str:
    base = link_service.public_base().rstrip("/") or "https://xhs-down.wo58.cn"
    scene = quote(channel, safe="")
    target = page or MINI_CHANNEL_PAGE
    return f"{base}/api/wechat/mini/brandcode?scene={scene}&page={quote(target, safe='')}"


def _create_mini_channel(
    db: Session,
    account: WechatAccount,
    admin_user: User,
    *,
    name: str,
    channel: str,
    binding_id: Optional[int],
    page: str,
) -> dict[str, Any]:
    from backend.app.services.wechat import mini_qr

    scene = qrcode_service._normalize_channel(channel)
    if len(scene) > 32:
        raise WechatError(-1, "小程序码渠道标识最长 32 位")
    target_page = (page or MINI_CHANNEL_PAGE).strip().lstrip("/")
    if not target_page.startswith("pages/"):
        raise WechatError(-1, "小程序页面路径需以 pages/ 开头")
    existing = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.account_id == account.id,
            WechatQrcode.channel == scene,
        )
    )
    if existing is not None:
        raise WechatError(-1, "该渠道标识已存在，请换一个")
    try:
        mini_qr.brand_code(scene=scene, page=target_page)
    except WechatError as exc:
        raise WechatError(-1, f"小程序码生成失败：{exc.message}") from exc
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"小程序码生成失败：{exc}") from exc
    config: dict[str, Any] = {"code_type": "miniprogram", "page": target_page}
    if binding_id:
        config["binding_id"] = int(binding_id)
    row = WechatQrcode(
        account_id=account.id,
        user_id=admin_user.id,
        name=(name or scene).strip()[:64],
        channel=scene,
        scene_str=scene,
        ticket="",
        qr_url=_mini_channel_qr_url(scene, target_page),
        binding_id=int(binding_id) if binding_id else None,
        action_type="album",
        action_config=config,
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "name": row.name,
        "channel": row.channel,
        "accountId": row.account_id,
        "qrUrl": row.qr_url,
        "codeType": "miniprogram",
        "page": target_page,
    }


def admin_sq_create_qrcode(
    db: Session,
    session: dict[str, Any],
    *,
    name: str = "",
    channel: str = "",
    account_id: Optional[int] = None,
    binding_id: Optional[int] = None,
    qr_url: str = "",
    code_type: str = "auto",
    page: str = "",
) -> dict[str, Any]:
    account_ids = _sq_account_ids(db, session)
    if not account_ids:
        raise WechatError(-1, "没有可用的公众号账号")
    account = _sq_pick_account(db, account_ids, account_id)
    admin_user = _sq_admin_user(db)
    if admin_user is None:
        raise WechatError(-1, "缺少可用的管理员账号")
    channel = (channel or "").strip()
    if not channel:
        raise WechatError(-1, "请填写渠道标识")
    mode = (code_type or "auto").strip().lower()
    if mode not in _CHANNEL_CODE_TYPES:
        raise WechatError(-1, "不支持的渠道码类型")
    binding = None
    if binding_id:
        binding = db.get(WechatAlbumBinding, int(binding_id))
        if binding is None or binding.account_id != account.id:
            raise WechatError(-1, "相册绑定不存在或不属于该公众号")
    manual_url = (qr_url or "").strip()
    if not manual_url and mode == "miniprogram":
        return _create_mini_channel(
            db,
            account,
            admin_user,
            name=name,
            channel=channel,
            binding_id=binding.id if binding else None,
            page=page,
        )
    if manual_url:
        scene = qrcode_service._normalize_channel(channel)
        existing = db.scalar(
            select(WechatQrcode).where(
                WechatQrcode.account_id == account.id,
                WechatQrcode.channel == scene,
            )
        )
        if existing is not None:
            raise WechatError(-1, "该渠道标识已存在，请换一个")
        row = WechatQrcode(
            account_id=account.id,
            user_id=admin_user.id,
            name=(name or scene).strip()[:64],
            channel=scene,
            scene_str=scene,
            ticket="",
            qr_url=manual_url,
            binding_id=binding.id if binding else None,
            action_type="album",
            action_config=(
                {"binding_id": binding.id} if binding else {}
            ) | {"code_type": "manual"},
            enabled=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "name": row.name,
            "channel": row.channel,
            "accountId": row.account_id,
            "qrUrl": row.qr_url,
            "codeType": "manual",
            "manual": True,
        }
    try:
        row = qrcode_service.create_qrcode(
            db,
            account,
            admin_user,
            name=(name or channel).strip(),
            channel=channel,
            binding_id=binding.id if binding else None,
        )
    except WechatError as exc:
        db.rollback()
        if mode == "auto":
            logger.warning(f"公众号渠道码创建失败，回退为小程序码: {exc.message}")
            return _create_mini_channel(
                db,
                account,
                admin_user,
                name=name,
                channel=channel,
                binding_id=binding.id if binding else None,
                page=page,
            )
        raise
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise WechatError(-1, f"创建渠道码失败：{exc}") from exc
    config = dict(row.action_config or {})
    if config.get("code_type") != "official":
        row.action_config = {**config, "code_type": "official"}
        db.commit()
        db.refresh(row)
    return {
        "id": row.id,
        "name": row.name,
        "channel": row.channel,
        "accountId": row.account_id,
        "qrUrl": row.qr_url,
        "codeType": "official",
    }


def admin_sq_update_qrcode(
    db: Session,
    session: dict[str, Any],
    *,
    qrcode_id: int,
    name: Optional[str] = None,
    enabled: Optional[bool] = None,
    qr_url: Optional[str] = None,
    binding_id: Optional[int] = None,
) -> dict[str, Any]:
    account_ids = _sq_account_ids(db, session)
    row = db.get(WechatQrcode, int(qrcode_id))
    if row is None or row.account_id not in account_ids:
        raise WechatError(-1, "渠道码不存在")
    if binding_id is not None:
        config = dict(row.action_config or {})
        if binding_id:
            binding = db.get(WechatAlbumBinding, int(binding_id))
            if binding is None or binding.account_id != row.account_id:
                raise WechatError(-1, "相册绑定不存在或不属于该公众号")
            row.binding_id = binding.id
            config["binding_id"] = binding.id
        else:
            row.binding_id = None
            config.pop("binding_id", None)
        row.action_config = config
    try:
        # update_qrcode 内部会对日期码调用 _sync_dated_qr_scene
        qrcode_service.update_qrcode(db, row, name=name, enabled=enabled)
    except WechatError:
        db.rollback()
        raise
    if qr_url is not None:
        row.qr_url = (qr_url or "").strip()
        db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "name": row.name,
        "channel": row.channel,
        "enabled": bool(row.enabled),
        "qrUrl": row.qr_url,
        "bindingId": int(row.binding_id) if row.binding_id else 0,
    }


# ---- 失效图片处理 ----

_BROKEN_REASONS = {"preview", "probe"}


def mark_album_image_broken(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    image_id: str,
    *,
    scene: str = "",
    link_token: str = "",
    qrcode_id: int = 0,
    reason: str = "preview",
) -> dict[str, Any]:
    """浏览端预览加载失败时上报原图失效，服务端随后从列表与统计中隐藏。"""
    from backend.app.services.wechat import sources as stb_sources

    binding = _binding(db, binding_id, scene=scene)
    _require_group(db, binding, session)
    _check_entry_scene(binding, scene)
    source_link, source_qrcode_id, source_channel = _check_access_mode(
        db, binding, link_token=link_token, qrcode_id=qrcode_id, session=session, scene=scene
    )
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    if unlock is None and _direct_access(db, binding, session):
        db.add(
            WechatMiniUnlock(
                subject_hash=subject,
                unionid_hash=str(session.get("uh") or ""),
                mini_openid_hash=str(session.get("moh") or ""),
                binding_id=binding.id,
                link_id=source_link.id if source_link is not None else None,
                day_key=link_service.day_key(),
                ad_unit_id="direct",
                qrcode_id=source_qrcode_id or None,
                channel=source_channel or "",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        unlock = _today_unlock(db, subject, binding.id)
    if unlock is None:
        raise WechatError(-1, "今日尚未解锁该相册")
    target = str(image_id or "").strip()
    if not _ALBUM_OBJECT_ID.match(target):
        return {"ok": True, "image_id": target, "skipped": True}
    visibility = resolve_visibility(binding, scene, anchor=unlock.created_at or shanghai_now())
    access_token = _album_access_token(db, binding, unlock, subject, visibility=visibility)
    kind = reason if reason in _BROKEN_REASONS else "preview"
    stb_sources.mark_stb_image_broken(
        binding.album_id, target, access_token=access_token, reason=kind
    )
    return {"ok": True, "image_id": target}


def admin_album_broken_images(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    page: int = 1,
    limit: int = 50,
) -> dict[str, Any]:
    """管理员查看相册内失效图片，用于重新拉取或删除。"""
    from backend.app.services.wechat import sources as stb_sources

    binding = _admin_binding(db, session, binding_id)
    data = stb_sources.stb_broken_images(
        binding.album_id, page=max(1, int(page or 1)), limit=min(100, max(1, int(limit or 50)))
    )
    base = stb_sources.stb_public_base()
    items: list[dict[str, Any]] = []
    for row in data.get("images") or []:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        for key in ("url", "thumb"):
            item[key] = _absolute_asset(stb_sources._stb_display_url(item.get(key), base)[0])
        items.append(item)
    return {
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "total": int(data.get("total") or 0),
        "items": items,
    }


def admin_duplicate_uploads(
    db: Session,
    session: dict[str, Any],
    *,
    status: str = "pending",
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    """管理员查看内容重复的素材，决定加入相册或忽略。"""
    from backend.app.api import stb_admin

    admin_guard(db, session)
    status = status if status in ("pending", "joined", "ignored") else "pending"
    data = stb_admin.duplicate_uploads(
        status=status,
        page=max(1, int(page or 1)),
        limit=min(100, max(1, int(limit or 20))),
    )
    raw_items = data.get("items") or data.get("requests") or []
    items: list[dict[str, Any]] = []
    for row in raw_items:
        if not isinstance(row, dict):
            continue
        image = row.get("image") if isinstance(row.get("image"), dict) else {}
        target = row.get("targetAlbum") if isinstance(row.get("targetAlbum"), dict) else {}
        source = row.get("sourceAlbum") if isinstance(row.get("sourceAlbum"), dict) else {}
        thumb = str(image.get("thumb") or image.get("url") or row.get("thumb") or "")
        url = str(image.get("url") or row.get("url") or "")
        items.append(
            {
                "id": str(row.get("id") or row.get("_id") or ""),
                "name": str(image.get("name") or row.get("name") or ""),
                "thumb": _absolute_asset(thumb),
                "url": _absolute_asset(url),
                "md5": str(image.get("md5") or ""),
                "status": str(row.get("status") or ""),
                "album": str(target.get("name") or row.get("album") or ""),
                "album_id": str(target.get("_id") or row.get("album_id") or ""),
                "source_album": str(source.get("name") or row.get("source_album") or ""),
                "created_at": str(row.get("createdAt") or row.get("created_at") or ""),
            }
        )
    return {
        "items": items,
        "total": int(data.get("total") or len(items)),
        "page": int(data.get("page") or page),
        "status": status,
    }


def admin_decide_duplicate(
    db: Session, session: dict[str, Any], request_id: str, *, action: str
) -> dict[str, Any]:
    """对重复素材做出决策：加入相册或忽略。"""
    from backend.app.api import stb_admin

    admin_guard(db, session)
    if action not in ("join", "ignore"):
        raise WechatError(-1, "无效的决策动作")
    rid = str(request_id or "").strip()
    if not rid:
        raise WechatError(-1, "缺少重复素材 ID")
    result = stb_admin.decide_duplicate(rid, {"action": action})
    logger.info("duplicate decision id={} action={} admin={}", rid, action, session.get("uid"))
    return {"ok": True, "action": action, "result": result if isinstance(result, dict) else {}}


def admin_broken_summary(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    """我的页面通知中心：汇总各相册失效图片数量。"""
    from backend.app.services.wechat import sources as stb_sources

    admin_guard(db, session)
    rows = db.scalars(
        select(WechatAlbumBinding).order_by(
            WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id.desc()
        )
    ).all()
    items: list[dict[str, Any]] = []
    total = 0
    seen_albums: set[str] = set()
    for binding in rows[:100]:
        album_id = str(binding.album_id or "")
        if not album_id or album_id in seen_albums:
            continue
        seen_albums.add(album_id)
        try:
            data = stb_sources.stb_broken_images(album_id, page=1, limit=1)
        except Exception:  # noqa: BLE001
            continue
        count = int(data.get("total") or 0)
        if count <= 0:
            continue
        total += count
        items.append(
            {
                "binding_id": binding.id,
                "album_id": binding.album_id,
                "album_name": binding.album_name,
                "count": count,
            }
        )
    return {"total": total, "items": items}


def admin_refresh_broken_image(
    db: Session, session: dict[str, Any], binding_id: int, image_id: str
) -> dict[str, Any]:
    """按来源链接重新解析，写回可访问的原图地址。"""
    from fastapi import HTTPException

    from backend.app.services.wechat import sources as stb_sources

    binding = _admin_binding(db, session, binding_id)
    target = str(image_id or "").strip()
    if not _ALBUM_OBJECT_ID.match(target):
        raise WechatError(-1, "该图片没有可重新拉取的来源")
    try:
        data = stb_sources.refresh_stb_image(binding.album_id, target)
    except HTTPException as exc:
        raise WechatError(-1, _stb_error_text(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"重新拉取失败: {exc}") from exc
    return {"ok": True, "image_id": target, "url": data.get("url") or ""}


_BROKEN_REFRESH_LOCK = threading.Lock()
_BROKEN_REFRESH_JOBS: dict[str, dict[str, Any]] = {}
_BROKEN_REFRESH_TTL = 6 * 3600.0


def _broken_job_cleanup(now: float) -> None:
    for key in list(_BROKEN_REFRESH_JOBS):
        job = _BROKEN_REFRESH_JOBS.get(key) or {}
        if job.get("state") != "running" and now - float(job.get("finished_at") or 0) > _BROKEN_REFRESH_TTL:
            _BROKEN_REFRESH_JOBS.pop(key, None)


def _broken_collect_ids(album_id: str, cap: int = 2000) -> list[str]:
    from backend.app.services.wechat import sources as stb_sources

    ids: list[str] = []
    seen: set[str] = set()
    page = 1
    while len(ids) < cap:
        data = stb_sources.stb_broken_images(album_id, page=page, limit=100)
        rows = data.get("images") or []
        if not isinstance(rows, list) or not rows:
            break
        total = int(data.get("total") or 0)
        for row in rows:
            if not isinstance(row, dict):
                continue
            image_id = str(row.get("_id") or row.get("id") or "").strip()
            if image_id and image_id not in seen and _ALBUM_OBJECT_ID.match(image_id):
                seen.add(image_id)
                ids.append(image_id)
        if len(rows) < 100 or (total and len(ids) >= total):
            break
        page += 1
    return ids[:cap]


def _broken_refresh_worker(album_id: str, ids: list[str], job: dict[str, Any]) -> None:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from backend.app.services.wechat import sources as stb_sources

    def one(image_id: str) -> tuple[bool, str]:
        try:
            stb_sources.refresh_stb_image(album_id, image_id)
            return True, ""
        except Exception as exc:  # noqa: BLE001
            detail = getattr(exc, "detail", None)
            return False, str(detail or exc)[:160]

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(one, image_id) for image_id in ids]
            for future in as_completed(futures):
                try:
                    ok, message = future.result()
                except Exception as exc:  # noqa: BLE001
                    ok, message = False, str(exc)[:160]
                with _BROKEN_REFRESH_LOCK:
                    job["processed"] = int(job.get("processed") or 0) + 1
                    if ok:
                        job["restored"] = int(job.get("restored") or 0) + 1
                    else:
                        job["failed"] = int(job.get("failed") or 0) + 1
                        if not job.get("last_error"):
                            job["last_error"] = message
        with _BROKEN_REFRESH_LOCK:
            job["state"] = "done"
            job["finished_at"] = time.time()
    except Exception as exc:  # noqa: BLE001
        logger.exception("broken refresh job failed album={}", album_id)
        with _BROKEN_REFRESH_LOCK:
            job["state"] = "failed"
            job["error"] = str(exc)[:200]
            job["finished_at"] = time.time()


def admin_start_broken_refresh(
    db: Session, session: dict[str, Any], binding_id: int
) -> dict[str, Any]:
    """后台批量尝试恢复相册全部失效图片，完成后可再清理仍失败项。"""
    binding = _admin_binding(db, session, binding_id)
    now = time.time()
    with _BROKEN_REFRESH_LOCK:
        _broken_job_cleanup(now)
        existing = _BROKEN_REFRESH_JOBS.get(binding.album_id)
        if existing and existing.get("state") == "running":
            return {"ok": True, "already_running": True, "job": dict(existing)}
    ids = _broken_collect_ids(binding.album_id)
    job: dict[str, Any] = {
        "album_id": binding.album_id,
        "state": "running",
        "total": len(ids),
        "processed": 0,
        "restored": 0,
        "failed": 0,
        "started_at": time.time(),
        "finished_at": 0.0,
        "last_error": "",
    }
    if not ids:
        job["state"] = "done"
        job["finished_at"] = time.time()
        with _BROKEN_REFRESH_LOCK:
            _BROKEN_REFRESH_JOBS[binding.album_id] = job
        return {"ok": True, "already_running": False, "job": dict(job)}
    with _BROKEN_REFRESH_LOCK:
        _BROKEN_REFRESH_JOBS[binding.album_id] = job
    threading.Thread(
        target=_broken_refresh_worker,
        args=(binding.album_id, ids, job),
        daemon=True,
        name=f"broken-refresh-{binding.album_id[:8]}",
    ).start()
    with _BROKEN_REFRESH_LOCK:
        return {"ok": True, "already_running": False, "job": dict(job)}


def admin_broken_refresh_status(
    db: Session, session: dict[str, Any], binding_id: int
) -> dict[str, Any]:
    binding = _admin_binding(db, session, binding_id)
    now = time.time()
    with _BROKEN_REFRESH_LOCK:
        _broken_job_cleanup(now)
        job = _BROKEN_REFRESH_JOBS.get(binding.album_id)
        snapshot = dict(job) if job else {
            "album_id": binding.album_id,
            "state": "idle",
            "total": 0,
            "processed": 0,
            "restored": 0,
            "failed": 0,
            "finished_at": 0.0,
        }
    return {"ok": True, "job": snapshot}


def admin_delete_broken_images(
    db: Session, session: dict[str, Any], binding_id: int
) -> dict[str, Any]:
    """批量清理相册内全部失效图片（复用 STB 批量删除）。"""
    from backend.app.api import stb_admin

    binding = _admin_binding(db, session, binding_id)
    with _BROKEN_REFRESH_LOCK:
        existing = _BROKEN_REFRESH_JOBS.get(binding.album_id)
        if existing and existing.get("state") == "running":
            raise WechatError(-1, "正在批量恢复中，请等待完成后再清理")
    ids = _broken_collect_ids(binding.album_id)
    if not ids:
        return {"ok": True, "total": 0, "deleted": 0}
    deleted = 0
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        result = stb_admin._call(
            "POST", "/api/admin/images/batch", json={"action": "delete", "ids": chunk}
        )
        if isinstance(result, dict):
            deleted += int(result.get("affected") or 0)
    with _BROKEN_REFRESH_LOCK:
        _BROKEN_REFRESH_JOBS.pop(binding.album_id, None)
    logger.info("broken images deleted album={} deleted={}/{}", binding.album_id, deleted, len(ids))
    return {"ok": True, "total": len(ids), "deleted": deleted}


def _stb_error_text(exc: Exception) -> str:
    detail = getattr(exc, "detail", "")
    if isinstance(detail, str) and detail:
        return detail
    return "STB 请求失败"


# ---- 平台解析存入相册（仅管理员） ----

_PARSE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
_PARSE_IMAGE_MAX_BYTES = 25 * 1024 * 1024
_PARSE_VIDEO_MAX_BYTES = 300 * 1024 * 1024
_PARSE_MAX_LINKS = 5
_PARSE_MAX_MEDIA = 60
_PARSE_UPLOAD_EMAIL = "mini-parse@wo58.cn"

_EXT_BY_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
}


def _parse_media_ext(url: str, content_type: str, fallback: str) -> str:
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    if kind in _EXT_BY_TYPE:
        return _EXT_BY_TYPE[kind]
    suffix = os.path.splitext(urlparse(url).path)[1].lower()
    if suffix and len(suffix) <= 5:
        return suffix
    return fallback


_MEDIA_REFERERS = (
    ("xiaohongshu", "https://www.xiaohongshu.com/"),
    ("xhscdn", "https://www.xiaohongshu.com/"),
    ("weibo", "https://m.weibo.cn/"),
    ("douyin", "https://www.douyin.com/"),
    ("kuaishou", "https://www.kuaishou.com/"),
    ("bilibili", "https://www.bilibili.com/"),
    ("youtube", "https://www.youtube.com/"),
    ("instagram", "https://www.instagram.com/"),
    ("tiktok", "https://www.tiktok.com/"),
)


def _media_referers(url: str, referer: str) -> list[str]:
    """按平台依次尝试 Referer，避免 CDN 因来源校验拒绝下载。"""
    host = (urlparse(url).hostname or "").lower()
    candidates = [referer]
    for key, base in _MEDIA_REFERERS:
        if key in host:
            candidates.append(base)
            break
    candidates.append("")
    ordered: list[str] = []
    for item in candidates:
        value = str(item or "").strip()
        if value not in ordered:
            ordered.append(value)
    return ordered


def _download_media(url: str, referer: str, max_bytes: int) -> tuple[bytes, str]:
    last_error = "下载失败"
    for ref in _media_referers(url, referer):
        headers = {
            "User-Agent": _PARSE_UA,
            "Accept": "image/avif,image/webp,image/apng,image/*,video/*,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        if ref:
            headers["Referer"] = ref
        try:
            with httpx.stream(
                "GET", url, headers=headers, follow_redirects=True, timeout=60
            ) as resp:
                resp.raise_for_status()
                content_type = resp.headers.get("content-type") or ""
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise WechatError(-1, "素材体积超过限制")
                    chunks.append(chunk)
            content = b"".join(chunks)
            if not content:
                last_error = "素材内容为空"
                continue
            return content, content_type
        except WechatError:
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc) or exc.__class__.__name__
            continue
    raise WechatError(-1, f"素材下载失败：{last_error}")


def _is_account_risk_error(message: str) -> bool:
    """账号级风控/异常：换一个账号可继续，不应当判定 Cookie 失效。"""
    text = str(message or "").lower()
    return any(
        key in text
        for key in (
            "账号异常",
            "300011",
            "风控",
            "访问频繁",
            "操作频繁",
            "请求太频繁",
            "rate limit",
            "too many requests",
            "spam",
            "429",
        )
    )


def _resolve_xhs_media(db: Session, link: str) -> dict[str, Any]:
    """用内容库的小红书 PC 账号直接取笔记详情，返回可下载的媒体地址。"""
    from backend.app.api.platforms.xhs.pc import (
        _cookies_to_string,
        _normalize_detail_payload,
        get_xhs_pc_api_adapter_factory,
    )
    from backend.app.api.quick_save import (
        _is_login_error,
        _mark_expired,
        _normalize_xhs_url,
        _resolve_link,
    )
    from backend.app.models import AccountCookieVersion, PlatformAccount

    resolved, _platform = _resolve_link(link)
    resolved, note_id_hint = _normalize_xhs_url(resolved)
    accounts = db.scalars(
        select(PlatformAccount).where(
            PlatformAccount.platform == "xhs",
            PlatformAccount.status != "expired",
            PlatformAccount.status != "deleted",
        )
    ).all()
    usable = sorted(accounts, key=lambda item: 0 if str(item.status or "") == "active" else 1)
    if not usable:
        raise WechatError(-1, "没有可用的小红书账号，请先在账号矩阵登录")
    factory = get_xhs_pc_api_adapter_factory()
    last_error = ""
    for account in usable:
        cookie_version = db.scalars(
            select(AccountCookieVersion)
            .where(AccountCookieVersion.platform_account_id == account.id)
            .order_by(AccountCookieVersion.created_at.desc())
        ).first()
        if cookie_version is None:
            last_error = "账号缺少 Cookie"
            continue
        try:
            cookies = _cookies_to_string(decrypt_text(cookie_version.encrypted_cookies))
            ok, message, raw = factory(cookies).get_note_info(resolved)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            continue
        if not ok:
            last_error = str(message or "小红书详情抓取失败")
            if _is_login_error(last_error):
                _mark_expired(db, account, last_error)
                continue
            if _is_account_risk_error(last_error):
                # 当前账号被风控/限流，尝试账号池中的其他账号。
                account.status_message = f"链接速存解析风控：{last_error}"[:500]
                db.commit()
                continue
            break
        normalized = _normalize_detail_payload(raw or {}, source_url=resolved)
        images = [str(url) for url in (normalized.get("image_urls") or []) if url]
        video = str(normalized.get("video_url") or "")
        cover = str(normalized.get("cover_url") or (images[0] if images else ""))
        return {
            "platform": "xhs",
            "title": str(normalized.get("title") or ""),
            "author": str(normalized.get("author_name") or ""),
            "coverUrl": cover,
            "videoUrl": video,
            "images": images,
            "origins": list(images),
        }
    raise WechatError(-1, last_error or "所有小红书账号均不可用")


def _resolve_parse_source(db: Session, link: str) -> dict[str, Any]:
    """小红书走内容库账号解析，其余平台沿用 STB 解析服务。"""
    from backend.app.api.quick_save import _detect_platform
    from backend.app.services.wechat import sources as stb_sources

    if _detect_platform(link) == "xhs":
        return _resolve_xhs_media(db, link)
    try:
        return stb_sources.resolve_share_link(link)
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, _stb_error_text(exc)) from exc


_PARSE_RESOLVE_TTL = 300
_PARSE_RESOLVE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_PARSE_RESOLVE_LOCK = threading.Lock()


def _resolve_parse_cached(db: Session, link: str) -> dict[str, Any]:
    """短时缓存解析结果，避免逐素材入库时重复调用平台接口。"""
    now = time.time()
    with _PARSE_RESOLVE_LOCK:
        cached = _PARSE_RESOLVE_CACHE.get(link)
        if cached is not None and now - cached[0] < _PARSE_RESOLVE_TTL:
            return cached[1]
    data = _resolve_parse_source(db, link)
    with _PARSE_RESOLVE_LOCK:
        if len(_PARSE_RESOLVE_CACHE) >= 64:
            stale = sorted(_PARSE_RESOLVE_CACHE.items(), key=lambda item: item[1][0])[:16]
            for key, _ in stale:
                _PARSE_RESOLVE_CACHE.pop(key, None)
        _PARSE_RESOLVE_CACHE[link] = (now, data)
    return data


_SOURCE_IMAGE_ID_RE = re.compile(r"/(?:notes_pre_post|note_pre_post_uhdr)/([A-Za-z0-9]+)")


def _source_image_id(value: Any) -> str:
    """提取来源平台图片唯一标识；小红书不同 CDN 共用同一个 notes_pre_post id。"""
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = _SOURCE_IMAGE_ID_RE.search(raw)
    if match:
        return match.group(1)
    parsed = urlparse(raw)
    segment = parsed.path.rstrip("/").rsplit("/", 1)[-1].split("!")[0]
    if segment.startswith("1040g") and len(segment) >= 16 and segment.isalnum():
        return segment
    return ""


def _parse_entries(data: dict[str, Any], link: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    video = str(data.get("videoUrl") or "").strip()
    if video:
        entries.append({"type": "video", "url": video, "index": 0, "image_id": ""})
    images = [str(url or "").strip() for url in (data.get("images") or [])]
    count = len([url for url in images if url])
    is_xhs = str(data.get("platform") or "").strip().lower() == "xhs"
    for index, target in enumerate(images):
        if not target:
            continue
        image_id = _source_image_id(target)
        entry = {
            "type": "image",
            "url": target,
            "index": index,
            "image_id": image_id,
            "image_count": count,
        }
        if is_xhs and image_id:
            # 入库下载走按 token 探测的原始图接口，避免固定拼接的 q/100 变体 404。
            entry["download_token"] = image_id
        entries.append(entry)
    return entries[:_PARSE_MAX_MEDIA]


def admin_parse_preview(
    db: Session, session: dict[str, Any], binding_id: int, *, text: str
) -> dict[str, Any]:
    """解析分享链接，返回平台、标题与可入库素材（不落库）。"""
    from backend.app.api.quick_save import _extract_links

    binding = _admin_binding(db, session, binding_id)
    links = _extract_links(text or "")[:_PARSE_MAX_LINKS]
    if not links:
        raise WechatError(-1, "没有识别到支持的分享链接")
    notes: list[dict[str, Any]] = []
    for link in links:
        data = _resolve_parse_cached(db, link)
        entries = _parse_entries(data, link)
        cover = _absolute_asset(str(data.get("coverUrl") or ""))
        notes.append(
            {
                "url": link,
                "platform": str(data.get("platform") or ""),
                "title": str(data.get("title") or ""),
                "author": str(data.get("author") or ""),
                "cover": cover,
                "media": entries,
                "count": len(entries),
            }
        )
    return {
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "notes": notes,
    }


_SOURCE_PAGE_HOSTS = (
    "xiaohongshu.com",
    "xhslink.com",
    "weibo.com",
    "weibo.cn",
    "douyin.com",
    "iesdouyin.com",
    "bilibili.com",
    "b23.tv",
    "instagram.com",
    "x.com",
    "twitter.com",
    "kuaishou.com",
    "youtube.com",
    "youtu.be",
    "qq.com",
)


def _source_page_allowed(value: str) -> bool:
    parsed = urlparse(str(value or "").strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in ("http", "https") or not host:
        return False
    return any(host == suffix or host.endswith("." + suffix) for suffix in _SOURCE_PAGE_HOSTS)


def admin_original_from_source(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    image_id: str,
    *,
    source_page_url: str,
    index: int = 0,
    source_image_id: str = "",
    expected_count: int = 0,
) -> dict[str, Any]:
    """仅存缩略图时，按帖子链接重新解析并返回对应原图地址。

    优先用入库时记录的图片唯一标识匹配；没有标识时按位置匹配，位置可能因
    帖子增删图而偏移，因此数量与入库时不一致时要求前端展示候选图选择。
    """
    binding = _admin_binding(db, session, binding_id)
    link = str(source_page_url or "").strip()
    if not _source_page_allowed(link):
        raise WechatError(-1, "来源链接不支持解析")
    from backend.app.services.wechat.sources import get_stb_image_original

    cached_original = get_stb_image_original(binding.album_id, str(image_id or ""))

    def _cached_response(match_type: str, original_url: str) -> dict[str, Any]:
        return {
            "ok": True,
            "image_id": str(image_id or ""),
            "album_id": binding.album_id,
            "platform": str(cached_original.get("platform") or ""),
            "title": "",
            "index": int(cached_original.get("sourceIndex") or index or 0),
            "count": int(cached_original.get("sourceImageCount") or 0),
            "matched": True,
            "match_type": match_type,
            "needs_choice": False,
            "original_url": original_url,
            "candidates": [],
        }

    # 已归档的原始字节优先直接返回，避免用户等待在线解析。
    if str(cached_original.get("telegramOriginalFileId") or "").strip():
        api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
        return _cached_response(
            "telegram",
            f"{api_base}/api/media/telegram-original"
            f"?album_id={quote(binding.album_id, safe='')}"
            f"&image_id={quote(str(image_id or ''), safe='')}",
        )

    # 小红书入库时记录了图片 token：直接交给服务端原图接口探测，
    # 命中 7 天缓存时无需重新解析帖子。
    cached_image_id = str(cached_original.get("sourceImageId") or "").strip()
    cached_platform = str(cached_original.get("platform") or "").strip().lower()
    xhs_token = str(source_image_id or cached_image_id).strip()
    if (
        xhs_token
        and len(xhs_token) >= 16
        and (cached_platform == "xhs" or xhs_token.startswith("1040g"))
    ):
        api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
        if api_base:
            return _cached_response(
                "xhs-original",
                f"{api_base}/api/media/xhs-original?token={quote(xhs_token, safe='')}&fmt=jpg&v=2",
            )

    cached_origin = str(cached_original.get("originUrl") or "").strip()
    if cached_origin and "wo58.cn" not in cached_origin.lower() and "stbfile" not in cached_origin.lower():
        return _cached_response("cached", cached_origin.split("!")[0])

    try:
        data = _resolve_parse_cached(db, link)
    except Exception as exc:  # noqa: BLE001
        logger.warning("original from source parse failed link={} err={}", link[:180], exc)
        raise WechatError(-1, "帖子解析失败，且没有可用的原图备份") from exc
    images: list[dict[str, Any]] = []
    for position, value in enumerate(data.get("images") or []):
        target = str(value or "").strip()
        if target:
            images.append(
                {
                    "index": position,
                    "url": target,
                    "image_id": _source_image_id(target),
                }
            )
    if not images:
        raise WechatError(-1, "帖子未解析到图片")
    count = len(images)
    wanted_id = str(source_image_id or "").strip()
    try:
        wanted_index = int(index)
    except (TypeError, ValueError):
        wanted_index = 0
    try:
        expected = int(expected_count or 0)
    except (TypeError, ValueError):
        expected = 0

    matched: Optional[dict[str, Any]] = None
    match_type = ""
    needs_choice = False
    if wanted_id:
        matched = next(
            (item for item in images if item["image_id"] and item["image_id"] == wanted_id),
            None,
        )
        if matched is not None:
            match_type = "id"
        else:
            # 图片已从帖子删除或 CDN 标识变化，交给用户从候选图里选
            needs_choice = True
    else:
        if expected and expected != count:
            needs_choice = True
        elif count > 1 and not expected:
            # 历史记录没有位置与数量信息，多图时无法确定对应关系
            needs_choice = True
        elif 0 <= wanted_index < count:
            matched = images[wanted_index]
            match_type = "index"
        else:
            needs_choice = True

    platform = str(data.get("platform") or "")
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")

    def proxied(target: str) -> str:
        if not api_base:
            return target
        suffix = f"&platform={quote(platform, safe='')}" if platform else ""
        return f"{api_base}/api/media/proxy?url={quote(target, safe='')}{suffix}"

    candidates = [
        {
            "index": item["index"],
            "image_id": item["image_id"],
            "url": proxied(item["url"]),
        }
        for item in images
    ]
    if matched is not None:
        try:
            from backend.app.services.telegram_archive import schedule_archive_url

            schedule_archive_url(
                album_id=binding.album_id,
                image_id=str(image_id or ""),
                url=matched["url"],
                platform=platform,
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("telegram original schedule failed image={} err={}", image_id, exc)
        try:
            from backend.app.services.wechat.sources import set_stb_source_meta

            set_stb_source_meta(
                binding.album_id,
                str(image_id or ""),
                {
                    "sourcePageUrl": link,
                    "platform": platform,
                    "originUrl": matched["url"],
                    "sourceIndex": matched["index"],
                    "sourceImageId": matched["image_id"],
                    "sourceImageCount": count,
                },
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("source meta backfill failed binding={} image={} err={}", binding.id, image_id, exc)
    return {
        "ok": True,
        "image_id": str(image_id or ""),
        "album_id": binding.album_id,
        "platform": platform,
        "title": str(data.get("title") or ""),
        "index": matched["index"] if matched is not None else wanted_index,
        "count": count,
        "matched": matched is not None,
        "match_type": match_type,
        "needs_choice": needs_choice or matched is None,
        "original_url": proxied(matched["url"]) if matched is not None else "",
        "candidates": candidates,
    }

def admin_set_source_meta(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    image_id: str,
    *,
    source_page_url: str,
    source_index: int,
    source_image_id: str = "",
    source_image_count: int = 0,
) -> dict[str, Any]:
    """回填用户选定的帖子位置与图片唯一标识，后续保存可直接精确匹配。"""
    from backend.app.services.wechat.sources import set_stb_source_meta

    binding = _admin_binding(db, session, binding_id)
    link = str(source_page_url or "").strip()
    if not _source_page_allowed(link):
        raise WechatError(-1, "来源链接不支持解析")
    try:
        wanted_index = max(0, int(source_index))
    except (TypeError, ValueError):
        wanted_index = 0
    payload: dict[str, Any] = {
        "sourcePageUrl": link,
        "sourceIndex": wanted_index,
        "sourceImageId": str(source_image_id or "").strip(),
    }
    count = int(source_image_count or 0)
    if count > 0:
        payload["sourceImageCount"] = count
    data = set_stb_source_meta(binding.album_id, str(image_id or ""), payload)
    if not data:
        raise WechatError(-1, "回填原图信息失败")
    return {"ok": True, "image_id": str(image_id or ""), "source": data.get("source") or payload}


def admin_parse_store(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    url: str,
    indexes: Optional[list[int]] = None,
) -> dict[str, Any]:
    """解析链接并把选中的素材下载后上传到指定相册。"""
    from backend.app.api import stb_admin

    binding = _admin_binding(db, session, binding_id)
    link = str(url or "").strip()
    if not link:
        raise WechatError(-1, "缺少分享链接")
    data = _resolve_parse_cached(db, link)
    entries = _parse_entries(data, link)
    if not entries:
        raise WechatError(-1, "链接未解析到可入库的素材")
    wanted = {int(i) for i in (indexes or []) if isinstance(i, int) or str(i).isdigit()}
    selected = [
        (idx, item) for idx, item in enumerate(entries) if not wanted or idx in wanted
    ]
    if not selected:
        raise WechatError(-1, "请选择要入库的素材")
    uploaded: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    failed = 0
    api_base = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    for idx, entry in selected:
        max_bytes = (
            _PARSE_VIDEO_MAX_BYTES if entry["type"] == "video" else _PARSE_IMAGE_MAX_BYTES
        )
        try:
            download_token = str(entry.get("download_token") or "").strip()
            if download_token:
                from backend.app.api.media_proxy import fetch_xhs_original

                content, content_type = fetch_xhs_original(download_token)
            else:
                content, content_type = _download_media(entry["url"], link, max_bytes)
            if len(content) > max_bytes:
                raise WechatError(-1, "素材体积超过限制")
            ext = _parse_media_ext(
                entry["url"], content_type, ".mp4" if entry["type"] == "video" else ".jpg"
            )
            filename = f"parse-{binding.id}-{idx}{ext}"
            origin_url = entry["url"]
            if download_token and api_base:
                origin_url = (
                    f"{api_base}/api/media/xhs-original?token={quote(download_token, safe='')}&fmt=jpg&v=2"
                )
            source_meta = {
                "source": "parse",
                "platform": str(data.get("platform") or ""),
                "originUrl": origin_url,
                "sourcePageUrl": link,
                "sourcePageTitle": str(data.get("title") or ""),
                "sourceIndex": entry.get("index"),
                "sourceImageId": entry.get("image_id") or "",
                "sourceImageCount": entry.get("image_count") or 0,
            }
            result = stb_admin.upload_album_image(
                binding.album_id,
                filename=filename,
                content=content,
                content_type=content_type,
                email=_PARSE_UPLOAD_EMAIL,
                client_ip="",
                auto_approve=True,
                source_meta=source_meta,
            )
        except Exception as exc:  # noqa: BLE001
            failed += 1
            reason = (
                getattr(exc, "detail", None)
                or str(exc)
                or "素材入库失败"
            )
            reason = str(reason)[:300]
            errors.append(
                {
                    "index": idx,
                    "type": entry["type"],
                    "url": entry["url"],
                    "reason": reason,
                }
            )
            logger.warning(
                "parse store item failed binding={} album={} idx={} type={} url={} err={}",
                binding.id,
                binding.album_id,
                idx,
                entry["type"],
                entry["url"][:180],
                reason,
            )
            continue
        if entry["type"] == "image" and isinstance(result, dict):
            uploaded_id = str(result.get("id") or "")
            duplicate = bool(result.get("pendingDuplicate") or result.get("dedup") == "md5")
            if uploaded_id and not duplicate:
                try:
                    from backend.app.services.telegram_archive import schedule_archive_bytes

                    schedule_archive_bytes(
                        album_id=binding.album_id,
                        image_id=uploaded_id,
                        content=content,
                        platform=str(data.get("platform") or ""),
                        url=entry["url"],
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.debug("telegram original schedule failed image={} err={}", uploaded_id, exc)
        if isinstance(result, dict) and (
            result.get("pendingDuplicate") or result.get("dedup") == "md5"
        ):
            duplicates.append(
                {
                    "type": entry["type"],
                    "id": str(result.get("id") or ""),
                    "reason": "相册中已存在相同素材",
                }
            )
            logger.info(
                "parse store duplicate binding={} album={} idx={} type={} id={}",
                binding.id,
                binding.album_id,
                idx,
                entry["type"],
                result.get("id"),
            )
            continue
        uploaded.append(
            {
                "type": entry["type"],
                "id": str(result.get("id") or "") if isinstance(result, dict) else "",
            }
        )
    logger.info(
        "parse store finished binding={} album={} uploaded={} duplicate={} failed={}",
        binding.id,
        binding.album_id,
        len(uploaded),
        len(duplicates),
        failed,
    )
    if not uploaded and not duplicates:
        reasons: list[str] = []
        for item in errors:
            text = str(item.get("reason") or "").strip()
            if text and text not in reasons:
                reasons.append(text)
        detail = "；".join(reasons)[:300] or "素材下载或上传失败"
        raise WechatError(-1, f"入库失败：{detail}")
    return {
        "ok": True,
        "binding_id": binding.id,
        "album_id": binding.album_id,
        "album_name": binding.album_name,
        "uploaded": len(uploaded),
        "duplicates": len(duplicates),
        "failed": failed,
        "items": uploaded,
        "duplicate_items": duplicates,
        "errors": errors,
    }

# ---------------------------------------------------------------------------
# 小程序报错 / 用户反馈上报
# ---------------------------------------------------------------------------
_FEEDBACK_RATE: dict[str, list[float]] = {}
_FEEDBACK_RATE_LOCK = threading.Lock()
_FEEDBACK_RATE_WINDOW = 60.0
_FEEDBACK_RATE_MAX = 30


def _feedback_json(value: Any, limit: int = 4000) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            text = str(value)
    return text[: max(0, int(limit))]


def _feedback_parse(value: Any) -> Any:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return text


def _feedback_rate_ok(key: str) -> bool:
    now = time.time()
    with _FEEDBACK_RATE_LOCK:
        hits = [t for t in _FEEDBACK_RATE.get(key, []) if now - t < _FEEDBACK_RATE_WINDOW]
        if len(hits) >= _FEEDBACK_RATE_MAX:
            _FEEDBACK_RATE[key] = hits
            return False
        hits.append(now)
        _FEEDBACK_RATE[key] = hits
        if len(_FEEDBACK_RATE) > 2000:
            for stale in list(_FEEDBACK_RATE.keys())[:500]:
                _FEEDBACK_RATE.pop(stale, None)
        return True


def submit_mini_feedback(
    db: Session,
    *,
    token: str = "",
    payload: dict[str, Any] | None = None,
    ip: str = "",
) -> dict[str, Any]:
    """接收小程序报错/用户反馈：带有效登录时附带用户身份，未登录也可上报。"""
    data = payload or {}
    session: Optional[dict[str, Any]] = None
    if token:
        try:
            session = read_session(token)
        except Exception:
            session = None
    user: Optional[WechatMiniUser] = None
    if session:
        try:
            user = db.get(WechatMiniUser, int(session.get("uid") or 0))
        except Exception:
            user = None
    client_user = data.get("user") if isinstance(data.get("user"), dict) else {}
    uid = str((user.uid if user is not None else "") or client_user.get("uid") or "")[:32]
    user_id = int(user.id) if user is not None else int(client_user.get("id") or 0)
    nickname = str((user.nickname if user is not None else "") or client_user.get("nickname") or "")[:64]
    subject_hash = str((session or {}).get("sh") or "")[:64]
    openid_hash = str((session or {}).get("moh") or "")[:64]
    unionid_hash = str((session or {}).get("uh") or "")[:64]
    if subject_hash:
        rate_key = subject_hash
    elif ip:
        rate_key = "ip:" + link_service.hmac_hex(ip, "ip")
    else:
        rate_key = "uid:" + (uid or "anon")
    if not _feedback_rate_ok(rate_key):
        return {"ok": True, "throttled": True}
    row = WechatMiniFeedback(
        user_id=user_id,
        uid=uid,
        nickname=nickname,
        subject_hash=subject_hash,
        openid_hash=openid_hash,
        unionid_hash=unionid_hash,
        page=str(data.get("page") or "")[:128],
        page_query=_feedback_json(data.get("query") or {}),
        page_state=_feedback_json(data.get("state") or {}),
        app_version=str(data.get("app_version") or "")[:32],
        scene=str(data.get("scene") or "")[:128],
        launch_scene=str(data.get("launch_scene") or "")[:32],
        platform=str(data.get("platform") or "")[:32],
        system=str(data.get("system") or "")[:128],
        network=str(data.get("network") or "")[:16],
        error_type=str(data.get("type") or "error")[:32],
        error_message=str(data.get("message") or "")[:2000],
        error_detail=_feedback_json(data.get("detail") if data.get("detail") is not None else {}),
        client_time=str(data.get("client_time") or "")[:32],
        ip_hash=link_service.hmac_hex(ip, "ip") if ip else "",
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        logger.exception("mini feedback save failed")
        raise WechatError(-1, "反馈上报失败")
    logger.warning(
        f"mini feedback saved id={row.id} uid={row.uid or '-'} page={row.page} "
        f"type={row.error_type} msg={row.error_message[:200] if row.error_message else ''}"
    )
    return {"ok": True, "id": row.id}


def admin_mini_feedbacks(
    db: Session,
    session: dict[str, Any],
    *,
    page: int = 1,
    limit: int = 20,
    keyword: str = "",
    error_type: str = "",
) -> dict[str, Any]:
    admin_guard(db, session)
    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 20)))
    statement = select(WechatMiniFeedback)
    kw = (keyword or "").strip()
    if kw:
        like = f"%{kw}%"
        statement = statement.where(
            or_(
                WechatMiniFeedback.uid.like(like),
                WechatMiniFeedback.nickname.like(like),
                WechatMiniFeedback.page.like(like),
                WechatMiniFeedback.error_message.like(like),
            )
        )
    if error_type:
        statement = statement.where(WechatMiniFeedback.error_type == error_type.strip()[:32])
    else:
        statement = statement.where(
            WechatMiniFeedback.error_type.not_in(("maintenance_compensation", "maintenance_ignored"))
        )
    total = int(db.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    rows = db.scalars(
        statement.order_by(WechatMiniFeedback.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    ).all()
    items = [
        {
            "id": row.id,
            "user_id": int(row.user_id or 0),
            "uid": row.uid or "",
            "nickname": row.nickname or "",
            "subject_hash": (row.subject_hash or "")[:12],
            "page": row.page or "",
            "query": _feedback_parse(row.page_query),
            "state": _feedback_parse(row.page_state),
            "app_version": row.app_version or "",
            "scene": row.scene or "",
            "launch_scene": row.launch_scene or "",
            "platform": row.platform or "",
            "system": row.system or "",
            "network": row.network or "",
            "type": row.error_type or "",
            "message": row.error_message or "",
            "detail": _feedback_parse(row.error_detail),
            "client_time": row.client_time or "",
            "created_at": row.created_at.isoformat() if row.created_at else "",
        }
        for row in rows
    ]
    return {"items": items, "total": total, "page": page, "limit": limit}
