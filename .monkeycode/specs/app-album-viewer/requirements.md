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
| 观众档案时间排序 | **已实现**（见 `audience-archive-time-sort`） |
| APP 相册范围 | **待问** |
| 解锁与权益 | **待问** |
| 小程序联动方式 | **待问** |

## Requirements（草案）

### Requirement 1: APP 相册列表与详情

**User Story:** AS 普通用户, I want 在 APP 内浏览相册与图片, so that 不打开小程序也能看内容。

#### Acceptance Criteria

1. WHEN APP 用户打开相册入口，THE system SHALL 展示有权限的相册列表
2. WHEN 用户进入相册，THE system SHALL 加载图片列表（优先直连/缓存，失败可代理）
3. WHEN 相册标记为仅 APP，THE system SHALL 在 APP 可见、小程序默认不可见（待确认策略）
4. WHEN 用户无权限，THE system SHALL 展示引导（扫码/解锁/提示），不暴露受保护原图 URL

### Requirement 2: 解锁与扫码

**User Story:** AS 用户, I want 扫码或完成既有解锁后能在 APP 继续查看, so that 权限与小程序一致。

#### Acceptance Criteria

1. WHEN 用户已通过小程序/广告/特权解锁，THE system SHALL 允许 APP 查看对应相册（待确认是否同一天额度）
2. WHEN 用户扫渠道码/路径码/日期码，THE system SHALL 可唤起 APP 或小程序（待确认）
3. WHEN 仅 APP 相册被扫入，THE system SHALL 写入可归因的进入记录（优先复用 scene-scan / unlocks）

### Requirement 3: 与小程序联动

**User Story:** AS 运营, I want 从后台生成小程序码/路径码并引导到 APP 相册, so that 获客链路完整。

#### Acceptance Criteria

1. WHEN 路径生成器/渠道码关联仅 APP 相册，THE system SHALL 能配置跳转目标（小程序 page 或 APP 深链）
2. WHEN 小程序侧对仅 APP 相册展示入口，THE system SHALL 按配置隐藏或显示「请用 App 查看」
3. WHEN scene 上报，THE system SHALL 与现有 `scene-scan` 统计兼容

### Requirement 4: 加载与权限（借鉴文档，范围待确认）

**User Story:** AS 系统, I want 图片加载可配置且权限可运营, so that 性能与合规可控。

#### Acceptance Criteria

1. WHEN 相册配置了图片 API 地址，THE system SHALL 按配置拼接/请求（可借鉴 `album_photo_api`+`albumId`）
2. WHEN 直连失败，THE system SHALL 按策略降级代理或重试
3. WHEN 权限点/等级/审核配置启用，THE system SHALL 按 PRD 语义过滤不可见内容（待确认是否本迭代纳入）

## Non-Goals（初稿）

- 不重写 STB 管理后台相册 CRUD
- 不在未确认前引入每日密码/下载积分全量 PRD
- 不改小程序已发布 2.9.40 的 scene 兼容语义

## Open Questions（≤3）

1. **APP 相册范围与解锁**：仅 APP 用新字段（如 `app_only`）还是复用 `entry_scenes`/`access_mode`？解锁是否复用 `wechat_mini_unlocks`（同 subject 同日免广告），还是 APP 独立权益？
2. **小程序联动**：扫码进小程序、扫码直开 APP、还是小程序内提示「用 App 打开」三选一/组合？路径生成器目标是小程序 page 还是 APP 深链？
3. **借鉴文档范围**：本迭代只做「相册浏览 + 配置化图片源 + 既有解锁」，还是必须纳入 PRD 权限点/每日图集/审核态？
