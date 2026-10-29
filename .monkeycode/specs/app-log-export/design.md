# 速存 APP 日志导出功能

Feature Name: app-log-export
Updated: 2026-10-29

## Description

在速存 APP（Android，`com.shequn.quicksave`）增加日志导出能力：采集最近 1 分钟内的操作日志与运行日志（含闪退），上传至后端，管理员可通过后台日志页按时间窗口查看与导出，用于分析 APP 异常原因。涉及三个端：Android APP（采集+导出+上报）、SQ 后端（日志存储+管理员鉴权接口+导出）、管理端前端（日志查看页+时间窗口选择+导出）。

## Architecture

```mermaid
flowchart LR
    A[速存 APP] -->|采集操作/运行日志| B[日志采集模块]
    B -->|合并并导出为文件| C[日志导出模块]
    C -->|上传日志文件| D[后端日志上传接口]
    D --> E[后端日志存储表 AppLog]
    F[管理端后台日志页] -->|管理员鉴权| G[后端日志查看/导出接口]
    G --> E
```

- **Android APP 端**：`LogCollector` 负责按最近 1 分钟窗口采集操作日志与运行日志（含未捕获异常即闪退记录），`LogExporter` 将窗口内日志合并为文件（JSON/CSV）并上传后端。
- **SQ 后端端**：新增 `AppLog` 模型与日志存储表，新增管理员鉴权的日志上传、列表查询、导出接口。
- **管理端前端**：新增后台日志页，提供时间窗口选择（默认最近 1 分钟）、日志列表查看与导出入口，受已有管理员鉴权保护。

## Components and Interfaces

### Android APP

- **LogCollector**：采集操作日志与运行日志，维护最近 1 分钟窗口（超窗丢弃），记录操作类型、来源、时间、结果；捕获未捕获异常，将异常类型、堆栈摘要、时间作为运行日志。
- **LogExporter**：将窗口内日志合并为统一文件格式，调用后端日志上传接口。
- 采集与上报通过现有 `ApiClient` 调用后端 `/api/admin/app-logs/upload`（管理员鉴权，APP 内置管理员 token 由用户首次登录管理员时下发）。

### 后端

- **AppLog 模型**：`app_log` 表，字段包括 `app_id`、`app_name`、`category`（`operation`/`runtime`/`crash`）、`content`（文本内容）、`created_at`、`time_window`。
- **日志上传接口**：管理员鉴权，接收日志文件，解析为结构化记录写入 AppLog 表。
- **日志查询接口**：管理员鉴权，支持时间窗口（默认最近 1 分钟，可指定更早窗口）过滤，返回日志列表。
- **日志导出接口**：管理员鉴权，按时间窗口导出日志为 JSON/CSV 文件。

### 管理端前端

- **后台日志页**：在 `AdminPage` 下新增日志页路由，含时间窗口选择器、日志列表、导出按钮，受 `ProtectedRoute`/管理员鉴权保护。
- 调用后端日志查询与导出接口，展示列表与导出结果。

## Data Models

### AppLog（后端 `app_log` 表）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer | 主键 |
| app_id | String(64) | APP 标识 |
| app_name | String(128) | APP 名称 |
| category | String(32) | operation 操作日志 / runtime 运行日志 / crash 闪退日志 |
| content | String(4000) | 日志正文 |
| created_at | DateTime | 采集时间（后端时间） |
| time_window | String(64) | 采集窗口描述，如 `recent_1m` 或指定时间段 |

## Correctness Properties

- 日志采集窗口固定为最近 1 分钟，采集与时间窗口查询不相互影响。
- 非管理员访问日志查看/导出接口必须鉴权失败。
- 时间窗口超出已采集范围时，接口返回实际可导出的范围，不返回 5xx。
- 日志文件格式（JSON/CSV）字段与后端 AppLog 字段一致。

## Error Handling

- **上报失败**：APP 保留已采集日志，返回可读错误提示，不丢弃日志。
- **导出范围为空**：后台展示空态提示，不展示错误。
- **鉴权失败**：后台隐藏日志入口或回到登录态。
- **后端时间窗口解析失败**：默认回退为最近 1 分钟窗口。

## Test Strategy

- Android 端：验证采集窗口为最近 1 分钟、未捕获异常被记为闪退日志、导出文件包含两类日志。
- 后端端：验证非管理员访问日志接口被拒绝；管理员按时间窗口查询与导出成功；超范围时间窗口返回实际范围。
- 管理端前端：验证日志页正常展示、时间窗口切换、导出按钮调用接口、空态提示。

## References

- `.monkeycode/specs/app-log-export/requirements.md` - 需求文档
- `/workspace/xhs/backend/app/models/api_log.py` - 现有日志模型参考
- `/workspace/xhs/backend/app/api/api_logs.py` - 现有 API 日志接口参考
- `/workspace/xhs/backend/app/api/admin.py` - 管理员鉴权接口参考
- `/workspace/xhs/android/app/src/main/java/com/shequn/quicksave/data/ApiClient.kt` - 现有 API 调用与主机切换参考
