from fastapi import APIRouter

from backend.app.qtb.stb.routers import album, auth, display, media, public

router = APIRouter()
router.include_router(auth.router)
router.include_router(album.router)
router.include_router(media.router)
router.include_router(display.router)
router.include_router(public.router)

__all__ = ["router"]
