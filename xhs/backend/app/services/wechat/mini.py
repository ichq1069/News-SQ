from __future__ import annotations

import os
import secrets
from datetime import timedelta
from typing import Any, Optional

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.security import decrypt_text
from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatMiniNonce,
    WechatMiniUnlock,
    WechatMiniUser,
    WechatUnionidBinding,
)
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat.errors import WechatError

MINI_SUB = "mini"
NONCE_TTL_SECONDS = 600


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
        "ad_unit_id": ad_unit_id(),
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

    configured_ad = ad_unit_id()
    if configured_ad and ad_unit_id_value and ad_unit_id_value != configured_ad:
        db.commit()
        raise WechatError(-1, "广告位配置不匹配")

    db.add(
        WechatMiniUnlock(
            subject_hash=subject,
            unionid_hash=str(session.get("uh") or ""),
            mini_openid_hash=str(session.get("moh") or ""),
            binding_id=binding.id,
            day_key=day,
            ad_unit_id=ad_unit_id_value or configured_ad,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return {"already": False, **access(db, session, binding.id)}


def status(db: Session, session: dict[str, Any]) -> dict[str, Any]:
    return {
        "unionid_bound": bool(str(session.get("uh") or "")),
        "account_ids": unionid_account_ids(db, str(session.get("uh") or "")),
        "albums": list_albums(db, session),
    }
