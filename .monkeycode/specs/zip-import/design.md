# 压缩包异步导入与感知指纹去重

Feature Name: zip-import
Updated: 2026-10-10

## Description

首页独立上传入口新增 zip 压缩包异步导入：提交即返回任务标识，服务端进程内 FIFO 队列分批解包，逐条复用 `uploadImageToStorage` 上传链入库，前端轮询进度与汇总。全站上传补感知指纹去重：入库前计算 dHash64，按后台可配置的汉明距离阈值与全库指纹比对，命中即复用既有图片；配套后台回填历史指纹与阈值配置界面。

## Architecture

```mermaid
flowchart TD
    A["首页上传区<br/>选择 zip"] --> B["POST /api/upload/zip<br/>（游客: /api/tourist/upload/zip）"]
    B --> C[" multer 落盘 uploads/tmp/zip-import/<token>.zip<br/>结构解析 + 条目数/容量校验 + 同用户互斥"]
    C --> D["ZipImportJob 建档 pending<br/>返回 { token, total }"]
    D --> E["进程内 FIFO 队列 zipImportQueue"]
    E --> F["逐条处理<br/>安全过滤 → 走 uploadImageToStorage"]
    F --> G{"MD5 命中?"}
    G -->|是| H["counts.md5Hits++ 复用既有图片"]
    G -->|否| I{"感知指纹<br/>距离≤阈值?"}
    I -->|是| J["counts.phashHits++ 复用既有图片"]
    I -->|否| K["正常入库 counts.imported++"]
    F -->|异常| L["counts.failed++<br/>errors 明细 cap 50"]
    M["GET /api/upload/zip/:token"] --> N["返回状态与进度计数"]
    F -.每批 10 条持久化进度.-> O[(ZipImportJob)]
    N -.读.-> O
    P["单图上传 /api/upload"] --> Q["uploadImageToStorage<br/>MD5 → phash 判重"]
    R["后台上传设置"] --> S["Config.upload<br/>dedupEnabled / phashThreshold"]
    S --> Q
    T["POST /api/admin/images/backfill-phash"] --> U["游标回填<br/>本地读文件 / 云端下载"]
    U --> O2[(Image.phash)]
    Q --> O2
```

## Components and Interfaces

### 后端

| 组件 | 位置 | 职责 |
|---|---|---|
| 导入提交接口 | `server/src/routes/images.js` 新增 `POST /upload/zip`（auth + checkIpWhitelist + multer `single('zip')`）与 `POST /tourist/upload/zip`（游客链路，校验站点游客上传开关） | 落盘压缩包、结构校验、建任务、入队，响应 `{ token, total, duplicateActive? }` |
| 进度查询接口 | `server/src/routes/images.js` 新增 `GET /upload/zip/:token` | 按 token 读任务；已登录且任务归属他人时 403；返回 `status/processed/total/counts/errors/failureReason` |
| 导入队列服务 | `server/src/services/zipImportQueue.js` 新增 | 模块内 FIFO（仿 `linkScheduler.js` 进程内模式）；并发 1；每批 10 条 `save()` 进度；启动时 `pending` 重入队、`processing` 标记中断失败 |
| 解包处理 | `zipImportQueue.js` 内 | adm-zip 读条目；路径清洗 + 解析前缀校验；累计字节数上限；条目落到 `uploads/tmp/zip-import/<token>/` 后调 `uploadImageToStorage` |
| 感知指纹 | `server/src/utils/phash.js` 新增 | `computePhash(filePath)`：sharp resize 9×8 灰度 raw → 64 位 dHash → 16 位 hex；`hammingDistance(hexA, hexB)`；`findPhashDuplicate(phash, threshold, excludeId)` 查库内最近邻 |
| 上传链集成 | `server/src/routes/images.js` `uploadImageToStorage`（422） | MD5 秒传之后、入库之前：图片类目计算 phash → 阈值内命中则复用（返回对象附 `dedup: 'phash'`）→ 未命中随记录入库；视频与开关关闭时跳过 |
| 回填接口 | `server/src/routes/admin.js` 新增 `POST /images/backfill-phash`（admin，仿 `backfill-captured-at` :532） | 游标遍历缺指纹图片：本地副本（原图优先、主文件回退）直算，缺失时按 `originalUrl → url → r2Url` 下载远端副本；返回 `{ processed, fromLocal, fromRemote, skipped, failed }`，无源文件计入 skipped，可重复执行 |
| 配置校验 | `server/src/routes/admin.js` 现有 `PUT /config` | 保存时校验 `upload.phashThreshold` 为 0-64 整数、`upload.dedupEnabled` 为布尔 |

### 前端

| 组件 | 位置 | 职责 |
|---|---|---|
| 压缩包入口 | `view/src/views/home/index.vue` 上传区 | 「导入压缩包」按钮 + 隐藏 `input[accept=".zip"]`；上传阶段进度条（axios `onUploadProgress`）→ 拿 token 后转轮询 |
| 任务进度卡 | 同文件新增组件段 | 展示 `已处理/总数`、`导入 n1 · 内容相同 n2 · 相似 n3 · 跳过 n4 · 失败 n5`；`token` 存 sessionStorage，刷新页面恢复轮询；终态汇总用 `$message` 中文提示并刷新链接列表 |
| 近重提示 | 同文件 `uploadImage` 成功分支 | 响应含 `dedup: 'phash'` 时 `$message.info('检测到相似图片已存在，已复用')`，否则维持原成功提示 |
| 判重配置 | `view/src/views/admin/config/index.vue` 上传设置折叠面板（:526） | NSwitch「感知去重」、NInputNumber「判重阈值（0-64，越小越严格）」、NButton「回填历史指纹」（带处理中态与结果提示），随既有 `PUT /api/admin/config` 保存 |

### 新增/变更接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/upload/zip` | 登录导入提交，body: multipart `zip` + `albumId/isPublic/tags/ip` |
| POST | `/api/tourist/upload/zip` | 游客导入提交，同上 + `email`，复用游客开关与审计 |
| GET | `/api/upload/zip/:token` | 任务进度与汇总查询 |
| POST | `/api/admin/images/backfill-phash` | 全库指纹回填 |
| POST/PUT | `/api/admin/config` | 既有保存通道，承载 `upload.dedupEnabled`、`upload.phashThreshold` |

## Data Models

### Image（`server/src/models/Image.js` 新增字段）

```javascript
phash: { type: String, default: null }  // 16 位 hex，dHash64
```

### Config.upload（`server/src/models/Config.js` 新增字段）

```javascript
dedupEnabled: { type: Boolean, default: true },   // 感知去重开关
phashThreshold: { type: Number, default: 4 }      // 汉明距离阈值 0-64
```

### ZipImportJob（`server/src/models/ZipImportJob.js` 新建）

```javascript
{
  token: { type: String, required: true, unique: true },   // crypto.randomBytes(16).toString('hex')
  status: { type: String, enum: ['pending','processing','done','failed'], default: 'pending' },
  user: { type: ObjectId, default: null },     // 游客任务为 null
  tourist: { type: Boolean, default: false },
  ip: String, email: String,                   // 游客审计快照
  albumId: ObjectId|null, isPublic: Boolean, tags: [String],  // 入口参数快照
  zipPath: String,                             // uploads/tmp/zip-import/<token>.zip
  total: Number, processed: { type: Number, default: 0 },
  counts: { imported: 0, md5Hits: 0, phashHits: 0, skippedNonImage: 0, skippedTooLarge: 0, skippedUnsafe: 0, failed: 0 },
  errors: [{ name: String, reason: String }],  // cap 50
  failureReason: String,
  createdAt: Date, updatedAt: Date,
  expiresAt: Date                              // createdAt + 24h，TTL 索引自动清理
}
```

## Correctness Properties

1. 复用判定严格有序：MD5 精确命中 → 感知阈值命中 → 正常入库；感知去重关闭或记录缺 `phash` 时行为与现状逐字节一致。
2. 上传请求以 `upload.maxSize` 为单条上限，与单图口径同源（Config 读取，无独立常量）。
3. 解包写入路径 `resolve(prefix + 清洗后条目名)` 必须以临时目录前缀开头，否则条目判 `skippedUnsafe`；累计解压字节数与条目数在提交与处理两个阶段双重校验。
4. 同用户同时至多一个活动任务（`pending/processing` 互斥）；任务 token 为 128 位随机值，查询凭 token 能力授权，登录者访问他人任务返回 403。
5. 进度一致性：`processed` 单调不减且 `processed ≤ total`；终态 `processed = total`（中断失败除外），`counts` 各类之和等于 `processed`。
6. 近重复用与 MD5 秒传同样只做「删除本地临时文件 + 返回既有记录」，不写新记录；相册归属仅在既有图片属于本人时回写（沿用 :488 语义）。
7. 回填幂等：已存在 `phash` 的记录跳过；失败记录下次重跑自然重试。

## Error Handling

| 场景 | 处理 |
|---|---|
| zip 结构损坏 / 非 zip | 提交阶段读目录失败 → 400 `压缩包无效或已损坏` |
| 条目数超安全上限 | 提交阶段拒绝，400 带计数（env `ZIP_IMPORT_MAX_ENTRIES`，默认 10000） |
| zip 文件超 2GB / 解压累计超 2GB | 提交阶段 multer `limits` 拒绝 / 处理阶段中止任务，任务 `failed` 带原因（env `ZIP_IMPORT_MAX_TOTAL_MB`，默认 2048） |
| 单条处理异常 | 捕获后 `failed++`、errors 记明细，继续下一条 |
| 每日上传限额耗尽 | 当前条目起停止入队处理，任务 `failed`（`已达每日上传限制`），已处理计数保留 |
| 服务重启 | 启动清扫：`pending` 重新入队，`processing` 置 `failed`（`服务重启中断`） |
| 远程图片下载失败（回填） | `failed++` 继续游标，响应统计失败数 |
| 阈值配置非法 | `PUT /config` 400，提示 `判重阈值需为 0-64 的整数` |
| 队列任务超 24h 未完成 | 标记 `failed` 并清理暂存文件；TTL 过期删记录 |

## Test Strategy

1. **单元断言（esbuild 打包跑）**：`computePhash` 对同图不同编码/缩放稳定性与 `hammingDistance` 阈值边界（0、阈值、阈值+1）；条目路径清洗覆盖 `../`、绝对路径、盘符、嵌套正常目录；Config 阈值校验边界。
2. **dev 后端 E2E（25518 + 27099）**：构造夹具 zip——合法图 ×2、MD5 重复图、缩放近重图、非图片、超 maxSize、路径穿越条目、子目录正常图——走登录导入，轮询至终态，断言 counts 各项与 errors 明细；游客路径断言开关拦截；提交互斥断言第二次 409/400。
3. **近重与配置**：单图上传近重 → 响应 `dedup:'phash'` 且前端 info 提示；`dedupEnabled=false` 关闭后同图正常入库（md5 不同、视觉相同夹具）；阈值调 0 后缩放图不再命中。
4. **回填**：dev 库清空 `phash` 触发回填 → `filled + failed = processed` 且全库 `phash` 非空比例符合预期；重复触发 `filled=0`。
5. **前端**：`vue-tsc --noEmit` 零错；Playwright 冒烟——入口选择 zip、传输进度、轮询进度卡、终态汇总 toast、链接列表刷新、配置页开关/阈值/回填按钮可用。

## References

[^1]: 当前工作区/server/src/routes/images.js#L422 — uploadImageToStorage 与 MD5 秒传
[^2]: 当前工作区/server/src/routes/images.js#L854 — 单图上传路由中间件链
[^3]: 当前工作区/server/src/routes/admin.js#L532 — backfill-captured-at 回填范式
[^4]: 当前工作区/server/src/services/linkScheduler.js — 进程内队列/调度先例
[^5]: 当前工作区/server/src/utils/hash.js — 既有哈希工具（MD5/SHA1）
[^6]: 当前工作区/server/src/models/Config.js#L47 — upload 配置块
[^7]: 当前工作区/view/src/views/home/index.vue#L494 — uploadImage 与游客入口分流
[^8]: 当前工作区/view/src/views/admin/config/index.vue#L526 — 上传设置折叠面板
