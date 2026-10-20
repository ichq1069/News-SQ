# 需求实施计划

- [x] 1. 数据模型与迁移
  - [x] 1.1 `backend/app/models/job.py` 的 `TrackedUser` 新增 `home_total`（Optional[int]）与 `home_total_at`（Optional[datetime]）字段
  - [x] 1.2 生成 alembic 迁移（`down_revision` 接当前 head）并应用到 MySQL，验证 `tracked_users` 新列存在
  - [x] 1.3 为 `TrackedUser` 新字段编写模型级单元测试（home_total 可空默认 None）

- [x] 2. 后端 user-hall 扩展（design 卡片增强、correctness 1）
  - [x] 2.1 `backend/app/api/notes.py` `GET /api/notes/user-hall` 聚合时关联 `tracked_users.home_total`，响应新增 `home_total` 可空字段
  - [x] 2.2 `backend/app/api/platforms/xhs/crawl.py` `user-notes-page` 抓取成功后按 `author_id` 回写 `tracked_users.home_total/home_total_at`（静默失败）
  - [x] 2.3 为 user-hall 编写接口测试：含 home_total 与缺省 None 两种断言

- [x] 3. 主页笔记勾选抓取（design 选择性抓取、requirements R4）
  - [x] 3.1 `crawl.py` `user-notes-page` 响应新增 `home_note_total`（`data.user.notes_count`，可空）
  - [x] 3.2 新增 `POST /api/xhs/crawl/user-notes/import`：校验 items 1-200、前置统计 skipped、其余走 `_save_normalized_notes`、返回 created/skipped/failed/errors
  - [x] 3.3 为 import 端点编写测试：空列表 422、超 200 为 422、重复 note_id 去重、混合 created/skipped 计数（design correctness 2、3）

- [x] 4. 检查点 - 确保所有后端测试通过（4/4 passed）

- [x] 5. 前端 API 层（design 组件接口）
  - [x] 5.1 `frontend/src/lib/api.ts` 与 `types/index.ts`：user-hall item 增加 `home_total`、`user-notes-page` 响应增加 `home_note_total`、新增 `importUserNotes` 函数与类型

- [x] 6. 融合页 author-hub-page（design 融合页、requirements R2）
  - [x] 6.1 新建 `frontend/src/pages/platforms/xhs/author-hub-page.tsx`：Segmented 三视图骨架（authors/snapshots/pickup）+ 读取 `?tab=` 参数
  - [x] 6.2 `router.tsx`：`/platforms/xhs/user-hall`（默认 authors）与 `/platforms/xhs/blogger`（默认 snapshots）改指融合页
  - [x] 6.3 迁移原 `user-hall-page.tsx` 卡片墙到 authors 视图（含一键抓取与互跳）
  - [x] 6.4 迁移原 `blogger-page.tsx` 表格与采集表单到 snapshots 视图，接入 `author_id` 过滤（卡片点选联动），操作成功后刷新两个视图数据（design 正确性 4）

- [x] 7. 作者卡片信息增强（design 卡片、requirements R3）
  - [x] 7.1 卡片渲染 antd Avatar（`author_avatar` 有图用图、缺则昵称首字符）+ 昵称 + 笔记数（`home_total ?? "-"`）+ 已收录数 `note_count`
  - [x] 7.2 `home_total` 非空且 `note_count < home_total` 时展示「已收录/总数」进度文本

- [x] 8. 主页笔记勾选视图（requirements R4）
  - [x] 8.1 pickup 视图：账号选择 + 作者主页 URL 输入 + 分页浏览（`user-notes-page` 游标加载），列表复选框
  - [x] 8.2 「全选本页」与已选计数；已选 >200 拦截提示
  - [x] 8.3 「抓取所选」调用 import 端点，完成后 toast 展示 created/skipped/failed；失败保留已选状态可重试

- [x] 9. 作者笔记列表实时更新（design 实时更新、requirements R5）
  - [x] 9.1 `author-notes-page.tsx` 增加 15 秒轮询：卸载清理、`visibilitychange` 隐藏暂停/可见立即拉取，刷新保持页码与筛选，请求失败静默保留数据（correctness 5）

- [x] 10. 检查点 - 确保 `tsc --noEmit` 与 `npm run build` 通过（产物 index-Dr0-BkyB.js 已生效，health 200）

## 实施记录 2026-10-15

- MySQL `tracked_users` 经 ALTER 加列；alembic 迁移 `ec4431aa6f25`（down=`aa10b20c3d41`，幂等加列）已 upgrade 到 head
- 修复：Fake adapter 需 `__init__(self, cookies)`；迁移 down_revision 必须接真 head `aa10b20c3d41`（双 head 会导致启动崩溃）
- 冒烟：user-hall 返回 home_total=None（未抓取前）；import 路由 401 已注册；前端新产物 index-Dr0-BkyB.js
