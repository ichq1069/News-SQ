# Requirements Document

Feature: app-album-viewer  
Updated: 2026-11-27  
Status: **Draft — 待 ≤3 问确认后改码**

## Introduction

普通用户需要在 APP（`com.shequn.quicksave`）内浏览相册：部分相册仅 APP 可见、需扫码或既有权益解锁，并与小程序码/路径码体系联动。参考 ZONERAMA 直连/代理、图集图片 API、以及 PRD 中的权限与图集运营模型。

## Glossary

- **APP 端相册**: Android QuickSave 新增的普通用户相册浏览界面（非管理后台）。
- **仅 APP 相册**: 仅在 APP 展示/可进入的相册（小程序列表可隐藏）。
- **扫码解锁**: 通过渠道码 / 路径码 / 小程序码 scene 解锁或进入相册（复用或映射现有 unlocks）。
- **小程序联动**: 小程序码生成、path-map、scene-scan 与 APP 深链/扫码打开 APP 的桥接。
- **媒体加载**: 直连 CDN / 服务端代理降级、批量图片 API、缩略图与缓存策略（借鉴 ZONERAMA 文档）。

## Reference Borrowings（三文档可借鉴点）

| 来源 | 可借鉴 |
|------|--------|
| ZONERAMA_INTEGRATION | 直连→代理降级；`zonerama-status`；错误头/批量上传；photo API 配置化 |
| ZONERAMA_ALBUM_PHOTO_API | `album_photo_api` + `albumId` 拼接图片列表；分页/字段约定 |
| PRD | 权限点矩阵；图集等级；每日图集/密码；下载积分；审核态；与现有 `access_mode`/`unlock`/`privilege` 对齐 |

## Confirmed Decisions

| 议题 | 结论 |
|------|------|
| 观众档案时间排序 | **已实现**（见 `audience-archive-time-sort`，commit `1b50237`） |
| APP 相册范围与解锁 | **由 APP/后台管理侧配置定义**（管理员配置哪些相册仅 APP、如何解锁/权益） |
| 小程序联动 | **小程序为主 + APP 入口**：扫码仍进小程序；APP 自带相册页；仅 APP 相册在小程序提示「请用 App 打开」 |
| 借鉴文档范围 | **完整 PRD 运营模型**：权限点、图集等级、每日图集/密码、下载积分、审核态 + 媒体层直连/代理/配置化图片 API |

## Open Questions（≤3）

1. ~~APP 相册范围与解锁~~ → **由后台管理配置**
2. ~~小程序联动~~ → **小程序为主 + APP 入口**
3. ~~借鉴文档范围~~ → **完整 PRD 运营模型**

## Requirements（确认后）

### Requirement 1: 后台配置仅 APP 相册与权益

**User Story:** AS 管理员, I want 在后台定义哪些相册仅 APP、如何解锁, so that 运营可控。

#### Acceptance Criteria

1. WHEN 管理员配置相册为仅 APP，THE system SHALL 标记该绑定/相册仅在 APP 列表可见
2. WHEN 管理员配置解锁方式（扫码/广告/特权/每日密码/积分等 PRD 能力），THE system SHALL 按配置执行
3. WHEN 配置变更，THE system SHALL 对 APP/小程序列表即时或缓存 TTL 内生效
4. WHEN 未配置仅 APP，THE system SHALL 默认双端可见（与现状一致）

### Requirement 2: APP 相册浏览

**User Story:** AS 普通用户, I want 在 APP 内浏览有权限的相册与图片, so that 不打开小程序也能看内容。

#### Acceptance Criteria

1. WHEN APP 用户打开相册入口，THE system SHALL 展示其有权限的相册（含仅 APP）
2. WHEN 用户进入相册，THE system SHALL 按配置加载图片（直连优先、失败代理）
3. WHEN 用户无权限，THE system SHALL 展示引导（扫码/解锁/密码/积分），不暴露受保护原图
4. WHEN 相册为仅 APP，THE system SHALL 在小程序列表默认不展示原图入口，可显示「请用 App 打开」

### Requirement 3: 小程序为主扫码联动

**User Story:** AS 用户, I want 扫码仍能进小程序看公开/已解锁内容, so that 链路不被打断。

#### Acceptance Criteria

1. WHEN 用户扫渠道码/路径码/日期码，THE system SHALL 仍打开小程序对应页
2. WHEN 相册仅 APP，THE system SHALL 在小程序展示引导文案/按钮指向 APP
3. WHEN scene 上报，THE system SHALL 与 `scene-scan` 统计兼容
4. WHEN 用户已在 APP 解锁且 subject 可关联，THE system SHALL 按配置决定小程序是否同步可见（默认同 subject 同日）

### Requirement 4: 完整 PRD 运营模型（本迭代范围）

**User Story:** AS 运营, I want 权限点、等级、每日图集、积分与审核可用, so that 内容分发可控。

#### Acceptance Criteria

1. WHEN 后台配置权限点/图集等级，THE system SHALL 按矩阵过滤 APP/小程序可见性
2. WHEN 启用每日图集密码，THE system SHALL 校验密码后授权当日访问
3. WHEN 启用下载积分，THE system SHALL 在下载动作扣减/校验积分
4. WHEN 相册处于审核态，THE system SHALL 仅授权账号/管理员可见，普通用户不可见
5. WHEN 图片 API 可配置，THE system SHALL 支持 base + albumId 拼接与分页

### Requirement 5: 媒体加载

**User Story:** AS 系统, I want 图片加载稳定且可运维, so that 弱网/源站故障可降级。

#### Acceptance Criteria

1. WHEN 直连成功，THE system SHALL 优先直连 CDN/源站
2. WHEN 直连失败或需鉴权头，THE system SHALL 降级服务端代理
3. WHEN 运营需要，THE system SHALL 暴露源站状态探针（可选）
