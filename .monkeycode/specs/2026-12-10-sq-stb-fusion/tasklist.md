# Task List — QTB (sq-stb-fusion)

> 数据库变更（Mongo→SQL 等）另案后置；本清单按 design.md 执行。
> 全程默认不切生产流量；legacy 双部署保持可回滚。

## P0 骨架

- [x] P0.1 新建 `xhs/backend/app/qtb/` 包结构（routers/admin/fusion/stb 占位）
- [x] P0.2 `qtb_mode_config` 持久化与 `GET/POST /api/qtb/mode`（shadow|primary|legacy，默认 legacy）
- [x] P0.3 `POST /api/qtb/cutover`、`POST /api/qtb/rollback`、`GET /api/qtb/cutover/logs`（管理员权限）
- [x] P0.4 `GET /api/qtb/shadow/stats`、`GET /api/qtb/shadow/diffs` 骨架（空数据可返回）
- [x] P0.5 SQL 表 `qtb_mode_config` / `qtb_cutover_log` / `fusion_shadow_logs`（走既有启动补表或 create_all，不动 alembic 链）
- [x] P0.6 QTB 路由挂载进 FastAPI app，健康检查 `/api/qtb/health`
- [x] P0.7 单测：mode 默认 legacy、权限、非法值 400

## P1 STB 移植（188 endpoint，路径逐字对齐）

- [x] P1.0 移植总表：`server/src/routes/*.js` → `qtb/stb/routers/*.py` 对照清单（endpoint 级勾选）→ `stb-endpoints.md`（188 条）
- [x] P1.1 Mongo 模型层：24 个 model 的 PyMongo/MongoEngine 封装（集合名字段名不变）— 已建 `stb/db.py` 连接层，集合/字段名与 Mongoose 默认复数命名保持一致，按需访问
- [x] P1.2 鉴权中间件：Session/Cookie、Service-Token、与 STB 等价 — `stb/auth.py`（JWT HS256 + X-STB-Service-Token + 服务用户解析）
- [x] P1.3 `public.js` + `auth.js` 移植与测试 — 两文件全量完成（public 15 + auth 36 = 51 条；累计勾选 52 含 display）。新增存储层 storage.py/delete_image.py，删图与游客审核补齐
- [x] P1.4 `images.js` + `display.js` + `storageGroups.js` 移植与测试 — display(1)、images 除 zip 导入外全部、storageGroups(4) 全部完成（累计勾选 61）；zip 暂 501
- [x] P1.5 `admin.js` + `unified.js` 移植与测试 — unified(3) 全部；admin.js 全量 74 端：Phase A（用户5/邀请码4/统计1/通知3）+ Phase B（相册4/白名单/审核汇总/游客上传/重复上传2/访问申请）+ Phase C（images 13 实现 + push-notion 2 走 501）+ Phase D（agents CRUD 5/ai-chat 2/model-configs CRUD 4/link-entries 2/link-schedules 4/source-meta 1/telegram-original 2 实现；mini-channels/agents chat/model fetch+test/notion/smtp/zip-imports/import-batch/link-run/refresh-source 走 501）。新增 exif.py/phash.py
- [x] P1.6 `config.js` + `logs.js` + `oauth.js` + `parse.js` 移植与测试 — logs(4)、config(15，其中 8 条 501 stub)、oauth(4)、parse(25：config/check-imported/xhs-import config+commit+albums+receive+receive-records 实现，其余解析/爬虫/浏览器/云导入 501）。新增 xhs_url.py
- [x] P1.7 静态资源：`/uploads` 挂载 StaticFiles（目录 `qtb_uploads_dir`，默认 `/workspace/uploads`，可 `QTB_UPLOADS_ROOT` 覆盖）；与原 Express 一致提供文件直出，浏览器缓存见 upstream 反代
- [x] P1.8 `server/test` 用例翻译为 pytest 并通过 — shanghaiTime(11)、unified 工具函数(10)、xhsClient.notifyMiniReview(4) 全部翻译为 pytest；新增 `xhs_client.py`；补齐 shanghai_time 的 week/month/add/format

## P2 融合层

- [x] P2.1 `fusion/client.py`：进程内 STB service 调用封装 — push_notes/list_albums/unified_stats/album_views/album_stats 复用 STB 路由核心逻辑，读写同一 Mongo；`use_http=True` 回退 HTTP 对照
- [x] P2.2 `fusion/state.py`：推送状态权威源 + 旧标记只读兼容 — `current_mode/is_shadow/is_primary` 复用 qtb_mode_config；`mark_notes_pushed` 委托 stb_intermediate 单一写口；`legacy_pushed_note_ids` 只读 notes.stb_pushed_at
- [x] P2.3 `fusion/shadow.py`：影子记录写入与差异聚合 — `record/diff_equal/stats/zero_mismatch` + `observe_if_shadow`（仅 shadow 模式记录，异常吞掉不阻断 legacy）
- [x] P2.4 `fusion/media_base.py`：多基址解析与统一去重键 — `sq/stb_public_base/media_base/absolute_url/url_key/dedupe_key`，URL 归一化忽略 scheme/端口/query
- [x] P2.5 旁路接入：legacy 调用点挂钩影子（只增不改语义）— `services/unified/stb.py` 的 stats/album_views/albums 返回前 `_observe`，shadow 模式下进程内结果与 HTTP 结果对照落影子表
- [x] P2.6 单测：client 等价、shadow 落库、media_base 兼容旧 URL — `test_qtb_fusion.py` 15 用例全绿

## P3 数据校验与切换门禁

- [x] P3.1 Mongo 集合计数+抽样校验脚本 — `fusion/validate.py`：`collection_counts/sample_keys/snapshot/compare`，固定种子抽样、计数与主键前后比对
- [x] P3.2 契约回归套件：相册/小程序/App/SQ 后台关键路径回放 — `fusion/contract.py` 6 条用例（公开相册/用户相册/display/parse config/统计鉴权/查重鉴权），`run_contract` 回放断言状态码与关键字段
- [x] P3.3 影子指标视图接真实数据，达标规则（差异率=0）写入 cutover 前置校验 — `/api/qtb/shadow/stats` 增加 diff_rate/pass_gate/by_kind 分组
- [x] P3.4 `cutover` 在回归/影子未达标时返回 409 — 影子 mismatch>0 时 409 `shadow_mismatch`，`force=true` 覆盖并记审计日志

## P4 切换演练与上线（需环境就绪）

- [x] P4.1 staging：Shadow → Primary → Rollback → Primary 全流程演练 — `fusion/rehearsal.py::run_rehearsal` 五步脚本化，可人工/测试一键回放；CLI `python -m backend.app.qtb.fusion validate|compare` 提供数据快照比对；见 `p4-runbook.md`
- [ ] P4.2 生产影子观察，差异清零（需生产环境，按 runbook 执行）
- [ ] P4.3 管理员确认 primary，观察期回归（需生产环境）
- [ ] P4.4 观察期后下线旧 SQ/STB 进程，保留回滚开关（需生产环境）

## 依赖与后置

- [ ] DB 变更方案（若要做 Mongo→SQL）：另立规格，不在本清单执行
