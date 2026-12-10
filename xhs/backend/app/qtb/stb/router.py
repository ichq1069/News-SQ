from fastapi import APIRouter

from backend.app.qtb.stb.routers import display

router = APIRouter()
router.include_router(display.router)

__all__ = ["router"]
