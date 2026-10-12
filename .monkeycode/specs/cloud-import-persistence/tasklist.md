# 云端导入入库持久化 任务清单

## 后端

- [x] 1. ImportTask status enum 增加 `waiting_cloud`；admin 取消接口允许取消等待态任务
- [x] 2. 新建 `services/cloudApi.js`：`cloudEnabled/cloudStatus/cloudQuery`（env 密钥与地址）
- [x] 3. `routes/parse.js`：POST `/cloud-import` 支持 `cloudBatchId`（等待态登记）；`runCloudImportTask` 增加 inFlight 去重与云端等待块（空批次计数、48h 超时）；导出执行入口
- [x] 4. 新增 nudge 接口 `POST /cloud-import/:taskId/cloud-done`（admin + createdBy 校验、幂等）
- [x] 5. 新建 `services/cloudImportScheduler.js` 并在 `app.js` 随服务启动（60s 周期，无密钥跳过）
- [x] 6. `docker-compose.yml` app 服务 environment 增加 `CLOUD_IMPORT_SECRET`、`CLOUD_IMPORT_BASE` 占位

## 前端

- [x] 7. `CloudWebImport.vue`：submitCloud 成功后立即登记任务（cloudBatchId）+ localStorage 持久化；云端完成改走 nudge
- [x] 8. 恢复条：挂载检测、继续（含 waiting_cloud 恢复云端轮询）、丢弃；finishImport 清除记录
- [x] 9. 批次 ID 入库 UI（查询批次 → 构建图片对 → 登记 → 轮询）
- [x] 10. 关闭文案改「关闭（后台继续入库）」；`AlbumWebImport.vue` 透传 pageTitle

## 验证

- [x] 11. `node --check` 后端 6 文件全过 + `vue-tsc` TYPECHECK_EXIT=0
- [x] 12. 本地闭环 `/tmp/opencode/e2e_persist.js` **14/14 PASS**（无批次ID立即执行；带批次ID等待态；无密钥保持等待；nudge 完成入库 2/2；幂等；非法批次ID 400；未知任务 404；等待态可取消）
- [x] 13. E2E 回归 `/tmp/opencode/e2e_unify.js` **18/18 PASS**

## 追加（HTTP 触发接口）

- [x] 14. `GET|POST /api/parse/cloud-import/tick`（tick 密钥或管理员鉴权、background 立即返回）+ compose 增加 `CLOUD_IMPORT_TICK_SECRET` + 需求6/设计补充
- [x] 15. 验证 `/tmp/opencode/e2e_tick.js` **10/10 PASS**（匿名401、错误密钥401、tick密钥200、Bearer 200、触发推进、重复 tick 幂等）；`e2e_persist.js` 回归 14/14

## 追加（增量直存 + 失败补录 + 后台触发页面）

- [x] 16. `parse.js`：`storeCloudLink` 直存建档（链接哈希占位 md5/sha1、宽高 0、size 取云端 file_size）替换 `importCloudImage` 下载路径；`recomputeProgress` 按结果重算进度
- [x] 17. `executeCloudImportTask` 重写：等待块增量直存已完成项 → 批次结束结算（云端失败标记 + `recheckOnTick`/`recheckUntil` 7 天补录窗口）→ 共同收尾直存；failed 补录分支按 `cloudQuery` 修正
- [x] 18. `cloudImportScheduler` 扩展：waiting（15）+ failed 补录复查（5）两组查询
- [x] 19. `logs/index.vue` 导入任务页签新增云端触发面板（tick 状态展示 + 立即触发 + cron 提示，Bearer 走全局拦截器）+ `waiting_cloud/云端` 标签与 admin type 过滤白名单补 `cloud`
- [x] 20. 本地云 mock `/tmp/opencode/fixture_cloud_mock.js`（25601，状态可编程）+ `e2e_persist.js` 改造（直存/增量/结算/失败补录用例）
- [x] 21. 回归：`node --check`（parse/admin/scheduler）+ `vue-tsc` TYPECHECK_EXIT=0 + `e2e_persist` **22/22** + `e2e_tick` **10/10** + `e2e_unify` **18/18** + `e2e_panel`（管理面板 UI）**7/7**

## 验证记录

- 2026-10-12：后端 `node --check`（parse/admin/ImportTask/cloudApi/cloudImportScheduler/app）全过；前端 `pnpm typecheck` EXIT=0。
- 2026-10-12：`e2e_persist.js` 14/14 —— 关键路径：登记 `waiting_cloud` → 无服务端密钥保持等待 → nudge → `runCloudImportTask` 下载本地 fixture 图片（25600）建档 completed（succeeded=2, failed=0）；取消等待态任务后 nudge 幂等返回 cancelled。
- 2026-10-12：`e2e_unify.js` 18/18（云模式新批次行与文案改动不影响既有流程）。中途出现的 1 FAIL 为跨脚本 originUrl 污染（persist E2E 误用 unify fixture 的谷歌图源），已改本地图源 25600 并清理开发库 originUrl 后恢复全过。
- 2026-10-12（增量直存改造）：`e2e_persist.js` 重写为 **22/22 PASS**（直存字段 url/size=0/md5=链接哈希；增量：云端已完成项先入库、任务保持等待、存云端 r2_url 且 file_size 生效；批次结束 tick 结算 completed 2/2；云端失败项结算 failed 并记录 timeout 错误；cloudQuery 补录后任务修正 completed、入库重试链接；未知批次等待/400/404/取消幂等）；`e2e_tick.js` 10/10；`e2e_unify.js` 18/18；`e2e_google.js` 5/5；管理面板 UI `e2e_panel.js` 7/7（面板渲染、密钥状态、点击触发展示统计、云端筛选项、无 JS 错误）；`vue-tsc` EXIT=0。
- 测试辅助：`/tmp/opencode/fixture_cloud_mock.js`（本地云 mock 25601，`POST /__state` 编程批次/查询状态）、`/tmp/opencode/fixture_cloud_imgs.js`（25600 三张 PNG）、`/tmp/opencode/e2e_panel.js`（面板 UI）。本地栈以 `CLOUD_IMPORT_SECRET=mock-secret CLOUD_IMPORT_BASE=http://127.0.0.1:25601 CLOUD_IMPORT_TICK_SECRET=local-tick-secret-abc` 启动。
- 待部署后线上冒烟：设置 `CLOUD_IMPORT_SECRET`/`CLOUD_IMPORT_TICK_SECRET` 环境变量与 tick crontab，管理后台「导入任务」页签面板点「立即触发」，验证已下载项增量出现在相册与任务进度；r2-down 重提失败链接后 7 天补录窗口内自动补录。
