# Task List

## Phase 1: XHS 后端云端接入

- [x] 1.1 `backend/app/services/r2down.py`：r2_enabled/submit_batch/get_status/query_r2_url（env 配置 + 超时 + ?secret=；修复路径含 ? 时密钥拼接）
- [x] 1.2 `backend/app/models/cloud_batch.py` + migration `c9d1a4f2e8b7`：cloud_batches 表
- [x] 1.3 `_run_note_jobs`：本地下载后，R2 配置时提交公网媒体 URL 到 r2-down
- [x] 1.4 `backend/app/services/cloud_poller.py`：APScheduler 30s 轮询，完成时 query 并更新 NoteAsset.url + 清理本地文件
- [x] 1.5 `POST /xhs/crawl/cloud-batch/{batch_id}/retry` 端点
- [x] 1.6 端到端验证：batch-save → 本地下载 → 提交 → 轮询完成 → url=R2 链接、local_path 清空、本地文件删除

## Phase 2: 部署与验证

- [x] 2.1 服务器 XHS unit drop-in `/etc/systemd/system/xhs-all-in-one.service.d/r2down.conf`（R2_DOWN_BASE/R2_DOWN_SECRET）
- [x] 2.2 真实 r2-down 验证（note 25 / asset 168 → `stbfile.wo58.cn/r2down/6f9d...webp`）
- [x] 2.3 py_compile 全部改动文件

## Phase 3: STB 风格对齐

- [x] 3.1 theme preset（dark/default/azir）themeColor → #1668dc，dark tokens 对齐 XHS（container #1f1f1f / layout #141414）
- [x] 3.2 settings.ts 默认 themeColor → #1668dc
- [x] 3.3 全局样式：滚动条 6px（dark thumb #434343）、`.card-hover` 上浮+主色描边+蓝色阴影；xhsimport 卡片挂载
- [x] 3.4 images 页网格视图（表格 ⇄ 网格切换、缩略图卡片 + 单张勾选、已选计数）
- [x] 3.5 vue-tsc --noEmit（TSC_EXIT=0）+ pnpm build（BUILD_EXIT=0）+ 部署 STB（DEPLOY2，线上资产含 1668dc / grid-card / card-hover 验证通过）

## Phase 4: 收尾

- [ ] 4.1 用户确认（任务清单与设计文档 review）
- [ ] 4.2 commit（等用户明确指示）
