# 中间库未来 7 天补录规划

Feature Name: intermediate-7day-plan
Updated: 2026-11-24

## Description

在既有中间库（`stb_intermediate_images`）之上，增加未来 7 天（含今天，上海时区）补录规划能力：

1. **查看**：按天分组展示计划补入条目（后台 + App 同一 API）。
2. **自动规划**：手动一键，或每日补入前自动；把未排期 pending 写入 `scheduled_day`，单日尽量填到 `batch_size`，同 `note_id` 尽量同天；可在设置中关闭每日自动。
3. **计划内换条目**：用另一条**未排期** pending 顶替某天计划；被换出条目回到未排期。
4. **改期 / 移出**：在 7 天窗口内改期，或清空 `scheduled_day` 移出规划。

不改写已 `scheduled_day` 的 pending；不改动 published/failed 条目排期逻辑之外的既有补入主流程。

## Architecture

```mermaid
flowchart TB
    subgraph clients [Clients]
        WEB[SQ 后台 intermediate-page]
        APP[App AdminScreen 中间库]
    end

    subgraph api [XHS Backend stb_admin]
        GET_PLAN[GET /stb-admin/intermediate/plan]
        AUTO[POST /stb-admin/intermediate/plan/auto]
        SWAP[POST /stb-admin/intermediate/plan/swap]
        RESCHEDULE[POST /stb-admin/intermediate/plan/reschedule]
        UNSCHEDULE[POST /stb-admin/intermediate/plan/unschedule]
    end

    subgraph service [stb_intermediate service]
        PLAN[plan_view / auto_plan / swap_item / reschedule_item / unschedule_item]
        PUBLISH[publish_due 定时补入]
    end

    DB[(stb_intermediate_images\nscheduled_day / status)]

    WEB --> GET_PLAN
    WEB --> AUTO
    WEB --> SWAP
    APP --> GET_PLAN
    APP --> AUTO
    APP --> SWAP
    APP --> RESCHEDULE
    WEB --> RESCHEDULE
    WEB --> UNSCHEDULE
    APP --> UNSCHEDULE
    GET_PLAN --> PLAN
    AUTO --> PLAN
    SWAP --> PLAN
    RESCHEDULE --> PLAN
    UNSCHEDULE --> PLAN
    PLAN --> DB
    PUBLISH --> DB
```

### 规划窗口

- 窗口 = `today .. today+6`（`YYYY-MM-DD`，Asia/Shanghai）。
- 查询：`status=pending AND scheduled_day IN window`，按 `scheduled_day` 升序，再按 `created_at, id`。
- 自动规划只动 `status=pending AND scheduled_day IS NULL`。

## Components and Interfaces

### 后端 Service（`xhs/backend/app/services/stb_intermediate.py`）

| 函数 | 职责 |
|------|------|
| `plan_window_days()` | 返回 7 天日期列表与 today |
| `plan_view(db)` | 一次查询返回 7 天分组 + 池内未排期计数 |
| `auto_plan(db, *, batch_size=None)` | 未排期 pending → 落库 `scheduled_day` |
| `swap_item(db, *, item_id, replacement_id)` | 计划内顶替；被换出 `scheduled_day=None` |
| `reschedule_item(db, *, item_id, day)` | 窗口内改期 |
| `unschedule_item(db, *, item_id)` | 清空排期，保持 pending |

### 后端 API（`xhs/backend/app/api/stb_admin.py`，均 `get_current_admin`）

| Method | Path | Body / Query | 响应要点 |
|--------|------|--------------|----------|
| GET | `/stb-admin/intermediate/plan` | 无 | `{today, days:[{day,label,count,items[]}], unscheduled_count, batch_size}` |
| POST | `/stb-admin/intermediate/plan/auto` | `{batch_size?}` | `{assigned, skipped, failed, days:[{day,count}]}` |
| POST | `/stb-admin/intermediate/plan/swap` | `{item_id, replacement_id}` | `{ok, affected_days:[..]}` |
| POST | `/stb-admin/intermediate/plan/reschedule` | `{item_id, day}` | `{ok, item_id, day}` |
| POST | `/stb-admin/intermediate/plan/unschedule` | `{item_id}` | `{ok, item_id}` |
| GET | `/stb-admin/intermediate/plan/pool` | `page,limit` | 未排期 pending 分页，供换图候选 |

设置扩展：`StbIntermediateSetting.auto_plan_enabled: int(0|1)` 默认 1；`get_settings`/`save_settings`/双端设置 UI 同步。

错误：HTTP 400 + 中文 `detail`；鉴权沿用既有 admin 依赖。

### SQ 后台（`xhs/frontend`）

- `src/lib/api.ts`：新增 `fetchStbIntermediatePlan`、`autoPlanStbIntermediate`、`swapStbIntermediatePlanItem`、`rescheduleStbIntermediatePlanItem`、`unscheduleStbIntermediatePlanItem` 与类型。
- `src/pages/admin/intermediate-page.tsx`：
  - 卡片「未来 7 天规划」：日期 Tab（今天…+6）+ 每日 count + 缩略图网格。
  - 操作：「自动规划」；条目「换图」「改期」「移出」。
  - 换图弹窗：从 `status=pending` 且非当天计划的池中选择（可复用列表接口 `status=pending` 分页，或 plan 响应附带的 `unscheduled` 预览列表）。

### App（`xhs/android`）

- `ApiService` / `Models.kt` / `QuickSaveRepository`：与后台同路径的 5 个接口。
- `AdminViewModel`：`plan` 状态、`autoPlan()`、`swapPlanItem()`、`reschedulePlanItem()`、`unschedulePlanItem()`。
- `AdminScreen` 中间库 Tab：增加「未来 7 天规划」Section：横向日期 Chip + 当日网格；长按/菜单：换图、改期、移出；顶部「自动规划」。

### 小程序（可选增强，本期非必须）

- `admin_album_upcoming` 可后续把 `intermediate` 按 `scheduled_day` 并入 7 天分组；本期不阻塞。

## Data Models

复用现有表，无新表：

```text
stb_intermediate_images
  status: pending | published | failed
  scheduled_day: 'YYYY-MM-DD' | null   # 规划落库字段（已有）
```

`plan_view` 条目序列化在 `serialize()` 基础上可补充 `day`。

### 自动规划算法

```text
pool = pending AND scheduled_day IS NULL ORDER BY created_at, id
groups by (album_id, note_id)  # 同笔记成组，组内保持 created_at
days = [today .. today+6]
for each day in days:
  remaining = batch_size - current_scheduled_count(day)
  while remaining > 0 and pool:
    take next group (or partial group if group size > remaining)
    assign scheduled_day = day
    remaining -= taken
  # 早期天优先；某天已因手工排期接近满时跳过或少填
return assigned/skipped/failed + per-day counts
```

约束：

- 不改已有 `scheduled_day`（含窗口外）。
- 单日目标 = `settings.batch_size`（请求可覆盖，1..200）。
- 同 `note_id` 尽量不拆天；若组大于剩余容量，允许拆组填满当天（组内连续）。

### 换条目算法

```text
load item (must pending, scheduled_day in window)
load replacement (must pending, scheduled_day is null OR != item.scheduled_day)
  # 若 replacement 已在其他规划日，视为把该日的一条移出再入今日——实现上：
  # 简化：replacement 必须 scheduled_day IS NULL（未排期池），避免静默抽空其他天
replacement.scheduled_day = item.scheduled_day
item.scheduled_day = None
commit
```

**决策**：replacement 仅允许 `scheduled_day IS NULL`（换图候选=未排期池）；从其他天挪入用 `reschedule` 显式操作。

### 每日自动规划钩子

- `StbIntermediateSetting` 增加 `auto_plan_enabled`（默认 `1`）与可选 `auto_plan_before_publish`（默认同开关）。
- `start_scheduler` 的 `_job` 在 `publish_due` **之前**：若 `auto_plan_enabled`，则调用 `auto_plan(db)`，再 `publish_due`。
- 手动 `POST /plan/auto` 始终可用，不受开关限制。
- 设置 API `PUT /intermediate/settings` 接受 `auto_plan_enabled`。

## Correctness Properties

1. **排期落库**：自动规划后，目标条目 `scheduled_day ∈ window` 且 `status=pending`。
2. **窗口外保护**：`scheduled_day < today` 或 `> today+6` 的 pending 不被 auto_plan 改写。
3. **换图原子性**：swap 在同一事务内完成两条更新，失败全回滚。
4. **状态门禁**：仅 `pending` 可参与 plan/swap/reschedule/unschedule。
5. **补入兼容**：`_due_rows` 逻辑保持「空排期或 `<= today` 才到期」；未来排期条目在到期前不被随机抽中。
6. **同笔记成组**：auto_plan 按 `(album_id, note_id)` 分组分配。
7. **并发**：swap/reschedule/unschedule 用 `SELECT ... FOR UPDATE` 或乐观更新（影响行数=1 校验），避免双写。

## Error Handling

| 场景 | 处理 |
|------|------|
| 非 admin | 401/403（既有依赖） |
| item 不存在 / 非 pending | 400「条目不存在或不可调整」 |
| replacement 不存在 / 非 pending / 已排期 | 400「请选择未排期的待补入图片」 |
| item_id == replacement_id | 400「不能与自身更换」 |
| day 非法或超窗 | 400「请选择今天起 7 天内的日期」 |
| auto_plan 无池 | 200，assigned=0 |
| 单条 DB 失败 | 计入 failed，继续其余；摘要返回 |
| STB/推送配置缺失 | 不影响 plan 只读接口 |

## Test Strategy

- **单元**（`xhs/tests/backend/`）：
  - `plan_view`：手工写入 7 天 + 窗外 + 未排期，断言分组与 count。
  - `auto_plan`：空池；刚好填满；同 note 成组；不改窗外；batch_size 上限。
  - `swap_item`：成功对换；replacement 已排期拒绝；非 pending 拒绝；自身拒绝。
  - `reschedule` / `unschedule`：窗口校验、状态门禁。
  - `publish_due` 回归：未来排期不入选、今天排期优先。
- **API**：admin 鉴权 401；五条路由注册与 400 路径。
- **手工**：后台/App 打开规划 → 自动规划 → 换图 → 改期 → 立即补入观察选中逻辑。

## Implementation Order

1. Service：`plan_view` / `auto_plan` / `swap` / `reschedule` / `unschedule`
2. API 五路由 + 测试
3. SQ 后台 UI + api.ts
4. App ApiService/ViewModel/AdminScreen
5. 部署后端 + 发布 App（按「直接更新部署」）
6. （可选）小程序 upcoming 按天并入中间库

## References

- `xhs/backend/app/services/stb_intermediate.py` — 现有入队、`_due_rows`、`update_schedule`、`publish_due`
- `xhs/backend/app/api/stb_admin.py:539+` — 中间库既有 admin API
- `xhs/backend/app/models/stb_intermediate.py` — `scheduled_day`
- `xhs/frontend/src/pages/admin/intermediate-page.tsx` — 后台中间库页
- `xhs/android/.../ui/admin/AdminScreen.kt` — App 中间库 Tab
- `xhs/miniprogram/pages/album-upcoming/album-upcoming.js` — 小程序未来内容（参考）
- `.monkeycode/specs/intermediate-7day-plan/requirements.md` — 需求
