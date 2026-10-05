# Notion 图片同步

Feature Name: notion-image-sync
Updated: 2026-10-05

## Description

管理员在 Notion 手动创建目标数据库（按管理端属性列指引），在管理端填入 Integration Token 与 Database ID 并通过连通性校验。校验通过后：新图片上传成功即在后台自动推送；管理端图片列表提供单条推送与按筛选结果批量推送；服务端以 Sync Record 保证同一图片更新既有 Notion 行，失败项可批量重试。

## Architecture

```mermaid
graph TD
    U[用户上传图片] --> A[images.js uploadImageToStorage]
    A -->|入库成功且非秒传| B["setImmediate Auto Push"]
    A -->|秒传命中| SKIP[跳过推送]
    B --> S["services/notion.js pushImage"]
    M[管理端 Images.vue] -->|单条/批量推送| API["POST /api/admin/images/push-*"]
    API --> S
    C[管理端 Config.vue Notion面板] -->|保存/测试| CFG["PUT/POST /api/admin/notion/config"]
    CFG --> N[Notion API]
    S --> N
    S --> R[(NotionSync 映射表)]
    B -->|失败| L["记录失败(NotionSync status=failed)"]
    L --> M2[管理端失败重试批量]
```

## Components and Interfaces

### 后端

- `server/src/models/NotionSync.js`（新增）
  - `{ image: ObjectId unique, pageId: String, status: 'synced'|'failed', lastError: String, pushedAt: Date }`
- `server/src/services/notion.js`（新增）
  - `buildProperties(image, siteUrl)`: 纯函数，图片记录 → Notion properties（字段见 Requirements 5；标题=文件名，链接=`siteUrl + image.url`，上传时间=date 带 `+08:00` 时区）
  - `pushImage(image, cfg)`: 有 Sync Record 且 page 存在则 `PATCH pages/{id}`，否则 `POST pages`；写回 pageId / 更新失败原因
  - `notionFetch(path, body, token)`: 统一 Authorization 与错误分类（401 凭据无效 / 404 数据库不存在 / 429 限流退避一次）
- `server/src/routes/admin.js`（扩展）
  - `GET /api/admin/notion/config`：返回 `{enabled, databaseId, tokenMasked, lastCheck...}`
  - `PUT /api/admin/notion/config`：保存 `{enabled, token, databaseId}`
  - `POST /api/admin/notion/test`：校验 token+databaseId（GET databases/{id}），写回校验状态
  - `POST /api/admin/images/:id/push-notion`：单条推送
  - `POST /api/admin/images/push-notion-batch`：`{...与列表相同的筛选参数, retryOnlyFailed?}`，按筛选条件聚合（上限 500），串行推送，返回 `{succeeded, failed, failures:[{id,name,error}]}`
- `server/src/routes/images.js`（扩展）
  - 上传入库成功后（非秒传）`setImmediate(() => pushImage(...))`；配置未启用/校验未通过直接跳过；推送结果不进入上传响应
- `server/src/models/Config.js`（扩展）：`notion: { enabled, token, databaseId, lastCheckAt, lastCheckOk, lastCheckError }`

### 前端

- `view/src/views/admin/Config.vue`（扩展）：Notion 面板——属性列指引清单（含类型列，一键复制）+ Token/Database ID 表单 + 测试连接 + 启用开关 + 校验状态展示
- `view/src/views/admin/Images.vue`（扩展）
  - 操作列：`推送 Notion` 按钮（成功后 toast；有映射时提示"已更新"）
  - 工具栏：`批量推送当前筛选` 按钮（loading 进度、结束后汇总成功/失败数，失败项展示于结果弹层）
  - `重试失败`：批量接口 `retryOnlyFailed=true`

## Data Models

| 模型 | 字段 | 说明 |
|------|------|------|
| Config.notion | enabled/token/databaseId/lastCheckAt/lastCheckOk/lastCheckError | token 仅服务端读取，GET 接口脱敏返回 |
| NotionSync | image(unique)/pageId/status/lastError/pushedAt | 图片到 Notion page 的幂等映射 |

Notion properties 列（与管理端指引一致）：

| 属性名 | Notion 类型 | 来源 |
|--------|------------|------|
| 文件名 | title | image.name |
| 链接 | url | siteUrl + image.url |
| 标签 | multi_select | image.tags（截断 100 项、单项 100 字符） |
| 相册 | select | image.album.name |
| 存储类型 | select | imageStoreType[type] |
| 大小(MB) | number | size / 1048576 保留 2 位 |
| 上传时间 | date | image.date 转 +08:00 |
| 上传者 | select | image.user.username |
| 备注 | rich_text | image.remarks |
| MD5 | rich_text | image.md5 |

## Correctness Properties

1. 同一图片最多一条 NotionSync（unique index），重复推送更新既有 page
2. Auto Push 失败不阻塞上传响应（fire-and-forget）
3. 秒传命中不再推送（避免重复写行）
4. 批量推送严格串行（规避 Notion 429），单条失败不影响后续
5. 未通过校验时禁用全部推送入口

## Error Handling

| 场景 | 处理 |
|------|------|
| 401/403 | 提示重新配置 Token，配置标记校验未通过，自动同步跳过 |
| 404 database | 提示检查 Database ID 与 Integration 是否已授权该库 |
| 429 | 单次 1s 退避重试，仍失败记为该条失败 |
| page 被手动删除（PATCH 404） | 清除 pageId 重新创建 |
| 批量中途整体失败 | 已完成数照常返回，失败项含原因 |

## Test Strategy

- 单测：`buildProperties` 各字段映射、空字段跳过、标签截断
- 集成（本地 mock Notion 服务）：保存配置/测试连接/单条推送/重复推送走 PATCH/批量汇总/失败重试
- 自动同步：上传接口返回后轮询 NotionSync 出现记录；秒传场景不新增
- 回归：未配置时上传行为与现网一致

## References

[^1]: 当前工作区 `.monkeycode/specs/notion-image-sync/requirements.md`
[^2]: 当前工作区 `server/src/routes/images.js`（uploadImageToStorage 入库点）
[^3]: 当前工作区 `server/src/routes/admin.js`（管理端路由与筛选参数复用）
