# 云端导入入库持久化 技术设计

## 总体方案

把入库登记从「云端下载完成后由浏览器发起」提前到「云端提交成功后立即发起」，服务端任务以 `waiting_cloud` 状态等待云端下载完成：

- 有服务端密钥：app 内 60 秒调度器轮询云端批次状态，完成即执行 `runCloudImportTask`。
- 无服务端密钥：浏览器云端轮询完成后调用 nudge 接口立即执行；关弹窗仅停进度展示，登记过的任务不丢。

```mermaid
graph LR
  A["浏览器提交云端 /api/submit"] --> B["浏览器 resolvePairs + POST cloud-import(cloudBatchId)"]
  B --> C["ImportTask 状态 waiting_cloud"]
  C --> D{"服务端密钥?"}
  D -- "有" --> E["调度器 60s 查云端状态"]
  D -- "无" --> F["浏览器云端轮询完成 → nudge"]
  E --> G["runCloudImportTask 入库"]
  F --> G
  C -. "重开对话框" .-> H["localStorage 恢复条 → import-batch 轮询"]
  I["批次 ID 入库：查云端批次 → 构建图片对 → 登记同一流程"] --> C
```

## 后端改动

### 1. 任务状态扩展（`server/src/models/ImportTask.js`）

`status` enum 增加 `'waiting_cloud'`。取消接口（`admin.js` `/import-batch/:id/cancel`）允许状态补入 `waiting_cloud`。

### 2. 云端 API 封装（新文件 `server/src/services/cloudApi.js`）

| 导出 | 说明 |
| --- | --- |
| `cloudEnabled()` | `CLOUD_IMPORT_SECRET` 非空 |
| `cloudStatus(batchId)` | GET `{base}/api/status?batch_id=&secret=`，15s 超时，返回 `{total,completed,pending,failed,tasks}` |
| `cloudQuery(origin)` | GET `{base}/api/query?url=&secret=`，预留（本期不使用，浏览器负责链接解析） |

`CLOUD_IMPORT_BASE` 缺省 `https://r2-down.wo58.cn`。网络/非 2xx 抛错，由调用方决定保持等待还是失败。

### 3. 登记与执行（`server/src/routes/parse.js`）

**POST `/cloud-import`**：请求体新增可选 `cloudBatchId`（校验 `/^[A-Za-z0-9_-]{1,64}$/`）。存在时任务建为 `status:'waiting_cloud'`，`meta.cloudBatchId`、`meta.waitingSince`；否则保持现状（立即执行）。响应 `{ taskId, status, total }`。

**`runCloudImportTask`**：

1. 模块级 `inFlightCloudImports = new Set()` 包裹入口，防调度器/nudge 并发重复执行。
2. 执行前等待块：`meta.cloudBatchId && !meta.cloudDone` 时——
   - `!cloudEnabled()` → 置 `waiting_cloud` 返回（等 nudge）；
   - `meta.waitingSince` 超 48h → failed「云端批次等待超时」；
   - `cloudStatus` 抛错 → 保持等待返回；
   - `pending > 0` → 保持等待返回；
   - `total` 全空且 `cloudEmptyChecks` 达 5 → failed「云端批次无任务记录」；`total` 全空则计数递增返回；
   - 完成 → `meta.cloudDone = true` 继续执行。
3. 其余处理逻辑不变（`importCloudImage` 下载 R2 文件算哈希建档）。图片对链接在浏览器登记前已用 `/api/query` 解析过（既有 resolvePairs），服务端不再重复解析。

**nudge 接口**：`POST /cloud-import/:taskId/cloud-done`，admin + 任务 `createdBy` 匹配；任务非存在返回 404；`waiting_cloud|pending|running` → `meta.cloudDone=true`、状态回 `pending`、触发 `runCloudImportTask` 并返回 `{ taskId, status:'running' }`；已结束幂等返回当前状态。

### 4. 调度器（新文件 `server/src/services/cloudImportScheduler.js`）

仿 `linkScheduler.js`：`runCloudImportWaitingOnce()` 每轮查 `type:'cloud'`、`status:'waiting_cloud'`、`meta.cloudBatchId` 存在的任务（limit 20，内存 inFlight 去重），逐个触发 `runCloudImportTask`；`!cloudEnabled()` 时直接返回 0。`startCloudImportScheduler()` 定时器周期 `CLOUD_IMPORT_TICK_MS`（默认 60000），`unref()`；在 `app.js` `startLinkScheduler()` 处并列启动。

## 前端改动（`view/src/components/CloudWebImport.vue`）

### 1. 提交即登记（submitCloud 改造）

`/api/submit` 成功且 `pairs` 构建后：

1. `resolvePairs()`（既有，浏览器密钥换真实 R2 链接）；
2. `POST /api/parse/cloud-import`，带 `url、imageUrls、albumId、isPublic、pageTitle、cloudBatchId: batchId`，得到 `importTaskId`；
3. 写 `localStorage[stb_cloud_import_pending] = { taskId, batchId, albumId, albumName, total, ts }`；
4. `pendingAtSubmit === 0` → `nudgeCloudDone()`；否则 `phase='cloud'` + 既有云端轮询。

### 2. 云端完成 → nudge（替代 startLocalImport 直接注册）

云端轮询完成分支改为 `nudgeCloudDone()`：`POST /api/parse/cloud-import/${importTaskId}/cloud-done` → `phase='import'` + 既有 `startImportPoll`。`startLocalImport` 仅保留给「再导入一批」以外的历史路径调用点清理（改为登记函数 `registerImport` 与 `nudgeCloudDone` 两个职责函数）。

### 3. 恢复条

- 挂载时读 `stb_cloud_import_pending`，存在则展示恢复条：`上次云端导入未完成：相册 · N 张 [继续] [丢弃]`。
- 继续：GET `/api/admin/import-batch/:taskId`——已结束 → toast 结果并清除；否则恢复 `importTaskId/batchId`，若任务 `waiting_cloud` 且浏览器有密钥 → 恢复云端轮询，否则直接 `phase='import'` 轮询进度。
- 丢弃：仅清本地记录（服务端任务继续，取消走任务列表）。
- `finishImport` 结束时清除持久化记录。

### 4. 批次 ID 入库

云端模式底部一行：输入框（占位「云端批次 ID」）+「按批次入库」按钮。流程：浏览器 `cloudFetch('/api/status?batch_id=')` → 过滤 `completed|pending` 且有 `r2_url` 的任务构建 pairs → `resolvePairs` → `POST cloud-import`（`cloudBatchId=该批次`，`url=cloudBase()/batch/<id>`，相册/公开取当前对话框）→ 有 pending 则恢复云端轮询，否则 nudge → 进度视图。批次不存在/无可用任务则提示。

### 5. 文案与透传

- 云端阶段关闭按钮文案改「关闭（后台继续入库）」；入库阶段「转入后台」保留。
- 父组件 `AlbumWebImport.vue` 透传 `pageTitle`（抓取页标题）给任务命名。

## 配置

| 变量 | 位置 | 缺省 | 说明 |
| --- | --- | --- | --- |
| `CLOUD_IMPORT_SECRET` | 服务端 env / compose | 空 | 配置后启用服务端自动等待 |
| `CLOUD_IMPORT_BASE` | 服务端 env / compose | `https://r2-down.wo58.cn` | 云端服务地址 |
| `CLOUD_IMPORT_TICK_MS` | 服务端 env | `60000` | 调度器周期 |

`docker-compose.yml` app 服务 `environment` 增加前两项占位。

## 风险与取舍

- **单条恢复**：localStorage 单槽，新提交覆盖旧记录；并行多批次走任务列表查看。
- **服务端无密钥**：浏览器离线且未配置密钥时任务停在等待态，需批次 ID 入库或补密钥救回；48h 超时仅在有密钥检查时生效。
- **登记时链接已解析**：浏览器登记前 resolvePairs，服务端不重复解析；浏览器崩溃于 resolvePairs 前则任务未登记，走批次 ID 入库救回。
- **取消**：等待态允许取消；调度器/nudge 触发的执行入口对 `cancelled` 早退（既有逻辑保留）。

## 验证计划

1. `node --check`（后端新/改文件）+ `vue-tsc`（前端）。
2. 本地 E2E：提交云端（fixture 云端 mock 不可用，改用直链+模拟 waiting_cloud：注册后由脚本调 nudge 验证闭环）；恢复条存/清；批次 ID 入库参数校验路径（无密钥时提示）。
3. 线上冒烟：部署后用真实云端密钥提交小批次，关弹窗验证 1-3 分钟内入库出现在相册与 import-batch 列表；`docker logs` 可见等待/执行日志。
