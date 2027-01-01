# STB MCP Server

把 STB 开放 API（`/api/openapi/v1`）封装为 MCP 工具，任何支持 stdio MCP 的客户端（Claude Desktop、Codex、自研 Agent）都能直接上传图片、查相册、取缩略图。

## 1. 准备 Key

管理后台 → 「开放 API」→ 新建 Key，得到 `stb_xxx`（只显示一次）。建议勾选 `images:read`、`images:write`、`albums:read`。

## 2. 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `STB_API_KEY` | （必填） | `stb_` 开头的开放 API Key |
| `STB_API_BASE` | `https://xhs-down.wo58.cn/api/openapi/v1` | 开放 API 基地址 |

## 3. 客户端配置

Claude Desktop / 通用 MCP 配置（stdio）：

```json
{
  "mcpServers": {
    "stb": {
      "command": "python",
      "args": ["D:/path/to/stb_mcp_server.py"],
      "env": {
        "STB_API_KEY": "stb_xxx",
        "STB_API_BASE": "https://xhs-down.wo58.cn/api/openapi/v1"
      }
    }
  }
}
```

Windows 上用 `python`（或 `py`）均可；需要 Python 3.8+，只依赖标准库。

## 4. 工具列表

| 工具 | 说明 |
|---|---|
| `stb_me` | Key 信息、权限、今日用量与剩余配额 |
| `stb_list_albums` | 列出相册（id + name） |
| `stb_list_images` | 分页列出相册图片（`album_id`、`page`、`page_size`、`media_type`） |
| `stb_upload_image` | 上传图片：`file_path`（本地文件）或 `url`（远程抓取，白名单域名）；可选 `album_id` 推入相册、`auto_approve` |
| `stb_get_thumb` | 把图片地址转成缩略图地址（`width` 默认 480，96~1600） |
| `stb_delete_image` | 删除本 Key 上传的本地图片（`file_name`） |
| `stb_random_image` | 从指定相册随机取一张图（`album_id`） |

## 5. 本地自测

```bash
set STB_API_KEY=stb_xxx
python stb_mcp_server.py
# 输入（每行一条 JSON-RPC）：
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"stb_me","arguments":{}}}
```

## 6. 注意

- 上传接口单张 ≤20MB，仅 jpg/png/gif/webp；返回的 `url` / `thumb` / `thumb_hd` 可直接使用。
- `stb_upload_image` 带 `url` 时，仅允许服务端白名单内的图片域名（小红书/微博/抖音/X/Instagram/公众号/本站域名等）。
- 开放 API 有每分钟限流与每日配额（Key 级别，在管理后台配置）；超额会返回 429。
