# Requirements Document

## Introduction

在 SQ 社群 SQ 项目的速存 APP（Android，`com.shequn.quicksave`）增加日志导出能力：采集最近 1 分钟内的操作日志与 APP 运行日志（包括闪退），以便管理员分析出现原因。日志由 APP 采集并上传至后端，后端以管理员鉴权接口提供查看与导出，管理员可在后台查看页按时间窗口查看、导出日志。

## Glossary

- **APP 操作日志**：速存 APP 执行的用户操作产生的结构化日志，含操作类型、触发来源、时间、结果等字段
- **APP 运行日志**：APP 运行过程中的运行日志，包括未捕获异常（闪退）记录，含日志级别、日志内容、异常栈摘要、时间等字段
- **时间窗口**：由管理员手动指定的日志时间查询区间，默认最近 1 分钟，可改为更早的固定窗口
- **日志导出**：按管理员指定时间窗口，将日志以文件（如 JSON/CSV）形式导出
- **日志存储**：后端持久化的日志记录，按 APP 标识与时间归档

## Requirements

### Requirement 1：APP 采集操作日志与运行日志

**User Story:** AS 速存 APP，I want 采集最近 1 分钟内的操作日志与运行日志（含闪退），so that 管理员能够基于这些日志分析 APP 异常原因。

#### Acceptance Criteria

1. WHEN APP 运行, the System SHALL 在内存中持续采集操作日志与运行日志，采集窗口为最近 1 分钟
2. WHEN 发生未捕获异常（闪退），the System SHALL 将异常信息（异常类型、堆栈摘要、时间）作为运行日志记录
3. WHEN 操作发生，the System SHALL 记录操作类型、触发来源、时间与结果
4. IF 运行日志累计超过 1 分钟窗口, the System SHALL 只保留窗口内的记录
5. WHEN 操作日志或运行日志为空, the System SHALL 仍可正常上报，不因空数据导致上报失败

### Requirement 2：APP 导出日志并上传后端

**User Story:** AS 速存 APP，I want 将采集到的日志导出为文件并上传至后端，so that 日志可进入管理员可查看的范围。

#### Acceptance Criteria

1. WHEN 管理员在 APP 触发日志导出, the System SHALL 将当前窗口内的操作日志与运行日志合并为文件并上传至后端日志上传接口
2. WHEN 上报失败, the System SHALL 保留已采集日志不丢弃，并在上报失败时返回可读的错误提示
3. IF 上报成功, the System SHALL 通知管理员日志已上传

### Requirement 3：后端日志存储与管理员鉴权

**User Story:** AS 管理员, I want 通过管理员鉴权接口查看与导出日志, so that 只有管理员能访问日志数据。

#### Acceptance Criteria

1. WHEN 非管理员访问日志查看/导出接口, the System SHALL 拒绝并返回鉴权失败
2. WHEN 管理员访问日志查看接口, the System SHALL 返回指定时间窗口内的日志列表
3. WHEN 管理员访问日志导出接口, the System SHALL 按指定时间窗口导出日志文件
4. WHEN 管理员指定的时间窗口超出已采集范围, the System SHALL 返回实际可导出的范围（不抛 5xx）

### Requirement 4：后台查看页与时间窗口选择

**User Story:** AS 管理员, I want 在后台查看日志并按时间窗口查看、导出, so that 管理员可针对异常时段定位 APP 问题。

#### Acceptance Criteria

1. WHEN 管理员进入后台日志页, the System SHALL 展示日志查看与导出入口
2. WHEN 管理员选择时间窗口, the System SHALL 以该时间窗口过滤日志展示
3. WHEN 管理员点击导出, the System SHALL 调用后端导出接口并展示导出结果
4. WHEN 日志页为空, the System SHALL 展示空态提示，不展示错误
5. IF 管理员鉴权失败, the System SHALL 回到登录或隐藏日志入口

## Non-functional Requirements

- **采集窗口**：固定最近 1 分钟，不随时间窗口变化
- **安全性**：日志查看与导出接口仅对管理员开放，非管理员访问须鉴权失败
- **可扩展性**：日志采集与导出逻辑与具体操作类型解耦，新增操作类型不影响采集逻辑
- **可维护性**：日志采集与上报、后端存储与查询、后台展示分模块，各自独立演进

## Constraints

- 日志采集在 APP 端进行，时间基准为 APP 本地服务器时间（后端时间），保证 APP 与后端时间一致
- 日志导出文件格式统一（JSON 与 CSV 均支持），字段保持一致
- 后台日志页保留已有后台鉴权与布局约定，不破坏既有管理端结构
