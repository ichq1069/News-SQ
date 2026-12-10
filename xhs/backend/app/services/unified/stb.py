from __future__ import annotations

from typing import Any, Iterable

import requests

from backend.app.api import stb_admin

_TIMEOUT_SECONDS = 5
_CHUNK_SIZE = 200


class StbUnavailable(RuntimeError):
    """STB 不可用时抛出，调用方负责降级为空数据。"""


def _token() -> str:
    try:
        return stb_admin._service_token()
    except Exception as exc:  # HTTPException / 配置缺失
        raise StbUnavailable("STB 服务令牌未配置") from exc


def _request(method: str, path: str, *, params: dict[str, Any] | None = None, json: Any = None) -> Any:
    try:
        response = requests.request(
            method,
            f"{stb_admin._base_url()}{path}",
            params=params,
            json=json,
            headers={"X-STB-Service-Token": _token()},
            timeout=_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        # 只保留可诊断信息，绝不回显令牌。
        raise StbUnavailable(f"STB 服务不可达: {exc.__class__.__name__}") from exc
    if response.status_code >= 400:
        raise StbUnavailable(f"STB 请求失败: HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise StbUnavailable("STB 返回内容不是合法 JSON") from exc


def _chunks(values: Iterable[Any], size: int = _CHUNK_SIZE) -> Iterable[list[Any]]:
    chunk: list[Any] = []
    for value in values:
        chunk.append(value)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def stats(days: int) -> dict[str, Any]:
    """STB 图床分区指标；失败由调用方捕获 StbUnavailable。"""
    data = _request("GET", "/api/admin/unified/stats", params={"days": days})
    daily = []
    for item in data.get("daily") or []:
        day = str(item.get("day") or "")[:10]
        if day:
            daily.append({"day": day, "images": _int(item.get("images"))})
    result = {
        "available": True,
        "albums": _int(data.get("albums")),
        "images": _int(data.get("images")),
        "storage_bytes": _int(data.get("storageBytes", data.get("storage_bytes"))),
        "uploads": _int(data.get("uploads")),
        "daily": daily,
        "timezone": "Asia/Shanghai",
    }
    _observe("stats", f"days:{days}", result)
    return result


def album_views(link_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    """按 linkId 汇总 STB AlbumLinkView：浏览量=count 求和，阅读量=dateKey 去重数。"""
    unique = sorted({int(value) for value in link_ids if value is not None})
    result: dict[int, dict[str, Any]] = {}
    for chunk in _chunks(unique):
        data = _request("POST", "/api/admin/unified/album-views", json={"linkIds": chunk})
        for item in data.get("items") or []:
            link_id = item.get("linkId", item.get("link_id"))
            if link_id is None:
                continue
            date_keys = item.get("dateKeys", item.get("date_keys")) or []
            result[int(link_id)] = {
                "count": _int(item.get("count")),
                "days": _int(item.get("days")),
                "date_keys": [str(value) for value in date_keys if value],
                "first_at": item.get("firstAt", item.get("first_at")),
                "last_at": item.get("lastAt", item.get("last_at")),
            }
    _observe("album_views", f"links:{len(unique)}", result)
    return result


def albums(album_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    """按 albumId 取 STB 相册总量，作为档案页的参考列。"""
    unique = sorted({str(value) for value in album_ids if value})
    result: dict[str, dict[str, Any]] = {}
    for chunk in _chunks(unique):
        data = _request("POST", "/api/admin/unified/albums", json={"albumIds": chunk})
        for item in data.get("items") or []:
            album_id = item.get("albumId", item.get("album_id"))
            if not album_id:
                continue
            result[str(album_id)] = {
                "view_count": _int(item.get("viewCount", item.get("view_count"))),
                "follower_count": _int(item.get("followerCount", item.get("follower_count"))),
                "image_count": _int(item.get("imageCount", item.get("image_count"))),
            }
    _observe("albums", f"albums:{len(unique)}", result)
    return result


def _observe(kind: str, object_key: str, legacy_result: Any) -> None:
    """shadow 模式下用进程内融合结果与 HTTP legacy 结果对照，差异落影子表。"""
    try:
        from backend.app.qtb.fusion import client as fusion_client
        from backend.app.qtb.fusion import shadow

        if kind == "stats":
            actual = fusion_client.unified_stats(int(object_key.split(":")[1]))
        elif kind == "album_views":
            chunk = sorted(legacy_result.keys())
            actual = fusion_client.album_views(chunk)
        elif kind == "albums":
            chunk = sorted(legacy_result.keys())
            actual = fusion_client.album_stats(chunk)
        else:
            return
        shadow.observe_if_shadow(kind, object_key, legacy_result, actual)
    except Exception:
        # 融合侧不可用（如 Mongo 未连）时静默跳过，绝不影响 legacy
        return
