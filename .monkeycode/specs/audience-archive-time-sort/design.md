# Design Document

Feature: audience-archive-time-sort  
Updated: 2026-11-27

## Overview

在微信用户列表与统一档案搜索上增加 `sort`/`order` 查询参数；前端观众档案筛选区增加排序 Segmented。

## Data Model

无新表/新列。排序字段：

| sort | `/wechat/users`（内存分组） | `/wechat/audience`（SQL） |
|------|---------------------------|---------------------------|
| `last_seen` | `item["last_seen_at"]` | `UnifiedUser.last_seen_at` |
| `first_seen` | `item["first_seen_at"]` | `UnifiedUser.created_at` |

`order=asc|desc`；空时间戳在 `users` 内存排序中按空串参与（`or ""`）。

## API

### `GET /wechat/users`

Query: `keyword`, `channel`, `binding`, `page`, `page_size`, **`sort=last_seen|first_seen`**, **`order=asc|desc`**

- FastAPI `Query(pattern=...)` 非法值 400
- 默认 `last_seen` + `desc`
- 仍经 `attach_uids_to_users` 附加统一 uid

### `GET /wechat/audience`

Query: `q`, `page`, `page_size`, **`sort`**, **`order`**

- `sort=first_seen` → `UnifiedUser.created_at`
- 其余 → `UnifiedUser.last_seen_at`
- tie-break：`UnifiedUser.id` 同向
- 列表项新增 `first_seen_at`（`_iso(user.created_at)`）

## Backend Touchpoints

- `backend/app/services/wechat/users.py` — `list_users(..., sort, order)`
- `backend/app/services/unified/audience.py` — `list_audience(..., sort, order)`；items 加 `first_seen_at`
- `backend/app/api/wechat/notify_router.py` — `GET /users` 透传
- `backend/app/api/wechat/audience_router.py` — `GET /audience` 透传

## Frontend Touchpoints

- `lib/api.ts` — `fetchWechatUsers` / `fetchWechatAudienceList` 增加 `sort`/`order`
- `types/index.ts` — `WechatAudienceListItem.first_seen_at`
- `pages/wechat/users-page.tsx` — 状态 `sort`/`order`；Segmented；`useEffect` 依赖；档案搜索带参；表格「建档时间」列

## Tests

- `test_wechat_users.py`：`sort=first_seen`/`last_seen`、`order` 升降序
- `test_unified_audience.py`：`list_audience` 按 `created_at`/`last_seen_at` 排序

## Non-Goals

- 不改档案内记录表排序
- 不新增 CSV 导出排序
- 不做列头一键 sorter 与服务端分页联动（可后续加）
