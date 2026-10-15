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

## 部署记录 2026-10-14（续：T2/T6/T8 前端与 Telegram 联动）
- 博主库页 `/platforms/xhs/blogger`、日志页 `/logs`、发现页双 Tab 已并入本轮前端构建
- 图库 `cloudMarkAssets` / `browserTransferAssets` / `onError` refresh-url 已上线
- Telegram 同步规格 `xhs-telegram-sync` 见独立 tasklist；入库即存储与云存自动同步已挂接

## UI 补强 2026-10-14（内容库/草稿/名人堂）
- [x] 内容库服务端翻页（卡片/表格/图库，page/page_size，默认 24）
- [x] 卡片/表格批量：云存储所选、浏览器转存所选（单批次云存）、推送 STB 所选（相册选择）
- [x] 浏览器转存合并批次：ingest `submit_cloud=0` + 结束一次 cloud-mark；browser-fetch worker 单次 r2 提交
- [x] 草稿工坊/发布中心破图：`RefreshableImg` + `POST /notes/assets/refresh-by-url`（尾段匹配回写 Draft/Publish）
- [x] 名人堂主页 ID：user-hall 支持 `q`，作者页优先取笔记 `author_id`，展示完整 ID 并可外链主页
- [x] 博主库 ↔ 名人堂：双向入口；博主行显示名人堂追踪/主页识别标签，可进作者页/主页
- [x] 图库每图显示来源标签（云存R2 / 本地 / 小红书 / 域名）
- 构建 `index-23LDYVA1.js`，tsc 通过，`/api/health` 200

## 404/翻页修复 2026-10-15
- [x] DB 连接池扩容：SQLite QueuePool 32+64（默认 5+10 耗尽导致媒体端点挂起）
- [x] /api/files/media/{file} 改 async，避开 anyio 线程池饿死
- [x] cloud_poller：R2 不可达且无 md5 时不覆盖 url/不删本地；云存成功后清空 local_path；轮询清陈旧 local_path
- [x] telegram_sync _asset_source_url：本地文件不存在时回退 asset.url
- [x] 发现页空态：当前页全已保存且 has_more 时提供「加载下一页」
- 构建 index-BZfxExz8.js；media/公网 200；无 QueuePool/媒体 404 新报错

## SQLite → MySQL 迁移 2026-10-15（锁表问题止血）
- [x] 停服前备份：`/www/backup/xhs_db_backup_20261015_055927/`（spider_xhs.db 5423104B integrity ok 34 表 + default.yaml.bak）
- [x] MySQL 5.7.44（宝塔）建库 `spider_xhs` utf8mb4_unicode_ci；账号 `spider_xhs` 密码 `xhs_Mm949389_2026`（root 密码用户提供）
- [x] 迁移脚本 `/tmp/xhs_migrate_sqlite_to_mysql.py`：Base.metadata.create_all + 按表 INSERT；必须 `SET FOREIGN_KEY_CHECKS=0`（字母序插表会被 FK 1452 拦）
- [x] 34 表 5423 行 ALL TABLES MATCH（notes 328 / note_assets 1723 / users 3）
- [x] `config/default.yaml` type: sqlite→mysql，mysql_password change_me→真实值；备份 `default.yaml.bak2`
- [x] 重启验证：health 200、登录/notes/assets/search/telegram-history/files-media 全 200、api_logs 重启后新增（写入落 MySQL）、SQLite mtime 不再变化
- 回滚路径：停服 → 用备份 db 覆盖 `data/spider_xhs.db` → yaml type 改回 sqlite → 重启

## 下载计数/未命名记录/破图修复 2026-10-15
- [x] 下载队列 0/N：根因是 `downloaded` 只计本次新下载，已有 local_path 或云存后清路径的资产不计数；`_run_note_jobs` 结束改按资产实况重算（local_path 或 cloud_marked_at 非空即成功），历史 161 条 job 已重算
- [x] 关键词采集空标题/无图：`_normalize_item` 未解包搜索卡 `note_card`；已修（merge note_card/note），25 条未命名笔记从 raw_json 回填标题+补 156 个 NoteAsset 并排队下载，剩 2 条源数据无标题用内容摘要回填
- [x] 草稿工坊无图：`batch_create_drafts` 不拷贝源素材；已补（url/local_path/sort_order），draft 1/3/4/5 共补 20 条 DraftAsset
- [x] 破图 refresh 增强：`_refresh_note_asset_core` 在 raw_json 候选前先 re-detail 拉新签名 URL（note detail 风控期间静默跳过，恢复后自动生效）
- [x] 脏数据清理：空 url NoteAsset/DraftAsset 各删 1 条
- [x] 验证：untitled=0、notes 无资产=0、新 job 计数 15/15·9/9·3/3、草稿 3/4/5 图 r2down GET 200、无新报错
- 已知不可恢复：note 1/7 等 10-13 老笔记页面已删除且图未云存（xhscdn 签名过期 403），draft 2 与相关 publish assets 为死链，重新从内容库发送新草稿即可获得好图

### P0 修复：发布中心 immediate 模式永远 pending（2026-10-15）

**现象**：草稿工坊「立即发布」/发布中心重试创建的 job 永久停在 pending（历史积压 5 条，10-13~10-14）。

**根因**：
- `drafts.py send_draft_to_publish` 创建 pending job 后无执行调用
- `scheduler_service.run_due_publish_jobs` 只消费 `publish_mode == "scheduled"`
- `_run_one_due_publish_job` 只认 `upload_status == "uploaded"` 资产，而 drafts 创建的资产全是 pending，无人执行上传步骤

**修复**（4 文件，补丁标记 `xhs-publish-immediate-fix-v1`，备份 `*.bak-publish-fix`）：
- `scheduler_service.py`：`_run_one_due_publish_job` 执行前将 pending 资产经 Creator API 上传（复用 adapter，单张失败记 upload_error 并跳过，全部失败才终止）；新增 `run_one_publish_job_now(job_id)`（独立 session、异常收敛为 job failed）与 `spawn_one_publish_job`（守护线程触发）
- `drafts.py`：`send_draft_to_publish` 在 immediate 且 pending 时 spawn 执行
- `publish.py`：`retry_publish_job` 对 immediate job 重试后 spawn 执行（scheduled 仍走调度器）
- `auto_tasks.py`：自动任务创建 publish_job 后 spawn 执行

**验证**：
- 服务重启 health 200，语法 ast 通过
- 积压清理：job5/4 → failed（xhscdn 签名过期资产上传 403，upload_error 已记录）；job2/3 → failed（创建时未选账号，Account not found）；pending 清零
- scheduled 模式同步受益（资产上传缺口一并修复）

### R2 直传 + Telegram 加固（2026-10-15）

**R2 直传（参考 STB oss.js uploadToR2）**：
- 新增 `services/r2_direct.py`：boto3 S3 兼容直传，endpoint `https://{account_id}.r2.cloudflarestorage.com`，region auto，key=`xhs/{本地文件名}`，publicUrl 与 STB 同桶同域（stbfile.wo58.cn）
- `config.py` 新增 `r2_account_id/r2_access_key_id/r2_secret_access_key/r2_bucket/r2_public_url`（env 注入，不落 yaml）
- `notes.py _submit_cloud_assets` 改为：直传可用时逐个上传并同步标记（url 改写、清 local_path、cloud_marked_at、md5、删本地文件）；失败资产回退 r2-down submit_batch
- `cloud_poller.py` 抽出 `mark_notes_cloud_ready(db, note_ids)` 供直传复用（note 级聚合打标逻辑不变）
- 凭证经 systemd drop-in `xhs-all-in-one.service.d/r2direct.conf`（600）从 STB mongo storage.r2 注入；boto3 装入 /opt/xhs/venv
- 验证：put_local_media 上传 → stbfile 公网 GET 200；asset 649 走 _submit_cloud_assets 直传成功（url 改写/清 local/打标）

**Telegram 加固**：
- 移除 `telegram_sync.py` `_SEED` 硬编码 bot token（真实 token 泄露源）；DB 加密 token 不受影响
- 新增 `_scrub/_scrub_with_token`：test_connection、sendPhoto、下载异常信息统一脱敏 bot token
- `file_proxy_url` 接入图片下载路径（此前仅存库未使用）：下载优先 file_proxy_url，回退 proxy；API 调用仍走 proxy
- 群组切换：前后端已具备（设置页 Chat ID + PUT /settings/telegram），无需新代码
- 验证：test_connection ok（Tkimg_bot / 特控自动图床存储），token 从 DB 解密正常

### TG 群单选 + 内容库按键 + 发布链路排障（2026-10-15）

**Telegram 群 Chat ID 单选**：
- GET chat-candidates 不可行：bot webhook 独占 update 队列（teleup.wo58.cn），getUpdates 被拒
- 改为 `POST /api/settings/telegram/resolve-chat`（`ChatIdPayload`）：getChat 校验群 ID → 返回 id/title/type；非 group/supergroup/channel 报 422
- 前端 `telegram-sync-page.tsx`：AutoComplete + localStorage 候选（最多20）+「验证并加入」按钮；`api.ts` 加 `resolveTelegramChat`
- 验证：真实群返回特控自动图床存储/supergroup；假 ID 422 "chat not found"；重启后 Bearer 认证冒烟通过

**内容库按键优化**：
- `library-page.tsx` 4 按钮（资产级云存/浏览器转存 + 笔记级对应）加 Tooltip 区分：云存储所选=服务端直传 R2（已有本地文件）；浏览器转存所选=浏览器代抓源图（403/签名过期时）
- 资产级「浏览器转存 R2」改名「浏览器转存所选」

**图一发布失败链路修复（job6 → published）**：
- 指纹路径：`xhs_creator_util.py` `_CREATOR_RAP_TPL_PATH` 改 `_STATIC_DIR` 直拼（原跨目录拼接致重复 `xhs_utils/xhs_creator/xhs_utils/...`）；hex len 872 验证通过
- ds 签名超时：`xhs_core/dsl.py` `DsFetcher._fetch` timeout 改 `(5,15)` 并加重试 3 次（as.xiaohongshu.com 偶发 >8s 慢响应，curl -4 实测 1.37s 通）
- code=-1 边缘拒绝：`creator_api_adapter.py` `_post_uploaded_image_note` 补 SDK 同款重试（3 次、间隔 5s；`apis.post_note` 原有重试只覆盖非上传路径）
- 真实响应曾为 406 `{"code":-1,"success":false}`（无 msg）：与 privacy/rap 头无关；对照实验极简文案被拒、原文案重试后 200 通过——概率性边缘拒绝，重试有效
- job6 最终发布成功：note id `6ad088590000000018011ebd`，已回填 status=published/external_note_id/published_at（避免重发重复笔记）
- 后端已重启加载补丁；前端产物 `index-Bx8kwtsc.js`（tsc+build 通过，含 resolve-chat UI）
- 验证：login→resolve-chat Bearer 200；假 ID 422；health ok

### 安全加固三项（2026-10-15，用户决策后执行）

**媒体端点签名（/api/files/media）**：
- 新增 `backend/app/core/signed_url.py`：HMAC-SHA256(secret_key, file:exp)，默认 7 天、硬上限 30 天
- `files.py download_media` 校验：有效 sig 放行，否则 401；白名单 `wx_pay.png/zfb_pay.jpg`（公开收款码，当前文件不存在、纯占位）
- 8 处 URL 生成点全部签发：files.py 3 处、drafts.py 展示、notes.py 展示/download_url/submit_url（r2-down 用）、crawl.py push 展示（XHS_MEDIA_BASE 绝对地址）、telegram_sync.py（TG 公网拉取）
- **不签**：drafts.py publish job 的 `PublishAsset.file_path`（adapter `_resolve_file_data` 本地读依赖裸路径）
- 前端无需重建：仅 library-page startsWith 判断 + settings 收款码硬编码（白名单覆盖）
- 冒烟：nosig=401、signed=200、假/过期 sig=401、notes API 200

**密钥权限**：
- unit 明文 `SECRET_KEY`/`STB_PUSH_SECRET` 移入 `xhs-all-in-one.service.d/secrets.conf`（600），unit 仅留非敏感 Environment；daemon-reload + restart 后 health/login 正常
- `/opt/stb/server/.env`（挂载进 stb-app-1 容器，容器内 root 可读）chmod 600

**图片广场 500→403**：
- STB `server/src/routes/images.js:94`：`site.gallery=false` 时 `res.status(500)` 改 403；已 scp 部署目录 + docker cp 进容器 + 重启 stb-app-1
- 冒烟：POST /api/images gallery 关闭返回 403 + 业务提示

**MySQL 3306**：用户决策保持监听 `*`，不改。
