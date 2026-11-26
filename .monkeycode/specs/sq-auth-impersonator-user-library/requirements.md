# Requirements Document

## Introduction

SQ 社群中台（`xhs`）需同时处理三件事：修复注册用户越权查看他人数据/权限信息的缺陷；为总管理员提供「切换进入用户系统」能力且不挤掉目标用户会话；在内容库增加按用户维度的信息平台入口。

## Glossary

- **SQ 系统**: `xhs` monorepo 中的社群中台（FastAPI + React），服务标识 `sq-hub`。
- **总管理员**: `User.role == "admin"` 的账号，由 `settings.admin_username` 启动提升。
- **注册用户**: `User.role == "user"` 的普通登录账号。
- **越权查看**: 注册用户读取到其他用户专属数据（日志、文件、权限相关信息）的行为。
- **切换进入**: 总管理员在自身会话不丢失的前提下，以目标用户身份访问用户侧功能。
- **目标用户会话**: 目标用户本人浏览器中已有的 access/refresh 登录态。
- **内容库**: `Note` / `NoteAsset` 按 `user_id` 归属的内容资产集合。
- **分用户信息平台**: 内容库内按用户维度聚合展示的信息面板（具体展示项见需求 3）。

## Requirements

### Requirement 1 — 注册用户不可见他人数据

**User Story:** AS 注册用户, I want 只看到自己名下的数据, so that 他人账号信息与操作痕迹不被泄露。

#### Acceptance Criteria

1. WHEN 注册用户请求操作日志列表, THE 系统 SHALL 仅返回 `ApiLog.user_id` 等于当前用户 ID 的记录。
2. WHEN 注册用户请求 R2 目录或统计, THE 系统 SHALL 仅允许列举当前用户前缀（`xhs-notes-u{userId}-` 等用户隔离前缀）下的对象。
3. IF 注册用户请求他人用户 ID 对应的权限/角色详情接口, THE 系统 SHALL 返回 403 或 404，且响应体不包含他人角色与权限字段。
4. WHEN 总管理员请求操作日志列表, THE 系统 SHALL 返回全站日志（管理员运维视图保持可用）。
5. WHEN 前端渲染非管理员可见菜单, THE 系统 SHALL 隐藏或禁用「全站操作日志」「全站 R2 目录」等仅管理员可用入口。

### Requirement 2 — 总管理员切换进入用户系统

**User Story:** AS 总管理员, I want 一键以目标用户身份进入用户系统并随时返回, so that 可协助排查用户问题而不打断用户本人登录。

#### Acceptance Criteria

1. WHEN 总管理员在用户列表选择「切换进入」, THE 系统 SHALL 以目标用户身份建立独立的切换态访问凭据。
2. WHILE 总管理员处于切换态, THE 系统 SHALL 将后续业务请求按目标用户 `user_id` 执行鉴权与数据归属。
3. WHEN 总管理员执行「返回管理员」, THE 系统 SHALL 恢复管理员自身身份，且管理员原会话凭据仍有效。
4. WHILE 目标用户本人在其他浏览器/标签页保持登录, THE 系统 SHALL 保持目标用户 access/refresh 会话有效且可继续刷新。
5. WHEN 总管理员进入切换态, THE 系统 SHALL 不写入、不覆盖、不吊销目标用户的 refresh token 存储。
6. IF 非总管理员请求建立切换态, THE 系统 SHALL 返回 403。
7. WHEN 总管理员处于切换态访问管理端专属接口, THE 系统 SHALL 按切换态身份判定权限（目标用户为普通用户时拒绝管理接口）。
8. WHEN 切换态凭据过期, THE 系统 SHALL 提示重新进入切换，且目标用户本人会话保持不受影响。

### Requirement 3 — 内容库分用户信息平台

**User Story:** AS 总管理员, I want 在内容库按用户查看归属与统计信息, so that 可掌握各用户内容规模与活跃情况。

#### Acceptance Criteria

1. WHEN 总管理员打开内容库的分用户信息入口, THE 系统 SHALL 展示用户列表及每用户的笔记数、素材数、最近入库时间。
2. WHEN 总管理员选择某一用户, THE 系统 SHALL 将内容库列表过滤为该用户 `user_id` 名下数据。
3. WHEN 注册用户打开内容库, THE 系统 SHALL 仅展示当前用户自己的分用户信息与自己的内容。
4. IF 注册用户请求查看其他用户的分用户信息明细, THE 系统 SHALL 拒绝并仅返回自身聚合数据。
5. WHEN 分用户信息加载失败, THE 系统 SHALL 展示错误提示且不展示半截伪造数据。
