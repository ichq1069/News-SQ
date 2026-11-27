from __future__ import annotations

import base64
import re
import uuid
from typing import Any, Optional
from urllib.parse import quote

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import (
    User,
    WechatAccount,
    WechatAlbumBinding,
    WechatPathMap,
    WechatQrcode,
)
from backend.app.services.wechat.errors import WechatError
from backend.app.services.wechat.mini_qr import brand_code
from backend.app.services.wechat.qrcodes import _normalize_channel

ENTRY_PAGE = "pages/index/index"
_SCENE_KEY_RE = re.compile(r"^pm[0-9a-f]{6,24}$", re.IGNORECASE)
_KINDS = ("index", "album", "unlock", "webview", "diy", "note", "custom")


def _new_scene_key() -> str:
    return f"pm{uuid.uuid4().hex[:12]}"


def is_path_map_scene(scene: str) -> bool:
    clean = (scene or "").strip()
    if clean.lower().startswith("qrscene_"):
        clean = clean[8:]
    return bool(_SCENE_KEY_RE.fullmatch(clean))


def _normalize_path(path: str) -> str:
    value = (path or "").strip()
    if not value:
        raise WechatError(-1, "路径不能为空")
    if not value.startswith("/"):
        value = f"/{value}"
    if len(value) > 512:
        raise WechatError(-1, "路径过长")
    return value


def _validate_binding(db: Session, account: WechatAccount, binding_id: Optional[int]) -> Optional[int]:
    if not binding_id:
        return None
    row = db.get(WechatAlbumBinding, int(binding_id))
    if row is None:
        raise WechatError(-1, "相册绑定不存在")
    if row.account_id != account.id:
        raise WechatError(-1, "相册绑定不属于该公众号")
    return int(row.id)


def _public_base() -> str:
    from backend.app.services.wechat import album_links

    try:
        base = (album_links.public_base() or "").rstrip("/")
    except Exception:  # noqa: BLE001
        base = ""
    return base or "https://xhs-down.wo58.cn"


def upsert_path_map(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    path: str,
    kind: str = "custom",
    binding_id: Optional[int] = None,
) -> WechatPathMap:
    clean_path = _normalize_path(path)
    clean_kind = (kind or "custom").strip()
    if clean_kind not in _KINDS:
        raise WechatError(-1, "不支持的路径类型")
    binding = _validate_binding(db, account, binding_id)
    if clean_kind in ("album", "unlock") and not binding:
        raise WechatError(-1, "相册/解锁路径必须绑定相册")
    if clean_kind not in ("album", "unlock"):
        binding = None

    row = db.scalar(
        select(WechatPathMap).where(
            WechatPathMap.account_id == account.id,
            WechatPathMap.path == clean_path,
        )
    )
    if row is None:
        row = WechatPathMap(
            account_id=account.id,
            user_id=user.id,
            scene_key=_new_scene_key(),
            path=clean_path,
            kind=clean_kind,
            binding_id=binding,
        )
        db.add(row)
    else:
        row.kind = clean_kind
        row.binding_id = binding
        row.path = clean_path
        row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row)
    return row


def resolve_scene(db: Session, scene: str) -> Optional[WechatPathMap]:
    clean = (scene or "").strip()
    if clean.lower().startswith("qrscene_"):
        clean = clean[8:]
    if not clean:
        return None
    return db.scalar(select(WechatPathMap).where(WechatPathMap.scene_key == clean))


def generate_path_map_qr(db: Session, row: WechatPathMap) -> bytes:
    return brand_code(scene=row.scene_key, page=ENTRY_PAGE, width=430)


def path_map_to_dict(
    row: WechatPathMap,
    *,
    image_base64: Optional[str] = None,
    qrcode: Optional[WechatQrcode] = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": row.id,
        "account_id": row.account_id,
        "scene_key": row.scene_key,
        "path": row.path,
        "kind": row.kind,
        "binding_id": row.binding_id,
        "qrcode_id": row.qrcode_id,
        "entry_page": ENTRY_PAGE,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if image_base64:
        data["image_base64"] = image_base64
    if qrcode is not None:
        data["qrcode"] = {
            "id": qrcode.id,
            "name": qrcode.name,
            "channel": qrcode.channel,
            "scene_str": qrcode.scene_str,
            "qr_url": qrcode.qr_url,
            "scan_count": qrcode.scan_count,
            "enabled": qrcode.enabled,
        }
    return data


def _encode_image(data: bytes) -> str:
    media = "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"
    return f"data:{media};base64,{base64.b64encode(data).decode('ascii')}"


def create_path_map_with_qr(
    db: Session,
    account: WechatAccount,
    user: User,
    *,
    path: str,
    kind: str = "custom",
    binding_id: Optional[int] = None,
) -> dict[str, Any]:
    row = upsert_path_map(
        db,
        account,
        user,
        path=path,
        kind=kind,
        binding_id=binding_id,
    )
    try:
        image = generate_path_map_qr(db, row)
    except WechatError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise WechatError(-1, f"小程序码生成失败：{exc}") from exc
    return path_map_to_dict(row, image_base64=_encode_image(image))


def save_path_map_as_qrcode(
    db: Session,
    account: WechatAccount,
    user: User,
    row: WechatPathMap,
    *,
    name: Optional[str] = None,
    channel: Optional[str] = None,
) -> WechatQrcode:
    scene = row.scene_key[:32]
    try:
        ch = _normalize_channel((channel or scene).strip())
    except WechatError as exc:
        raise WechatError(-1, exc.message) from exc
    if ch != scene and not _SCENE_KEY_RE.fullmatch(ch):
        # 允许自定义渠道名，但 scene 始终用 scene_key 以便扫码分流
        pass

    qr_url = (
        f"{_public_base()}/api/wechat/mini/brandcode"
        f"?scene={quote(scene, safe='')}&page={quote(ENTRY_PAGE, safe='')}"
    )
    action_type = "album" if row.binding_id else "page"
    action_config: dict[str, Any] = {
        "code_type": "miniprogram",
        "page": ENTRY_PAGE,
        "path_map_id": row.id,
        "path": row.path,
        "kind": row.kind,
    }
    if row.binding_id:
        action_type = "album"
        action_config["binding_id"] = int(row.binding_id)
    else:
        action_type = "page"
        action_config["page_key"] = (row.path.split("?", 1)[0].strip("/") or "index")[:32]

    display_name = (name or f"路径码_{row.kind}_{scene}").strip()[:64]

    existing = db.scalar(
        select(WechatQrcode).where(
            WechatQrcode.account_id == account.id,
            WechatQrcode.scene_str == scene,
        )
    )
    if existing is None:
        existing = db.scalar(
            select(WechatQrcode).where(
                WechatQrcode.account_id == account.id,
                WechatQrcode.channel == ch,
            )
        )
    if existing is None:
        existing = db.scalar(
            select(WechatQrcode).where(
                WechatQrcode.account_id == account.id,
                WechatQrcode.channel == scene,
            )
        )

    if existing is None:
        row_qr = WechatQrcode(
            account_id=account.id,
            user_id=user.id,
            name=display_name,
            channel=ch[:64],
            scene_str=scene,
            ticket="",
            qr_url=qr_url,
            subscribe_reply="",
            scan_reply="",
            enabled=True,
            scan_count=0,
            subscribe_count=0,
            binding_id=row.binding_id,
            action_type=action_type,
            action_config=action_config,
        )
        db.add(row_qr)
        db.flush()
    else:
        existing.name = display_name
        existing.channel = ch[:64]
        existing.scene_str = scene
        existing.ticket = ""
        existing.qr_url = qr_url
        existing.enabled = True
        existing.binding_id = row.binding_id
        existing.action_type = action_type
        existing.action_config = action_config
        existing.updated_at = shanghai_now()
        row_qr = existing

    row.qrcode_id = row_qr.id
    row.updated_at = shanghai_now()
    db.commit()
    db.refresh(row_qr)
    db.refresh(row)
    logger.info("path_map saved as channel qr map_id={} qr_id={} scene={}", row.id, row_qr.id, scene)
    return row_qr


def list_path_maps(db: Session, account: WechatAccount) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WechatPathMap)
        .where(WechatPathMap.account_id == account.id)
        .order_by(WechatPathMap.id.desc())
    ).all()
    items: list[dict[str, Any]] = []
    for row in rows:
        qr = db.get(WechatQrcode, row.qrcode_id) if row.qrcode_id else None
        items.append(path_map_to_dict(row, qrcode=qr))
    return items
