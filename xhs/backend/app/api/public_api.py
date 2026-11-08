from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.services import public_random_image as service

router = APIRouter(prefix="/public", tags=["public"])

_MODE_ALIASES = {"json": "json", "image": "image", "redirect": "image", "img": "image"}


def _headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",
    }


@router.get("/random-image")
def random_image(
    request: Request,
    key: str = Query(default=""),
    fmt: str = Query(default="", alias="format"),
    db: Session = Depends(get_db),
):
    config = service.load_config(db)
    if not config.get("enabled"):
        raise HTTPException(status_code=503, detail="随机图片接口未开启")
    provided = key or request.headers.get("x-api-key") or ""
    if not service.authenticate(db, provided):
        raise HTTPException(status_code=401, detail="API Key 无效")
    mode = str(fmt or config.get("default_format") or "json").strip().lower()
    mode = _MODE_ALIASES.get(mode, "")
    if not mode:
        raise HTTPException(status_code=400, detail="format 仅支持 json 或 image")
    item = service.pick_item(config.get("album_id") or "")
    if item is None:
        raise HTTPException(status_code=404, detail="该相册暂无可用图片")
    if mode == "image":
        return RedirectResponse(item["url"], status_code=302, headers=_headers())
    payload = service.build_payload(item, config.get("fields") or [])
    return JSONResponse(payload, headers=_headers())
