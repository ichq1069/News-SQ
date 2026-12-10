"""移植 server/src/routes/storageGroups.js —— 管理端存储组 CRUD。

- GET    /api/admin/storage-groups/       列表（附带绑定源信息、是否默认）
- POST   /api/admin/storage-groups/       新建
- PATCH  /api/admin/storage-groups/{id}   更新
- DELETE /api/admin/storage-groups/{id}   删除（组内用户回退默认）

仅 admin 角色可访问。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Request

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.db import get_collection

router = APIRouter()


def _now():
    return datetime.now(timezone.utc)


def _admin(request: Request, authorization: Optional[str], service_token: Optional[str]) -> dict:
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权限")
    return user


def _enabled_source(source_id):
    conf = get_collection("configs").find_one() or {}
    sources = (conf.get("storage") or {}).get("sources") or []
    for s in sources:
        if s.get("id") == source_id and s.get("enabled"):
            return s
    return None


def _obj(doc):
    if doc is None:
        return None
    out = dict(doc)
    for k, v in list(out.items()):
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
    return out


@router.get("/admin/storage-groups/")
def list_groups(request: Request, authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    conf = get_collection("configs").find_one() or {}
    storage = conf.get("storage") or {}
    sources = storage.get("sources") or []
    default_id = storage.get("defaultSourceId") or ""
    groups = get_collection("storagegroups").find({}).sort("createdAt", -1)
    items = []
    for g in groups:
        item = _obj(g)
        source = next((s for s in sources if s.get("id") == g.get("storageSourceId")), None)
        item["storageSourceName"] = source.get("name") if source else "（存储源已删除）"
        item["storageSourceType"] = source.get("type") if source else ""
        item["storageSourceEnabled"] = bool(source and source.get("enabled"))
        item["isDefault"] = g.get("storageSourceId") == default_id
        items.append(item)
    return items


@router.post("/admin/storage-groups/")
def create_group(request: Request, payload: dict,
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    name = payload.get("name")
    source_id = payload.get("storageSourceId")
    enabled = payload.get("enabled", True)
    if not name or not source_id:
        raise HTTPException(status_code=400, detail="组名和存储源为必填项")
    if not _enabled_source(source_id):
        raise HTTPException(status_code=400, detail="绑定的存储源不存在或未启用")
    coll = get_collection("storagegroups")
    if coll.find_one({"name": name}):
        raise HTTPException(status_code=400, detail="存储组名称已存在")
    doc = {"name": name, "storageSourceId": source_id, "enabled": bool(enabled),
           "createdAt": _now(), "updatedAt": _now()}
    res = coll.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"message": "存储组创建成功", "group": _obj(doc)}


@router.patch("/admin/storage-groups/{group_id}")
def update_group(group_id: str, payload: dict, request: Request,
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(group_id))
    except Exception:
        raise HTTPException(status_code=404, detail="存储组不存在")
    coll = get_collection("storagegroups")
    group = coll.find_one({"_id": oid})
    if not group:
        raise HTTPException(status_code=404, detail="存储组不存在")
    if "name" in payload:
        name = payload["name"]
        if coll.find_one({"name": name, "_id": {"$ne": oid}}):
            raise HTTPException(status_code=400, detail="存储组名称已存在")
        group["name"] = name
    if "storageSourceId" in payload:
        sid = payload["storageSourceId"]
        if not _enabled_source(sid):
            raise HTTPException(status_code=400, detail="绑定的存储源不存在或未启用")
        group["storageSourceId"] = sid
    if "enabled" in payload:
        group["enabled"] = bool(payload["enabled"])
    group["updatedAt"] = _now()
    set_fields = {k: group[k] for k in ("name", "storageSourceId", "enabled", "updatedAt")}
    coll.update_one({"_id": oid}, {"$set": set_fields})
    return {"message": "存储组更新成功", "group": _obj(group)}


@router.delete("/admin/storage-groups/{group_id}")
def delete_group(group_id: str, request: Request,
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    try:
        oid = ObjectId(str(group_id))
    except Exception:
        raise HTTPException(status_code=404, detail="存储组不存在")
    coll = get_collection("storagegroups")
    if not coll.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="存储组不存在")
    coll.delete_one({"_id": oid})
    get_collection("users").update_many({"storageGroupId": oid}, {"$set": {"storageGroupId": None}})
    return {"message": "存储组删除成功"}
