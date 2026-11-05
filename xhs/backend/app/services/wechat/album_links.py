from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import date, datetime, timedelta
from typing import Any, Optional
from urllib.parse import quote, urlencode

import httpx
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.security import decrypt_text
from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import (
    WechatAccount,
    WechatAlbumBinding,
    WechatAlbumBrowserTicket,
    WechatAlbumLink,
    WechatAlbumLinkEvent,
)
from backend.app.services.wechat.errors import WechatError

LINK_MODES = ("per_user_daily", "daily_public", "per_user_permanent")
DATE_MODES = ("before_today_keep", "before_today_expire", "before_issue_keep", "same_day_only")
PERMANENT_ALLOWED_DATES = ("before_today_keep", "before_issue_keep")
EVENT_TYPES = {
    "issue",
    "open",
    "wechat_guide",
    "browser_ticket_issue",
    "browser_ticket_use",
    "browser_ticket_fail",
    "oauth_ok",
    "oauth_denied",
    "code_ok",
    "code_fail",
    "session_exchange",
    "album_stay",
    "revoke",
}


def _secret() -> str:
    value = (os.getenv("ALBUM_LINK_SECRET") or "").strip()
    if len(value) >= 16:
        return value
    return get_settings().secret_key


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}".encode("utf-8"))


def hmac_hex(value: str, purpose: str = "") -> str:
    message = f"{purpose}:{value}".encode("utf-8")
    return hmac.new(_secret().encode("utf-8"), message, hashlib.sha256).hexdigest()


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def short_token(binding_id: int, period_key: str, subject_hash: str) -> str:
    raw = f"short:{binding_id}:{period_key}:{subject_hash}".encode("utf-8")
    return _b64url(hmac.new(_secret().encode("utf-8"), raw, hashlib.sha256).digest()[:18])


def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def mask_openid(openid_hash: str) -> str:
    if not openid_hash:
        return ""
    return f"{openid_hash[:6]}****{openid_hash[-4:]}"


def day_key(moment: Optional[datetime] = None) -> str:
    return (moment or shanghai_now()).strftime("%Y-%m-%d")


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime(day.year, day.month, day.day)
    return start, start + timedelta(days=1)


def compute_cutoff(date_mode: str, *, permanent: bool = False, now: Optional[datetime] = None) -> tuple[Optional[datetime], Optional[datetime], Optional[datetime]]:
    now = now or shanghai_now()
    start, end = day_bounds(now.date())
    if date_mode == "same_day_only":
        return start, start, end
    if date_mode == "before_issue_keep":
        return now, None, None
    if date_mode in ("before_today_keep", "before_today_expire"):
        return start, None, None
    raise ValueError(f"不支持的日期模式: {date_mode}")


def validate_modes(link_mode: str, date_mode: str) -> None:
    if link_mode not in LINK_MODES:
        raise ValueError("无效的地址模式")
    if date_mode not in DATE_MODES:
        raise ValueError("无效的日期模式")
    if link_mode == "per_user_permanent" and date_mode not in PERMANENT_ALLOWED_DATES:
        raise ValueError("永久地址只支持“今天之前可看”或“发行时刻之前可看”")


def mode_requires_openid(link_mode: str) -> bool:
    return link_mode in ("per_user_daily", "per_user_permanent")


def _period_key(binding: WechatAlbumBinding, now: datetime) -> str:
    if binding.link_mode == "per_user_permanent":
        return "permanent"
    return now.strftime("%Y-%m-%d")


def _subject(binding: WechatAlbumBinding, identity: str, now: datetime) -> str:
    if binding.link_mode == "daily_public":
        return hmac_hex(f"public:{binding.account_id}:{binding.album_id}", "subject")
    return hmac_hex(identity, "subject")


def subject_hash(binding: WechatAlbumBinding, identity: str, now: Optional[datetime] = None) -> str:
    return _subject(binding, identity, now or shanghai_now())


def period_key(binding: WechatAlbumBinding, now: Optional[datetime] = None) -> str:
    return _period_key(binding, now or shanghai_now())


def _short_expiry(binding: WechatAlbumBinding, now: datetime) -> Optional[datetime]:
    if binding.link_mode == "per_user_permanent":
        return None
    if binding.date_mode == "before_today_expire":
        return day_bounds(now.date())[1]
    if binding.date_mode == "same_day_only":
        return day_bounds(now.date())[1]
    return now + timedelta(seconds=max(300, int(binding.link_ttl_seconds or 86400)))


def public_base(request=None) -> str:
    configured = (os.getenv("SQ_PUBLIC_BASE") or "").strip().rstrip("/")
    if configured:
        return configured
    if request is not None:
        return str(request.base_url).rstrip("/")
    return ""


def oauth_enabled(account: Optional[WechatAccount] = None) -> bool:
    """是否使用微信网页授权。域名未配置时可设为 0；也可用 APPIDS 白名单只对已认证账号启用。"""
    flag = (os.getenv("WECHAT_OAUTH_ENABLED") or "1").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    allow = (os.getenv("WECHAT_OAUTH_APPIDS") or "").strip()
    if allow and account is not None:
        allowed = {item.strip() for item in allow.split(",") if item.strip()}
        if allowed:
            return account.app_id in allowed
    return True


def oauth_base(request=None) -> str:
    """网页授权回调域名。微信要求该域名已在「网页授权域名」中配置，可与分享链接域名不同。"""
    configured = (os.getenv("WECHAT_OAUTH_BASE") or "").strip().rstrip("/")
    return configured or public_base(request)


def album_base(binding: WechatAlbumBinding) -> str:
    value = (binding.album_base_url or "").strip().rstrip("/")
    if value:
        return value
    return (os.getenv("STB_PUBLIC_URL") or "https://mpic.dhso.top").strip().rstrip("/")


def encode_album_id(album_id: str) -> str:
    try:
        raw = bytes.fromhex(album_id)
    except ValueError:
        return album_id
    if len(raw) != 12:
        return album_id
    return _b64url(raw)


def album_url(binding: WechatAlbumBinding, token: str = "") -> str:
    path = f"/a/{encode_album_id(binding.album_id)}"
    if token:
        return f"{album_base(binding)}{path}?{urlencode({'t': token})}"
    return f"{album_base(binding)}{path}"


def short_url(base: str, token: str) -> str:
    return f"{base.rstrip('/')}/api/wechat/album-entry/{quote(token)}"


def record_event(
    db: Session,
    link_id: int,
    event_type: str,
    *,
    viewer_hash: str = "",
    ip: str = "",
    user_agent: str = "",
    detail: Optional[dict[str, Any]] = None,
) -> None:
    if event_type not in EVENT_TYPES:
        return
    db.add(
        WechatAlbumLinkEvent(
            link_id=link_id,
            event_type=event_type,
            viewer_hash=viewer_hash,
            ip=(ip or "")[:64],
            ip_hash=hmac_hex(ip or "", "ip") if ip else "",
            user_agent=(user_agent or "")[:512],
            detail_json=detail or {},
        )
    )


def issue_link(
    db: Session,
    binding: WechatAlbumBinding,
    *,
    openid: str = "",
    viewer_hash: str = "",
    base: str = "",
    qrcode_id: Optional[int] = None,
    channel: str = "",
    account_id: Optional[int] = None,
) -> tuple[WechatAlbumLink, str, str]:
    validate_modes(binding.link_mode, binding.date_mode)
    if (binding.access_mode or "any") == "qr_only" and not qrcode_id:
        raise WechatError(-1, "该相册仅支持扫码进入，请扫描渠道二维码打开")
    now = shanghai_now()
    identity = openid or viewer_hash or "anonymous"
    # 公共链接对所有微信用户开放，不绑定到第一个打开的人
    openid_hash = (
        hmac_hex(openid, "openid")
        if openid and binding.link_mode != "daily_public"
        else ""
    )
    subject_hash = _subject(binding, identity if not openid else openid, now)
    period = _period_key(binding, now)
    token = short_token(binding.id, period, subject_hash)
    cutoff, day_start, day_end = compute_cutoff(binding.date_mode, permanent=binding.link_mode == "per_user_permanent", now=now)
    code = "" if binding.link_mode == "daily_public" else generate_code()
    code_hash = hmac_hex(code, "code") if code else ""

    link = db.scalar(
        select(WechatAlbumLink).where(
            WechatAlbumLink.binding_id == binding.id,
            WechatAlbumLink.period_key == period,
            WechatAlbumLink.subject_hash == subject_hash,
        )
    )
    if link is None:
        link = WechatAlbumLink(
            binding_id=binding.id,
            account_id=int(account_id or binding.account_id or 0),
            album_id=binding.album_id,
            link_mode=binding.link_mode,
            date_mode=binding.date_mode,
            period_key=period,
            subject_hash=subject_hash,
            short_token_hash=sha256_hex(token),
            openid_hash=openid_hash,
            openid_masked=mask_openid(openid_hash),
            cutoff_at=cutoff,
            code_hash=code_hash,
            code_expires_at=now + timedelta(seconds=max(60, int(binding.code_ttl_seconds or 600))) if code else None,
            code_attempts=0,
            status="issued",
            short_expires_at=_short_expiry(binding, now),
            auth_level="oauth" if openid else ("public" if binding.link_mode == "daily_public" else "code"),
            viewer_cookie_hash=viewer_hash,
        )
        db.add(link)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            link = db.scalar(
                select(WechatAlbumLink).where(
                    WechatAlbumLink.binding_id == binding.id,
                    WechatAlbumLink.period_key == period,
                    WechatAlbumLink.subject_hash == subject_hash,
                )
            )
            if link is None:
                raise
    if link.status == "revoked":
        link.status = "issued"
        link.revoked_at = None
    if account_id and int(account_id) != int(link.account_id or 0):
        # 同一个人可能在不同公众号触发同一条共用相册，链接归最近一次接待的公众号，
        # 避免网页授权用旧账号换 openid 导致“链接不属于当前微信用户”。
        link.account_id = int(account_id)
    link.short_token_hash = sha256_hex(token)
    link.link_mode = binding.link_mode
    link.date_mode = binding.date_mode
    link.cutoff_at = cutoff
    link.short_expires_at = _short_expiry(binding, now)
    if code:
        if link.code_hash and link.code_expires_at and link.code_expires_at > now:
            link.code_prev_hash = link.code_hash
            link.code_prev_expires_at = link.code_expires_at
        link.code_hash = code_hash
        link.code_expires_at = now + timedelta(seconds=max(60, int(binding.code_ttl_seconds or 600)))
        link.code_attempts = 0
        if link.status in ("locked", "expired", "consumed"):
            link.status = "issued"
    if openid_hash:
        link.openid_hash = openid_hash
        link.openid_masked = mask_openid(openid_hash)
    if viewer_hash:
        link.viewer_cookie_hash = viewer_hash
    if qrcode_id:
        link.qrcode_id = int(qrcode_id)
        link.channel = (channel or "")[:64]
    record_event(db, link.id, "issue", viewer_hash=viewer_hash, detail={"period": period, "mode": binding.link_mode})
    db.commit()
    db.refresh(link)
    return link, token, code


def issue_reply_text(binding: WechatAlbumBinding, account: WechatAccount, link: WechatAlbumLink, token: str, code: str, base: str) -> str:
    url = short_url(base, token)
    lines = [f"【{binding.album_name or '相册'}】专属访问链接：", url]
    if code:
        minutes = max(1, int(binding.code_ttl_seconds or 600) // 60)
        if link.authorized_at is not None:
            lines.append(f"你已验证过，本机可直接打开；换设备请输入验证码：{code}（{minutes} 分钟内有效）")
        else:
            lines.append(f"验证码：{code}（{minutes} 分钟内有效，仅可使用一次，输入后本机免验证）")
        if account.account_type == "service" and binding.in_wechat_browsing and oauth_enabled(account):
            lines.append("在微信内直接打开会自动授权，无需输入验证码。")
        lines.append("若提示验证码失效，请重新发送关键词获取新验证码。")
    if binding.date_mode == "same_day_only":
        lines.append("可见范围：仅限今天上传的内容。")
    elif binding.date_mode in ("before_today_keep", "before_today_expire"):
        lines.append("可见范围：今天之前上传的内容。")
    else:
        lines.append("可见范围：截至获取链接时上传的内容。")
    return "\n".join(lines)


def find_short_link(db: Session, token: str) -> Optional[WechatAlbumLink]:
    if not token:
        return None
    return db.scalar(select(WechatAlbumLink).where(WechatAlbumLink.short_token_hash == sha256_hex(token)))


def link_state_error(link: WechatAlbumLink, binding: WechatAlbumBinding, account: WechatAccount) -> str:
    if link.status == "revoked" or link.revoked_at is not None:
        return "revoked"
    if not binding.enabled or not account.enabled:
        return "disabled"
    now = shanghai_now()
    if link.short_expires_at and link.short_expires_at <= now:
        return "expired"
    return ""


def refresh_open(db: Session, link: WechatAlbumLink) -> None:
    now = shanghai_now()
    if link.first_open_at is None:
        link.first_open_at = now
    link.last_open_at = now
    link.open_count = int(link.open_count or 0) + 1


def entry_payload(binding: WechatAlbumBinding, link: WechatAlbumLink, viewer_hash: str) -> dict[str, Any]:
    now = shanghai_now()
    cutoff = link.cutoff_at
    day_start = day_end = None
    if binding.link_mode == "per_user_permanent":
        cutoff, day_start, day_end = compute_cutoff(binding.date_mode, permanent=True, now=now)
    elif binding.date_mode == "same_day_only":
        cutoff, day_start, day_end = compute_cutoff(binding.date_mode, now=now)
    payload: dict[str, Any] = {
        "sub": "album-entry",
        "aud": "stb-album",
        "albumId": link.album_id,
        "bindingId": binding.id,
        "linkId": link.id,
        "viewerHash": viewer_hash or link.openid_hash or link.viewer_cookie_hash,
        "dateMode": binding.date_mode,
        "sessionTtl": int(binding.session_ttl_seconds or 7200),
        "cutoff": cutoff.isoformat() + "+08:00" if cutoff else None,
        "dayStart": day_start.isoformat() + "+08:00" if day_start else None,
        "dayEnd": day_end.isoformat() + "+08:00" if day_end else None,
        "jti": secrets.token_urlsafe(24),
        "iat": int(now.replace(tzinfo=SHANGHAI_TZ).timestamp()),
        "exp": int((now.replace(tzinfo=SHANGHAI_TZ) + timedelta(minutes=5)).timestamp()),
    }
    return payload


def sign_entry_token(payload: dict[str, Any]) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    head = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    body = _b64url(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    signing_input = f"{head}.{body}"
    signature = hmac.new(_secret().encode("utf-8"), signing_input.encode("utf-8"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url(signature)}"


def create_entry(db: Session, binding: WechatAlbumBinding, link: WechatAlbumLink, viewer_hash: str) -> str:
    link.status = "consumed"
    link.consumed_at = shanghai_now()
    record_event(db, link.id, "open", viewer_hash=viewer_hash)
    db.commit()
    return sign_entry_token(entry_payload(binding, link, viewer_hash))


def sign_state(payload: dict[str, Any]) -> str:
    body = _b64url(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    signature = hmac.new(_secret().encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
    return f"{body}.{_b64url(signature)}"


def parse_state(state: str) -> Optional[dict[str, Any]]:
    try:
        body, signature = state.split(".", 1)
        expected = hmac.new(_secret().encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_decode(signature), expected):
            return None
        payload = json.loads(_b64url_decode(body))
        if int(payload.get("exp") or 0) < int(shanghai_now().replace(tzinfo=SHANGHAI_TZ).timestamp()):
            return None
        return payload
    except Exception:
        return None


def oauth_authorize_url(account: WechatAccount, redirect_uri: str, state: str, scope: str = "snsapi_base") -> str:
    params = {
        "appid": account.app_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scope,
        "state": state,
    }
    return "https://open.weixin.qq.com/connect/oauth2/authorize?" + urlencode(params) + "#wechat_redirect"


def exchange_oauth_code(account: WechatAccount, code: str) -> str:
    try:
        secret = decrypt_text(account.app_secret_enc)
    except Exception as exc:
        raise WechatError(-1, "AppSecret 解密失败，请重新保存账号") from exc
    try:
        response = httpx.get(
            "https://api.weixin.qq.com/sns/oauth2/access_token",
            params={"appid": account.app_id, "secret": secret, "code": code, "grant_type": "authorization_code"},
            timeout=20,
        )
        payload = response.json()
    except Exception as exc:
        raise WechatError(-1, f"微信授权失败: {exc}", retryable=True) from exc
    if payload.get("errcode"):
        raise WechatError(int(payload.get("errcode")), str(payload.get("errmsg") or "微信授权失败"))
    openid = str(payload.get("openid") or "")
    if not openid:
        raise WechatError(-1, "微信未返回 openid")
    return openid


def create_browser_ticket(db: Session, link: WechatAlbumLink, openid_hash: str, viewer_hash: str, ttl: int = 600) -> str:
    ticket = secrets.token_urlsafe(24)
    db.add(
        WechatAlbumBrowserTicket(
            link_id=link.id,
            ticket_hash=sha256_hex(ticket),
            openid_hash=openid_hash,
            viewer_cookie_hash=viewer_hash,
            expires_at=shanghai_now() + timedelta(seconds=max(60, ttl)),
        )
    )
    record_event(db, link.id, "browser_ticket_issue", viewer_hash=viewer_hash)
    db.commit()
    return ticket


def consume_browser_ticket(db: Session, ticket: str) -> Optional[WechatAlbumBrowserTicket]:
    if not ticket:
        return None
    now = shanghai_now()
    result = db.execute(
        update(WechatAlbumBrowserTicket)
        .where(
            WechatAlbumBrowserTicket.ticket_hash == sha256_hex(ticket),
            WechatAlbumBrowserTicket.used_at.is_(None),
            WechatAlbumBrowserTicket.expires_at > now,
        )
        .values(used_at=now)
    )
    db.commit()
    if result.rowcount != 1:
        return None
    return db.scalar(select(WechatAlbumBrowserTicket).where(WechatAlbumBrowserTicket.ticket_hash == sha256_hex(ticket)))


def verify_code(db: Session, link: WechatAlbumLink, binding: WechatAlbumBinding, code: str) -> tuple[bool, str, int]:
    now = shanghai_now()
    if link.status in ("revoked", "expired"):
        return False, "链接已失效，请回公众号重新获取", 0
    if link.status == "locked":
        return False, "验证码尝试次数过多，请回公众号重新获取", 0
    valid_hashes: list[str] = []
    if link.code_hash and link.code_expires_at and link.code_expires_at > now:
        valid_hashes.append(link.code_hash)
    if link.code_prev_hash and link.code_prev_expires_at and link.code_prev_expires_at > now:
        valid_hashes.append(link.code_prev_hash)
    if not valid_hashes:
        has_history = bool(link.code_hash or link.code_prev_hash)
        return False, ("验证码已过期，请回公众号重新获取" if has_history else "验证码已使用，请回公众号重新获取"), 0
    provided = hmac_hex(code.strip(), "code") if code else ""
    if not provided or not any(hmac.compare_digest(item, provided) for item in valid_hashes):
        link.code_attempts = int(link.code_attempts or 0) + 1
        remaining = max(0, int(binding.code_max_attempts or 5) - link.code_attempts)
        if remaining <= 0:
            link.status = "locked"
        record_event(db, link.id, "code_fail", viewer_hash=link.openid_hash, detail={"remaining": remaining})
        db.commit()
        return False, ("验证码错误次数过多，请回公众号重新获取" if remaining <= 0 else f"验证码错误，还可尝试 {remaining} 次"), remaining
    link.code_hash = ""
    link.code_expires_at = None
    link.code_prev_hash = ""
    link.code_prev_expires_at = None
    link.code_attempts = 0
    link.status = "authorized"
    link.authorized_at = now
    record_event(db, link.id, "code_ok", viewer_hash=link.openid_hash)
    db.commit()
    return True, "验证通过", 0


def access_ttl(binding: WechatAlbumBinding, link: WechatAlbumLink) -> int:
    ttl = max(60, int(binding.session_ttl_seconds or 7200))
    if link.short_expires_at:
        remaining = int((link.short_expires_at - shanghai_now()).total_seconds())
        ttl = min(ttl, max(60, remaining))
    return ttl


def access_token(link: WechatAlbumLink, ttl_seconds: int) -> str:
    expires = int((shanghai_now() + timedelta(seconds=max(60, ttl_seconds))).replace(tzinfo=SHANGHAI_TZ).timestamp())
    body = f"{link.id}:{expires}"
    return f"{body}.{hmac_hex(body, 'access')}"


def verify_access_token(link: WechatAlbumLink, value: str) -> bool:
    if not value:
        return False
    try:
        body, signature = value.split(".", 1)
        link_id, expires = body.split(":", 1)
        if int(link_id) != link.id:
            return False
        if int(expires) <= int(shanghai_now().replace(tzinfo=SHANGHAI_TZ).timestamp()):
            return False
        return hmac.compare_digest(hmac_hex(body, "access"), signature)
    except Exception:
        return False


def binding_stats(db: Session, bindings: list[int], start: Optional[datetime], end: Optional[datetime]) -> dict[str, Any]:
    base = select(WechatAlbumLink).where(WechatAlbumLink.binding_id.in_(bindings)) if bindings else select(WechatAlbumLink).where(False)
    if start:
        base = base.where(WechatAlbumLink.created_at >= start)
    if end:
        base = base.where(WechatAlbumLink.created_at < end)
    sub = base.subquery()
    issued = db.scalar(select(func.count()).select_from(sub)) or 0
    opened = db.scalar(select(func.count()).select_from(sub).where(sub.c.open_count > 0)) or 0
    unique_viewers = db.scalar(select(func.count(func.distinct(sub.c.openid_hash))).where(sub.c.openid_hash != "")) or 0
    total_opens = db.scalar(select(func.coalesce(func.sum(sub.c.open_count), 0))) or 0

    event_stmt = select(WechatAlbumLinkEvent).where(WechatAlbumLinkEvent.link_id.in_(select(sub.c.id)))
    if start:
        event_stmt = event_stmt.where(WechatAlbumLinkEvent.created_at >= start)
    if end:
        event_stmt = event_stmt.where(WechatAlbumLinkEvent.created_at < end)
    event_sub = event_stmt.subquery()
    failed = db.scalar(
        select(func.count()).select_from(event_sub).where(event_sub.c.event_type.in_(("code_fail", "oauth_denied", "browser_ticket_fail")))
    ) or 0

    link_rows = db.execute(
        select(func.date(sub.c.created_at).label("day"), func.count(), func.coalesce(func.sum(sub.c.open_count), 0))
        .group_by("day")
        .order_by("day")
    ).all()
    event_rows = db.execute(
        select(func.date(event_sub.c.created_at).label("day"), event_sub.c.event_type, func.count())
        .group_by("day", event_sub.c.event_type)
        .order_by("day")
    ).all()
    trend: dict[str, dict[str, int]] = {}
    for day, count, opens in link_rows:
        key = str(day)
        trend.setdefault(key, {"issued": 0, "opened": 0, "failed": 0, "opens": 0})
        trend[key]["issued"] += int(count or 0)
        trend[key]["opens"] += int(opens or 0)
    for day, event_type, count in event_rows:
        key = str(day)
        trend.setdefault(key, {"issued": 0, "opened": 0, "failed": 0, "opens": 0})
        if event_type == "open":
            trend[key]["opened"] += int(count or 0)
        if event_type in ("code_fail", "oauth_denied", "browser_ticket_fail"):
            trend[key]["failed"] += int(count or 0)
    return {
        "issued": int(issued),
        "opened": int(opened),
        "unique_viewers": int(unique_viewers),
        "total_opens": int(total_opens),
        "failed": int(failed),
        "trend": [{"date": key, **value} for key, value in sorted(trend.items())],
    }


def binding_stats_by_album(
    db: Session,
    bindings: list[int],
    start: Optional[datetime],
    end: Optional[datetime],
) -> dict[int, dict[str, int]]:
    """按相册绑定聚合访问指标，避免逐条绑定重复查询。"""
    if not bindings:
        return {}
    link_stmt = select(WechatAlbumLink).where(WechatAlbumLink.binding_id.in_(bindings))
    if start:
        link_stmt = link_stmt.where(WechatAlbumLink.created_at >= start)
    if end:
        link_stmt = link_stmt.where(WechatAlbumLink.created_at < end)
    sub = link_stmt.subquery()
    count_rows = db.execute(
        select(
            sub.c.binding_id,
            func.count().label("issued"),
            func.coalesce(func.sum(case((sub.c.open_count > 0, 1), else_=0)), 0).label("opened"),
            func.count(func.distinct(case((sub.c.openid_hash != "", sub.c.openid_hash)))).label("unique_viewers"),
            func.coalesce(func.sum(sub.c.open_count), 0).label("total_opens"),
        ).group_by(sub.c.binding_id)
    ).all()

    event_stmt = (
        select(WechatAlbumLink.binding_id, WechatAlbumLinkEvent.event_type, func.count())
        .join(WechatAlbumLink, WechatAlbumLink.id == WechatAlbumLinkEvent.link_id)
        .where(WechatAlbumLink.binding_id.in_(bindings))
    )
    if start:
        event_stmt = event_stmt.where(WechatAlbumLinkEvent.created_at >= start)
    if end:
        event_stmt = event_stmt.where(WechatAlbumLinkEvent.created_at < end)
    event_rows = db.execute(
        event_stmt.group_by(WechatAlbumLink.binding_id, WechatAlbumLinkEvent.event_type)
    ).all()

    stats: dict[int, dict[str, int]] = {
        int(row.binding_id): {
            "issued": int(row.issued or 0),
            "opened": int(row.opened or 0),
            "unique_viewers": int(row.unique_viewers or 0),
            "total_opens": int(row.total_opens or 0),
            "failed": 0,
        }
        for row in count_rows
    }
    for binding_id, event_type, count in event_rows:
        item = stats.setdefault(
            int(binding_id),
            {"issued": 0, "opened": 0, "unique_viewers": 0, "total_opens": 0, "failed": 0},
        )
        if event_type in ("code_fail", "oauth_denied", "browser_ticket_fail"):
            item["failed"] += int(count or 0)
    return stats
