from fastapi import APIRouter

from backend.app.qtb.stb.routers import (admin, album, auth, config, display, logs,
                                         media, oauth, parse, public, public_album,
                                         storage_groups, unified, upload)

router = APIRouter()
router.include_router(auth.router)
router.include_router(album.router)
router.include_router(media.router)
router.include_router(display.router)
router.include_router(public.router)
router.include_router(public_album.router)
router.include_router(upload.router)
router.include_router(storage_groups.router)
router.include_router(unified.router)
router.include_router(logs.router)
router.include_router(config.router)
router.include_router(oauth.router)
router.include_router(admin.router)
router.include_router(parse.router)

__all__ = ["router"]
