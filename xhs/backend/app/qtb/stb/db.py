"""STB 域 MongoDB 访问层（PyMongo）。

切换设计：相册域继续使用现有 MongoDB，集合名与字段名与 Express/Mongoose 保持一致，
切换日数据零搬迁。连接串优先取 MONGODB_URI，其次 QTB_MONGODB_URI，默认本地 stb 库。
"""

from __future__ import annotations

import os
import threading
from typing import Optional

try:
    from pymongo import MongoClient
    from pymongo.database import Database
except Exception:  # pragma: no cover - 未安装 pymongo 时延后报错
    MongoClient = None  # type: ignore
    Database = None  # type: ignore

_lock = threading.Lock()
_client = None
_client_uri: Optional[str] = None


def mongo_uri() -> str:
    return (
        os.getenv("QTB_MONGODB_URI")
        or os.getenv("MONGODB_URI")
        or "mongodb://127.0.0.1:27017/stb"
    )


def get_client():
    global _client, _client_uri
    uri = mongo_uri()
    if MongoClient is None:
        raise RuntimeError("pymongo 未安装：无法连接 STB MongoDB")
    with _lock:
        if _client is None or _client_uri != uri:
            _client = MongoClient(uri, serverSelectionTimeoutMS=3000, connectTimeoutMS=3000)
            _client_uri = uri
        return _client


def get_db() -> "Database":
    return get_client().get_default_database()


def get_collection(name: str):
    return get_db()[name]


def ping() -> bool:
    try:
        get_client().admin.command("ping")
        return True
    except Exception:
        return False


def close() -> None:
    global _client, _client_uri
    with _lock:
        if _client is not None:
            try:
                _client.close()
            except Exception:
                pass
        _client = None
        _client_uri = None
