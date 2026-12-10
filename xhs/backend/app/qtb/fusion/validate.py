"""数据校验工具（P3.1 / design Test Strategy 4）。

对 Mongo 集合做「计数 + 主键抽样比对」，用于迁移前后或切换前的体检：
- ``collection_counts``：逐集合 ``count_documents``，可选按查询过滤。
- ``sample_keys``：按固定种子抽样主键，保证多次运行取到同一批，便于前后比对。
- ``compare``：比较两份快照（计数与抽样键集合），返回差异明细。

不依赖 Express，可被脚本、测试、admin 门禁复用。
"""

from __future__ import annotations

import hashlib
import random
from typing import Any, Iterable, Optional

from backend.app.qtb.stb.db import get_collection

DEFAULT_COLLECTIONS = (
    "users",
    "albums",
    "images",
    "albumfollows",
    "albumlinkviews",
    "albumaccessrequests",
    "storagegroups",
    "xhsimportrecords",
    "xhsreceiverecords",
)


def _stable_seed(name: str) -> int:
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return int(digest[:12], 16)


def collection_counts(
    collections: Iterable[str] = DEFAULT_COLLECTIONS,
    *,
    query: Optional[dict[str, Any]] = None,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name in collections:
        try:
            counts[name] = int(get_collection(name).count_documents(query or {}))
        except Exception:
            counts[name] = -1
    return counts


def sample_keys(
    collection: str,
    sample: int = 20,
    *,
    query: Optional[dict[str, Any]] = None,
) -> list[str]:
    """按集合名派生的固定种子抽样主键（``_id`` 字符串），排序后返回。"""
    try:
        cursor = get_collection(collection).find(query or {})
    except Exception:
        return []
    keys: list[str] = []
    for doc in cursor:
        if "_id" in doc:
            keys.append(str(doc["_id"]))
    rng = random.Random(_stable_seed(collection))
    if len(keys) > sample:
        keys = rng.sample(keys, sample)
    keys.sort()
    return keys


def snapshot(
    collections: Iterable[str] = DEFAULT_COLLECTIONS,
    *,
    sample: int = 20,
    query: Optional[dict[str, Any]] = None,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for name in collections:
        result[name] = {
            "count": collection_counts([name], query=query).get(name, -1),
            "keys": sample_keys(name, sample, query=query),
        }
    return result


def compare(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """比对两份快照，返回计数差异与抽样键缺失/新增。"""
    diffs: list[dict[str, Any]] = []
    ok = True
    for name in sorted(set(before) | set(after)):
        b = before.get(name) or {}
        a = after.get(name) or {}
        b_count = int(b.get("count", 0))
        a_count = int(a.get("count", 0))
        b_keys = set(b.get("keys") or [])
        a_keys = set(a.get("keys") or [])
        missing = sorted(b_keys - a_keys)
        added = sorted(a_keys - b_keys)
        count_mismatch = b_count != a_count
        sample_mismatch = bool(missing or added)
        if count_mismatch or sample_mismatch:
            ok = False
            diffs.append(
                {
                    "collection": name,
                    "count_before": b_count,
                    "count_after": a_count,
                    "missing_keys": missing,
                    "added_keys": added,
                }
            )
    return {"ok": ok, "diffs": diffs}
