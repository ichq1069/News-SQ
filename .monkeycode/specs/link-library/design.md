# 链接库（列表页批量收集链接 + 逐条导入）

Feature Name: link-library
Updated: 2026-10-09

## Description

管理员在管理端新建"链接库"页：提交列表页 URL 与页码范围后创建收集任务，后台用 Playwright 逐页抓取条目链接（去重）入库；库内条目按状态筛选浏览，点击"导入"选择目标相册后复用 `AlbumWebImport`（预填 `initialUrl`）逐条导入图片，任务完成回写"已导入"。同批放开导入链路三处数量限制（web-import 100、store-urls 30、单页抓图 slice 100→1000）。

## Architecture

```mermaid
sequenceDiagram
    participant U as 管理员
    participant V as Links.vue
    participant P as parse.js
    participant B as browser.js(fetchPage)
    participant L as LinkEntry
    participant T as ImportTask(type=collect)
    participant W as runWebImportTask

    U->>V: 提交 URL + 页码范围
    V->>P: POST /api/parse/collect-links
    P->>T: 创建任务(pending) 并异步 runCollectTask
    loop 每页 pageFrom..pageTo
        P->>B: fetchPage(pageUrl, extractLinks)
        B-->>P: links[{url,title}]
        P->>L: upsert 去重入库 + 写进度
    end
    P-->>T: 终态 completed/failed/cancelled
    U->>V: 点击条目"导入"→ 选相册
    V->>W: 打开 AlbumWebImport(initialUrl=条目URL)
    W->>P: web-import 任务逐张转存
    P->>L: 按 meta.sourceUrl 回写 status=imported
```

## Components and Interfaces

### 后端

| 组件 | 位置 | 职责 |
|---|---|---|
| `LinkEntry` 模型 | `server/src/models/LinkEntry.js` 新建 | 链接库持久化 |
| `ImportTask.type` | `server/src/models/ImportTask.js` | enum 增加 `'collect'`；`links` 改为默认 `[]`（collect 任务无 links，改由路由层校验 link/web 类型非空） |
| `fetchPage` 扩展 | `server/src/services/browser.js:35` | 新增 `extractLinks` 选项，evaluate 返回 `links:[{url,title}]` |
| 收集接口 | `server/src/routes/parse.js` | `POST /collect-links` + `runCollectTask` |
| 链接库接口 | `server/src/routes/admin.js` | `GET/DELETE /link-entries` |
| 导入回写 | `parse.js` `runWebImportTask` | 终态 `succeeded>=1` 时按 `meta.sourceUrl` 更新 LinkEntry |
| 限制放开 | `parse.js:752,840` `browser.js:147` | 移除 30/100；slice 改 1000 |

**API 约定**

```
POST /api/parse/collect-links        (admin)
  body: { url, pageFrom, pageTo, pageUrlPattern?, selector? }
  resp: { taskId }

GET /api/admin/link-entries          (admin)
  params: { page=1, limit=20, status=unimported|imported, q }
  resp: { entries, total, page, limit }
  entries item: { _id, url, title, sourceListUrl, status, importedAt, createdAt }

DELETE /api/admin/link-entries/:id   (admin)  → { success }
POST  /api/admin/import-batch/:id/cancel  复用（collect 任务可取消）
```

**页码 URL 推导**：`pageUrlPattern` 含 `{page}` 占位则直接替换；否则第 1 页用原 URL，第 N 页为 `原URL + '/page/N/'`（WordPress 形态）。某页 404/访问失败 → 记入 `results` 错误并停止后续页（R1.3）。

**链接提取规则**（`fetchPage` evaluate，作用于选择器或主内容区）：
1. 作用域：`selector` 提供时取该选择器内所有 `<a>`；否则取 `article a, .post a, main a, #content a` 并集，为空则回退 `body a`
2. 过滤：仅同 `hostname`；排除 `/page/\d+`、`/category/`、`/tag/`、`/author/`、`/feed`、`wp-*`、`?*paged*`、纯锚点、根路径 `/`
3. 有效锚点需有非空文本（或含 `<img>` 且 alt 非空）；标题取文本裁剪 200 字符，空则取 img alt
4. 按 href 去重，`slice(0, 200)`（R2.6）

**收集任务执行**（`runCollectTask`，模式与 `runWebImportTask` 一致）：
- 逐页串行；每页结束后从库重读 `status`，cancelled 即停止并 save
- `progress.total=总页数, processed=已完成页, succeeded=成功页, failed=失败页`
- `results[]`：`{link: 页URL, status: success|failed, error}`，`meta={mode:'collect', listUrl, pageFrom, pageTo, selector, added}`
- 单任务页数上限 1000；终态：`failed>0 ? 'failed' : 'completed'`（取消 → `cancelled`）

### 前端

| 组件 | 位置 | 职责 |
|---|---|---|
| `Links.vue` | `view/src/views/admin/Links.vue` 新建 | 收集表单 + 条目列表（筛选/搜索/分页/删除）+ 导入弹窗 |
| 路由 | `view/src/router/index.js` | admin 子路由 `links` |
| 导航 | `view/src/App.vue:170` `adminMenus` | 增加 `{ name:'links', title:'链接库' }` |
| 导入弹窗 | `AlbumWebImport.vue` 复用 | 经 `Links.vue` 选相册后带 `albumId + initialUrl` 打开；无需改动组件 |
| 记住相册 | `Links.vue` | localStorage `linkImportAlbumId` 记上次相册，选择器默认回填 |

**Links.vue 布局**：顶部「收集链接」卡片（URL、起止页码、可选 CSS 选择器、提交按钮，提交后提示去日志页看进度）；下方条目表（标题、来源页、状态 Tag、导入时间、操作：导入/删除），工具栏含状态 Select + 搜索框；「导入」操作弹相册 Select 对话框 → 打开 `AlbumWebImport`。

## Data Models

```js
// server/src/models/LinkEntry.js
{
  url: { type: String, required: true, trim: true, unique: true },
  title: { type: String, default: '', maxlength: 300 },
  sourceListUrl: { type: String, default: '' },
  status: { type: String, enum: ['unimported', 'imported'], default: 'unimported' },
  importedAt: { type: Date, default: null },
  createdBy: { type: ObjectId, ref: 'User', default: null }
} // timestamps; indexes: url unique, status, createdAt desc
```

`ImportTask` 变更：`type` enum 增加 `'collect'`；`links` 去掉 `required` 与 1-200 校验（改为默认 `[]`，路由层对 `link`/`web` 类型仍强制 1..N 非空）。`meta.mode='collect'`。

## Correctness Properties

1. 链接库内 `url` 全局唯一（upsert 跳过已存在）
2. 收集任务任意时刻可取消，已入库条目保留，终态与 `progress.processed<=progress.total` 一致
3. 某页失败后不再访问后续页码；失败页在 `results` 中可查
4. `web-import` 终态 `succeeded>=1` 且 `meta.sourceUrl` 存在 → 对应 LinkEntry.status='imported'；图片后续删除不回退链接状态
5. 删除 LinkEntry 不影响已导入图片；重复导入由既有 URL/md5 去重拦截
6. 限制放开后逐张进度、取消、失败统计行为保持不变（`processed` 按实际张数）

## Error Handling

| 场景 | 处理 |
|---|---|
| 列表页 URL 不可达/超时 | `fetchPage` 既有 408/400/403 抛错 → 该页记 results 错误、任务停后续页 |
| 页码范围非法（pageFrom>pageTo 或 >1000） | 接口 400 中文提示 |
| 提取 0 条链接 | 页面照常记入 success，`added` 不变，前端提示该页无条目 |
| 页面含重复/跨域/分页链接 | evaluate 内过滤，库内 upsert 双保险 |
| collect 任务与 web 任务并发 | 共用单 Playwright 实例、各用独立 context，无共享状态 |
| 删除链接库条目被误点 | 前端 Modal.confirm 确认后调 DELETE |

## Test Strategy

扩展 `/tmp/mongo-test/test.mjs`（mongod 27099 + app 25519 + mock 25520）：

1. **收集任务**：mock_parse 增加列表页 fixture（page1 5 条目 + 分页/分类噪声链接、page2 4 条目含 1 重复、page3 404）→ 断言：任务创建、条目入库且 URL 唯一、重复跳过、噪声链接未入库、page3 失败后任务 failed 且 results 记录、`meta.added` 正确
2. **取消**：慢页 fixture 提交后立即 cancel → 终态 cancelled、`processed<total`、已入库保留
3. **web-import 放开**：提交 150 张（mock 10 色块不同 query 拼 150 URL）→ 400 不再出现、任务创建且 progress.total=150
4. **store-urls 放开**：提交 40 条 → 受理
5. **回写**：收集出的条目经 web-import 成功导入后 → `status='imported'`、`importedAt` 非空
6. **链接库接口**：分页/`status` 筛选/`q` 搜索/删除
7. **fetchPage extractLinks**：mock 列表页 → links 含条目标题、过滤分页与分类、去重、≤200；images 超 100 条时返回 >100（slice 1000 生效）
8. 回归：既有 80 用例保持绿

## References

[^1]: `/workspace/.monkeycode/specs/link-library/requirements.md` - 本功能需求文档
[^2]: `/workspace/server/src/services/browser.js#L35` - fetchPage 扩展点
[^3]: `/workspace/server/src/routes/parse.js#L713,L815` - check-imported / web-import
[^4]: `/workspace/server/src/routes/admin.js#L1508` - import-batch 任务接口（复用）
[^5]: `/workspace/view/src/components/AlbumWebImport.vue#L114` - initialUrl 预填复用点
[^6]: `/workspace/view/src/App.vue#L170` - adminMenus 导航注册
