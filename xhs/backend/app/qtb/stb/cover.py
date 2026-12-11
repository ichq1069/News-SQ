"""对齐 server/src/utils/cover.js：相册封面读时回退。

coverImage 为空时按 date 倒序取首张非视频、非待审图片，回填 coverFallback。
集合名沿用 Mongo：albums / images。
"""

from __future__ import annotations

from typing import List

from bson import ObjectId

from backend.app.qtb.stb.db import get_collection


def attach_cover_fallback(albums: List[dict]) -> List[dict]:
    if not albums:
        return albums
    pending = [a for a in albums if a and not a.get("coverImage")]
    if not pending:
        return albums
    ids = []
    for album in pending:
        try:
            ids.append(ObjectId(str(album["_id"])))
        except Exception:
            continue
    rows = get_collection("images").aggregate([
        {"$match": {"album": {"$in": ids}, "mediaType": {"$ne": "video"},
                    "status": {"$nin": ["pending", "rejected"]}}},
        {"$addFields": {"_sortTime": {"$ifNull": ["$date", "$createdAt"]}}},
        {"$sort": {"_sortTime": -1}},
        {"$group": {"_id": "$album", "imageId": {"$first": "$_id"},
                    "thumb": {"$first": "$thumb"}, "url": {"$first": "$url"}}},
    ])
    by_album = {str(r["_id"]): r for r in rows}
    for album in pending:
        row = by_album.get(str(album["_id"]))
        if row:
            album["coverFallback"] = {"_id": str(row["imageId"]), "thumb": row.get("thumb"), "url": row.get("url")}
    return albums


def attach_cover_fallback_one(album: dict) -> dict:
    if album and not album.get("coverImage"):
        attach_cover_fallback([album])
    return album
