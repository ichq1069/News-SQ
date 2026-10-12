# Cloud Web Import — 任务清单

Feature: cloud-web-import
需求: requirements.md（R1-R7） | 设计: design.md
更新: 2026-10-11

## 决策与前置

- [x] **D-1 入库方式**：方案 B——本地仅存云端返回的 r2_url 链接，文件字节留在云端 R2（2026-10-11 用户确认）
- [x] **D-2 解析降级**：云端 `/api/parse` 优先，非鉴权失败（403/空列表/网络）自动降级本地 `/api/parse/browser` 并提示；401 不降级（2026-10-12 实施，目标站 Cloudflare Managed Challenge 根因，图片直链 CDN 下载不受影响）
- [x] **P-1 云端 CORS**：用户在 Cloudflare 规则配 ACAO 静态 `*`（2026-10-11），curl 验证 GET/POST/真实密钥 query 全带 `access-control-allow-origin: *`；OPTIONS 仍 404 但简单请求不发预检，无影响（真实密钥 UI 手工冒烟见「验证」节）

## 服务端

- [x] `models/ImportTask.js`：`type` 枚举新增 `'cloud'`（results 子文档加 `originUrl`）
- [x] `routes/parse.js`：`POST /cloud-import`（校验同构 `/web-import`：来源地址/1000 张上限/相册归属/IP 黑名单/默认私有）+ `runCloudImportTask` + `importCloudImage`（临时文件探测 md5/sha1/尺寸 → `Image` 直建，`type:'cloud'`、`source:'parse'`、`platform:'cloud_import'`，零自有存储副本，逐张进度 + 取消）；并发导入撞 md5 唯一索引（E11000）时转 `skipped` 而非 `failed`（2026-10-12 真实冒烟发现）
- [x] `utils/deleteImage.js`：`deleteStorageFile` 新增 `case 'cloud'` 无操作分支（记录删除链路可用）

## 前端

- [x] `components/AlbumWebImport.vue`：对话框顶部加模式切换（本地/云端），本地区域模板级包裹（逻辑零改动），云端模式挂载 `CloudWebImport`
- [x] `components/CloudWebImport.vue` 新建：密钥与服务地址配置（localStorage）、URL 输入 + 解析预览勾选（复用 `/api/parse/check-imported` 标已导入）、`cloudFetch` 原生 fetch 封装（全端点 `?secret=` + `AbortSignal.timeout` 超时）
- [x] 提交：`POST /submit` 捕获 `batch_id + results[].r2_url`，触发一次 `POST /process`
- [x] 阶段一：2 秒轮询 `GET /status`（上限 150，`pending` 归零/401/卸载三路停止）
- [x] 阶段二：`POST /api/parse/cloud-import` → 轮询既有 `/api/admin/import-batch/:taskId` → 结果汇总（成功/跳过/失败），`imported` 事件回传刷新
- [x] 错误映射：401 密钥错误、400/422 透传云端文案、TypeError 网络/跨域、轮询超时提示；卸载清理 timer
- [x] 解析降级：`runParse` 云端 parse 失败（非 auth）或空列表 → `parseByLocalBrowser()` 调自有 `/api/parse/browser`（`authHeaders()`、映射 `data.images[].src||url`、去重），提示「云端解析受限，改用本地浏览器解析」；auth 直抛不降级
- [x] 真实云端联调修复（2026-10-12 真实密钥冒烟发现，五连修）：① 请求体改 `text/plain` 简单请求规避 OPTIONS 404 预检（原 `application/json` 触发预检被 404 拦截，解析被误降级、提交直接失败）；② `submit` 超时 30s→120s（真实云端首轮同步下载实测 62s）；③ 云端轮询完成分支加 `phase` 守卫，杜绝并发 tick 双发 `cloud-import` 任务；④ 入库前 `/api/query` 按来源地址换取真实 R2 链接（云端去重后 `results.r2_url` 指向不存在的新对象名会 404）；⑤ 去重幻影批次卡死修复——云端对全部已存储 URL 的 submit 返回 `results[].status='completed'` 且不生成批次任务（`/api/status` 恒为空、批次列表不可见），原逻辑无条件进云轮询导致永久卡住，现全部已完成时跳过轮询直接入库，另加 status 连续 5 次为空则跳过轮询的兜底

## 验证

- [x] `node --check` 改动的服务端文件；`cd view && pnpm typecheck`（TSC_EXIT=0）；改动文件 eslint 无新增错误（CloudWebImport 0 错，AlbumWebImport 2 错为基线旧债）
- [x] API：mock 云端 `/files/*.png` 调 `POST /cloud-import`（`verify_cloud_import_api.mjs` 32/32 绿：字段断言、origin/md5 双重去重、删除链路、4 项校验负例）
- [x] E2E 主链路（本地 mock 云端 9 端点 + CORS 头，`verify_cloud_import_ui.mjs` 27/27 绿）：模式切换、密钥 401、解析→提交→云端轮询→入库轮询→汇总、本地模式回归、自有后端请求不含密钥、console/pageerror 零报错；新增降级三断言（403→本地浏览器 cells=2、降级提示、auth 不降级）
- [ ] E2E 补充边界：轮询上限（150 次停止）、关闭弹窗卸载停表、本地模式抓取全流程冒烟（本地路径零改动，仅切换可见性已验证）
- [x] P-1 真实云端 UI 冒烟（2026-10-12 真实密钥 `smoke_cloud_real.mjs` **18/18 全绿**）：真实解析维基 41 图零降级、去重快路径（已存储 URL 跳过云轮询直接入库 skip=2）、云端轮询全路径（新 URL submit→status 轮询→入库 succ=2、check-imported 两条 origin 命中）、质询站降级承接（放行时直连成功，降级以 mock E2E 为准）、密钥零泄漏、console 零报错
- [ ] 提交：docs(spec) 与 feat(projects) 分离（排除 version.js/.buildver/view-next/node-compile-cache）

## 备注

- 本地网页导入逻辑（`AlbumWebImport.vue` 既有代码路径）禁改，仅允许模式包裹的模板级改动
- 云端 9 端点规格不变（parse/submit/status/batches/query/hash/health/process/process-pending），全端点 `?secret=` 查询参数鉴权（与云端首页 API 文档一致，POST 亦然）；响应字段以文档为准（`数量/链接`、`batch_id/results[].r2_url`、`completed/pending/failed`）
- 云端请求禁用 stores/axios（避免 Bearer 外泄与 10 秒超时误报）
- 本地验证栈：dev_env（mongo 27099 + server 25519 + mock 25520）+ vite 25518，账号 `boy/949389`；mock 云端规划端口 25521
