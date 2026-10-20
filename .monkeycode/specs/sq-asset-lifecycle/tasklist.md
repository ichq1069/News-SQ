# 需求实施计划

- [x] 1. 数据模型与迁移
  - [x] 1.1 新增 alembic 迁移（down_revision=f7a2c9e41b05）：notes.deleted_at、note_assets.deleted_at 加索引，telegram_settings.video_auto_sync 默认 1；inspector 幂等加列（design: Data Models）
  - [x] 1.2 模型字段：Note.deleted_at、NoteAsset.deleted_at（nullable datetime + index），TelegramSetting.video_auto_sync（bool default True）
  - [x] 1.3 服务器跑迁移 alembic upgrade head 并确认 head（a3e8d1c57f26）

- [x] 2. AssetReaper 清理服务
  - [x] 2.1 r2_direct.py 新增 delete_object(key) -> bool（boto3，与 put 同 bucket/client）
  - [x] 2.2 telegram_sync.py 新增 delete_telegram_messages(db, asset_id) -> int：deleteMessage + 清理同步记录，失败容错记日志
  - [x] 2.3 新建 backend/app/services/asset_reaper.py：reaper_reap_asset / reaper_reap_note / reaper_is_r2_object_shared（R2 key 从 asset.url 解析、本地 unlink、共享 md5 跳过、CleanupResult 容错聚合）（requirements R1.1-R1.5、design 正确性 1/2）
  - [ ]* 2.4 单测 test_asset_reaper.py：本地 unlink、R2 删除/共享跳过、TG 删除、失败容错（mock boto3/telegram）

- [x] 3. 软删除与回收站后端
  - [x] 3.1 删除端点改软删：DELETE /api/notes/{id} 置 note+assets deleted_at（保留 tags/comments），DELETE /api/notes/{id}/assets/{asset} 置单资产（requirements R2.1/R2.2、design 2）
  - [x] 3.2 全部 Note/NoteAsset 主列表查询加 deleted_at IS NULL 过滤（grep select(Note 逐一：get_notes、douyin works/search、统计、名人堂、hub 预留）（正确性 3）
  - [x] 3.3 新建 backend/app/api/trash.py：GET /api/trash、POST restore（note 级联/asset 校验）、DELETE 彻底删、POST clear（返回成功失败计数）；main.py 注册 router（requirements R2.4-R2.8、design 2 表）
  - [x] 3.4 重采集与批量保存覆盖处接入 reaper：crawl.py:196、notes.py:1407 删旧资产前先 reap（requirements R1.6）
  - [ ]* 3.5 回收站端点测试：软删列表消失、恢复回归+关联保留、恢复被拒、彻底删调 reaper、清空计数
  - [x] 3.6 检查点 - 服务器跑全量回归，确保 5 failed=基线，如有疑问请询问用户（结果 6 failed：新增删除测试仍断言硬删，已改为软删+purge 语义并单测通过）

- [x] 4. 回收站前端
  - [x] 4.1 api.ts：fetchTrash / restoreTrashItem / purgeTrashItem / clearTrash 类型与函数
  - [x] 4.2 新建 pages/platforms/xhs/trash-page.tsx：笔记/资产 Tab、恢复/彻底删操作、清空（Popconfirm 说明同步删 R2 与 TG）
  - [x] 4.3 router.tsx 注册 /trash（顶层两壳共享）；app-shell 与 douyin-app-shell footerNav 加"回收站"
  - [x] 4.4 library-page 删除确认文案改"移入回收站"（单删+批量）
  - [x] 4.5 检查点 - 服务器 npx tsc --noEmit 与 npm run build 均为 0（TSC_EXIT=0、BUILD_EXIT=0，bundle index-DVQQDHrI.js；任务6更名文件待最终 build 再同步）

- [x] 5. 视频自动同步 Telegram
  - [x] 5.1 开关接线：telegram_sync 配置端点暴露 video_auto_sync，maybe_auto_sync 图片看 auto_sync、视频看 video_auto_sync（design 3 开关设计）
  - [x] 5.2 放开 4 处 image 过滤：_needs_sync、run_sync 查询、run_sync_background 查询、cloud_poller 自动筛选（requirements R3.1）
  - [x] 5.3 新增 _send_video（sendVideo + 超限/失败 fallback sendDocument、429 退避），_execute_batch 按 asset_type 分支（requirements R3.2）
  - [x] 5.4 前端 telegram-sync-page：文案改"图片与视频"、设置卡加视频自动同步开关、统计分类型（requirements R3.3/R3.5）
  - [ ]* 5.5 测试：_needs_sync 对 video 放开、分支调 _send_video（mock）、开关隔离（正确性 5）

- [x] 6. 更名社群（SQ）
  - [x] 6.1 前端文案：index.html title、app-shell logo、douyin-app-shell、login-page、settings、platform-select、coming-soon（design 4a 表）
  - [x] 6.2 后端标识：config.py app_name/api_title、main.py health service=sq-hub、tests/backend/test_api.py:17 断言同步（服务器实测 health 已返回 sq-hub）
  - [x] 6.3 运维文档：docker-compose/Dockerfile 注释与 container_name=sq-hub、config/*.yaml 头注释、README 项目名
  - [x] 6.4 MEMORY.md 唯一命名对照：XHS-RED→SQ-RED、XHS-DY→SQ-DY，STB 不变，保留判别顺序结构（requirements R4.7）
  - [x] 6.5 基础设施标识核查：spider_xhs 库名、/opt/xhs 目录、localStorage key、package.json name 未被改动

- [x] 7. 统管平台
  - [x] 7.1 后端 backend/app/api/hub.py：GET /api/hub/assets（join notes、双 deleted_at 过滤、平台/类型/云存筛选、分页）、GET /api/hub/notes；main.py 注册（requirements R4.4/R4.5）（冒烟：assets 4318、douyin 710、notes 1021）
  - [x] 7.2 api.ts：fetchHubAssets / fetchHubNotes
  - [x] 7.3 新建 pages/platforms/hub/hub-page.tsx：Tab1 媒体汇总（筛选+网格+跳转原平台）、Tab2 笔记列表（requirements R4.4-R4.6）
  - [x] 7.4 新建 HubShell 精简壳；router.tsx 顶层 /hub 路由；两壳 footerNav 加"统管平台"；platform-select 加常驻卡片（requirements R4.3、design 4b）
  - [ ]* 7.5 hub 端点测试：跨平台聚合、deleted 过滤、分页
  - [x] 7.6 检查点 - 服务器 tsc 与 build 均为 0（TSC_EXIT=0、BUILD_EXIT=0，bundle index-CaQiHB5V.js）

- [x] 8. 最终检查点 - 全量回归 5 failed=基线（结果 5 failed/141 passed=基线）；服务器重启后冒烟：软删→回收站恢复→彻底删观察 R2/TG 清理、/hub 聚合联动、health sq-hub、TG video_auto_sync 配置均通过

- [x] 9. 用户增补批次（回收站修复与统管增强）
  - [x] 9.1 修复清空回收站 500：asset_reaper.reaper_reap_note 补删 download_jobs（FK notes.id 1451 根因）；修复后实测 clear succeeded=7 failed=0
  - [x] 9.2 内容库图片库视图单图删除：GalleryView 卡片删除按钮+Popconfirm→deleteNoteAsset→移入回收站并刷新列表
  - [x] 9.3 内容库消费 ?note_id 参数：列表命中直接开详情，未命中 fetchSavedNote 单独拉取（配合统管跳转定位）
  - [x] 9.4 统管平台素材入口弹窗：卡片点击打开 Modal（大图/视频占位+笔记信息），含「打开对应平台笔记/删除素材/推送 STB 相册」按钮，不再直接跳转
  - [x] 9.5 统管平台单图删除与推送：deleteNoteAsset+列表移除；pushNotesToStb images 子集（note_id+单 url）+相册选择/自定义
  - [x] 9.6 统管壳菜单聚合不跳壳：HubShell 菜单改 /hub/* 前缀；router 注册 /hub/tasks|/hub/trash|/hub/models|/hub/logs|/hub/settings 复用既有页面；新建 hub-tasks-page（调度任务全平台 TaskCenterPage allPlatforms+下载队列小红书/抖音两 Tab）；TaskCenterPage 加 allPlatforms（fetchTasks 不筛平台+平台列+执行到期任务双平台）
  - [x] 9.7 检查点 - 服务器 tsc+build 均为 0（bundle index-u5lj78vm.js）；冒烟：batch-save 造数→hub notes 命中→单图软删后 assets 少 1 且 hub assets total 联动减 1→笔记软删后 hub notes 归 0→purge 200 db_removed=3（含 download_jobs 清理验证）→gone 404；trash clear 修后实测 200 无 1451

- [x] 10. 用户增补批次二（弹窗修复、多选批量、视频库）
  - [x] 10.1 修复统管弹窗按钮无反应：去掉 antd Image 嵌套 preview（手机端遮罩拦截点击），缩略图改原生 img+window.open；删除确认改 Modal.confirm（不依赖 Popconfirm 嵌套）
  - [x] 10.2 hub 资产多选与批量：AssetCollection 组件（checkbox 网格+全选本页）；批量删除（串行 deleteNoteAsset+确认）、批量云存（cloudMarkAssets asset_ids，服务端自动跳过已云存）、批量推STB（按笔记分组 pushNotesToStb images，跳过 stb_pushed 已推与无直链）
  - [x] 10.3 hub 已推STB筛选与标记：后端 /api/hub/assets 加 stb_pushed 参数（Note.stb_pushed_at）+ 序列化返回；筛选下拉"推STB不限/已推/未推"；卡片与弹窗显示"已推"标签；api.ts fetchHubAssets 加 stb_pushed、types HubAsset 加 stb_pushed
  - [x] 10.4 统管视频库 Tab：Tabs 加"视频库"（AssetCollection fixedType=video，video 标签显示首帧；复用多选/批量删除/云存/推STB；弹窗视频带 controls 播放）
  - [x] 10.5 内容库视频库视图（小红书/抖音两壳共用）：Segmented 加"视频库"；VideoGalleryView（视频网格+checkbox+单删/删所选+云存所选 asset_ids+导出直链 TXT/CSV）；当前视图统计同步
  - [x] 10.6 检查点 - 服务器 tsc+build 均为 0（bundle index-B2vCebnx.js）；冒烟：health sq-hub、hub stb_pushed=true 1939/false 2512（合计 4451 样本字段正确）、视频资产 155 个

- [x] 11. 多选增强：划拉框选与区间选
  - [x] 11.1 新建 hooks/use-drag-select.ts：useDragSelect（容器 mousedown/move/up 框选，命中 [data-ds-key] 相交卡片，Shift 拖拽=加选，拖后抑制 click）、rangeKeys（Shift 区间选按显示顺序取闭区间）、DragSelectOverlay 选框渲染
  - [x] 11.2 内容库 GalleryView（图片库）接入：点击/checkbox 设锚点，Shift+点击区间加选，拖动框选（替换式），Shift+拖动加选；双击预览保留
  - [x] 11.3 内容库 VideoGalleryView（视频库）接入：同图片库交互
  - [x] 11.4 统管 AssetCollection（媒体汇总+视频库）接入：Shift+点击卡片=区间选中（不打开弹窗），拖动框选（不触发弹窗），普通点击仍打开详情弹窗；工具条与内容库加操作提示
  - [x] 11.5 检查点 - 服务器 tsc+build 均为 0，线上 bundle index-UPx41GGd.js（hook 扩展名 .ts→.tsx 修复后构建通过）

- [x] 12. 用户增补批次三（去水印：小红书右下角站娘水印与抖音 playwm）
  - [x] 12.1 根因定位：采集/下载链路无任何去水印处理；小红书 CDN 图片 query 带 `|watermark/3/image/<b64>/position/right/bottom` 管道（pc.py _first_url 原样保留）→ 水印烧进下载文件；存量已转存 stbfile 的资产水印在像素层；抖音视频 play_addr 待数据确认（play vs playwm）
  - [x] 12.2 新建 services/url_clean.py：clean_media_url（去 |watermark 尾段 + /playwm→/play 防御）+ clean_media_urls
  - [x] 12.3 采集入口全接清洗：pc.py _first_url/_all_urls/_video_url、douyin normalize/adapter _first_url、keyword_collect_service _normalize_item（images+cover）、notes batch-save 入库（image/video url）、refresh-url fresh_urls、_collect_image_candidates 候选链
  - [x] 12.4 真机定位与验证（两轮部署）：真实数据无 |watermark 管道，水印主因是采集选中 !nc_n_webp_mw_1 变体（CDN 叠加右下角小红书水印）；用户示例同 ID 验证 mw_1 有水印、裸path/imageView2 无水印；清洗规则升级为重写 ci.xiaohongshu.com/…?imageView2/0/q/100!/format/jpg（去签名前缀尾两段、avatar 跳过、|watermark/playwm 保留）；服务端单测+HEAD 200+batch-save 端到端入库重写验证通过，服务 sq-hub 正常
  - [x] 12.5 存量策略：新采集/刷新链接即为无水印形态（refresh 已接入清洗）；已转存文件带水印的资产走"刷新图片链接+重新云存"换链重传；个别源文件被平台烘焙水印的图 URL 层无解（占比待观察）；测试笔记 wmtest_20261017 留库作验证样本

- [x] 13. 用户增补批次四（下载队列来源为空、cookie 过期判定过快）
  - [x] 13.1 根因定位：①来源=notes.source，batch-save 新建 Note（notes.py:1403）与名人堂存库（blogger.py:91）未赋 source→前端显示"-"；②cookie 检查 scheduler 每 2h 跑，adapter.get_user_info 把网络/风控/5xx 异常一律抛 RuntimeError，scheduler/accounts 手动检查任何异常直接置 expired 并发过期通知
  - [x] 13.2 来源补全：batch-save 新建 Note 补 source="batch_save"（已有空 source 回填）；名人堂存库补 source="hall_save"；download-queue-page sourceLabel 补中文映射（批量保存/名人堂保存）
  - [x] 13.3 cookie 误判修复：新建 services/cookie_health.py（is_auth_failure 正则分类认证失效、连续瞬时失败计数阈值 3）；scheduler _check_single_account：认证类→expired，瞬时类→保留原状态+status_message 记失败次数，连续 3 次（约 6h）才判 expired；accounts check_account 手动检查同规则（瞬时不改状态仅提示）
  - [x] 13.4 检查点 - 服务器部署成功（py_compile 5/5、TSC=0、BUILD=0 bundle index-tXmMVEYt.js、health sq-hub active）；batch-save 造数 fix4src1792219746 入库 source=batch_save 且 download_jobs.source=batch_save；账号状态 id=7/4/2 active，id=6/3 为修复前历史 expired（保留待用户重登）
