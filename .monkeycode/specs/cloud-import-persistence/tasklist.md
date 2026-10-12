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

## 验证记录

- 2026-10-12：后端 `node --check`（parse/admin/ImportTask/cloudApi/cloudImportScheduler/app）全过；前端 `pnpm typecheck` EXIT=0。
- 2026-10-12：`e2e_persist.js` 14/14 —— 关键路径：登记 `waiting_cloud` → 无服务端密钥保持等待 → nudge → `runCloudImportTask` 下载本地 fixture 图片（25600）建档 completed（succeeded=2, failed=0）；取消等待态任务后 nudge 幂等返回 cancelled。
- 2026-10-12：`e2e_unify.js` 18/18（云模式新批次行与文案改动不影响既有流程）。中途出现的 1 FAIL 为跨脚本 originUrl 污染（persist E2E 误用 unify fixture 的谷歌图源），已改本地图源 25600 并清理开发库 originUrl 后恢复全过。
- 测试辅助：`/tmp/opencode/e2e_persist.js`（API 级闭环）、`/tmp/opencode/fixture_cloud_imgs.js`（本地三张 PNG，端口 25600）。
- 待部署后线上冒烟：设置 `CLOUD_IMPORT_SECRET` 环境变量，提交真实小批次后关弹窗，1-2 个调度周期内入库出现在相册；`docker logs stb-app-1` 可见云端批次检查与执行日志。
