# XHS Telegram 群同步 — Technical Design

Feature Name: xhs-telegram-sync  
Updated: 2026-10-14

## Description

在 Spider_XHS 增加 Telegram 群同步：把云存成功图片发送到配置的群；提供独立后台配置页与同步历史。默认种子值取自 STB 现网 Telegram 配置。

## Architecture

```mermaid
graph TD
  UI[Telegram 同步页] --> API[settings/telegram + telegram-sync API]
  API --> DB[(SQLite: app_settings, telegram_sync_batches, telegram_sync_items, note_assets.telegram_synced_at)]
  API --> SVC[TelegramSyncService]
  CP[cloud_poller / cloud-mark] -->|auto_sync| Q[同步队列内存/DB pending]
  Q --> SVC
  SVC --> TG[Telegram Bot API]
  TG -->|sendPhoto| GRP[(Telegram 群)]
  SVC --> HIST[batch + item 历史]
```

## Components and Interfaces

### 1. 数据模型

**`app_settings`**（键值或单行扩展；推荐单行 JSON 列）
- key: `telegram_sync`
- value JSON:
  - `enabled: bool`
  - `auto_sync: bool`
  - `bot_token_encrypted: str`（API 回掩码）
  - `chat_id: str`
  - `proxy: str`
  - `timeout: int` 默认 30
  - `base_api_url: str` 默认 `https://api.telegram.org`
  - `file_proxy_url: str`
  - `updated_at`

**`telegram_sync_batches`**
- id, user_id, status (`running|success|partial|failed`)
- trigger (`manual|auto|retry`)
- total, success, failed
- started_at, finished_at, error

**`telegram_sync_items`**
- id, batch_id, asset_id, note_id
- status (`success|failed|skipped`)
- error, message_id（Telegram 返回）
- created_at

**`note_assets` 扩展列**
- `telegram_synced_at: datetime | null`

### 2. API

| Method | Path | 说明 |
|--------|------|------|
| GET | `/api/settings/telegram` | 配置（token 掩码） |
| PUT | `/api/settings/telegram` | 保存配置 |
| POST | `/api/settings/telegram/test` | getMe / getChat 测试 |
| POST | `/api/telegram-sync/run` | body: `{ note_ids?, asset_ids?, force? }` → 启动批次，返回 batch_id |
| GET | `/api/telegram-sync/history` | 分页批次列表 |
| GET | `/api/telegram-sync/batches/{id}` | 批次详情 + items |
| POST | `/api/telegram-sync/batches/{id}/retry-failed` | 重试失败项 |

### 3. TelegramSyncService

- `get_config(db) -> TelegramConfig`：DB 优先，缺行则 seed STB 默认 + env 覆盖
- `encrypt/decrypt` botToken：复用 `backend.app.core.security.encrypt_text`
- `send_photos(chat_id, items, caption)`：python-telegram-bot 或纯 requests 调 Bot API
  - 有 proxy 用 `HTTPProxyAdapter` / httpx proxy
  - 429 → sleep `retry_after`，最多 3 次
- `run_sync(user_id, asset_ids, trigger)`：写 batch、逐条 item、更新 `telegram_synced_at`
- 并发：模块级 `Lock` 按 chat 串行；大批量用线程池 worker（复用 download_scheduler 风格）或 FastAPI BackgroundTasks

### 4. 自动同步挂点

- `notes.py` `cloud-mark` 成功路径：若 `config.auto_sync and config.enabled` → `run_sync(trigger=auto)`
- `cloud_poller` 标记资产成功路径：同样入队

### 5. 前端

- 新路由 `/platforms/xhs/telegram-sync`
- 菜单「Telegram 同步」
- 页面 Tab/Card：
  1. 配置表单 + 测试连接 + 保存
  2. 同步历史 Table + 批次详情 Drawer + 重试失败
  3. 手动同步：输入 note_id 列表或「扫描全部未同步云存图片」按钮
- api.ts: `fetchTelegramConfig/updateTelegramConfig/testTelegram/getTelegramHistory/runTelegramSync/...`

### 6. 种子默认（STB 现网）

| 字段 | 默认 |
|------|------|
| botToken | STB 现网 token（仅服务端 seed，文档不落明文） |
| chatId | `-1003848996181` |
| proxy | `""` |
| timeout | `30` |
| enabled | `false`（安全默认，管理员打开） |
| auto_sync | `false` |

Env 覆盖：`TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` / `TELEGRAM_PROXY`。

## Correctness Properties

1. 未 `cloud_marked` 的资产永不发送（Requirement 3）。
2. 同一 asset 成功记录存在时默认 skip，`force=true` 才重发。
3. botToken 明文永不出现在 API 响应。
4. batch.total = success + failed + skipped。

## Error Handling

| 场景 | 处理 |
|------|------|
| 未启用 | run 返回 400 `telegram_disabled` |
| 401/403 | batch failed，error 写明 token/权限 |
| 429 | 按 retry_after 重试 ≤3 |
| 图片下载失败 | item failed，记录 URL 错误，可 retry-failed |
| 代理失败 | 按配置 fallbackDirect 决定直连重试或失败 |

## Test Strategy

- 单测：config seed/override、mask token、429 重试计数
- 集成：mock Telegram HTTP → run_sync 写 batch/items/asset 标记
- 冒烟：真实 bot `getMe`；选 1 张已云存图 sendPhoto

## Implementation Tasks (suggested)

1. models + migration（settings / batches / items / asset 列）
2. services/telegram_sync.py + security encrypt
3. api/settings.py + api/telegram_sync.py + cloud 挂点
4. 前端 api + 页 + 菜单路由
5. 种子默认 + 部署重启 + 冒烟

## References

- STB `server/src/models/Config.js` telegram 字段
- STB `server/src/utils/oss.js` `uploadToTelegram`
- XHS `backend/app/api/notes.py` cloud-mark / assets
- XHS `backend/app/core/security.py` encrypt_text
