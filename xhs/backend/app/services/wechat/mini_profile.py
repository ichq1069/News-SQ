from __future__ import annotations

import secrets
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import (
    WechatAccount,
    WechatMiniProfileField,
    WechatMiniProfileValue,
    WechatMiniUser,
)

FIELD_TYPES = {"text", "textarea", "number", "date", "select"}


def _fail(message: str) -> None:
    raise ValueError(message)


def _mini_account_id(db: Session, account_id: int = 0) -> int:
    account = db.get(WechatAccount, account_id) if account_id else None
    if account is not None and account.account_type == "mini":
        return account.id
    row = db.scalar(
        select(WechatAccount.id)
        .where(WechatAccount.account_type == "mini", WechatAccount.enabled.is_(True))
        .order_by(WechatAccount.id)
    )
    return int(row or account_id or 0)


def _normalize_options(raw: Any) -> list[str]:
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, list):
        return []
    items = []
    for value in raw:
        text = str(value or "").strip()[:32]
        if text and text not in items:
            items.append(text)
    return items[:30]


def _field_payload(field: WechatMiniProfileField) -> dict[str, Any]:
    return {
        "id": field.id,
        "key": field.field_key,
        "label": field.label,
        "field_type": field.field_type,
        "options": list(field.options or []),
        "required": bool(field.required),
        "enabled": bool(field.enabled),
        "sort_order": int(field.sort_order or 0),
    }


def list_fields(db: Session, account_id: int, *, include_disabled: bool = True) -> list[dict[str, Any]]:
    key = _mini_account_id(db, account_id)
    statement = select(WechatMiniProfileField).where(WechatMiniProfileField.account_id == key)
    if not include_disabled:
        statement = statement.where(WechatMiniProfileField.enabled.is_(True))
    rows = db.scalars(
        statement.order_by(WechatMiniProfileField.sort_order, WechatMiniProfileField.id)
    ).all()
    return [_field_payload(row) for row in rows]


def create_field(db: Session, account_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    key = _mini_account_id(db, account_id)
    label = str(payload.get("label") or "").strip()[:32]
    if not label:
        _fail("请填写字段名称")
    field_type = str(payload.get("field_type") or "text").strip().lower()
    if field_type not in FIELD_TYPES:
        field_type = "text"
    options = _normalize_options(payload.get("options"))
    if field_type == "select" and not options:
        _fail("下拉字段需要至少一个选项")
    field_key = str(payload.get("key") or "").strip()[:32]
    if not field_key:
        field_key = "field_" + secrets.token_hex(3)
    exists = db.scalar(
        select(WechatMiniProfileField.id).where(
            WechatMiniProfileField.account_id == key,
            WechatMiniProfileField.field_key == field_key,
        )
    )
    if exists is not None:
        _fail("字段标识已存在")
    row = WechatMiniProfileField(
        account_id=key,
        field_key=field_key,
        label=label,
        field_type=field_type,
        options=options,
        required=bool(payload.get("required")),
        enabled=bool(payload.get("enabled", True)),
        sort_order=int(payload.get("sort_order") or 0),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _field_payload(row)


def update_field(db: Session, account_id: int, field_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    key = _mini_account_id(db, account_id)
    row = db.scalar(
        select(WechatMiniProfileField).where(
            WechatMiniProfileField.id == int(field_id),
            WechatMiniProfileField.account_id == key,
        )
    )
    if row is None:
        _fail("资料字段不存在")
    if "label" in payload:
        label = str(payload.get("label") or "").strip()[:32]
        if not label:
            _fail("请填写字段名称")
        row.label = label
    if "field_type" in payload:
        field_type = str(payload.get("field_type") or "text").strip().lower()
        row.field_type = field_type if field_type in FIELD_TYPES else "text"
    if "options" in payload:
        row.options = _normalize_options(payload.get("options"))
    if row.field_type == "select" and not row.options:
        _fail("下拉字段需要至少一个选项")
    if "required" in payload:
        row.required = bool(payload.get("required"))
    if "enabled" in payload:
        row.enabled = bool(payload.get("enabled"))
    if "sort_order" in payload:
        row.sort_order = int(payload.get("sort_order") or 0)
    db.commit()
    db.refresh(row)
    return _field_payload(row)


def delete_field(db: Session, account_id: int, field_id: int) -> None:
    key = _mini_account_id(db, account_id)
    row = db.scalar(
        select(WechatMiniProfileField).where(
            WechatMiniProfileField.id == int(field_id),
            WechatMiniProfileField.account_id == key,
        )
    )
    if row is None:
        _fail("资料字段不存在")
    db.query(WechatMiniProfileValue).filter(WechatMiniProfileValue.field_id == row.id).delete()
    db.delete(row)
    db.commit()


def user_custom_fields(db: Session, user: WechatMiniUser) -> list[dict[str, Any]]:
    account_key = _mini_account_id(db, user.account_id or 0)
    fields = list_fields(db, account_key, include_disabled=False)
    if not fields:
        return []
    values = {
        row.field_id: row.value
        for row in db.scalars(
            select(WechatMiniProfileValue).where(WechatMiniProfileValue.user_id == user.id)
        ).all()
    }
    items = []
    for field in fields:
        items.append(
            {
                "key": field["key"],
                "label": field["label"],
                "field_type": field["field_type"],
                "options": field["options"],
                "required": field["required"],
                "value": values.get(int(field["id"])) or "",
            }
        )
    return items


def save_values(db: Session, user: WechatMiniUser, values: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(values, dict):
        return user_custom_fields(db, user)
    account_key = _mini_account_id(db, user.account_id or 0)
    fields = list_fields(db, account_key, include_disabled=False)
    by_key = {field["key"]: field for field in fields}
    rows = {
        row.field_id: row
        for row in db.scalars(
            select(WechatMiniProfileValue).where(WechatMiniProfileValue.user_id == user.id)
        ).all()
    }
    for field_key, raw in values.items():
        field = by_key.get(str(field_key))
        if field is None:
            continue
        text = str(raw if raw is not None else "").strip()[:500]
        if field["field_type"] == "number" and text:
            try:
                text = str(int(float(text)))
            except (TypeError, ValueError):
                _fail(f"{field['label']}需要填写数字")
        if field["field_type"] == "select" and text and text not in field["options"]:
            _fail(f"{field['label']}选项无效")
        if field["field_type"] == "date" and text and len(text) > 10:
            text = text[:10]
        field_id = int(field["id"])
        row = rows.get(field_id)
        if row is None:
            row = WechatMiniProfileValue(user_id=user.id, field_id=field_id, value=text)
            db.add(row)
            rows[field_id] = row
        else:
            row.value = text
    db.flush()
    complete = True
    for field in fields:
        if not field["required"]:
            continue
        row = rows.get(int(field["id"]))
        if row is None or not (row.value or "").strip():
            complete = False
            break
    if not complete:
        _fail("请填写完整的必填资料")
    db.commit()
    return user_custom_fields(db, user)


def profile_complete(db: Session, user_id: int) -> bool:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return False
    account_key = _mini_account_id(db, user.account_id or 0)
    fields = [field for field in list_fields(db, account_key, include_disabled=False) if field["required"]]
    if not fields:
        return False
    values = {
        row.field_id: (row.value or "").strip()
        for row in db.scalars(
            select(WechatMiniProfileValue).where(WechatMiniProfileValue.user_id == user.id)
        ).all()
    }
    return all(values.get(int(field["id"])) for field in fields)


def admin_user_values(db: Session, user_id: int) -> list[dict[str, Any]]:
    user = db.get(WechatMiniUser, user_id)
    if user is None:
        return []
    return user_custom_fields(db, user)
