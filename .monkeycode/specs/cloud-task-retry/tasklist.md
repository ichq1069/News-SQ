# Task List — cloud-task-retry

## Backend

- [x] 1. `cloudImportScheduler.js` 导出 `runCloudTaskOnce(taskId)`：inFlight 防重 + 执行 `runCloudImportTask`，返回 `{ ok, reason? }`
- [x] 2. `parse.js` 新增 `POST /cloud-import/:taskId/retry-recheck`（auth+admin）：404/400 校验 → 续窗 7 天 → runCloudTaskOnce（busy 409）→ 返回最新 status/progress
- [x] 3. `node --check` 两个文件

## Frontend

- [x] 4. `logs/index.vue` 导入任务操作列加「补录重试」按钮（cloud+failed），loading 防连点，成功后刷新列表
- [x] 5. `CloudWebImport.vue` 结果视图 failed 区加「云端补录重试」，成功后刷新结果计数/清恢复记录
- [x] 6. `CloudWebImport.vue` 恢复条：resumePending 发现 failed 改为显示补录重试入口（不再直接清除）
- [x] 7. `vue-tsc` 类型检查（TSC_EXIT=0）

## Verify & Deploy

- [x] 8. E2E：`e2e_retry.js` 12/12（过期续窗、立即补录、400/404/401 拒绝路径）+ `e2e_persist.js` 回归 22/22
- [ ] 9. 构建、部署、线上冒烟（生产失败任务点补录重试）

## 附带修复（同批交付）

- [x] 10. 相册管理页破图：`storeCloudLink` 的 `thumb` 由 null 改为指向 r2 链接；`album-manage/index.vue` 封面/网格/封面选择三处加 `thumb || url` fallback，类型补 url
