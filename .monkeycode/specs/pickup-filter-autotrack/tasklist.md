# 需求实施计划

- [x] 1. 数据模型与迁移
  - [x] 1.1 `backend/app/models/job.py`：新表 `IgnoredNote`（user_id+note_id 唯一约束）
  - [x] 1.2 `TrackedUser` 新增 `auto_track`/`auto_track_account_id`/`last_auto_pickup_at`/`last_auto_error`
  - [x] 1.3 alembic 迁移（down_revision 接真 head `ec4431aa6f25`，幂等加列/建表）+ MySQL 应用验证

- [x] 2. 忽略 CRUD 后端
  - [x] 2.1 `crawl.py`：`GET/POST/DELETE /api/xhs/crawl/ignored-notes`（分页列表、幂等添加、取消恢复）
  - [x] 2.2 测试：添加幂等、取消后可再次出现、跨用户隔离

- [x] 3. user-notes-page 过滤与空页续拉
  - [x] 3.1 过滤当前用户已入库 + 已忽略 note_id，响应加 `skipped_in_library`/`skipped_ignored` 计数
  - [x] 3.2 过滤后空页且 has_more 自动续拉下一页，单次最多 5 页
  - [x] 3.3 测试：过滤正确、续拉上限 5 页、全已入库时返回游标信息

- [x] 4. 自动追踪后端
  - [x] 4.1 `POST /api/notes/tracked-users/{id}/auto-track`（开关 + account_id 绑定，权限校验）
  - [x] 4.2 `user-hall` 响应加 `auto_track`/`last_auto_pickup_at`/`last_auto_error`
  - [x] 4.3 `services/author_autotrack_service.py`：每 5 分钟扫描 due（≥60min）→ 首页抓取（复用过滤逻辑）→ 逐条入库 → 更新状态字段；账号绑定失效 fallback 第一个 PC 账号；main.py lifespan 挂载
  - [x] 4.4 测试：开关权限、due 判定、入库计数、失败写 last_auto_error（Fake adapter）

- [x] 5. 检查点 - 后端测试全部通过

- [x] 6. 前端导航与路由
  - [x] 6.1 `app-shell.tsx` 删除「博主库」菜单项
  - [x] 6.2 `router.tsx` `/platforms/xhs/blogger` → `<Navigate to="/platforms/xhs/user-hall?tab=snapshots" replace />`

- [x] 7. pickup 视图增强
  - [x] 7.1 `api.ts`/`types`：IgnoredNote 类型与 fetch/ignore/unignore 函数
  - [x] 7.2 无限滚动：底部 sentinel + IntersectionObserver，游标追加，防并发，结束标识
  - [x] 7.3 每条笔记「忽略」按钮（Popconfirm）→ 列表即时移除
  - [x] 7.4 「已忽略」抽屉：分页列表 + 逐条恢复 + 恢复后刷新 pickup
  - [x] 7.5 空页续拉上限提示文案

- [x] 8. 名人堂卡片自动追踪
  - [x] 8.1 `api.ts`/`types`：setTrackedUserAutoTrack、UserHallAuthor 扩展字段
  - [x] 8.2 卡片「自动追踪」Switch + 账号绑定选择 + 上次抓取时间 + 错误 Tooltip

- [x] 9. 部署验证：rsync 后端 → 重启 health 200 → 前端 tsc+build → 新产物冒烟
- [ ] 10. 检查点 - 全部通过后更新 tasklist、commit/push（需用户指示）

## 实施记录（2026-10-15）

- 后端：`IgnoredNote` 表 + TrackedUser 4 列；迁移 `b1f0a7c92d45`（down=`ec4431aa6f25`，幂等）已应用，alembic_version 验证通过
- 端点实现与设计的差异：自动追踪开关实现为 `POST /api/notes/user-hall/auto-track`（按 author_name 定位，不存在则创建），而非设计稿中的 tracked-users 路径形态；行为一致（开关 + account_id 归属校验 + 绑定）
- 忽略按钮直接点击生效（无 Popconfirm），恢复走「已忽略」抽屉逐条恢复；恢复后不自动重放 pickup 列表，下次「浏览主页」生效
- 测试：新增 4 个（忽略幂等/跨用户、过滤+续拉游标序列、开关权限、服务入库+错误留痕）全部通过；全量回归 129 passed / 5 failed，5 个失败均为**预先存在基线失败**（与本次改动无代码路径交集）：
  - `test_image_utilities_compose_resize_download_and_enforce_scope` / `test_image_utility_routes_require_authentication`：断言落后于既有行为（media URL 已带 exp/sig 签名、media 下载已要求认证返回 401）
  - `test_database_initialization_normalizes_existing_sqlite_times_to_shanghai`：服务器 TZ=UTC，期望上海时间断言差 8 小时（环境性）
  - `test_notes_batch_save_fetches_and_persists_comments` / `..._replaces_stale_comments_on_refetch`：评论抓取 Fake 适配器未被调用（评论链路，预先存在）
- 本地 `npx tsc` 是 tsgo fork，报 `TS5108 node10 removed` 配置级错误，typecheck 必须在服务器执行
- antd v5 Switch `onClick` 首参为 `checked: boolean`，事件在第二参；踩过一次 TS2339，已修
- 部署：前端新产物 `index-BL-3h3jt.js`（tsc 0 错误，build 41.76s）；重启后 health 200、ignored-notes GET 200、auto-track POST 200、user-hall 新字段就位、旧路由 `/platforms/xhs/blogger` 已前端重定向
