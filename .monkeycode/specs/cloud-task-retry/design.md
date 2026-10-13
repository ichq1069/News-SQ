# 云端导入失败任务补录重试

Feature Name: cloud-task-retry
Updated: 2026-10-13

## Description

为失败的云端导入任务提供手动「补录重试」入口：管理员在后台导入任务列表或浏览器导入页触发一次立即补录复查（复用 `recheckFailedCloudTask` 逻辑），并把补录窗口续期 7 天。建立在 `cloud-import-persistence` 规格之上，自动复查调度（60 秒轮询）保持不变。

## Architecture

```mermaid
graph TD
  A["后台任务列表按钮"] -->|"POST /api/parse/cloud-import/:taskId/retry-recheck"| E
  B["浏览器导入页按钮"] -->|"同一端点"| E
  E["parse.js: 鉴权+校验+续窗"] --> F["cloudImportScheduler: runCloudTaskOnce（inFlight 防重）"]
  F --> G["executeCloudImportTask（failed 分支）"]
  G --> H["recheckFailedCloudTask：cloudQuery 失败条目 → storeCloudLink 直存"]
  H --> I{"全部成功?"}
  I -->|是| J["status=completed"]
  I -->|否| K["保持 failed，进度已更新"]
```

## Components and Interfaces

### 后端

1. **`server/src/services/cloudImportScheduler.js` 新增导出 `runCloudTaskOnce(taskId)`**
   - 复用模块内 `inFlight` 集合：已在执行返回 `{ ok: false, reason: 'busy' }`；否则 add → 动态 import `runCloudImportTask` 执行 → finally delete，返回 `{ ok: true }`
   - 与 `runCloudImportWaitingOnce` 共享同一 inFlight 集合，调度器轮询与手动触发互斥

2. **`server/src/routes/parse.js` 新增端点 `POST /cloud-import/:taskId/retry-recheck`**（`auth` + `checkRole(['admin'])`，与 cloud-done 同族）
   - 任务不存在 → 404 `{ error: '任务不存在' }`
   - `type !== 'cloud'` 或 `status !== 'failed'` → 400 `{ error: '仅失败的云端任务可补录重试' }`
   - 续窗：`meta.recheckOnTick = true`，`meta.recheckUntil = now + 7d`，先 `task.save()`
   - 调 `runCloudTaskOnce`：busy → 409 `{ error: '任务正在执行中，请稍后再试' }`
   - 前台 await 完成后返回 `{ status, progress: { total, processed, succeeded, failed } }`（反映本次补录后的最新状态）
   - `recheckFailedCloudTask` 内部校验窗口未过期——端点先续窗再触发，故过期任务也能立即复查

### 前端

3. **`view/src/views/admin/logs/index.vue` 导入任务表操作列**
   - `row.type === 'cloud' && row.status === 'failed'` 时在「详情」旁渲染「补录重试」按钮
   - 点击后 `retryingId` 记录当前行，按钮 loading；POST 成功后 message 提示成功/失败计数并刷新列表

4. **`view/src/components/CloudWebImport.vue` 两处入口**
   - **结果视图**（phase='done' 且 failed 非空）：failed 列表上方加「云端补录重试」按钮；点击成功后重新拉取任务并刷新结果计数，若转 completed 清除本地恢复记录
   - **恢复条**：`resumePending` 发现任务 failed 时不再直接清除，改为显示「上次云端导入失败 · [补录重试] [清除]」状态；重试成功且 completed 时清除记录

## Data Models

不新增持久化字段。复用 `ImportTask.meta.recheckOnTick`（Boolean）与 `meta.recheckUntil`（Date），语义与自动复查一致。

## Correctness Properties

1. 手动触发与调度器轮询共享 inFlight 集合，同一任务同一时刻至多一个执行实例
2. 补录重试先续窗再执行，`recheckFailedCloudTask` 的过期守卫不会误拦手动触发
3. 补录结果全部成功时任务自动转 `completed` 并回写 LinkEntry；仍有失败时保持 `failed`，窗口内调度器继续兜底
4. 仅 admin 凭证可调用；任务类型/状态不满足条件时拒绝

## Error Handling

- busy（inFlight 占用）→ 409，前端 message 提示稍后再试
- `cloudEnabled()` 为 false（服务端密钥未配）→ `recheckFailedCloudTask` 内部直接 return，端点返回的 progress 无变化；前端无需特判
- `recheckFailedCloudTask` 中 `prepareCloudStoreContext` 失败或单条 `cloudQuery` 抛错 → 沿用现有行为（中止本轮、任务保持 failed），下轮再试

## Test Strategy

- `node --check` 校验 parse.js / cloudImportScheduler.js
- `vue-tsc` 类型检查
- E2E（本地栈 + 云 mock）：建 waiting 任务 → 置为 failed（带 originUrl、recheckOnTick）→ 点补录重试 → 验证 completed/进度与续窗；busy 防重与非 failed 拒绝路径各一例
- 线上冒烟：对生产任务 `6accf973578c2fb19a09d2e5` 触发一次，观察进度与 recheckUntil 续期

## References

- [cloud-import-persistence design](../cloud-import-persistence/design.md) — recheckFailedCloudTask / storeCloudLink / inFlight 语义
- server/src/routes/parse.js:1135 — recheckFailedCloudTask
- server/src/routes/parse.js:1485 — tick 端点鉴权模式
- server/src/services/cloudImportScheduler.js:5 — inFlight
- view/src/views/admin/logs/index.vue:502 — 导入任务操作列
- view/src/components/CloudWebImport.vue:32 — 恢复条
