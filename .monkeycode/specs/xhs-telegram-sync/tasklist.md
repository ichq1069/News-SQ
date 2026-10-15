# Task List — xhs-telegram-sync

## T1 数据模型与配置
- [x] `TelegramSetting` / `TelegramSyncBatch` / `TelegramSyncItem` 模型
- [x] `NoteAsset.telegram_synced_at` 列（ALTER data DB）
- [x] 种子配置：STB 现网 botToken/chatId，token Fernet 加密
- [x] `GET/PUT /api/settings/telegram`（token 掩码回显）
- [x] `POST /api/settings/telegram/test`（getMe/getChat）

## T2 同步服务
- [x] `TelegramSyncService`：同 chat 串行锁、429 重试≤3、sendPhoto
- [x] `POST /api/telegram-sync/run` + `run_sync_background` / `maybe_auto_sync`
- [x] `GET /history`、`GET /batches/{id}`、`POST /batches/{id}/retry-failed`
- [x] 云存成功自动同步挂 `cloud_poller`（`auto_sync` 开关）

## T3 入库即存储联动
- [x] `library_storage.enqueue_note_storage`（DownloadJob pending）
- [x] keyword_collect / blogger add-to-library / crawl save 均入队
- [x] `_run_note_jobs` 支持下载 + 云存提交（不在 open batch 的图）

## T4 前端页
- [x] `/platforms/xhs/telegram-sync` 配置表单 + 测试连接 + 手动同步 + 历史/详情/重试
- [x] api.ts：fetch/update/test/run/history/batch/retry
- [x] 菜单「Telegram 同步」+ 路由注册
- [x] tsc / vite build 通过，静态服务验证

## 部署记录 2026-10-14
- 冒烟：`POST /settings/telegram/test` → `{"ok":true,"bot":"Tkimg_bot","chat":"特控自动图床存储"}`
- 手动同步 asset 64 → batch #18 `success`，message_id=4216
- 云存轮询自动同步批次 `trigger=auto` 连续 success
- 前端构建 `index-BQc9AABf.js`，`xhs-all-in-one` 重启后 `/api/health` ok、首页 200
- 默认 enabled/auto_sync=false，需在页面手动开启后再全量同步
