# AI Agent & Browser Intake Design

Feature Name: ai-agent-browser-intake
Updated: 2026-10-08

## Description

为图床管理端新增四项能力：Notion 画廊视图、AI 智能体管理（模型 + CRUD + 后台页）、浏览器抓图（Playwright 无头浏览器）、链接批量导入。全部走管理员鉴权，与现有 Notion 推送、parse 解析链路复用。

## Architecture

```mermaid
graph TD
    subgraph 前端
        AdminImages["admin/Images.vue<br/>新增 Notion 画廊 Tab"]
        GalleryChat["NotionGalleryChat.vue<br/>AI 浏览对话面板"]
        AdminAgents["admin/Agents.vue<br/>Agent 管理页"]
        ImportModal["ImportBatchModal.vue<br/>批量导入弹窗"]
    end

    subgraph 路由层
        AdminRouter["routes/admin.js<br/>Agent CRUD + import-batch"]
        ParseRouter["routes/parse.js<br/>新增 /browser + /batch"]
        ConfigRouter["routes/config.js<br/>新增 notion.gallery"]
    end

    subgraph 服务层
        AgentModel["models/Agent.js"]
        ImportTask["models/ImportTask.js"]
        NotionSvc["services/notion.js<br/>新增 listImages"]
        BrowserSvc["services/browser.js<br/>Playwright 封装"]
        ParseSvc["services/parse.js<br/>复用 parseShareUrl + store"]
    end

    subgraph 外部
        NotionAPI["Notion API"]
        PW["Playwright<br/>chromium"]
        TargetURL["目标网页"]
    end

    AdminImages --> AdminRouter
    GalleryChat --> AdminRouter
    AdminAgents --> AdminRouter
    ImportModal --> AdminRouter
    AdminRouter --> AgentModel
    AdminRouter --> ImportTask
    AdminRouter --> ParseRouter
    ParseRouter --> BrowserSvc
    ParseRouter --> ParseSvc
    BrowserSvc --> PW
    PW --> TargetURL
    ParseSvc --> NotionSvc
    NotionSvc --> NotionAPI
    AgentModel -->|"加密 API Key"| MongoDB
    ImportTask --> MongoDB
```

## Components and Interfaces

### 1. Notion 画廊视图 + AI 浏览对话

- **画廊接口**: `GET /api/admin/notion/gallery?page&limit&search`，复用现有 Notion 凭据（Config 中 `notion.token` / `notion.databaseId`）
- **画廊服务**: `services/notion.js` 新增 `listImages(page, limit)`，调用 Notion `databases/{id}/query` 分页查询，返回图片属性（名称、链接、标签、封面）
- **画廊前端**: `admin/Images.vue` 的 Tab 切换新增「Notion 画廊」，网格展示 + 筛选 + 分页
- **AI 对话面板**（画廊页内右侧/底部浮动面板）:
  - 组件: `NotionGalleryChat.vue`，含消息列表 + 输入框 + Agent 思考步骤展示
  - 入口: `POST /api/admin/agents/:id/chat`，入参 `{ agentId, message, context: { page: 'notion_gallery' } }`
  - Agent 根据 context 知道当前在 Notion 画廊页，可调用 `notion_query` / `notion_update` / `browser_navigate` 等技能
  - 流式响应: SSE 返回 `data: { type: 'thinking', content }` / `data: { type: 'tool_call', tool, args }` / `data: { type: 'result', content }`
- **错误**: 凭据缺失 → 引导配置；API 失败 → 展示错误码与原因；Agent 超时 → 提示重试

### 2. AI 智能体

- **模型** `models/Agent.js`:
  - `name` (String, required, unique, trim)
  - `skills` ([String], required) — 技能标识符枚举：
  - 内容能力：`image_audit`, `tag_generate`, `desc_translate`, `ocr`, `nsfw_check`
  - 浏览器：`browser_navigate`, `browser_screenshot`, `browser_extract`
  - Notion：`notion_query`, `notion_update`
  - `apiConfig` (Object): `{ endpoint, apiKey, model, temperature, maxTokens }`，`apiKey` 存储前 AES-256 加密
  - `enabled` (Boolean, default true)
  - `deletedAt` (Date, default null) — 软删除
  - `createdAt`, `updatedAt`
- **接口** `routes/admin.js`:
  - `GET /api/admin/agents?page&limit&search`
  - `GET /api/admin/agents/:id`
  - `POST /api/admin/agents` — 校验 name 唯一、skills 非空、apiConfig 完整
  - `PUT /api/admin/agents/:id`
  - `DELETE /api/admin/agents/:id` — 软删除（deletedAt = now）
- **后台页** `view/src/views/admin/Agents.vue`: 列表（表格）+ 新建/编辑弹窗（表单）+ 删除二次确认
- **鉴权**: `auth + checkRole(['admin'])`

### 3. 浏览器抓图

- **依赖**: 服务端安装 `playwright` + `playwright-chromium`，启动时 `npx playwright install chromium`
- **接口** `POST /api/parse/browser`:
  - 入参: `{ url, screenshot?, extractImages? }`
  - 出参: `{ screenshot (base64 dataURL), images [{src, alt, width, height}], title }`
  - 鉴权: `auth + checkRole(['admin'])`
- **服务** `services/browser.js`:
  - 单例 Chromium 浏览器（launch 复用）
  - `fetchPage(url)` → 新 page → `goto(url, { waitUntil: 'networkidle', timeout: 30000 })` → 截图 + `evaluate` 提取 `img[src]` 列表
  - 失败: timeout → 408, blocked → 403, DNS 失败 → 400
- **超时**: 30s，通过 `Promise.race` + browser context timeout 控制

### 3.5. AI 浏览对话（Notion 画廊内）

- **定位**: 在 Notion 画廊视图中，以聊天面板形式让管理员用自然语言与 AI Agent 交互，Agent 可调用浏览器/Notion 技能完成操作
- **接口**: `POST /api/admin/agents/:id/chat`（SSE 流式）
- **Agent 技能路由**:
  - `notion_query` → 调用 `services/notion.js` 的 `listImages` / `getPage`
  - `notion_update` → 调用 Notion API 更新页面属性
  - `browser_navigate` → 调用 `services/browser.js` 的 `fetchPage`
  - `browser_screenshot` → 截图返回 dataURL
  - `browser_extract` → 提取图片列表
  - 内容技能（`image_audit`, `tag_generate` 等）→ 调用 Agent 的 apiConfig 调用 LLM
- **前端**: `NotionGalleryChat.vue` 挂载在画廊页，消息气泡 + 思考步骤时间线 + 输入框，支持图片结果直接展示在聊天中

### 4. 链接批量导入

- **模型** `models/ImportTask.js`:
  - `name` (String) — 任务名
  - `links` ([String], required) — URL 列表
  - `status` (enum: pending, running, completed, failed)
  - `progress` (Object): `{ total, processed, succeeded, failed }`
  - `results` ([Object]): `{ link, status, imageId, error }`
  - `deletedAt` (Date)
- **接口** `routes/admin.js`:
  - `POST /api/admin/import-batch` — 创建任务，返回 taskId
  - `GET /api/admin/import-batch/:id` — 查询进度与结果
  - `POST /api/admin/import-batch/:id/cancel` — 取消运行中任务
- **执行**: 创建后异步启动，逐条调用 `parseShareUrl` → `storeParsedMedia`（复用 parse/store 逻辑），更新 progress
- **去重**: 导入前查询 Image 集合按 url 去重，已存在的跳过
- **前端** `ImportBatchModal.vue`: 输入链接（每行一个）+ 任务名 + 提交 + 进度条 + 结果列表

## Data Models

### Agent (models/Agent.js)
| 字段 | 类型 | 约束 |
|------|------|------|
| name | String | required, unique, trim |
| skills | [String] | required, enum |
| apiConfig.endpoint | String | required |
| apiConfig.apiKey | String | required, 存储前 AES-256 加密 |
| apiConfig.model | String | default 'gpt-4o' |
| apiConfig.temperature | Number | default 0.7, min 0, max 2 |
| apiConfig.maxTokens | Number | default 1024 |
| enabled | Boolean | default true |
| deletedAt | Date | default null |

### ImportTask (models/ImportTask.js)
| 字段 | 类型 | 约束 |
|------|------|------|
| name | String | default '导入任务' |
| links | [String] | required, max 200 |
| status | String | enum: pending/running/completed/failed |
| progress.total | Number | |
| progress.processed | Number | |
| progress.succeeded | Number | |
| progress.failed | Number | |
| results | [{ link, status, imageId, error }] | |
| deletedAt | Date | default null |

## Correctness Properties

- **Agent 加密**: apiConfig.apiKey 写入前必须 AES 加密，读取后解密；日志与错误响应中不得输出 Key 明文
- **Agent 软删除**: DELETE 仅置 deletedAt，不物理删除；30 天后定时任务清理
- **浏览器超时**: 单次 page.goto 不超过 30000ms，整体接口不超过 35000ms
- **导入去重**: 逐条比对 Image.url，已存在跳过不报错
- **导入不阻塞**: 任务创建后异步执行，接口立即返回 taskId
- **鉴权**: 所有 admin 接口必须 `auth + checkRole(['admin'])`

## Error Handling

| 场景 | HTTP 状态 | 响应 |
|------|----------|------|
| Agent name 重复 | 409 | `{ error: '名称已存在' }` |
| Agent 不存在 | 404 | `{ error: '智能体不存在' }` |
| 浏览器 URL 超时 | 408 | `{ error: '页面加载超时' }` |
| 浏览器 URL 被拦截 | 403 | `{ error: '无法访问该页面' }` |
| 浏览器 URL 域名不可达 | 400 | `{ error: '域名无法解析' }` |
| Notion 凭据缺失 | 401 | `{ error: '未配置 Notion 凭据' }` |
| 导入链接为空 | 400 | `{ error: '请至少输入一个链接' }` |
| 导入链接超 200 | 400 | `{ error: '单次最多 200 个链接' }` |

## Test Strategy

1. **单元测试**: Agent 模型 CRUD（含加密/解密、软删除）、ImportTask 状态机、browser 服务 mock
2. **集成测试**: 
   - `POST /api/admin/agents` 创建 → `GET` 查询 → `PUT` 更新 → `DELETE` 软删除 → `GET` 仍存在但 deletedAt 非空
   - `POST /api/parse/browser` mock Playwright 返回截图与图片列表
   - `POST /api/admin/import-batch` 创建 → 进度查询 → 完成
3. **E2E**: 管理页 Agent 列表/新建/编辑/删除流程；画廊视图加载；导入弹窗提交与进度查看

## References

- [notion-image-sync spec](../notion-image-sync/requirements.md) - 现有 Notion 推送需求
- [parse.js](../../server/src/routes/parse.js#L335) - 现有链接解析路由
- [admin.js](../../server/src/routes/admin.js) - 现有 admin 路由模式（auth + checkRole(['admin'])）
- [checkRole.js](../../server/src/middleware/checkRole.js) - 鉴权中间件
- [NotionSync.js](../../server/src/models/NotionSync.js) - 现有 Notion 同步模型