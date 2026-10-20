# Pickup Filter & Autotrack Design

Feature Name: pickup-filter-autotrack
Updated: 2026-10-15

## Description

对 XHS 作者资产中心的增强：
1. pickup 视图列表过滤已入库与已忽略笔记，支持无限滚动加载；
2. 单条笔记忽略 + 已忽略抽屉恢复；
3. 名人堂作者卡片开启自动追踪，后台每小时抓取主页首页增量入库；
4. 左侧导航去掉「博主库」重复入口，旧路径重定向。

## Architecture

```mermaid
graph TD
  subgraph Frontend
    Menu[app-shell 菜单 仅名人堂]
    Hub[author-hub-page 三视图]
    Pickup[PickupView 无限滚动+忽略]
    Authors[AuthorsView 自动追踪开关]
    Drawer[已忽略抽屉]
  end
  subgraph Backend
    CrawlAPI[crawl.py user-notes-page 过滤]
    IgnoreAPI[ignored-notes CRUD]
    TrackAPI[tracked-users auto_track 开关]
    AutoSvc[author_autotrack_service 每小时]
  end
  DB[(MySQL ignored_notes / tracked_users 扩展)]
  Menu --> Hub
  Hub --> Pickup
  Hub --> Authors
  Pickup --> CrawlAPI
  Pickup --> Drawer
  Drawer --> IgnoreAPI
  Authors --> TrackAPI
  AutoSvc --> CrawlAPI
  CrawlAPI --> DB
  IgnoreAPI --> DB
  TrackAPI --> DB
```

## Components and Interfaces

### 后端

1. **新表 `IgnoredNote`**（`backend/app/models/job.py`）
   - `id`, `user_id`(FK users, index), `note_id`(String(128), index), `created_at`
   - `UniqueConstraint(user_id, note_id)`
2. **`TrackedUser` 扩展**
   - `auto_track: int default 0`（0/1）
   - `auto_track_account_id: Optional[int]`（FK platform_accounts，开启追踪时绑定）
   - `last_auto_pickup_at: Optional[datetime]`
   - `last_auto_error: Optional[str]`（Text，卡片展示用）
3. **忽略 CRUD**（`crawl.py`）
   - `GET /api/xhs/crawl/ignored-notes?page&page_size` → 分页列表（附 note 标题/封面尽力关联）
   - `POST /api/xhs/crawl/ignored-notes` body `{note_id}` → 幂等添加
   - `DELETE /api/xhs/crawl/ignored-notes/{note_id}` → 取消忽略
4. **`user-notes-page` 过滤增强**
   - 响应 items 过滤：当前用户已入库 note_id + 已忽略 note_id
   - 空页自动续拉：过滤后为空且 `has_more` 为真时继续请求下一页，单次调用最多 5 页
   - 响应新增 `skipped_in_library`、`skipped_ignored` 计数（调试/前端徽标用，可选）
5. **`user-hall` 响应扩展**：item 增加 `auto_track`、`last_auto_pickup_at`、`last_auto_error`
6. **自动追踪 API**：`POST /api/notes/tracked-users/{id}/auto-track` body `{enabled: bool, account_id?: int}`（开启时绑定账号）
7. **`author_autotrack_service.py`**
   - `check_due_authors()`：每 5 分钟由 BackgroundScheduler 调用；扫描 `auto_track=1` 且 `last_auto_pickup_at` 为空或距今 ≥60 分钟的 tracked_users
   - 对每个 due 作者：取绑定账号（失效则 fallback 该用户名下第一个 PC 账号；仍无则记 last_auto_error 跳过）→ 调用 user-notes-page 首页逻辑（含过滤）→ `_save_normalized_notes` 逐条入库（单条 try/except）→ 更新 `home_total`、`last_auto_pickup_at`、清空/写入 `last_auto_error`
   - `main.py` lifespan 中与 keyword_collect 同模式启动

### 前端

1. **`app-shell.tsx`**：删除「博主库」菜单项；「名人堂」不变
2. **`router.tsx`**：`/platforms/xhs/blogger` 改为 `<Navigate to="/platforms/xhs/user-hall?tab=snapshots" replace />`
3. **PickupView**
   - 列表底部 sentinel + IntersectionObserver 触发 `loadMore`（保留游标分页追加）
   - 每条笔记卡片操作区加「忽略」按钮（Popconfirm）
   - 顶部「已忽略 N」按钮打开 Drawer：分页列出已忽略项，逐条「恢复」；恢复后 pickup 列表可刷新
   - 加载中防并发；`has_more=false` 显示结束标识
4. **AuthorsView 卡片**
   - 操作区加 Switch「自动追踪」；开启时弹 Select 选绑定账号（默认当前用户名下第一个账号）
   - 追踪开启时显示上次自动抓取时间；`last_auto_error` 非空时 Tooltip/Tag 展示
5. **`lib/api.ts`/`types`**：`IgnoredNote`、`fetchIgnoredNotes`/`ignoreNote`/`unignoreNote`、`setTrackedUserAutoTrack`；`UserHallAuthor` 加 auto_track 字段

## Data Models

```python
class IgnoredNote(Base):
    __tablename__ = "ignored_notes"
    __table_args__ = (UniqueConstraint("user_id", "note_id", name="uq_ignored_user_note"),)
    id: int PK
    user_id: int FK users.id index
    note_id: str String(128) index
    created_at: datetime default shanghai_now

# TrackedUser 新增列
auto_track: int default 0
auto_track_account_id: Optional[int] FK platform_accounts.id
last_auto_pickup_at: Optional[datetime]
last_auto_error: Optional[str] Text
```

## Correctness Properties

1. 忽略与入库过滤均按 `(user_id, note_id)` 作用域，跨用户隔离。
2. `POST ignored-notes` 重复提交幂等（DB unique + 捕获冲突视为成功）。
3. 自动抓取仅保存「未入库且未忽略」笔记；单条保存失败不影响其余条目与周期状态。
4. 自动抓取失败写 `last_auto_error` 且保持 `auto_track=1`；成功清空 error。
5. 无限滚动串行加载：上一页未完成不发起下一页。
6. pickup 空页续拉单次上限 5 页，防止全已入库账号无限请求。

## Error Handling

- 忽略 CRUD：未登录 401；note_id 空 422；取消不存在的忽略返回成功（幂等）。
- 自动追踪开关：tracked_users 不存在或不属于当前用户 404；开启时 account_id 不属于当前用户 403。
- 自动抓取：账号 Cookies 失效/接口 502 → `last_auto_error` 记录摘要，下周期重试。

## Test Strategy

- 后端（追加 `tests/backend/test_api.py`）：
  1. 忽略添加幂等与取消后 user-notes-page 重新出现
  2. user-notes-page 过滤已入库+已忽略，空页自动续拉上限
  3. auto-track 开关权限与响应字段
  4. autotrack service：due 判定、入库计数、失败写 last_auto_error（Fake adapter）
- 前端：`tsc --noEmit` + `npm run build` 通过；UI 手工冒烟（无限滚动、忽略抽屉、开关）

## References

- [^1]: `.monkeycode/specs/library-hall-enhancements/design.md` 融合页结构
- [^2]: `backend/app/services/keyword_collect_service.py` 定时任务模式
- [^3]: `xhs/backend/app/api/platforms/xhs/crawl.py` user-notes-page/import 现状
