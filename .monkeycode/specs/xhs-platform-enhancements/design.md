
## 实施补记（2026-10-14）

### 已上线内容

- **STB 接收直链不重存**：`server/src/routes/parse.js` 新增 `selfHostedUrlCheck`（检测 site.url 与 storage.*.domain/publicUrl）；命中则 `storeXhsLink`（`linkOnly: true` 跳过 600ms 下载间隔）；未命中走 `storeXhsBackup`。
- **双侧记录**：STB `XhsReceiveRecord`（Mongo）+ `GET /xhs-import/receive-records`；XHS `push_records` 表 + push-notes 成功后写入 + `GET /notes/push-records`。
- **XHS 新表**（migration `b8c1e7a2f9d4`）：`push_records`、`download_jobs`、`keyword_collect_tasks`、`keyword_collect_runs`、`tracked_users`。
- **下载队列**：batch-save 建/复位 DownloadJob；`_run_note_jobs` 更新 running/done/partial；`GET /notes/download-jobs`、`POST /notes/download-jobs/{id}/retry`；前端 `download-queue-page`（重启残留 pending 显示为「中断」）。
- **名人堂**：`GET /notes/user-hall`（Note.author_name 全量聚合）+ TrackedUser 自动追踪（batch-save/keyword 保存）+ `GET /notes/authors/{name}/notes`；前端 `user-hall-page` 跳 `library?author=`。
- **关键词采集**：`keyword_collect_service`（APScheduler 每分钟 check_due，最小间隔 30 分钟，不推 STB）+ `/keyword-collect` CRUD/run-now + 前端 `keyword-collect-page`。
- **数据抓取用户主页**：`DataCrawlRequest.mode` 增加 `"user"`，`/data` 端点按主页 URL 分页 `get_user_notes_page` 至无更多或 max_notes；前端 Select 增加选项。
- **内容库筛选**：云存储/已推 STB 改为 Select 三态（全部/是/否）。
- **图片库导出直链**：GalleryView 增加 TXT/CSV 导出（勾选导所选，未勾选导当前页全部）。
- **图片工坊内容库选图**：Reference Picker 增加「内容库选图」Tab（分页笔记 + 图片网格点击选用）。
- **视频 R2**：`asset_downloader` 视频超时 600s；`cloud_poller` MAX_POLL_FAILURES 10→40（约 20 分钟）。
