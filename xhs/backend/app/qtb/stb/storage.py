"""对齐 server/src/utils/storage.js 的存储源解析（提交解構阶段）。

- resolve_storage(user, config): 用户所属启用存储组的源 > 站点默认源
- describe_active_storage(user, config): 面向展示的名称/类型
- resolve_storage_for_image(image): 按图片 storageSourceId 解析
"""

from __future__ import annotations

from typing import Optional

from backend.app.qtb.stb.db import get_collection


def _get_conf(config: Optional[dict]) -> dict:
    return config if config is not None else (get_collection("configs").find_one() or {})


def _to_plain(value):
    if hasattr(value, "to_mongo"):
        return value.to_mongo().to_dict()
    return value


def _merge_source(base: dict, source: dict) -> dict:
    merged = dict(base)
    merged["type"] = source.get("type")
    base_type = base.get(source.get("type"))
    base_type = _to_plain(base_type) if isinstance(base_type, dict) else {}
    if not isinstance(base_type, dict):
        base_type = {}
    merged[source.get("type")] = {**base_type, **(source.get(source.get("type")) or {})}
    merged["sourceId"] = source.get("id")
    return merged


def _source_enabled(source: dict) -> bool:
    return bool(source.get("enabled"))


def resolve_storage(user: Optional[dict], config: Optional[dict] = None) -> dict:
    conf = _get_conf(config)
    base = conf.get("storage") or {}
    sources = base.get("sources") or []
    source = None
    group_id = user.get("storageGroupId") if user else None
    if group_id:
        group = get_collection("storagegroups").find_one({"_id": group_id})
        if group and group.get("enabled"):
            sid = group.get("storageSourceId")
            source = next((s for s in sources if s.get("id") == sid and _source_enabled(s)), None)
    if not source:
        source = next((s for s in sources if s.get("id") == base.get("defaultSourceId") and _source_enabled(s)), None) \
            or next((s for s in sources if _source_enabled(s)), None)
    if not source:
        return {"storage": base, "sourceId": None}
    if source.get("type") not in ("local", "b2"):
        # QTB 写入支持本地与 B2；选中其他云端源（oss/telegram 等）时回退本地，
        # 旧数据读取仍按各图片自身的 storageSourceId 解析，互不影响
        local = next((s for s in sources if s.get("type") == "local" and _source_enabled(s)), None)
        if local:
            storage = _merge_source(base, local)
            storage["storageFallback"] = source.get("type")
            return {"storage": storage, "sourceId": local.get("id")}
        storage = {**base, "type": "local", "sourceId": None, "storageFallback": source.get("type")}
        return {"storage": storage, "sourceId": None}
    return {"storage": _merge_source(base, source), "sourceId": source.get("id")}


def describe_active_storage(user: Optional[dict], config: Optional[dict] = None) -> dict:
    conf = _get_conf(config)
    resolved = resolve_storage(user, conf)
    source_id = resolved["sourceId"]
    sources = ((conf.get("storage") or {}).get("sources")) or []
    source = next((s for s in sources if s.get("id") == source_id), None) if source_id else None
    if not source:
        return {"sourceId": None, "name": "本地存储", "type": "local"}
    return {"sourceId": source.get("id"), "name": source.get("name") or source.get("type"), "type": source.get("type")}


def resolve_storage_for_image(image_info: dict) -> dict:
    conf = get_collection("configs").find_one() or {}
    base = conf.get("storage") or {}
    sources = base.get("sources") or []
    sid = image_info.get("storageSourceId")
    source = next((s for s in sources if s.get("id") == sid), None) if sid else None
    if not source:
        return base
    return _merge_source(base, source)