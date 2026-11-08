from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User
from backend.app.services import public_random_image as service

router = APIRouter(
    prefix="/admin/random-image",
    tags=["admin-random-image"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("/config")
def get_config(db: Session = Depends(get_db)):
    config = service.load_config(db)
    config["field_options"] = service.FIELD_LABELS
    return config


@router.put("/config")
def update_config(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
):
    return service.save_config(db, payload)


@router.get("/albums")
def get_albums():
    return {"items": service.album_options()}


@router.post("/test")
def test_pick(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
):
    config = service.load_config(db)
    album_id = str(payload.get("album_id") or config.get("album_id") or "").strip()
    if not album_id:
        raise HTTPException(status_code=400, detail="请先选择相册")
    fields = service.sanitize_fields(payload.get("fields") or config.get("fields") or [])
    item = service.pick_item(album_id)
    if item is None:
        raise HTTPException(status_code=404, detail="该相册暂无可用图片")
    return {
        "payload": service.build_payload(item, fields),
        "image": item.get("url") or "",
        "thumb": item.get("thumb") or "",
        "album_id": album_id,
    }


@router.get("/keys")
def list_keys(db: Session = Depends(get_db)):
    return {"items": service.list_keys(db)}


@router.post("/keys")
def create_key(
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
):
    return service.create_key(
        db,
        name=str(payload.get("name") or ""),
        note=str(payload.get("note") or ""),
    )


@router.put("/keys/{key_id}")
def update_key(
    key_id: int,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
):
    row = service.update_key(db, key_id, payload)
    if row is None:
        raise HTTPException(status_code=404, detail="Key 不存在")
    return row


@router.delete("/keys/{key_id}")
def delete_key(key_id: int, db: Session = Depends(get_db)):
    if not service.delete_key(db, key_id):
        raise HTTPException(status_code=404, detail="Key 不存在")
    return {"ok": True}
