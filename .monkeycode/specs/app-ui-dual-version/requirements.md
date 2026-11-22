# Requirements Document

Feature: app-ui-dual-version  
Updated: 2026-11-22  
Status: 已确认（入口=设置一项；范围=主壳+四 Tab；默认=全员旧版）

## Introduction

社群速存 Android APP 引入新版 UI（方向 A「墙即世界」）时，保留现网旧版 UI，用户可在设置中切换。默认旧版，降低改版风险。

## Glossary

- **旧版 UI**：当前已发布 Compose 界面（深色 Ink/Panel，四 Tab：速存/任务/内容库/我的）。
- **新版 UI**：基于 `docs/design/app-redesign/dir-a-wall.html` 方向 A 落地的主壳与四 Tab 关键屏。
- **界面版本偏好**：本机持久化的 UI 版本选择（`classic` | `next`）。
- **主壳（MainShell）**：登录后承载 Tab 导航与路由的根容器。

## Confirmed Decisions

| 议题 | 结论 |
|------|------|
| 切换入口 | 我的 → 设置内一项「界面版本」 |
| 新版范围 | 主壳 + 四 Tab 关键屏；详情/二级页可复用旧组件 |
| 默认版本 | 全员默认旧版；自愿切换新版 |

## Requirements

### Requirement 1 · 界面版本可切换

**User Story:** AS 用户, I want 在设置里选择旧版或新版界面, so that 我可以按习惯使用并随时回退。

#### Acceptance Criteria

1. WHEN 用户打开「我的 → 设置」，系统 SHALL 展示「界面版本」选项，可选值为「旧版」与「新版」。
2. WHEN 用户选择「新版」并确认，系统 SHALL 重建主壳并使用新版 UI 渲染。
3. WHEN 用户选择「旧版」并确认，系统 SHALL 重建主壳并使用旧版 UI 渲染。
4. WHEN 用户未做过选择，系统 SHALL 使用「旧版」。
5. WHILE 用户在任一版本内操作，系统 SHALL 使用同一套业务数据、会话与接口。

### Requirement 2 · 偏好持久化

**User Story:** AS 用户, I want 界面版本选择重启后仍生效, so that 不必每次重新设置。

#### Acceptance Criteria

1. WHEN 用户确认切换界面版本，系统 SHALL 将偏好写入 SharedPreferences。
2. WHEN APP 进程重启，系统 SHALL 读取已保存偏好并应用。
3. IF 键不存在或值非法，系统 SHALL 回退为「旧版」。

### Requirement 3 · 新版 UI 功能对等（方向 A 关键屏）

**User Story:** AS 用户, I want 新版覆盖主功能入口, so that 切换后仍能速存、看任务、进内容库、改设置。

#### Acceptance Criteria

1. WHEN 用户处于新版 UI，系统 SHALL 提供四类主入口：链接速存、任务、内容库、我的。
2. WHEN 用户在新版触发链接速存，系统 SHALL 调用与旧版相同的业务逻辑与接口。
3. WHEN 用户在新版查看任务/修复进度，系统 SHALL 展示与旧版一致的数据，且进度 100% 进入完成态。
4. WHEN 用户在新版打开内容库/图片墙，系统 SHALL 展示与旧版一致的笔记与图片数据。
5. WHEN 管理员在新版，系统 SHALL 保留管理入口可达（形式可随布局调整，权限不变）。
6. WHERE 新版尚未覆盖的二级页，系统 SHALL 复用旧版对应 Composable 或路由。

### Requirement 4 · 切换即时与安全

**User Story:** AS 用户, I want 切换不丢登录态、不崩溃, so that 操作可预期。

#### Acceptance Criteria

1. WHEN 用户切换界面版本，系统 SHALL 不清除登录会话与本地缓存。
2. WHEN 切换后重建主壳，系统 SHALL 恢复到默认 Tab（速存）或安全回落。
3. IF 新版某屏渲染失败导致无法启动，系统 SHALL 允许用户以旧版启动或提供回退路径。

### Requirement 5 · 默认旧版

**User Story:** AS 老用户, I want 升级后默认仍是旧版, so that 习惯不被强制改变。

#### Acceptance Criteria

1. WHEN 用户覆盖安装且从未设置界面版本，系统 SHALL 默认进入旧版 UI。
2. WHEN 用户明确选择新版后，系统 SHALL 持续使用新版直至用户改回。
