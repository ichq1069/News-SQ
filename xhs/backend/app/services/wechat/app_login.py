from __future__ import annotations

import logging
import re
import secrets
from datetime import timedelta
from typing import Any, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatAppLoginChallenge, WechatMiniUser
from backend.app.services.wechat import album_links as link_service
from backend.app.services.wechat.errors import WechatError

logger = logging.getLogger(__name__)

CHALLENGE_TTL_SECONDS = 300
CODE_TTL_SECONDS = 600
CODE_MAX_ATTEMPTS = 5
OA_KEYWORD_PREFIX = "APP登录"  # deprecated: long keyword no longer issued
NO_UNIONID_MSG = "请先在小程序登录并完善身份后，再使用该登录方式"
_SIX_DIGIT = re.compile(r"^\d{6}$")


def _now():
    return shanghai_now()


def _token() -> str:
    return secrets.token_urlsafe(24)


def _public_id() -> str:
    # scene = "alogin:" + public_id 需 <=32
    return secrets.token_urlsafe(10)[:16]


def scene_for(public_id: str) -> str:
    return f"alogin:{public_id}"[:32]


def parse_scene(scene: str) -> str:
    raw = (scene or "").strip()
    if not raw.startswith("alogin:"):
        return ""
    return raw.split(":", 1)[1].strip()


def oa_keyword(public_id: str) -> str:
    return f"{OA_KEYWORD_PREFIX}{public_id}"


def parse_oa_keyword(content: str) -> str:
    text = (content or "").strip()
    if not text.upper().startswith(OA_KEYWORD_PREFIX.upper()):
        # exact Chinese prefix
        if not text.startswith(OA_KEYWORD_PREFIX):
            return ""
    rest = text[len(OA_KEYWORD_PREFIX) :].strip()
    return rest


def _expire_if_needed(db: Session, row: WechatAppLoginChallenge) -> WechatAppLoginChallenge:
    now = _now()
    if row.status in ("pending", "confirmed") and row.expires_at and row.expires_at <= now:
        row.status = "expired"
        db.commit()
        db.refresh(row)
    return row


def _create(
    db: Session,
    *,
    method: str,
    ip: str = "",
    ua_hash: str = "",
    bound_uid: int = 0,
    subject_hash: str = "",
    already_confirmed: bool = False,
) -> tuple[WechatAppLoginChallenge, str]:
    token = _token()
    pid = _public_id()
    now = _now()
    row = WechatAppLoginChallenge(
        method=method,
        status="confirmed" if already_confirmed else "pending",
        token_hash=link_service.hmac_hex(token, "app_login_token"),
        public_id=pid,
        bound_uid=bound_uid,
        subject_hash=subject_hash,
        created_ip=ip[:64],
        ua_hash=ua_hash[:64],
        created_at=now,
        expires_at=now + timedelta(seconds=CHALLENGE_TTL_SECONDS),
        confirmed_at=now if already_confirmed else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, token


def start_qrcode(db: Session, *, ip: str = "", ua_hash: str = "") -> dict[str, Any]:
    from backend.app.services.wechat import mini_qr

    row, token = _create(db, method="qrcode", ip=ip, ua_hash=ua_hash)
    scene = scene_for(row.public_id)
    try:
        png = mini_qr.brand_code(scene=scene, page="", width=430)
    except WechatError:
        db.delete(row)
        db.commit()
        raise
    except Exception as exc:  # noqa: BLE001
        db.delete(row)
        db.commit()
        raise WechatError(-1, f"小程序码生成失败: {exc}", retryable=True) from exc
    import base64

    return {
        "challenge": token,
        "public_id": row.public_id,
        "scene": scene,
        "qr_png_base64": base64.b64encode(png).decode("ascii"),
        "expires_in": CHALLENGE_TTL_SECONDS,
        "poll_seconds": 2,
    }


def start_oa(db: Session, *, ip: str = "", ua_hash: str = "") -> dict[str, Any]:
    row, token = _create(db, method="oa_code", ip=ip, ua_hash=ua_hash)
    code = link_service.generate_code()
    now = _now()
    row.code_hash = link_service.hmac_hex(code, "app_login_code")
    row.code_expires_at = now + timedelta(seconds=CHALLENGE_TTL_SECONDS)
    row.code_attempts = 0
    db.commit()
    db.refresh(row)
    return {
        "challenge": token,
        "public_id": row.public_id,
        "code": code,
        "keyword": code,
        "hint": f"请在公众号回复：{code}",
        "expires_in": CHALLENGE_TTL_SECONDS,
        "code_ttl_seconds": CHALLENGE_TTL_SECONDS,
        "poll_seconds": 2,
    }


_QR_TICKET_CACHE: dict[str, str] = {}


def _qr_image_url(ticket: str) -> str:
    from urllib.parse import quote

    return f"https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket={quote(ticket, safe='')}"


def start_oa_qr(
    db: Session, *, ip: str = "", ua_hash: str = "", reuse: str = ""
) -> dict[str, Any]:
    """生成服务号带参二维码：扫码即确认登录，不用回公众号打 6 位码。

    reuse 传入上一次的 challenge：仍在有效期内就直接复用，省掉一次微信接口往返。
    """
    from backend.app.services.wechat import bridge
    from backend.app.services.wechat import qrcodes as qr_service

    account = bridge.service_account(db)
    if account is None:
        raise WechatError(-1, "未配置可用的服务号，请改用验证码登录", retryable=False)

    if reuse:
        cached_row = _load_by_token(db, reuse)
        cached_ticket = _QR_TICKET_CACHE.get(cached_row.public_id) if cached_row else ""
        if (
            cached_row is not None
            and cached_row.method == "oa_qr"
            and cached_row.status == "pending"
            and cached_ticket
            and cached_row.expires_at
            and cached_row.expires_at > _now()
        ):
            return {
                "challenge": reuse,
                "public_id": cached_row.public_id,
                "qr_url": _qr_image_url(cached_ticket),
                "account_name": account.name or "",
                "expires_in": max(0, int((cached_row.expires_at - _now()).total_seconds())),
                "poll_seconds": 2,
                "reused": True,
            }

    row, token = _create(db, method="oa_qr", ip=ip, ua_hash=ua_hash)
    scene = f"alogin:{row.public_id}"
    try:
        ticket = qr_service.request_scene_ticket(db, account, scene)
    except WechatError:
        db.delete(row)
        db.commit()
        raise
    except Exception as exc:  # noqa: BLE001
        db.delete(row)
        db.commit()
        raise WechatError(-1, f"服务号二维码生成失败: {exc}", retryable=True) from exc

    _QR_TICKET_CACHE[row.public_id] = ticket
    if len(_QR_TICKET_CACHE) > 500:
        _QR_TICKET_CACHE.clear()
        _QR_TICKET_CACHE[row.public_id] = ticket

    return {
        "challenge": token,
        "public_id": row.public_id,
        "qr_url": _qr_image_url(ticket),
        "account_name": account.name or "",
        "expires_in": CHALLENGE_TTL_SECONDS,
        "poll_seconds": 2,
    }


def handle_oa_qr_scan(
    db: Session,
    account: Any,
    *,
    event_key: str,
    unionid: str = "",
    openid: str = "",
) -> Optional[str]:
    """公众号扫一扫：scene=alogin:<public_id> 时确认登录；非本场景返回 None。"""
    scene = (event_key or "").strip()
    if not scene.lower().startswith("alogin:"):
        return None
    public_id = scene.split(":", 1)[1].strip()
    row = _load_by_public_id(db, public_id)
    if row is None or row.method != "oa_qr":
        return "登录二维码已失效，请回到 App 重新获取"
    if row.status in ("confirmed", "consumed"):
        return "登录已确认，请回到 App 继续。"
    if row.status == "expired" or (row.expires_at and row.expires_at <= _now()):
        return "登录二维码已过期，请回到 App 重新获取"

    if not unionid and openid:
        from backend.app.services.wechat import mini as mini_service

        unionid = mini_service.capture_unionid(db, account, openid, timeout=3.0) or ""
    if not unionid:
        return NO_UNIONID_MSG

    unionid_hash = link_service.hmac_hex(unionid, "unionid")
    openid_hash = link_service.hmac_hex(openid, "mini_openid") if openid else ""
    user = _find_or_create_by_unionid(db, unionid_hash=unionid_hash, openid_hash=openid_hash)
    now = _now()
    row.status = "confirmed"
    row.bound_uid = int(user.id)
    row.subject_hash = unionid_hash
    row.confirmed_at = now
    db.commit()
    logger.info("app_login oa qr confirmed challenge=%s uid=%s", row.public_id, user.id)
    return "登录已确认，请回到 App 继续。"


def _load_by_token(db: Session, challenge: str) -> Optional[WechatAppLoginChallenge]:
    if not challenge:
        return None
    token_hash = link_service.hmac_hex(challenge.strip(), "app_login_token")
    row = db.scalar(select(WechatAppLoginChallenge).where(WechatAppLoginChallenge.token_hash == token_hash))
    if row is None:
        return None
    return _expire_if_needed(db, row)


def _load_by_public_id(db: Session, public_id: str) -> Optional[WechatAppLoginChallenge]:
    pid = (public_id or "").strip()
    if not pid:
        return None
    row = db.scalar(select(WechatAppLoginChallenge).where(WechatAppLoginChallenge.public_id == pid))
    if row is None:
        return None
    return _expire_if_needed(db, row)


def status_payload(row: WechatAppLoginChallenge) -> dict[str, Any]:
    return {
        "status": row.status,
        "method": row.method,
        "expires_in": max(0, int((row.expires_at - _now()).total_seconds())) if row.expires_at else 0,
        "public_id": row.public_id,
    }


def qrcode_status(db: Session, challenge: str) -> dict[str, Any]:
    row = _load_by_token(db, challenge)
    if row is None or row.method != "qrcode":
        raise HTTPExceptionInvalid("登录码无效或已失效")
    return status_payload(row)


class HTTPExceptionInvalid(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def confirm_qrcode(
    db: Session,
    *,
    scene: str,
    user: WechatMiniUser,
) -> dict[str, Any]:
    """方向 A：小程序 scene 确认。要求 unionid（Q3=C）。"""
    pid = parse_scene(scene)
    if not pid:
        return {"ok": False, "reason": "bad_scene", "message": "无效的登录码"}
    row = _load_by_public_id(db, pid)
    if row is None or row.method != "qrcode":
        return {"ok": False, "reason": "not_found", "message": "登录码无效或已失效"}
    if row.status == "consumed":
        return {"ok": False, "reason": "consumed", "message": "登录码已被使用"}
    if row.status == "expired":
        return {"ok": False, "reason": "expired", "message": "登录码已过期，请在 App 重新获取"}
    if row.status == "confirmed":
        return {"ok": True, "status": "confirmed"}
    if not user.unionid_hash:
        return {"ok": False, "reason": "no_unionid", "message": NO_UNIONID_MSG}
    row.status = "confirmed"
    row.bound_uid = int(user.id)
    row.subject_hash = user.unionid_hash or user.mini_openid_hash or ""
    row.confirmed_at = _now()
    db.commit()
    return {"ok": True, "status": "confirmed"}


def create_qrcode_for_mini(
    db: Session,
    *,
    user: WechatMiniUser,
    ip: str = "",
    ua_hash: str = "",
) -> dict[str, Any]:
    """方向 B：小程序出已确认码，App 扫码 complete。"""
    if not user.unionid_hash:
        return {"ok": False, "reason": "no_unionid", "message": NO_UNIONID_MSG}
    from backend.app.services.wechat import mini_qr

    row, token = _create(
        db,
        method="qrcode",
        ip=ip,
        ua_hash=ua_hash,
        bound_uid=int(user.id),
        subject_hash=user.unionid_hash or user.mini_openid_hash or "",
        already_confirmed=True,
    )
    scene = scene_for(row.public_id)
    try:
        png = mini_qr.brand_code(scene=scene, page="", width=430)
    except WechatError:
        db.delete(row)
        db.commit()
        raise
    import base64

    return {
        "ok": True,
        "challenge": token,
        "public_id": row.public_id,
        "scene": scene,
        "qr_png_base64": base64.b64encode(png).decode("ascii"),
        "expires_in": CHALLENGE_TTL_SECONDS,
    }


def complete_qrcode(db: Session, challenge: str) -> WechatMiniUser:
    raw = (challenge or "").strip()
    row = _load_by_token(db, raw)
    if row is None:
        # Direction B scan payload may be scene or public_id
        pid = parse_scene(raw) if raw.startswith("alogin:") else raw
        row = _load_by_public_id(db, pid)
    if row is None or row.method != "qrcode":
        raise HTTPExceptionInvalid("登录码无效或已失效")
    if row.status == "expired":
        raise HTTPExceptionInvalid("登录码已过期，请重新获取", 400)
    if row.status == "consumed":
        raise HTTPExceptionInvalid("登录码已被使用", 401)
    if row.status != "confirmed" or not row.bound_uid:
        raise HTTPExceptionInvalid("请先用微信扫码并在小程序确认", 400)
    # atomic consume
    result = db.execute(
        update(WechatAppLoginChallenge)
        .where(
            WechatAppLoginChallenge.id == row.id,
            WechatAppLoginChallenge.status == "confirmed",
        )
        .values(status="consumed", consumed_at=_now())
    )
    db.commit()
    if result.rowcount != 1:
        raise HTTPExceptionInvalid("登录码已被使用", 401)
    user = db.get(WechatMiniUser, int(row.bound_uid))
    if user is None:
        raise HTTPExceptionInvalid("登录用户不存在", 401)
    return user


def _find_or_create_by_unionid(
    db: Session,
    *,
    unionid_hash: str,
    openid_hash: str = "",
) -> WechatMiniUser:
    user = db.scalar(select(WechatMiniUser).where(WechatMiniUser.unionid_hash == unionid_hash))
    if user is not None:
        return user
    from backend.app.services.wechat.mini_uid import generate_mini_uid

    # Q2=A：首次可无 QQ；Q3=C：有 unionid 才建号
    mini_openid = openid_hash or link_service.hmac_hex(f"oa:{unionid_hash}", "mini_openid")
    existing = db.scalar(select(WechatMiniUser).where(WechatMiniUser.mini_openid_hash == mini_openid))
    if existing is not None:
        if not existing.unionid_hash:
            existing.unionid_hash = unionid_hash
            db.commit()
            db.refresh(existing)
        return existing
    user = WechatMiniUser(
        uid=generate_mini_uid(db, has_unionid=True),
        mini_openid_hash=mini_openid,
        unionid_hash=unionid_hash,
        login_count=0,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except Exception:  # noqa: BLE001
        db.rollback()
        user = db.scalar(select(WechatMiniUser).where(WechatMiniUser.unionid_hash == unionid_hash))
        if user is None:
            raise
    return user


def handle_oa_keyword(
    db: Session,
    *,
    content: str,
    unionid: str = "",
    openid: str = "",
) -> Optional[str]:
    """公众号回 6 位码：匹配 pending oa_code challenge 并确认。非 6 位/未匹配返回 None。"""
    text = (content or "").strip()
    if not _SIX_DIGIT.match(text):
        return None

    code_hash = link_service.hmac_hex(text, "app_login_code")
    now = _now()
    row = db.scalar(
        select(WechatAppLoginChallenge)
        .where(
            WechatAppLoginChallenge.method == "oa_code",
            WechatAppLoginChallenge.status == "pending",
            WechatAppLoginChallenge.code_hash == code_hash,
            WechatAppLoginChallenge.expires_at > now,
        )
        .order_by(WechatAppLoginChallenge.id.desc())
        .limit(1)
    )
    if row is None:
        # 未匹配任何登录 challenge：不拦截，交给相册码/关键词
        return None

    if row.status == "consumed":
        return "该登录码已使用，请在 App 重新发起登录"
    if row.status == "expired":
        return "登录已过期，请在 App 重新发起登录"

    if not unionid:
        # Q3=C：无 unionid 引导先小程序登录
        return NO_UNIONID_MSG

    unionid_hash = link_service.hmac_hex(unionid, "unionid")
    openid_hash = link_service.hmac_hex(openid, "mini_openid") if openid else ""
    user = _find_or_create_by_unionid(db, unionid_hash=unionid_hash, openid_hash=openid_hash)

    row.status = "confirmed"
    row.bound_uid = int(user.id)
    row.subject_hash = unionid_hash
    row.confirmed_at = now
    row.code_attempts = 0
    db.commit()
    logger.info("app_login oa code matched challenge=%s uid=%s", row.public_id, user.id)
    return "登录已确认，请回到社群相册 App 继续。"


def oa_status(db: Session, challenge: str) -> dict[str, Any]:
    row = _load_by_token(db, challenge)
    if row is None or row.method not in ("oa_code", "oa_qr"):
        raise HTTPExceptionInvalid("登录请求无效或已失效")
    return status_payload(row)


def complete_oa(db: Session, challenge: str) -> WechatMiniUser:
    row = _load_by_token(db, challenge)
    if row is None or row.method not in ("oa_code", "oa_qr"):
        raise HTTPExceptionInvalid("登录请求无效或已失效")
    if row.status == "expired":
        raise HTTPExceptionInvalid("登录已过期，请重新发起", 400)
    if row.status == "consumed":
        raise HTTPExceptionInvalid("登录请求已使用", 401)
    if row.status != "confirmed" or not row.bound_uid:
        raise HTTPExceptionInvalid("请先在公众号回复 6 位登录码", 400)

    result = db.execute(
        update(WechatAppLoginChallenge)
        .where(
            WechatAppLoginChallenge.id == row.id,
            WechatAppLoginChallenge.status == "confirmed",
        )
        .values(status="consumed", consumed_at=_now())
    )
    db.commit()
    if result.rowcount != 1:
        raise HTTPExceptionInvalid("登录请求已使用", 401)
    user = db.get(WechatMiniUser, int(row.bound_uid))
    if user is None:
        raise HTTPExceptionInvalid("登录用户不存在", 401)
    return user


def verify_oa_code(db: Session, *, challenge: str, code: str) -> WechatMiniUser:
    """兼容旧 App 输入码路径：码匹配且已由公众号确认后 complete。"""
    row = _load_by_token(db, challenge)
    if row is None or row.method != "oa_code":
        raise HTTPExceptionInvalid("登录请求无效或已失效")
    now = _now()
    provided = link_service.hmac_hex((code or "").strip(), "app_login_code")
    if not row.code_hash or not provided or row.code_hash != provided:
        if row.code_expires_at and row.code_expires_at <= now:
            raise HTTPExceptionInvalid("登录码已过期，请重新发起", 400)
        raise HTTPExceptionInvalid("登录码不正确", 400)
    if row.status == "pending":
        raise HTTPExceptionInvalid("请先在公众号回复该 6 位登录码", 400)
    return complete_oa(db, challenge)
