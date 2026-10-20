# 接口文档

本仓库对外暴露两套 HTTP API，并通过内部 HTTP 契约互相调用。

| 系统 | 基础地址（生产） | 本地地址 | 文档 |
|------|------------------|----------|------|
| STB（图床） | `https://stb.wo58.cn` | `http://127.0.0.1:25519` | 本文「STB HTTP API」 |
| XHS（内容中台） | `https://xhs-down.wo58.cn` | `http://127.0.0.1:18000` | 本文「XHS HTTP API」 |
| r2-down | `https://r2-down.wo58.cn` | 由 `R2_DOWN_BASE` 配置 | `update/API.md` |

## 通用约定

**认证**

- STB：登录后签发 JWT，客户端以 `Authorization: Bearer <token>` 携带；`server/src/middleware/auth.js` 校验 `JWT_SECRET`。
- XHS：OAuth2 Password 流程（`tokenUrl=/api/auth/login`），`access_token` 以 `Authorization: Bearer <token>` 携带；`backend/app/core/deps.py:get_current_user` 解析当前用户。
- STB 调用 XHS 时优先使用服务账号 JWT（`XHS_SERVICE_TOKEN`），无该变量时用 `XHS_SERVICE_USER` / `XHS_SERVICE_PASS` 登录换取令牌（`server/src/services/xhsClient.js`）。
- 除登录、注册、站点配置、公开相册等少数端点外，接口均要求认证。

**请求与响应**

- 请求/响应均为 JSON（上传为 `multipart/form-data`），STB 的 JSON body 上限 4MB。
- XHS 列表接口统一返回 `{items, total, page, page_size}`；分页参数 `page` 从 1 开始，`page_size` 上限通常为 100。
- 错误：XHS 返回 FastAPI 标准 `{"detail": "..."}`；STB 返回 `{"error": "..."}`，鉴权失败为 401，权限不足为 403。
- 删除类操作在 XHS 中多为软删除（`deleted_at`），并提供回收站接口。

**跨域**

- STB 使用 `cors()` 全局放开；生产由 Nginx 同域反代，开发时 Vite 代理 `/api` 到后端。

---

## STB HTTP API

路由按挂载点分组（`server/src/app.js`）：

| 挂载点 | 路由文件 | 说明 |
|--------|----------|------|
| `/api/auth` | `routes/auth.js` | 登录注册、用户资料、相册关注、邀请码 |
| `/api` | `routes/images.js` | 图片上传/查询/修改、批量操作、导出、统计 |
| `/oauth` | `routes/oauth.js` | GitHub / Google OAuth 回调 |
| `/api/admin` | `routes/admin.js`、`config.js`、`logs.js`、`storageGroups.js` | 管理后台：用户、配置、日志、存储组 |
| `/api/public` | `routes/public.js` | 无需登录的公开主页/相册访问 |
| `/api/parse` | `routes/parse.js` | 链接解析、云导入、小红书导入接收 |

### 认证与用户（`/api/auth`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/config` | 站点配置（上传限制、注册模式、AI 开关等），STB 前端启动即调用 |
| POST | `/login` | `{username, password}` → `{token, user}` |
| POST | `/register` | 注册（受 `registration.mode` 控制） |
| POST | `/register/send-code` | 注册邮箱验证码 |
| POST | `/verify-code` | 校验验证码 |
| POST | `/reset-password` | 重置密码 |
| POST | `/change-password` | 修改密码（需登录） |
| POST | `/upload-avatar` | 上传头像 |
| GET | `/info` / POST `/my` | 当前用户信息 |
| POST | `/users/search`、`/users`、`/users/create`、`/users/:userId` | 用户检索与管理 |
| GET/POST | `/follow/albums`、`/follow/feed` | 相册关注与动态 |
| POST | `/albums/:albumId/access-request`、`/albums/:albumId/unlock` | 私密相册申请与解锁 |
| POST | `/albums/:albumId/view` | 相册访问计数 |
| POST | `/albums/:albumId/notes`、`/albums/:id/notes/merge` | 相册备注 |
| POST | `/albums/:id/whitelist`、DELETE `/albums/:id/whitelist/:userId` | 相册白名单 |
| GET/POST | `/invite-codes`、`/invite-codes/generate`、`/invite-codes/export` | 邀请码 |

### 图片与上传（`/api`，`routes/images.js`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/upload` | 单图上传，`multipart` 字段 `image`；校验 IP 白名单与日限额 |
| POST | `/tourist/upload` | 游客上传（按配置开启） |
| POST | `/upload/zip`、`/tourist/upload/zip` | ZIP 批量上传 |
| GET | `/upload/zip/:token` | 查询 ZIP 导入进度 |
| POST | `/images` | 以 URL/远端方式创建图片记录 |
| GET | `/images` | 图片列表（筛选、分页） |
| GET/PATCH/DELETE | `/images/:id` | 详情、修改备注/标签/相册、删除 |
| PATCH | `/images/:id/public`、`/images/public/batch` | 公开/私有切换 |
| POST | `/images/batch`、`/images/delete/batch` | 批量操作 |
| POST | `/images/export-links`、`/images/export-zip` | 导出外链 / 打包下载 |
| POST | `/images/facets` | 标签/来源聚合 |
| POST | `/images/backfill-phash`、`/images/backfill-captured-at` | 感知哈希/拍摄时间回填 |
| POST | `/images/:id/push-notion`、`/images/push-notion-batch` | 推送 Notion |
| POST | `/upload-watermark` | 上传水印图 |
| POST | `/stats` | 统计面板数据 |

### 相册（`/api/albums` 相关）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/albums/:id` | 相册详情 |
| POST | `/albums`、`/albums/new`、`/albums/my` | 创建/我的相册 |
| PATCH/PUT/DELETE | `/albums/:id` | 修改/删除 |
| POST | `/albums/:id/follow` | 关注相册 |
| GET/POST | `/albums/:id/tourist-uploads`、`.../approve`、`.../reject` | 游客上传审核 |
| GET | `/albums/:id/access-requests`、PATCH `/access-requests/:id` | 访问申请处理 |
| GET | `/albums/:id` 等 | 白名单成员列表见 `whitelist-members` |

### 管理后台（`/api/admin`）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET/POST/PUT/DELETE | `/users`、`/users/:id` | 用户管理 |
| GET/PUT | `/config`、PATCH `/config/default-source` | 站点配置 |
| POST | `/storage/test`、`/smtp/test`、`/proxy/test`、`/model-configs/test` | 连接测试 |
| GET/PUT | `/storage-groups` | 存储组与存储源绑定 |
| GET/POST/PUT/DELETE | `/link-entries`、`/link-schedules` | 外链与定时任务 |
| POST | `/link-schedules/:id/run` | 立即执行链路任务 |
| GET/POST/PUT/DELETE | `/model-configs`、`/agents`、`/agents/:id/chat` | AI 模型与智能体 |
| GET/POST/DELETE | `/logs`、`/logs/stats` | 操作/上传日志 |
| GET/POST | `/notifications`、`/notifications/read-all` | 通知 |
| GET/PUT | `/notion-config`、`/google-photos-config`、`/proxy-config` | 第三方集成配置 |
| GET/POST | `/import-batch`、`/import-batch/:id`、`/import-batch/:id/cancel` | 批量导入 |
| GET/POST | `/cloud-import`、`/cloud-import/tick`、`/cloud-import/:taskId/...` | 云存导入任务 |

### 公开访问（`/api/public`）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/users/:userId` | 公开用户主页 |
| GET | `/users/:userId/albums` | 公开相册列表 |
| GET | `/albums/:albumId` | 公开相册详情 |
| POST | `/albums/:albumId/unlock` | 密码相册解锁 |
| POST | `/albums/:albumId/view` | 访问计数 |

### 链接解析与小红书导入（`/api/parse`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/collect-links` | 批量解析分享链接 |
| POST | `/web-import`、`/check-imported` | 网页/URL 导入 |
| POST | `/store`、`/store-urls` | 存储远端 URL |
| POST | `/cloud-import`、`/cloud-import/tick` | 云导入任务 |
| GET | `/xhs-import/albums`、`/xhs-import/config`、`/xhs-import/receive-records` | 小红书导入配置与记录 |
| POST | `/xhs-import/receive` | 接收 XHS 推送的笔记与素材（核心回调） |
| POST | `/xhs-import/push` | 由 STB 主动向 XHS 推送 |
| POST | `/xhs-import/resolve`、`/xhs-import/commit` | 链接解析与入库 |

---

## XHS HTTP API

所有路由统一挂载在 `/api`（`backend/app/main.py`），下表为业务前缀。

| 前缀 | 模块 | 说明 |
|------|------|------|
| `/auth` | `api/auth.py` | 登录、刷新令牌、当前用户 |
| `/accounts` | `api/accounts.py` | 平台账号 CRUD、Cookie 健康 |
| `/xhs/login-sessions` | `api/login_sessions.py` | 小红书扫码/密码登录会话 |
| `/notes` | `api/notes.py` | 内容库、素材、下载任务、批量保存/打标、导出 |
| `/trash` | `api/trash.py` | 回收站（软删恢复/彻底删除） |
| `/hub` | `api/hub.py` | 素材库/内容库聚合视图 |
| `/files` | `api/files.py` | 媒体文件访问与代理 |
| `/drafts` | `api/drafts.py` | 草稿 |
| `/publish` | `api/publish.py` | 发布记录与执行 |
| `/tasks` | `api/tasks.py` | 通用任务 |
| `/auto-tasks` | `api/auto_tasks.py` | 自动任务（定时采集/发布） |
| `/keyword-groups` | `api/keyword_groups.py` | 关键词分组 |
| `/keyword-collect` | `api/keyword_collect.py` | 关键词采集配置与轮询 |
| `/tags` | `api/tags.py` | 标签 |
| `/notifications` | `api/notifications.py` | 站内通知 |
| `/model-configs` | `api/model_configs.py` | 大模型配置 |
| `/ai` | `api/ai.py` | 内容改写/生成 |
| `/blogger` | `api/blogger.py` | 博主追踪 |
| `/logs` | `api/api_logs.py` | 接口调用日志 |
| `/telegram-sync` | `api/telegram_sync.py` | Telegram 同步与设置 |
| `/settings` | `api/telegram_sync.py` | 系统设置 |
| `/platforms/weibo` | `api/platforms/weibo/*` | 微博采集与发布（6 个 POST 端点） |
| `/xhs/pc` | `api/platforms/xhs/pc.py` | 小红书 PC 接口代理（笔记详情等） |
| `/xhs/crawl` | `api/platforms/xhs/crawl.py` | 搜索、用户笔记、推送 STB、云批处理 |
| `/xhs/creator` | `api/platforms/xhs/creator.py` | 创作者中心数据 |
| `/xhs/analytics` | `api/platforms/xhs/analytics.py` | 数据统计 |
| `/xhs/monitoring` | `api/platforms/xhs/monitoring.py` | 监控采集 |
| `/douyin/accounts`、`/douyin/login`、`/douyin/crawl`、`/douyin/search`、`/douyin/analytics` | `api/platforms/douyin/*` | 抖音账号、登录、采集、搜索、统计 |

### 关键端点

**认证**

```
POST /api/auth/login
Content-Type: application/json
{"username": "...", "password": "..."}

200 {"access_token": "...", "refresh_token": "...", "token_type": "bearer", "user": {"id": 3, "username": "..."}}
```

**内容库**

```
GET /api/notes?page=1&page_size=20&platform=xhs&keyword=...
Authorization: Bearer <token>

200 {"items": [...], "total": 1214, "page": 1, "page_size": 20}
```

`/api/notes` 必须使用无尾斜杠形式，`/api/notes/` 会返回 404。

**素材库**

```
GET /api/hub/assets?platform=xhs&asset_type=image&cloud_marked=true&page=1&page_size=24

200 {"items": [{"id": 1, "note_id": 2, "platform": "xhs", "url": "https://stbfile.wo58.cn/...",
                "local_path": "", "cloud_marked": true, "telegram_synced": false,
                "stb_pushed": true, "created_at": 1}], "total": 5155, "page": 1, "page_size": 24}
```

`page_size` 上限 100，超过返回 422。`url` 由 `_asset_display_url` 生成：已云存的素材直接返回 R2/图床直链，否则返回经签名代理的地址。

**素材云存**

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/notes/assets/cloud-mark` | 提交素材到云存（内部按直传/URL 通道分流） |
| POST | `/api/notes/assets/{asset_id}/refresh-url` | 刷新源地址（平台链接过期时） |
| POST | `/api/notes/assets/{asset_id}/resolve-source` | 解析素材真实源 |
| POST | `/api/notes/assets/refresh-by-url` | 按 URL 批量刷新 |
| POST | `/api/notes/assets/ingest` | 外部素材入库 |
| POST | `/api/notes/assets/browser-transfer` | 浏览器抓取后转存 |
| POST | `/api/notes/{note_id}/resubmit-cloud` | 重提整篇笔记的素材 |

**推送图床与 Telegram**

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/xhs/crawl/stb-albums` | 列出 STB 相册（依赖 `STB_BASE_URL`，未启动时 503/502） |
| POST | `/api/xhs/crawl/push` | 推送单篇笔记素材到 STB 相册 |
| POST | `/api/xhs/crawl/push-notes` | 批量推送 |
| POST | `/api/notes/assets/browser-transfer` | 浏览器转存 |
| 多端点 | `/api/telegram-sync/*` | Telegram 会话、同步、设置 |

**任务与调度**

| 方法 | 路径 | 说明 |
|------|------|------|
| GET/POST | `/api/tasks` | 任务列表与创建 |
| GET/POST/PATCH/DELETE | `/api/auto-tasks` | 自动任务 |
| GET/PATCH | `/api/keyword-collect` | 关键词采集配置 |
| GET/POST | `/api/keyword-groups` | 关键词分组 |
| GET | `/api/notes/download-jobs`、POST `/download-jobs/{job_id}/retry` | 下载任务 |
| GET | `/api/notes/push-records` | 推送记录 |

---

## 跨系统契约

### STB → XHS（`server/src/services/xhsClient.js`）

| 用途 | 调用 |
|------|------|
| 获取令牌 | `POST /api/auth/login` |
| 笔记详情 | `POST /api/xhs/pc/notes/detail` |
| 用户笔记分页 | `POST /api/xhs/crawl/user-notes-page` |
| 账号列表 | `GET /api/accounts` |
| 推送素材到图床 | `POST /api/xhs/crawl/push` |

配置项：`XHS_API_BASE`（必填）、`XHS_SERVICE_TOKEN` 或 `XHS_SERVICE_USER`/`XHS_SERVICE_PASS`。

### XHS → STB

| 用途 | 调用 |
|------|------|
| 列出相册 | `GET {STB_BASE_URL}/api/parse/xhs-import/albums?secret=<STB_PUSH_SECRET>` |
| 推送笔记与素材 | `POST {STB_BASE_URL}/api/parse/xhs-import/receive`（`crawl.py:950`） |

配置项：`STB_BASE_URL`（例如 `http://127.0.0.1:25519`）、`STB_PUSH_SECRET`（推送签名，与 STB 侧一致）。

### XHS → r2-down / R2

| 用途 | 接口/模块 |
|------|-----------|
| URL 批量拉取入 R2 | `POST {R2_DOWN_BASE}/api/batch`（`r2down.py`） |
| 直传 R2 | `r2_direct.py`（S3 兼容 API，环境变量 `R2_*`） |
| 批次轮询回写 | `cloud_poller.py` |

`R2_DOWN_BASE` 默认 `https://r2-down.wo58.cn`，`R2_DOWN_SECRET` 作为签名密钥；R2 直连需 `R2_ACCOUNT_ID`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET`、`R2_PUBLIC_URL`。

### STB → parse-video

短视频分享链接解析由 `server/src/routes/parse.js` 调用 parse-video（容器内 `parse-video:8080`），解析结果落 `ImportTask` / `LinkSchedule`。

---

## 健康检查

| 系统 | 方式 |
|------|------|
| STB | `POST /api/auth/config` 返回 200 即服务可用；容器健康由 Docker 检查 |
| XHS | `GET /api/health` → `{"status":"ok","service":"sq-hub"}` |
| MySQL | `SELECT 1`（`database_init` 启动时自检） |
| MongoDB | 容器 `healthy`（`mongosh ping`） |
