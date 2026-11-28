# APP Analytics Tracking

Feature Name: app-analytics-tracking
Updated: 2026-11-28

## Description

为管理端 APP（quicksave）与用户端 APP（gallery）提供统一埋点上报、服务端落库、PC 概览/趋势/明细统计。身份口径：绑定 QQ 的用户必为小程序用户，person_key 使用小程序 `uid`；管理端使用管理员 `user.id`；未登录回退 `device_id`。

## Architecture

```mermaid
flowchart LR
  subgraph clients [Android Apps]
    A1[Admin App AppAnalytics]
    A2[User App AppAnalytics]
  end
  subgraph backend [XHS Backend]
    B1[POST /api/app-analytics/events]
    B2[app_events table]
    B3[GET /admin/app-analytics/overview|trend|events|dictionary]
  end
  subgraph pc [SQ Admin PC]
    C1[Admin tab app-stats]
  end
  A1 -->|batch upload| B1
  A2 -->|batch upload| B1
  B1 --> B2
  B3 --> B2
  C1 --> B3
```

## Components and Interfaces

### Backend

- `backend/app/models/app_event.py` — `AppEvent` ORM
- `backend/app/api/app_analytics.py` — 公开 ingest + 管理端统计
- `main.py` include router

**Ingest** `POST /api/app-analytics/events`（无需登录，限流靠 app_id 校验）:

```json
{
  "app_id": "com.shequn.gallery",
  "app_name": "Gallery",
  "device_id": "uuid",
  "person_key": "mini:123",
  "app_version": "1.0.1",
  "events": [
    {"event_name": "album_open", "occurred_at": "ISO", "props": {"binding_id": 1}}
  ]
}
```

**Admin**（`get_current_admin`）:

- `GET /admin/app-analytics/overview?start&end` — 分应用 KPI
- `GET /admin/app-analytics/trend?start&end&app_id&days` — 按日序列
- `GET /admin/app-analytics/events?start&end&app_id&event_name&page&page_size` — 明细
- `GET /admin/app-analytics/dictionary` — 事件字典

### Android

- 两端各一份轻量 `AppAnalytics`：本地队列 + 定时/阈值批量上传
- Admin：生命周期 + 管理端操作
- User：生命周期 + 登录/相册业务；person_key=`mini:{uid}` 或 `device:{id}`

### Frontend

- Admin 菜单 `app-stats` + tab 内嵌 `AppStatsPanel`
- 概览卡片 + 趋势图（纯 CSS/SVG 折线，避免重图表依赖）+ 明细表

## Data Models

```text
app_events
  id PK
  app_id VARCHAR(64) index
  app_name VARCHAR(128) default ""
  event_name VARCHAR(64) index
  category VARCHAR(32) default "other"  -- lifecycle|album|admin|other
  person_key VARCHAR(128) index default ""
  device_id VARCHAR(64) index default ""
  app_version VARCHAR(32) default ""
  props JSON/Text default "{}"
  occurred_at DateTime index  -- 客户端事件时间
  created_at DateTime index   -- 服务端入库时间
  is_registered Int default 1 -- 字典命中
```

事件字典（代码常量，非表）：

| event_name | category | 中文名 | app 维度 |
|---|---|---|---|
| app_launch | lifecycle | 启动 | both |
| app_foreground | lifecycle | 回前台 | both |
| app_background | lifecycle | 进后台 | both |
| screen_view | lifecycle | 页面浏览 | both |
| login | album | 登录 | user |
| logout | album | 登出 | user |
| album_list_view | album | 相册列表浏览 | user |
| album_open | album | 打开相册 | user |
| image_view | album | 查看图片 | user |
| unlock | album | 解锁相册 | user |
| binding_create | admin | 创建绑定 | admin |
| binding_update | admin | 更新绑定 | admin |
| binding_delete | admin | 删除绑定 | admin |
| review_publish | admin | 审核发布 | admin |
| album_publish | admin | 相册发布 | admin |
| draft_publish | admin | 草稿发布 | admin |

## Correctness Properties

- 未登记 event_name 落库且 `is_registered=0`
- 空 event_name / 非法 app_id 整批 400
- DAU：`person_key` 非空时按 person_key 去重，否则 device_id；上海时区日界
- 统计接口仅 admin

## Error Handling

- ingest 校验失败 400 + detail
- 统计 401/403 走现有 deps
- 客户端上传失败保留本地队列，上限 500 条丢弃最旧

## Test Strategy

- `xhs/tests/backend/test_app_analytics.py`：ingest 校验、落库、overview/trend/events、未登记标记、权限
- Android：编译通过 + 关键埋点调用点存在
- 手工：PC 统计页空态/有数

## References

- `.monkeycode/specs/app-analytics-tracking/requirements.md`
- 现有 `AppLog` 操作审计（`/admin/app-logs`）保持独立，不与埋点混用
