# 云端导入入库持久化 技术设计

## 总体方案

把入库登记从「云端下载完成后由浏览器发起」提前到「云端提交成功后立即发起」，服务端任务以 `waiting_cloud` 状态等待云端下载完成；入库本身改为**增量直存**——本站只把云端返回的 R2 链接写成图片记录，不下载文件、不本地算哈希：

- 有服务端密钥：60 秒调度器/HTTP tick 轮询云端批次状态，每轮把云端已完成项直存入相册（增量可见），批次结束时结算失败项。
- 无服务端密钥：浏览器云端轮询完成后调用 nudge，服务端以登记时已解析的链接直接建档；关弹窗仅停进度展示，登记过的任务不丢。
- 云端失败项：结算时打补录窗口标记，后续触发按来源地址查询云端，云端重试成功后自动补录（需求 7）。

```mermaid
graph LR
  A["浏览器提交云端 /api/submit"] --> B["浏览器 resolvePairs + POST cloud-import(cloudBatchId)"]
  B --> C["ImportTask 状态 waiting_cloud"]
  C --> D{"服务端密钥?"}
  D -- "有" --> E["调度器 60s 查云端状态"]
  D -- "无" --> F["浏览器云端轮询完成 → nudge"]
  E --> G["增量直存已完成项（不下载）"]
  G -- "pending=0" --> H["结算：失败项标记 + 补录窗口"]
  F --> I["以登记链接直接建档"]
  C -. "重开对话框" .-> J["localStorage 恢复条 → import-batch 轮询"]
  K["后台触发面板 / cron tick"] --> E
  L["失败项云端重试成功 → 补录复查"] --> G
```

## 后端改动

### 1. 任务状态扩展（`server/src/models/ImportTask.js`）

`status` enum 增加 `'waiting_cloud'`。取消接口（`admin.js` `/import-batch/:id/cancel`）允许状态补入 `waiting_cloud`。

### 2. 云端 API 封装（新文件 `server/src/services/cloudApi.js`）

| 导出 | 说明 |
| --- | --- |
| `cloudEnabled()` | `CLOUD_IMPORT_SECRET` 非空 |
| `cloudStatus(batchId)` | GET `{base}/api/status?batch_id=&secret=`，15s 超时，返回 `{total,completed,pending,failed,tasks}`，`tasks[]` 含 `{original_url,r2_url,status,file_size,error}` |
| `cloudQuery(origin)` | GET `{base}/api/query?url=&secret=`，20s 超时，返回 `{stored,status,r2_url,file_size,error}`，补录复查使用 |

`CLOUD_IMPORT_BASE` 缺省 `https://r2-down.wo58.cn`。网络/非 2xx 抛错，由调用方决定保持等待还是失败。

### 3. 登记与执行（`server/src/routes/parse.js`）

**POST `/cloud-import`**：请求体新增可选 `cloudBatchId`（校验 `/^[A-Za-z0-9_-]{1,64}$/`）。存在时任务建为 `status:'waiting_cloud'`，`meta.cloudBatchId`、`meta.waitingSince`；否则保持现状（立即执行）。响应 `{ taskId, status, total }`。

**`storeCloudLink`（直存建档，替换 `importCloudImage` 下载路径）**：

1. 批次内链接去重 → 来源地址（`toOriginalImageUrl` 归一）查重 → `md5 = md5(link)` 查重与唯一键（E11000 统一判跳过）。
2. 建档字段：`url/filePath = link`、`md5/sha1 = 内容哈希(字符串链接)`、`width/height = 0`、`size = 云端 file_size（缺省 0）`、`type:'cloud'`、`platform:'cloud_import'`，其余与原链路一致。
3. 返回与原链路一致的 `{status:'success'|'skipped'|'failed', item}` 结构。

**`recomputeProgress(task)`**：按 `results[].status` 重算 `progress`（processed/succeeded/failed），供增量入库与补录修正共用。

**`executeCloudImportTask`**：

1. 终态早退（cancelled/completed；failed 仅在补录窗口内继续），模块级 `inFlight` 去重包裹入口（`runCloudImportTask` 导出不变）。
2. **补录分支**（`status='failed'` 且 `meta.recheckOnTick` 且 `recheckUntil` 未过期且 `cloudEnabled()`）：对 `failed` 且带 `originUrl` 的条目逐个 `cloudQuery`，`stored` 则取 `r2_url/file_size` 直存并修正状态；全部补录成功 → 任务改 `completed`；否则保存并返回，下轮触发继续。
3. **等待块**（`meta.cloudBatchId && !meta.cloudDone`）：
   - `!cloudEnabled()` → 置 `waiting_cloud` 返回（等 nudge）；
   - `meta.waitingSince` 超 48h → failed「云端批次等待超时」；
   - `cloudStatus` 抛错 → 保持等待返回；
   - `total` 全空且 `cloudEmptyChecks` 达 5 → failed「云端批次无任务记录」；全空则计数递增返回；
   - 用 `stat.tasks` 建 `originUrl→任务`、`r2_url→任务` 映射，**增量直存**本轮已 `completed` 的待处理条目（链接取云端 `r2_url`——云端内容去重时会把它改写为真实存在的对象地址，大小取 `file_size`），逐条 `recomputeProgress + save`；
   - `pending > 0` 或 `completed+failed < total` → 保持 `waiting_cloud` 返回（已入库部分可见）；
   - 批次结束 → 结算：剩余待处理条目按云端状态置成功补入/失败（记录 `ct.error`），带 `originUrl` 的失败条目设置 `meta.recheckOnTick=true`、`meta.recheckUntil=now+7d`；`meta.cloudDone = true`。
4. **共同收尾路径**：`status='running'` → 对仍为 `pending` 的条目直存（链接：云端映射命中且 completed 用 `ct.r2_url`，否则用登记时 `entry.link`——nudge/无密钥路径即此形态）→ 逐条重算进度 → 按 `failed===0` 置 `completed/failed` → 成功≥1 时更新 `LinkEntry` 为 `imported`。
5. 校验段去掉 `maxImageBytes`/下载相关配置，保留相册、来源地址、用户校验。

**nudge 接口**：`POST /cloud-import/:taskId/cloud-done`，admin + `createdBy` 匹配；`waiting_cloud|pending|running` → `meta.cloudDone=true`、状态回 `pending`、触发执行（无云端数据时直接走共同收尾直存 `entry.link`）；已结束幂等返回当前状态。

### 4. 调度器（新文件 `server/src/services/cloudImportScheduler.js`）

`runCloudImportWaitingOnce()` 每轮两组查询（合计 limit 20）：`status:'waiting_cloud'` 且 `meta.cloudBatchId` 存在（limit 15）；`status:'failed'` 且 `meta.recheckOnTick` 且 `meta.recheckUntil > now`（limit 5，补录复查）。内存 `inFlight` 去重，逐个触发 `runCloudImportTask`；`!cloudEnabled()` 时直接返回 `{cloudEnabled:false, waiting:0, triggered:0}`。两种模式：内置定时器串行 `await`（`background:false`）；HTTP 触发 `background:true` 立即返回。`startCloudImportScheduler()` 周期 `CLOUD_IMPORT_TICK_MS`（默认 60000），`unref()`，`app.js` 随启动。

### 5. HTTP 触发接口（`server/src/routes/parse.js`）

`GET|POST /api/parse/cloud-import/tick`，鉴权守卫 `tickOrAdmin`：配置了 `CLOUD_IMPORT_TICK_SECRET` 时接受 `?secret=` 或 `x-tick-secret` 匹配，否则回落管理员 Bearer（`auth` + `checkRole(['admin'])`）。处理器调用 `runCloudImportWaitingOnce({ background: true })` 同步返回 `{ cloudEnabled, waiting, triggered, at }`，长任务后台继续。`docker-compose.yml` 增加 `CLOUD_IMPORT_TICK_SECRET` 占位。

外部 cron 用法（服务器本机，端口 `127.0.0.1:25519`）：

```bash
curl -fsS "http://127.0.0.1:25519/api/parse/cloud-import/tick?secret=<CLOUD_IMPORT_TICK_SECRET>"
```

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

### 6. 后台触发面板（`view/src/views/admin/logs/index.vue`）

「导入任务」页签工具栏下方新增触发面板：

- 进入页签或点击「立即触发」→ `GET /api/parse/cloud-import/tick`（axios 全局拦截器带管理员 Bearer）。
- 展示：`cloudEnabled`（云端密钥：已配置/未配置）、`waiting`（等待任务）、`triggered`（本轮启动）、`at`（最近触发时间）；`cloudEnabled=false` 时提示补配 `CLOUD_IMPORT_SECRET`。
- 外部 cron 提示文案仅展示接口路径形态，不展示任何密钥值。
- 触发后若任务状态有变化可再点「刷新」查看任务列表。

## 配置

| 变量 | 位置 | 缺省 | 说明 |
| --- | --- | --- | --- |
| `CLOUD_IMPORT_SECRET` | 服务端 env / compose | 空 | 配置后启用服务端自动等待 |
| `CLOUD_IMPORT_BASE` | 服务端 env / compose | `https://r2-down.wo58.cn` | 云端服务地址 |
| `CLOUD_IMPORT_TICK_MS` | 服务端 env | `60000` | 调度器周期 |
| `CLOUD_IMPORT_TICK_SECRET` | 服务端 env / compose | 空 | HTTP 触发接口的接入密钥（`?secret=` / `x-tick-secret`） |

`docker-compose.yml` app 服务 `environment` 增加前两项占位。

## 风险与取舍

- **直存不校验内容**：宽高记 0、md5/sha1 为链接哈希（满足唯一键），内容真实性由云端保证；来源地址去重与链接去重兜底重复。前端 `MediaCell` 对 `w<=0||h<=0` 不套纵横比，展示不受影响。
- **单条恢复**：localStorage 单槽，新提交覆盖旧记录；并行多批次走任务列表查看。
- **服务端无密钥**：浏览器离线且未配置密钥时任务停在等待态，需批次 ID 入库或补密钥救回；48h 超时与补录复查仅在有密钥检查时生效。
- **登记时链接已解析**：浏览器登记前 resolvePairs，服务端直存时以云端 `r2_url` 为准（覆盖内容去重改写场景）；浏览器崩溃于 resolvePairs 前则任务未登记，走批次 ID 入库救回。
- **补录窗口 7 天**：防止失败任务被无限复查；窗口内每轮对失败条目各一次 `cloudQuery`，量级等于失败数。
- **取消**：等待态允许取消；调度器/nudge 触发的执行入口对 `cancelled` 早退（既有逻辑保留）。

## 验证计划

1. `node --check`（后端新/改文件）+ `vue-tsc`（前端）。
2. 本地 E2E（本地云 mock `127.0.0.1:25601`，可编程状态）：
   - 无批次 ID → 立即直存完成（不下载，size=0）；
   - 带批次 ID：mock 批次部分完成 → 等待态且已完成项增量入库；批次全部完成 → 结算完成、链接取云端 `r2_url`；
   - 云端失败项 → 任务失败并带错误；mock 翻转为已存储 → tick 补录 → 任务修正完成（需求 7）；
   - 未知批次保持等待、非法批次 ID 400、nudge 幂等、未知任务 404、等待态可取消。
3. `e2e_tick.js`（鉴权与触发语义）与 `e2e_unify.js`（双入口回归）全过。
4. 线上冒烟：部署后配置 `CLOUD_IMPORT_SECRET`/`CLOUD_IMPORT_TICK_SECRET`，管理后台触发面板点「立即触发」，验证已下载项出现在相册与任务进度；crontab 每分钟调 tick。
