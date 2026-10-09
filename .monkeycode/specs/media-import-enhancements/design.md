# 上传格式与导入增强设计

Feature Name: media-import-enhancements
Updated: 2026-10-09

## Description

六项改进的统一技术设计：上传默认转换 webp 并保留原图副本、导入来源 URL 预查重、网页导入默认不进广场、批量推送 Notion 的 500 上限推进修复、相册封面读时回退首图、网页导入改后台任务并提供进度日志。

已拍板的三个决策：
1. 原图跟随主图推送到当前存储源，删除时一并清理
2. 来源 URL 预查重按全库执行（与 md5 全局去重语义一致）
3. "第一张图"= 相册列表视图首张（`date` 倒序，`$ifNull(date, createdAt)`）

## Architecture

```mermaid
flowchart TD
    subgraph 上传链路
        A[上传请求] --> B[uploadImageToStorage]
        B --> C{convertFormat 默认 webp}
        C --> D[输出处理图]
        B --> E{keepOriginal 默认开}
        E --> F[原图副本推送主存储源]
        F --> G[Image.originalUrl/originalPath]
        D --> H[Image.url]
    end
    subgraph 网页导入
        I[提交导入] --> J[POST /api/parse/web-import 201 taskId]
        J --> K[runWebImportTask 后台执行]
        K --> L[URL 预查重]
        L --> M[下载 md5 查重]
        M --> N[转存 + 镜像]
        K --> O[ImportTask type=web 持久化进度]
        P[导入弹窗轮询] --> O
        Q[日志页导入任务 Tab] --> O
    end
    subgraph Notion 批量推送
        R[筛选条件] --> S[筛选集全量 id]
        S --> T[排除已同步]
        T --> U[取前 500 未同步]
        U --> V[推送并返回 pending 余量]
    end
    subgraph 封面回退
        W[相册列表/详情] --> X{coverImage}
        X -->|有| Y[手动封面]
        X -->|无| Z[helper 查 date 倒序首张图片]
        Z --> AA[coverFallback]
    end
```

## Components and Interfaces

### 1. 上传格式与原图（Requirement 1）

- `Config.js` `upload.convertFormat`：default 改 `'webp'`；新增 `upload.keepOriginal: Boolean default true`
- `images.js uploadImageToStorage`（L464-L748）：
  - 质量压缩分支（L622）的 switch 改按**目标格式** `upload.convertFormat || format`，修复 convertFormat 与 qualityOpen 同开时输出回退源格式的缺陷
  - `keepOriginal` 开启时：`generateFileName` 生成原图文件名（保留源扩展）→ `fs.copyFile(file.path, ${uploadPath}${origName})` → `pushFileToStorage({storage, processedPath: 拷贝路径, processedFilename: origName, uploadPath})` → 存 `originalUrl=url`、`originalPath=filePath` → 远端型上传成功后删拷贝件；失败 `console.warn` 置 null，主流程继续
  - 原图不参与 R2/Telegram 镜像（`pushImageMirrors` 不变），只随主存储源
- `Image.js` 新增 `originalUrl: String default null`、`originalPath: String default null`
- `utils/deleteImage.js`：把现有按 `type` 删除主文件的 switch 抽成 `deleteStorageFile(type, pathOrId, user, storage)`，主图 `url/path` 与原图 `originalUrl/originalPath` 共用（local unlink、telegram deleteFromTelegram(fileId)、远端按 key 删），原图删除 best-effort warn 不阻断
- `Config.vue` 转换格式下拉补显式"不转换"项；部署时一次性将线上存量 `convertFormat: ''` 更新为 `'webp'`（部署说明告知）
- `ImageInfoModal.vue`：有 `originalUrl` 时展示"原图"行与链接

### 2. 导入去重（Requirement 2）

- `parse.js /store-urls` 循环内（L713）：
  - 进入循环前：`seenInBatch` Set 按 URL 去重，重复项记 skipped（reason `本批次内重复`）
  - 下载前：`Image.findOne({ originUrl: imageUrl })` 命中记 skipped（reason `来源地址已导入过`）并跳过下载
  - 下载后 md5 命中维持现状（reason `已存在相同图片`）
- 新增 `POST /api/parse/check-imported`（admin）：body `{urls: [String] ≤100}` → 返回 `{existing: [String]}`；`AlbumWebImport.vue` 抓取成功后调用，已导入项默认取消勾选并标"已导入"角标
- `AlbumWebImport.vue` 结果明细的跳过原因改用后端返回的 `s.reason`（替换 L101 硬编码）
- `browser.js fetchPage` 单页内已按 href 去重（L122-128），维持不变

### 3. 网页导入默认私有（Requirement 3）

- `AlbumWebImport.vue`：`publicFlag` 初始值 `false`（L130），开关文案"公开到图片广场"
- 后端 `String(isPublic ?? 'true')` 语义保持（其它调用方默认行为不变），组件显式传 `'false'`
- 网页创建相册 `permission` 默认 `'private'` 已满足（Albums.vue L185），补回归断言

### 4. Notion 批量推送推进（Requirement 4）

- `admin.js push-notion-batch`（L403-L454）重排执行顺序：
  1. `buildImageConditions` 得筛选查询 → `Image.find(query).sort({date:-1}).select('_id')` 取全量 id（不设 limit）
  2. `NotionSync.find({image:{$in:allIds}, status:'synced', pageId:{$ne:''}}).distinct('image')` 排除已同步 → `pendingIds`
  3. `retryOnlyFailed` 时在 `pendingIds` 上交集 `NotionSync status:'failed'` 的 image 集
  4. `targets.slice(0, NOTION_BATCH_LIMIT)` 后再 `find({_id:{$in:batchIds}}).populate(...)` 载入
- 响应字段：`skipped` = 筛选集内已同步数（`allIds.length - pendingIds.length`）、新增 `pending` = 仍待推送数（`targets.length`）、`total` = 本批执行数、`truncated` 语义不变
- `Images.vue handleBatchPush`：结果提示按 `pending > 0` 显示"还有 N 张未推送，可再次点击继续推送"

### 5. 相册默认封面首图（Requirement 5）

- 新增 `server/src/utils/cover.js`：`attachCoverFallback(albums)`
  - 取 `albums` 中 `coverImage` 为空的 id，一次聚合查 `{album:{$in:ids}, mediaType:{$ne:'video'}}`（兼容无 mediaType 字段的老记录 = 图片），`sort({date:-1, createdAt:-1})` 按 album 分组取首张，populate `thumb url`，填 `album.coverFallback = {_id, thumb, url}`
  - `mediaType:{$ne:'video'}` 天然跳过视频；手动封面优先（只回填 coverImage 为空项）
- 各出口调用（数组统一调 helper）：
  - `auth.js`：我的相册列表 L546 聚合出口、相册详情相关 L558/L576/L630
  - `public.js`：用户主页 L95-119、图集广场 L137-169、公开相册详情 L323/L395
  - `admin.js`：管理端相册列表（如有封面字段回填）
- 前端展示改 `coverImage || coverFallback`：`My.vue` L29、`Gallery.vue` L85、`Feed.vue` L10、`UserPage.vue` L23、`AlbumManage.vue` 卡片；`UserPublicAlbumDetail.vue` hero 已有首图兜底（L961），补 `coverFallback` 进候选链
- 封面角标（AlbumManage L125 `cell-badge`）只认 `coverImage`，fallback 不标"封面"
- `removeCover` 后 coverImage=null → 下次读取自动回退首图（Requirement 5.4）

### 6. 网页导入后台任务化（Requirement 6）

- `ImportTask.js` 扩展：
  - `type: {type:String, enum:['link','web'], default:'link'}`
  - `meta: {sourceUrl, pageTitle, albumId, isPublic}`（Mixed）
  - `results[]` 加 `alt: {type:String, default:''}`
- 新路由 `parse.js POST /web-import`（admin）：body 同 store-urls（`url, pageTitle, imageUrls, albumId, isPublic`）→ 校验（复用 store-urls 的 url/albumId/数量 ≤100 校验）→ 建 `ImportTask{type:'web', links: urls, meta, results: pending}` → `runWebImportTask(id).catch()` fire-and-forget → `201 {taskId}`
- 执行体 `runWebImportTask`（parse.js，抽共享函数 `storeWebImportImage` 供同步 store-urls 与任务共用）：
  - 逐项：`status==='cancelled'` 即 break → URL 预查重 → `downloadMedia` → md5 查重 → `uploadImageToStorage`（isPublic/album/来源字段）→ `pushImageMirrors` → 写 `results[i].status = success|failed|skipped` + `error` + `imageId`、`alt` → `progress` 累加 → `save()`
  - 结束：`status = failed>0 ? 'failed' : 'completed'`（全部失败才 failed，部分失败 completed——与现 runImportTask 一致的判定按现状：`failed === 0 ? completed : failed`，保持一致）
- 既有查询/取消复用：`GET /api/admin/import-batch/:id`（轮询）、`POST /api/admin/import-batch/:id/cancel`
- 新增 `GET /api/admin/import-batch`（list）：body `{page, limit, type}` → 任务列表（名称/类型/状态/进度/时间），`notDeleted()` 过滤
- `AlbumWebImport.vue` 改造：
  - `startImport` → `POST /api/parse/web-import` 拿 taskId → 同弹窗 1.5s 轮询（复用 `ImportBatchModal` 的进度条与逐项状态 tag 视觉）
  - "转入后台"按钮：关弹窗任务继续；完成态在弹窗内展示 succeeded/skipped/failed 汇总（由 results 聚合）
  - 入口：`Logs.vue` 增加"导入任务" Tab（列表 + 点开逐项日志），`/admin/logs` 路由不变
- 同步 `POST /store-urls` 保留（测试与兼容路径），组件全部切换到异步接口

## Data Models

```js
// Image 新增
originalUrl:  { type: String, default: null }   // 原图访问地址
originalPath: { type: String, default: null }   // 原图存储 key/本地路径（删除用）

// Config.upload 新增/变更
convertFormat: { enum: ['', 'jpeg','jpg','png','webp','gif'], default: 'webp' }  // default 变更
keepOriginal:  { type: Boolean, default: true }

// ImportTask 新增
type: { type: String, enum: ['link','web'], default: 'link' }
meta: { sourceUrl: String, pageTitle: String, albumId: String, isPublic: Boolean }  // Mixed
results[].alt: { type: String, default: '' }

// 相册列表响应新增（读时回填，非持久化）
coverFallback: { _id, thumb, url }   // coverImage 为空时 = date 倒序首张图片
```

## Correctness Properties

1. 原图推送失败仅 warn 置空，主图入库结果不受影响；主图删除后原图文件与 `originalUrl` 一并清理（best-effort）
2. `convertFormat` 与 `qualityOpen` 同开时输出扩展名与编码恒等于 convertFormat
3. 来源 URL 预查重命中时该 URL 不产生网络下载（集成测试断言 mock 下载计数不增）
4. Notion 连续两次同筛选推送：第一次推进 min(500, 未同步数)，第二次推进剩余；筛选集 ≤500 时第二次 `succeeded=0, pending=0`
5. `coverFallback` 永不出现在 `coverImage` 非空的相册上；角标判断不读 `coverFallback`
6. 任务取消后 `progress.processed` 不再增长，已完成的 `results` 条目保留
7. `isPublic` 组件默认 false 不影响 `/upload`、`/store` 等其它入口的默认 true 语义

## Error Handling

| 场景 | 处理 |
| --- | --- |
| 原图推送存储失败 | warn + `originalUrl=null`，主流程继续 |
| 原图删除失败（远端/Telegram） | warn，记录删除不被阻断 |
| 任务执行中服务重启 | 沿用 ImportTask 现状（running 滞留）；list 页对超 30 分钟 running 显示"可能已中断"提示 |
| 任务内单张失败 | `results[i]=failed + error`，继续后续项 |
| check-imported 传入 >100 URL | 400 拒绝 |
| 转换格式为非法值 | schema enum 拦截（400/500 由既有配置保存路径处理） |

## Test Strategy

集成测试（`/tmp/mongo-test/test.mjs`，现有 57 项基础上扩展）：

1. **原图保留**：Config `keepOriginal=true` 上传/store-urls → `originalUrl` 非空且本地文件存在 → 删除图片 → 原图文件消失、记录清除
2. **webp 转换**：`convertFormat='webp'` 上传 png → `Image.url` 以 `.webp` 结尾；`qualityOpen=true` + convert 同开 → 输出仍为 webp（回归 L622 修复）
3. **URL 预查重**：导入后同 URL 二次 store-urls → skipped reason=`来源地址已导入过` 且 mock 图片下载计数不增；同批内重复 URL 仅一条成功
4. **默认私有**：body `isPublic:'false'` → 入库 `isPublic=false`（组件默认值以构建特征串 + 冒烟验证）
5. **Notion 推进**：插入 502 条测试 Image → 第一次 batch `succeeded=500, pending=2` → 第二次 `succeeded=2, pending=0`；`retryOnlyFailed` 交集语义不变
6. **封面回退**：无封面相册 3 图（date 倒序）→ 列表 `coverFallback._id` = 最新图；首条为视频时 fallback 落到图片；有手动封面时 `coverFallback` 不回填；`removeCover` 后恢复
7. **后台任务**：POST web-import → 201 taskId → 轮询至 `completed`，`results` 全 success/skipped、`progress` 对齐；第二任务 cancel → `status=cancelled` 且不再推进

线上冒烟：上传 png 验证转 webp + 原图链接；重复导入验证免下载跳过；Notion 筛选推送看 pending 提示；网页导入关弹窗后在日志页回看任务进度；无封面相册显示首图。

## References

- [^1]: `当前工作区/server/src/routes/images.js#L464-L748` uploadImageToStorage 主处理链
- [^2]: `当前工作区/server/src/routes/images.js#L173-L310` pushFileToStorage 返回 {url, filePath}
- [^3]: `当前工作区/server/src/routes/parse.js#L654-L752` store-urls 同步导入（保留）
- [^4]: `当前工作区/server/src/routes/admin.js#L403-L454` push-notion-batch 与 buildImageConditions
- [^5]: `当前工作区/server/src/models/ImportTask.js` 任务模型
- [^6]: `当前工作区/server/src/routes/admin.js#L1501-L1642` import-batch 异步模式与 runImportTask
- [^7]: `当前工作区/server/src/utils/deleteImage.js` 按 type 删除 switch
- [^8]: `当前工作区/view/src/components/AlbumWebImport.vue` 导入组件
- [^9]: `当前工作区/view/src/views/admin/Images.vue#L302-L317` 批量推送
- [^10]: `当前工作区/server/src/models/Config.js#L47-L96` upload 配置组
