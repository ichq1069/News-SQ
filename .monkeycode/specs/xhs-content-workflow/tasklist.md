# Task List — xhs-content-workflow

## T1 热词卡止血与清理
- [x] 共用 `is_note_card` / 过滤 helper（pc/crawl/kw）
- [x] `keyword_collect_service` 跳过 hot_query/rec_query
- [x] `batch-save` 拒绝非法 raw，返回 rejected
- [x] 迁移/脚本清理 notes 中 model_type∈{hot_query,rec_query}

## T2 博主库与流向
- [x] `blogger_notes` 表 + alembic（create_all + `aa10b20c3d41` stamp 到 data DB）
- [x] `collect_author_notes` 改道写博主库（列表页直存）
- [x] `/api/blogger/*` 列表/采集/删除/加入内容库
- [x] 加入内容库快照复制 + 去重
- [x] 名人堂作者与 tracked_users 同步展示（collect 内 `_track_author`）
- [x] 前端 `/platforms/xhs/blogger` 博主库页 + 菜单

## T3 下载队列
- [x] retry 允许 pending 幂等
- [x] DownloadScheduler 常驻消费 pending
- [x] 全局 URL 去重
- [x] 队列页 pending 可重试、多任务并行

## T4 浏览器转存 R2
- [x] AssetTransferJob 模型与 API browser-transfer / ingest
- [x] 用户浏览器 multipart 上传通道
- [x] worker asset_transfer + Playwright 拉流 + r2-down
- [x] 图片库「浏览器转存所选」UI
- [x] `/assets/browser-fetch` 服务端 Playwright 后台任务

## T5 图片库多选与手动云存
- [x] gallery 默认多选、按笔记分组选中
- [x] 云存储所选 → cloud-mark API
- [x] 与 T4 转存按钮并列

## T6 操作日志
- [x] ApiLog 中间件全量 /api
- [ ] api_logs 扩展列（现有 endpoint/status/meta 够用，暂缓）
- [x] 1 天 + 100MB 清理任务
- [x] 后台日志查询 API `GET /api/logs` + 页面 `/logs`

## T7 发现页合并
- [x] discovery 双 Tab 迁入关键词采集
- [x] 旧路由跳转、隐藏菜单

## T8 过期图片刷新
- [x] refresh-url API + notes.assets 列表
- [x] 前端库视图 onError 调 refresh-url 并替换 src（浏览器拉流兜底）

## 执行顺序
T1 → T3 → T4 → T5 → T2 → T6 → T8 → T7

## 部署记录 2026-10-14
- 后端 `blogger_notes` + ApiLog 中间件 + `/api/blogger/*` 已上线，`xhs-all-in-one` active，`/api/health` 200
- 前端 `npm run build` 成功（`index-DMU4jubi.js`），静态服务 dist 200
- alembic 真库路径为 `sqlite:///./data/spider_xhs.db`；`backend/alembic.ini` 默认 URL 指向 `backend/app/storage`，迁移勿直接用该 URL，应用侧以 settings.database_url 为准
