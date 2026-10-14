# XHS 采集入库工作流改造

Feature Name: xhs-content-workflow
Updated: 2026-10-14

## Description

重构 XHS 内容进入路径：热词卡防入库、发现/名人堂/博主库/内容库四层流向、博主库独立表 + Playwright 无头抓取、下载队列可重试与全局 URL 去重、图片库多选与手动云存储、全量 API 操作日志（1 天/100MB）、发现页双 Tab 合并、过期图片后端统一刷新。

已确认决策：

| 议题 | 决策 |
|------|------|
| 名人堂 ↔ 博主库作者 | 共用作者表，双向同步 |
| 无头抓取配置 | 全局开关 + 并发/间隔 |
| 博主页采集详情 | 列表页直存，字段缺失才补拉详情 |
| 下载重试去重 | 全局按资源 URL 去重 |
| 图片库点击 | 进入视图即多选 |
| 过期图片 | 后端统一刷新 |
| 页面合并 | 单页双 Tab，后端调度不变 |
| 热词脏数据 | 自动清理 + 三层拦截 |
| 日志 | 复用 `api_logs`，全量 API |
| 博主库存储 | 独立表 `blogger_notes` |
| 无头技术栈 | Playwright chromium headless |
| 合并后旧菜单 | 隐藏「关键词采集」菜单，仅发现页双 Tab |
| 博主库→内容库写入 | 快照复制标题/正文/图片列表/raw |
| 无头进程模型 | 独立 worker（API 投递任务） |
| 浏览器转存 R2 | 参考 STB：优先浏览器拉流再传 R2；CORS 失败回退 Playwright worker；上传复用 r2-down |

## Architecture

```mermaid
flowchart TB
  subgraph FE["前端 单页双 Tab"]
    DISC["Tab1 笔记发现<br/>搜索/URL/保存"]
    KW["Tab2 关键词采集<br/>任务/启停/状态"]
    LIB["内容库 卡片/表格/图片库"]
    HALL["名人堂"]
    BLOG["博主库"]
    DLQ["下载队列"]
  end

  subgraph API["FastAPI"]
    NOTES["/notes/*"]
    CRAWL["/xhs/crawl/*"]
    KWCOL["keyword_collect API+调度"]
    BLOGAPI["/blogger/* 博主库"]
    RETRY["下载调度器 DownloadScheduler"]
    MW["ApiLog 中间件 全量落库"]
    REFRESH["图片 URL 刷新"]
  end

  subgraph DATA["数据"]
    NOTE[(notes 内容库)]
    BNOTE[(blogger_notes 博主库)]
    AUTHOR[(tracked_users 作者表 双向同步)]
    JOB[(download_jobs)]
    ASSET[(note_assets)]
    LOG[(api_logs 1d/100MB)]
  end

  DISC -->|保存笔记| NOTES --> NOTE
  DISC -->|加入名人堂| NOTES --> AUTHOR
  HALL -->|全量采集| BLOGAPI --> BNOTE
  HALL <-->|增删同步| AUTHOR
  BLOG -->|加入内容库| NOTES --> NOTE
  BLOG -->|无头/API 采集| PLAY["Playwright Service<br/>或 PC API Adapter"]
  KW --> KWCOL
  KWCOL -->|热词过滤后| NOTE
  DLQ --> RETRY --> JOB
  RETRY -->|URL 级去重| ASSET
  LIB -->|手动云存| NOTES
  MW --> LOG
  REFRESH --> ASSET
```

## Components and Interfaces

### 1. 热词卡三层拦截与清理

- **关键词采集** `keyword_collect_service._normalize_item`：`raw.model_type ∈ {hot_query, rec_query}` 直接 `continue`；与 `crawl._data_items` 共用同一谓词（新 helper `is_note_card(item)`，pc/crawl/kw 三处调用）。
- **批量保存** `notes.batch_save_notes`：逐条校验 `payload.notes[].raw.model_type`，非法条目收集进 `rejected[]` 返回，合法条目照常保存。
- **详情/归一化** `_normalize_search_item`：结果带 `card_type`；无 `note_card`/`note` 的条目返回空 `note_id`（上游自然丢弃）。
- **一次性清理** 启动迁移（alembic data migration 或部署脚本）：删除 `notes` 中 `json_extract(raw_json,'$.model_type') IN ('hot_query','rec_query')`；同步删关联 `note_assets`/`download_jobs`。
- **默认列表排除**：`get_notes` 默认排除历史标记 `raw_json.model_type` 非笔记的行（清理后双保险）。

### 2. 数据流向

| 动作 | 入口 | 落点 |
|------|------|------|
| 保存笔记 | 笔记发现「保存」 | `notes` + DownloadJob |
| 作者入堂 | 发现「加入名人堂」/ 保存时可选 | `tracked_users`（仅作者，不抓博文） |
| 名人堂全量采集 | 名人堂作者页 | `blogger_notes`（**不**写 `notes`） |
| 博主库 → 内容库 | 博主库多选「加入内容库」 | **快照复制**写入 `notes` + DownloadJob，按 `note_id` 去重 |
| 作者同步 | 任一侧增删作者 | `tracked_users` 单表，名人堂与博主库同一查询源 |

- 名人堂列表数据源改为：`tracked_users`（作者）+ 各自 `note_count`（内容库笔记数 / 博主库笔记数分列）。
- 现有 `collect_author_notes`（`notes.py:589`）改为写 `blogger_notes`，保留 URL/xsec 提取逻辑；列表页直存（决策 3），仅当 `image_list`/`type`/`time` 缺失时补 `get_note_info`。

### 3. 博主库

**新表 `blogger_notes`**（独立于 `notes`）：

```
id, user_id, platform_account_id, platform
blogger_note_id          # 小红书 note id
author_id, author_name
title, content, cover_url
image_urls JSON, video_url, note_url
in_content_library bool  # 冗余：内容库是否已有（以 notes 查为准可刷新）
raw_json JSON
created_at, updated_at
UNIQUE(user_id, blogger_note_id)
```

**API 前缀 `/api/blogger/*`**：

- `GET /notes` 分页/按作者
- `POST /notes/add-to-library` `{ids[]}` → **快照复制**写入 `notes`（按 `note_id` 去重）+ 下载任务
- `POST /authors/{id}/collect` 全量采集（后台任务）
- `DELETE /notes/{id}`

**无头通道**（全局配置，存 `config/default.yaml` 或 settings 表）：

```
crawl.channel: "api" | "headless"
crawl.headless.concurrency: 1..4
crawl.headless.interval_ms: 1000..10000
crawl.headless.timeout_s: 30
```

- **进程模型：独立 worker**。FastAPI 只写任务队列表 `blogger_collect_jobs`（状态 `queued/running/done/failed`）并返回；`xhs-headless-worker`（独立进程，systemd/compose 服务）轮询队列，用 `playwright.async_api` chromium headless 访问 `user_url`，抽取与 `get_user_notes_page` 等价的 notes 结构，回写结果或 error。
- worker 与 API 通过 DB 解耦（SQLite WAL）；worker 内 `concurrency` 个并发 + `interval_ms` 抖动；单任务 `timeout_s` 超时记 failed，可重试，不中断批。
- 归一化与「列表页直存、缺字段才补详情」抽 `blogger_ingest.py`，API 与 worker 共用。
- 部署：新增 `xhs-headless-worker` 服务；`playwright install chromium` 仅进 worker 环境。

### 4. 下载队列重试

现状问题（`notes.py:397`）：`pending/running` 返回 400；无全局调度器，仅 `BackgroundTasks` 串行消费 → 第二个重试要等第一个跑完；前端仅失败态显示重试按钮。

设计：

1. **`DownloadScheduler`**（apscheduler 或 asyncio 循环，随 app 启动）：每 N 秒捞 `pending` 任务，按全局并发执行；重启恢复 pending。
2. **重试语义**：
   - `failed/partial/interrupted` → 清空失败资产、`status=pending`、入调度（同现逻辑）。
   - `pending` → 幂等：返回 `ok`，不报 400。
   - `running` → 返回 `ok`（提示 already running），前端可连点。
3. **全局 URL 去重**：下载前查「同 URL 且状态 pending/running 的 asset/job」，命中则跳过 HTTP，等待其完成后复用 `local_path`；DB 层唯一约束不做（同 URL 可属多笔记），用内存 + DB 查询双检。
4. **并行受理**：多个 retry API 同时返回 200；调度器并行度 ≥2（可配）。
5. **前端**：`pending` 显示「重试/刷新队列」；任意状态可点，不互斥禁用；状态轮询保持。

### 5. 图片库多选与手动云存储

- `viewMode === "gallery"` 时默认 `galleryMultiSelect = true`；卡片/表格不受影响。
- 点击图片：切换选中；并按 `note_id` 分组——点击任一张时，该笔记全部图片设为与点击结果一致的选中态；再点（组内已是全选时）取消全组。
- 大图预览：多选模式下改由「预览」按钮或双击打开 Drawer（与发现页一致的媒体灯箱）。
- **手动云存储**：工具条「云存储所选」→ `POST /api/notes/cloud-mark` `{asset_ids[] | note_ids[]}`，复用 `_submit_cloud_assets` / r2-down 通道；仅 `cloud_marked_at IS NULL` 且已有下载候选的资产入批；按钮仅当选中含未云存素材时可用，完成后 toast 成功/失败计数。
- 鉴权与日志：写 api_logs（meta: asset_ids 数量）。

### 6. 操作日志（全量 API）

- **中间件** `ApiLogMiddleware`：所有 `/api/*` 请求（含失败）写 `api_logs`。
- 扩展字段（alembic）：`method`, `path`, `query`, `status_code`, `duration_ms`, `ip`, `user_agent`, `error_snippet`（截断）；保留现有 `user_id/endpoint/status/meta`。
- user_id 从请求上下文/`Authorization` 解析（登录失败为 null）。
- **清理任务**（同 app 内定时，每 5 分钟）：
  1. 删 `created_at < now() - 1 day`
  2. 若 `SUM(length)` 或磁盘估算 `> 100MB`，按 id 升序批量删至 ≤100MB
- 体积估算：`SELECT id FROM api_logs ORDER BY id` 累加 `length(COALESCE(meta,'')) + length(path) + ...` 或周期性 `VACUUM` 策略；实现取「按行估算和」，超阈值分批 DELETE（每批 1000）。
- **后台页**：`GET /api/admin/api-logs`（分页、method/path/user/status 筛选）+ 前端日志页（可复用 STB 日志页信息架构）。

### 7. 发现页合并

- 路由 `/platforms/xhs/discovery` 单页；`Segmented`/`Tabs`：「搜索发现」「关键词采集」。
- Tab2 复用现有 `keyword-collect-page` 内容迁入 `discovery-page`（或 lazy 组件），保留 `/platforms/xhs/keyword-collect` 路径 `Navigate` 到 discovery 并带 `?tab=collect`。
- 侧边菜单：保留「笔记发现」；**隐藏**原「关键词采集」菜单项，任务入口仅在 Tab 内。
- 后端 `keyword_collect` 调度与 API 不变。

### 8. 过期图片统一刷新

- **触发点**：`_asset_display_url` 或列表序列化时服务端主动探测不可行（成本高）→ 采用：
  1. 前端 `<img onError>` → `POST /api/notes/assets/{id}/refresh-url`（薄触发）；后端为唯一刷新实现（决策：后端统一刷新）。
  2. 后端：403/签名失效 → 用原始 `note.raw_json` 图链重签（xhs CDN 签名逻辑或重新 `get_note_info` 取 `image_list`）→ 更新 `NoteAsset.url` → 返回新 display URL。
  3. 可选批量：`POST /notes/assets/refresh-batch {ids[]}` 供图片库「刷新过期图」。
- 刷新失败：asset 标记 `refresh_failed_at`（新列），UI 徽标 + 可再试；不阻塞同笔记其它图。
- 与本地 `local_path` 关系：已有本地副本优先返回本地，跳过远程刷新。

### 9. 浏览器转存 R2（参考 STB 本地模式）

STB 参考：`AlbumWebImport` 本地模式「本地浏览器抓取并转存到本站存储」→ `uploadToR2`；云端模式走 r2-down。

XHS 映射：

```mermaid
sequenceDiagram
  participant U as 用户浏览器
  participant FE as 内容库/图片库
  participant API as FastAPI
  participant W as headless worker
  participant R as R2(r2-down)

  FE->>API: POST /notes/assets/browser-transfer {ids}
  API->>API: 建 AssetTransferJob(queued)
  alt 用户浏览器可直取且 CORS 允许
    U->>U: fetch(asset.url) blob
    U->>API: POST /notes/assets/ingest (multipart + asset_id)
    API->>R: 提交 r2-down
    R-->>API: 完成
  else 回退无头
    W->>W: Playwright/RequestContext 拉 URL
    W->>R: 提交 r2-down
    R-->>W: 完成
    W->>API: 更新 asset.cloud_marked_at
  end
  FE->>API: 轮询 transfer 状态
```

- **触发**：图片库多选「浏览器转存所选」；下载/云标记失败后的单条重试；`POST /api/notes/assets/browser-transfer`。
- **上传目标**：优先 `r2_down` 现有通道（与云端任务同一存储）；若后台配置了 STB 同型 `R2_*` 直传凭证，可加直传分支（本期默认 r2-down）。
- **用户浏览器通道**：`fetch` + `Authorization` 上传 multipart `POST /api/notes/assets/ingest`；`asset_id` 关联；成功即写 `local_path` + 提交云标记。CORS/403 则前端标记需回退。
- **无头通道**：worker 增加 `kind=asset_transfer` 任务：Playwright `request.get(url)` 或 page 访问取字节 → 写本地 media 目录 → r2-down → 更新 DB。复用既有 worker 进程与队列（新表列 `job_kind`）。
- **与云端下载队列关系**：浏览器转存**不**依赖 DownloadJob 的服务器直下；成功后 Asset 云状态与 r2-down 轮询路径一致（`cloud_marked_at`）。
- **去重**：同一 `asset_id` 仅一个 active transfer job；成功后幂等返回。

## Data Models

### 新增/变更

```mermaid
erDiagram
  users ||--o{ tracked_users : owns
  users ||--o{ notes : owns
  users ||--o{ blogger_notes : owns
  tracked_users ||--o{ notes : "author_id"
  tracked_users ||--o{ blogger_notes : "author_id"
  notes ||--o{ note_assets : has
  notes ||--o{ download_jobs : has
  blogger_notes ||..o{ notes : "add-to-library 复制"
  api_logs {
    int id
    string method
    string path
    int status_code
    int duration_ms
    json meta
    datetime created_at
  }
  blogger_notes {
    int id
    int user_id
    string blogger_note_id
    string author_id
    bool in_content_library
    json image_urls
  }
```

- `tracked_users`：保持，名人堂/博主库作者唯一源（双向同步 = 单表双视图）。
- `note_assets`：+ `refresh_failed_at` nullable。
- `api_logs`：见上扩展列。
- `blogger_collect_runs`（可选）：任务级统计，与 `keyword_collect_runs` 同型。

## Correctness Properties

1. 任意入库路径写入的 `Note.note_id` 必对应 `note_card` 存在的条目（热词卡恒不入库）。
2. 同一 `user_id + note_id` 在 `notes` 至多一行；同 URL 资产同时至多一个 active 下载执行者。
3. 博主库采集写入不产生 `notes` 行；「加入内容库」以快照复制产生独立 `notes` 行（标题/正文/图片列表/raw 拷贝），此后两侧编辑互不影响；`blogger_notes.in_content_library` 最终为 true。
4. `tracked_users` 增删对名人堂与博主库立即可见（同一查询，无需对账任务）。
5. `api_logs` 满足：`age ≤ 1 day` 或已被清理；估算体积 ≤ 100MB（清理任务收敛后）。
6. 图片库多选点击不打开大图；关闭多选后点击打开大图（回归）。

## Error Handling

| 场景 | 处理 |
|------|------|
| 无头浏览器超时/崩溃 | 记 run.error，任务 failed，可重试；进程级隔离，避免拖垮 API |
| 批量保存混合合法/热词 | 合法保存 + `rejected` 列表，HTTP 200 |
| 重试时 job 已 running | 幂等成功 |
| URL 去重等待超时 | 降级直下，失败进 failed 可再试 |
| 图片重签失败 | asset 标记 `refresh_failed_at`，返回 502 详情给前端 toast |
| 日志写失败 | 吞掉并 counter，不影响业务请求 |
| 清理与写入竞争 | DELETE 按 `created_at`/`id` 条件，短事务 |

## Test Strategy

- **单元**：`is_note_card`；批量保存混合 payload；`blogger_notes`→`notes` 去重；重试幂等状态机；URL 去重表；日志 1 天与 100M 两阈值 SQL；多选分组选中逻辑（前端组件测试或手测清单）。
- **接口**：发现保存/入堂/名人堂采集落点断言（只进 blogger_notes）；加入内容库后 notes 出现；并发 retry 多个 200。
- **E2E 冒烟**：双 Tab 切换与旧路由跳转；图片库点击选中/取消/组联动；云存按钮状态；日志页筛选。
- **清理**：预置热词卡 fixture，跑迁移后行数为 0。
- 回归：搜索/爬虫既有 hot_query 过滤行为不变。

## Implementation Order

1. `is_note_card` + 关键词采集拦截 + batch-save 拒绝 + 历史清理（先止血）
2. `blogger_notes` 表 + 名人堂采集改道 + 加入内容库 API/UI
3. 发现页双 Tab 合并与旧路由
4. DownloadScheduler + 重试语义 + 全局 URL 去重 + 队列 UI
5. 图片库多选 + 手动云存
6. ApiLog 中间件 + 清理任务 + 后台日志页
7. Playwright 独立 worker + 全局配置
8. 过期图 refresh API + 前端 onError 接入

## References

- [^1]: `/opt/xhs/backend/app/services/keyword_collect_service.py` — 热词卡漏斗入口
- [^2]: `/opt/xhs/backend/app/api/platforms/xhs/pc.py:330` — 现有 hot_query 过滤
- [^3]: `/opt/xhs/backend/app/api/notes.py:589` — collect_author_notes（待改道）
- [^4]: `/opt/xhs/backend/app/api/notes.py:381` — retry_download_job（待改语义）
- [^5]: `/opt/xhs/backend/app/models/api_log.py` — 日志表基线
- [^6]: `/opt/xhs/backend/app/models/job.py:80` — tracked_users 作者单表
- [^7]: `/workspace/server/src/services/browser.js` — STB Playwright 无头参考
- [^8]: `/opt/xhs/frontend/src/pages/platforms/xhs/discovery-page.tsx` — 合并与多选落点
