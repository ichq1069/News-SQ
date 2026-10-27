from __future__ import annotations

import os
import secrets
import time
from datetime import timedelta
from typing import Any, Optional
from urllib.parse import quote, urlparse

import httpx
from loguru import logger
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.security import decrypt_text
from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import (
    Note,
    NoteAsset,
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniNonce,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatUnionidBinding,
)
from backend.app.core.signed_url import sign_media_url, sign_remote_image_url
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat import mini_client
from backend.app.services.wechat.errors import WechatError

MINI_SUB = "mini"
NONCE_TTL_SECONDS = 600
_URL_LINK_CACHE: dict[int, tuple[str, float]] = {}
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
            timeout=20,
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


def capture_unionid(db: Session, account: WechatAccount, openid: str, timeout: float = 10.0) -> None:
    """公众号侧拿到 openid 后尽力补 unionid，失败不影响主流程。"""
    if not openid:
        return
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
        if unionid:
            record_unionid(db, account.id, unionid, openid)
    except Exception:
        db.rollback()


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
    if user is None:
        user = WechatMiniUser(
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

    session = {
        "uid": user.id,
        "moh": mini_openid_hash,
        "uh": unionid_hash,
        "sh": subject,
    }
    return {
        "token": _issue_session(session),
        "expires_in": _session_ttl(),
        "unionid_bound": bool(account_ids),
        "account_ids": account_ids,
        "ad_unit_id": primary_ad_unit(db),
        "ad_units": ad_units(db, "rewarded"),
        "subscribe_template_ids": notify_service.mini_template_ids(db),
        "albums": list_albums(db, session),
    }


def _visible_bindings(db: Session, session: dict[str, Any]) -> list[WechatAlbumBinding]:
    statement = (
        select(WechatAlbumBinding)
        .join(WechatAccount, WechatAccount.id == WechatAlbumBinding.account_id)
        .where(WechatAlbumBinding.enabled.is_(True), WechatAccount.enabled.is_(True))
    )
    account_ids = unionid_account_ids(db, str(session.get("uh") or ""))
    if account_ids:
        statement = statement.where(WechatAlbumBinding.account_id.in_(account_ids))
    else:
        whitelist = _account_whitelist()
        if whitelist:
            statement = statement.where(WechatAlbumBinding.account_id.in_(whitelist))
    return list(
        db.scalars(
            statement.order_by(WechatAlbumBinding.priority.desc(), WechatAlbumBinding.id)
        ).all()
    )


def list_albums(db: Session, session: dict[str, Any]) -> list[dict[str, Any]]:
    subject = _session_subject(session)
    day = link_service.day_key()
    bindings = _visible_bindings(db, session)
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
    return [
        {
            "id": binding.id,
            "account_id": binding.account_id,
            "account_name": accounts[binding.account_id].name if binding.account_id in accounts else "",
            "album_id": binding.album_id,
            "album_name": binding.album_name,
            "keyword": binding.keyword,
            "date_mode": binding.date_mode,
            "unlock_open_mode": binding.unlock_open_mode or "miniapp",
            "unlocked": binding.id in unlocks,
        }
        for binding in bindings
    ]


def _binding(db: Session, binding_id: int) -> WechatAlbumBinding:
    binding = db.get(WechatAlbumBinding, binding_id)
    if binding is None or not binding.enabled:
        raise WechatError(-1, "相册绑定不存在或已停用")
    account = db.get(WechatAccount, binding.account_id)
    if account is None or not account.enabled:
        raise WechatError(-1, "公众号账号已停用")
    return binding


def create_nonce(db: Session, session: dict[str, Any], binding_id: int) -> dict[str, Any]:
    binding = _binding(db, binding_id)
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
    return {"nonce": nonce, "expires_in": NONCE_TTL_SECONDS, "binding_id": binding.id}


def mark_ad_click(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    nonce: str,
    *,
    ip: str = "",
    user_agent: str = "",
) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    subject = _session_subject(session)
    now = shanghai_now()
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


def _link_for(db: Session, binding: WechatAlbumBinding, subject: str) -> tuple[Any, str]:
    identity = f"mini:{subject}"
    link, _, _ = link_service.issue_link(db, binding, openid=identity, viewer_hash=subject)
    token = link_service.sign_entry_token(link_service.entry_payload(binding, link, subject))
    return link, token


def access(db: Session, session: dict[str, Any], binding_id: int) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    subject = _session_subject(session)
    unlock = _today_unlock(db, subject, binding.id)
    if unlock is None:
        raise WechatError(-1, "今日尚未解锁该相册")
    link, token = _link_for(db, binding, subject)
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
    }


def list_album_images(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    *,
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    from backend.app.services.wechat.sources import list_stb_images

    binding = _binding(db, binding_id)
    subject = _session_subject(session)
    if _today_unlock(db, subject, binding.id) is None:
        raise WechatError(-1, "今日尚未解锁该相册")
    data = list_stb_images(album_id=binding.album_id, page=page, page_size=page_size)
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
    }


def unlock(
    db: Session,
    session: dict[str, Any],
    binding_id: int,
    nonce: str,
    *,
    ad_unit_id_value: str = "",
) -> dict[str, Any]:
    binding = _binding(db, binding_id)
    subject = _session_subject(session)
    now = shanghai_now()
    day = link_service.day_key(now)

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
        raise WechatError(-1, "解锁凭证无效或已过期，请重新观看广告")
    if _require_ad_click() and nonce_row.clicked_at is None:
        raise WechatError(-1, "请先点击并看完激励视频后再解锁")
    consumed = db.execute(
        update(WechatMiniNonce)
        .where(WechatMiniNonce.id == nonce_row.id, WechatMiniNonce.used_at.is_(None))
        .values(used_at=now)
    )
    if consumed.rowcount != 1:
        db.rollback()
        raise WechatError(-1, "解锁凭证已使用，请重新观看广告")

    existing = _today_unlock(db, subject, binding.id)
    if existing is not None:
        db.commit()
        return {"already": True, **access(db, session, binding.id)}

    total = db.scalar(
        select(func.count())
        .select_from(WechatMiniUnlock)
        .where(WechatMiniUnlock.subject_hash == subject, WechatMiniUnlock.day_key == day)
    )
    if int(total or 0) >= _daily_limit():
        db.commit()
        raise WechatError(45009, "今日解锁次数已达上限，请明天再来")

    from backend.app.services.wechat import mini_ads

    allowed = mini_ads.allowed_unit_ids(db, "rewarded")
    selected_ad = (ad_unit_id_value or "").strip()
    if selected_ad and allowed and selected_ad not in allowed:
        db.commit()
        raise WechatError(-1, "广告位配置不匹配")
    configured_ad = primary_ad_unit(db)

    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            unionid_hash=str(session.get("uh") or ""),
            mini_openid_hash=str(session.get("moh") or ""),
            binding_id=binding.id,
            day_key=day,
            ad_unit_id=selected_ad or configured_ad,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return {"already": False, **access(db, session, binding.id)}


def generate_unlock_url(db: Session, binding_id: int, *, force: bool = False) -> str:
    binding = _binding(db, binding_id)
    now = time.time()
    cached = _URL_LINK_CACHE.get(binding.id)
    if not force and cached and cached[1] > now:
        return cached[0]
    if not force and _URL_LINK_FAIL_UNTIL.get(binding.id, 0) > now:
        raise WechatError(-1, "小程序链接生成失败，请稍后重试")
    account = resolve_account(db)
    if account is None:
        raise WechatError(-1, "小程序未启用或未配置")
    query = f"bindingId={binding.id}&name={quote(binding.album_name or '', safe='')}"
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
    _URL_LINK_CACHE[binding.id] = (url, now + 3500)
    return url


_HOME_URL_CACHE: dict[str, tuple[str, float]] = {}
_HOME_URL_FAIL_UNTIL: dict[str, float] = {}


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
    return {
        "unionid_bound": bool(str(session.get("uh") or "")),
        "account_ids": unionid_account_ids(db, str(session.get("uh") or "")),
        "albums": list_albums(db, session),
    }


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
