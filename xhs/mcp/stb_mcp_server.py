#!/usr/bin/env python3
"""STB 开放 API 的 MCP Server（stdio 传输，仅依赖 Python 标准库）。

环境变量：
  STB_API_BASE  开放 API 基地址，默认 https://xhs-down.wo58.cn/api/openapi/v1
  STB_API_KEY   在「管理后台 → 开放 API」创建的 stb_ 开头 Key
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

API_BASE = os.environ.get("STB_API_BASE", "https://xhs-down.wo58.cn/api/openapi/v1").rstrip("/")
API_KEY = os.environ.get("STB_API_KEY", "").strip()
PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "stb-mcp"
SERVER_VERSION = "1.0.0"


def _origin() -> str:
    for suffix in ("/api/openapi/v1", "/api/openapi"):
        if API_BASE.endswith(suffix):
            return API_BASE[: -len(suffix)]
    parsed = urllib.parse.urlsplit(API_BASE)
    return f"{parsed.scheme}://{parsed.netloc}"


def _request(method: str, path: str, *, params=None, json_body=None, raw_body=None, headers=None, timeout=60):
    if not API_KEY:
        raise RuntimeError("未配置 STB_API_KEY 环境变量（请在管理后台 → 开放 API 创建 Key）")
    url = API_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = None
    req_headers = {"X-API-Key": API_KEY, "User-Agent": "stb-mcp/1.0"}
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    elif raw_body is not None:
        data = raw_body
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body).get("detail")
        except Exception:
            detail = body[:300]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"网络错误: {exc.reason}") from exc


def _encode_multipart(fields: dict, files: list) -> tuple[bytes, str]:
    boundary = "----stbmcp" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for key, value in (fields or {}).items():
        if value is None:
            continue
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode("utf-8")
        )
    for field, filename, content, content_type in files:
        chunks.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {content_type}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


# ---------------------------------------------------------------------------
# 工具实现
# ---------------------------------------------------------------------------


def tool_me(_args: dict):
    return _request("GET", "/me")[1]


def tool_list_albums(_args: dict):
    return _request("GET", "/albums")[1]


def tool_list_images(args: dict):
    album_id = str(args.get("album_id") or "").strip()
    if not album_id:
        raise RuntimeError("album_id 必填，可先调用 stb_list_albums 获取")
    params = {
        "album_id": album_id,
        "page": int(args.get("page") or 1),
        "page_size": int(args.get("page_size") or 40),
    }
    media_type = str(args.get("media_type") or "").strip()
    if media_type:
        params["media_type"] = media_type
    return _request("GET", "/images", params=params)[1]


def tool_upload_image(args: dict):
    album_id = str(args.get("album_id") or "").strip()
    auto_approve = bool(args.get("auto_approve"))
    url = str(args.get("url") or "").strip()
    file_path = str(args.get("file_path") or "").strip()
    if url and not file_path:
        body = {"url": url}
        if album_id:
            body["album_id"] = album_id
        if auto_approve:
            body["auto_approve"] = True
        return _request("POST", "/images/from-url", json_body=body)[1]
    if not file_path:
        raise RuntimeError("需要提供 file_path（本地图片路径）或 url（远程图片地址）")
    if not os.path.isfile(file_path):
        raise RuntimeError(f"文件不存在: {file_path}")
    with open(file_path, "rb") as handle:
        content = handle.read()
    filename = os.path.basename(file_path)
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    fields = {}
    if album_id:
        fields["album_id"] = album_id
    if auto_approve:
        fields["auto_approve"] = "true"
    body, ctype = _encode_multipart(fields, [("file", filename, content, content_type)])
    return _request("POST", "/images", raw_body=body, headers={"Content-Type": ctype})[1]


def tool_get_thumb(args: dict):
    url = str(args.get("url") or "").strip()
    if not url:
        raise RuntimeError("url 必填")
    if "/api/notes/assets/thumb" in url:
        return {"thumb": url}
    width = int(args.get("width") or 480)
    width = max(96, min(1600, width))
    origin = _origin()
    absolute = origin + url if url.startswith("/") else url
    return {
        "thumb": f"{origin}/api/notes/assets/thumb?url={urllib.parse.quote(absolute, safe='')}&w={width}",
        "width": width,
    }


def tool_delete_image(args: dict):
    file_name = str(args.get("file_name") or "").strip()
    if not file_name:
        raise RuntimeError("file_name 必填")
    return _request("DELETE", "/images/" + urllib.parse.quote(file_name, safe=""))[1]


def tool_random_image(args: dict):
    album_id = str(args.get("album_id") or "").strip()
    if not album_id:
        raise RuntimeError("album_id 必填，可先调用 stb_list_albums 获取")
    return _request("GET", "/random", params={"album_id": album_id})[1]


TOOLS = [
    {
        "name": "stb_me",
        "description": "查看当前 STB 开放 API Key 的信息、权限范围、今日调用量与剩余配额。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "handler": tool_me,
    },
    {
        "name": "stb_list_albums",
        "description": "列出 STB 图床中的相册（id + name），上传或查询图片前可用它拿 album_id。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "handler": tool_list_albums,
    },
    {
        "name": "stb_list_images",
        "description": "分页列出一个相册里的图片（返回 url、thumb、尺寸、标题等）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "album_id": {"type": "string", "description": "相册 ID（来自 stb_list_albums）"},
                "page": {"type": "integer", "description": "页码，默认 1", "minimum": 1},
                "page_size": {"type": "integer", "description": "每页数量，默认 40，最大 100", "minimum": 1, "maximum": 100},
                "media_type": {"type": "string", "description": "image / video / all，默认 image"},
            },
            "required": ["album_id"],
            "additionalProperties": False,
        },
        "handler": tool_list_images,
    },
    {
        "name": "stb_upload_image",
        "description": "上传图片到 STB：传 file_path 上传本地文件，或传 url 由服务端抓取远程图片。返回 url / thumb / thumb_hd；可选 album_id 同时推送到 STB 相册。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "本地图片路径（与 url 二选一）"},
                "url": {"type": "string", "description": "远程图片地址（与 file_path 二选一，仅支持白名单域名）"},
                "album_id": {"type": "string", "description": "可选：同时推送到该 STB 相册"},
                "auto_approve": {"type": "boolean", "description": "可选：推送到相册时自动审核通过"},
            },
            "additionalProperties": False,
        },
        "handler": tool_upload_image,
    },
    {
        "name": "stb_get_thumb",
        "description": "把一个图片地址转换成 STB 缩略图地址（默认 480 宽，可指定 96~1600）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "原图地址（或 /api/files/media/... 相对地址）"},
                "width": {"type": "integer", "description": "缩略图宽度，默认 480", "minimum": 96, "maximum": 1600},
            },
            "required": ["url"],
            "additionalProperties": False,
        },
        "handler": tool_get_thumb,
    },
    {
        "name": "stb_delete_image",
        "description": "删除本 Key 通过开放 API 上传的本地图片（按返回的 file_name/id）。STB 相册里的图片不支持在此删除。",
        "inputSchema": {
            "type": "object",
            "properties": {"file_name": {"type": "string", "description": "上传时返回的 file_name（同 id）"}},
            "required": ["file_name"],
            "additionalProperties": False,
        },
        "handler": tool_delete_image,
    },
    {
        "name": "stb_random_image",
        "description": "从指定 STB 相册随机取一张图片（返回 url、thumb、尺寸等）。",
        "inputSchema": {
            "type": "object",
            "properties": {"album_id": {"type": "string", "description": "相册 ID"}},
            "required": ["album_id"],
            "additionalProperties": False,
        },
        "handler": tool_random_image,
    },
]


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _result(req_id, result: dict) -> None:
    _send({"jsonrpc": "2.0", "id": req_id, "result": result})


def _error(req_id, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}})


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}
        if method == "initialize":
            _result(
                req_id,
                {
                    "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            )
        elif method in ("notifications/initialized", "initialized"):
            continue
        elif method == "ping":
            _result(req_id, {})
        elif method == "tools/list":
            _result(
                req_id,
                {
                    "tools": [
                        {"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]}
                        for t in TOOLS
                    ]
                },
            )
        elif method == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            tool = next((t for t in TOOLS if t["name"] == name), None)
            if tool is None:
                _error(req_id, -32602, f"未知工具: {name}")
                continue
            try:
                data = tool["handler"](args if isinstance(args, dict) else {})
                text = json.dumps(data, ensure_ascii=False, indent=2)
                _result(req_id, {"content": [{"type": "text", "text": text}], "isError": False})
            except Exception as exc:  # noqa: BLE001
                _result(req_id, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        elif req_id is not None:
            _error(req_id, -32601, f"未知方法: {method}")


if __name__ == "__main__":
    main()
