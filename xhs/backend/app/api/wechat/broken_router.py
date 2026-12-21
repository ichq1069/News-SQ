from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_admin
from backend.app.models import User
from backend.app.services.background_tasks import task_manager
from backend.app.services.wechat import broken_images as broken_service

router = APIRouter(prefix="/wechat", tags=["wechat-mini-broken-images"])


def _fail(exc: Exception) -> HTTPException:
    detail = getattr(exc, "detail", None)
    message = str(detail or exc or "操作失败")
    return HTTPException(status_code=400, detail=message[:300])


@router.get("/mini-admin/broken-images")
def broken_overview(
    current_user: User = Depends(get_current_admin),
) -> dict[str, Any]:
    return {
        "scan": broken_service.latest_scan(),
        "running_scan": task_manager.find_running(kind=broken_service.TASK_KIND_SCAN),
        "tasks": task_manager.list(kinds=broken_service.TASK_KINDS, limit=30),
    }


@router.post("/mini-admin/broken-images/scan")
def broken_scan(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bindings = broken_service.list_bindings(db)
    return broken_service.start_scan(bindings)


@router.get("/mini-admin/broken-images/tasks")
def broken_tasks(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
) -> dict[str, Any]:
    return {
        "items": task_manager.list(kinds=broken_service.TASK_KINDS, limit=limit),
        "running_scan": task_manager.find_running(kind=broken_service.TASK_KIND_SCAN),
    }


@router.get("/mini-admin/broken-images/tasks/{task_id}")
def broken_task_detail(
    task_id: str,
    current_user: User = Depends(get_current_admin),
) -> dict[str, Any]:
    task = task_manager.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="后台任务不存在或已过期")
    return {"task": task}


@router.get("/mini-admin/bindings/{binding_id}/broken-images")
def broken_list(
    binding_id: int,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return broken_service.list_broken_images(db, binding_id, page=page, limit=limit)
    except ValueError as exc:
        raise _fail(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"读取失效图片失败: {str(exc)[:200]}") from exc


@router.post("/mini-admin/bindings/{binding_id}/broken-images/refresh-all")
def broken_refresh_all(
    binding_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return broken_service.start_refresh(db, binding_id)
    except ValueError as exc:
        raise _fail(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"启动批量恢复失败: {str(exc)[:200]}") from exc


@router.post("/mini-admin/bindings/{binding_id}/broken-images/delete-all")
def broken_delete_all(
    binding_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return broken_service.delete_all(db, binding_id)
    except ValueError as exc:
        raise _fail(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"清理失效图片失败: {str(exc)[:200]}") from exc


@router.post("/mini-admin/bindings/{binding_id}/broken-images/{image_id}/refresh")
def broken_refresh_one(
    binding_id: int,
    image_id: str,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return broken_service.refresh_image(db, binding_id, image_id)
    except ValueError as exc:
        raise _fail(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"重新拉取失败: {str(exc)[:200]}") from exc


@router.post("/mini-admin/bindings/{binding_id}/broken-images/{image_id}/delete")
def broken_delete_one(
    binding_id: int,
    image_id: str,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return broken_service.delete_image(db, binding_id, image_id)
    except ValueError as exc:
        raise _fail(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"删除失效图片失败: {str(exc)[:200]}") from exc
