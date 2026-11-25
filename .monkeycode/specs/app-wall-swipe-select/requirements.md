# Requirements Document

Feature: app-wall-swipe-select  
Updated: 2026-11-25  
Status: 已确认（2026-11-25 · 划拉=拖过即选 · 范围=仅图片墙 · 滚动=边缘/空白/双指）

## Introduction

内容库图片墙在已有「点选 + 批量操作条」基础上，增加划拉（按住拖过网格）连续/范围多选，减少逐张点选成本。

## Glossary

- **图片墙**：内容库主列表（网格 / 瀑布流），`ImageWallScreen`。
- **划拉多选**：手指按住网格并拖过，沿途格子按选定规则进入 `selected`。
- **既有选中**：`ImageWallUiState.selected: Set<Long>`，点选与划拉共用。
- **批量操作条**：`selectionMode` 下顶部「私密库 / 推送 STB / 整理 / 删除 / 取消」。
- **网格格子**：`WallTile` 单元（3 列网格或 2 列瀑布流）。

## Confirmed Decisions

| 议题 | 结论 |
|------|------|
| 现有多选 | 已有：点选 toggle、操作条、私密库/STB/整理/删除；**长按进动作菜单，非多选入口** |
| 划拉语义 | **A**：拖过即选中，已选保持，不改写为区间 |
| 作用范围 | **A**：仅内容库图片墙（`ImageWallScreen`） |
| 与列表滚动 | **A**：网格内按住拖=划拉选中；滚动走边缘/空白/双指 |

## Requirements

### Requirement 1 · 划拉进入/扩展选中

**User Story:** AS 用户, I want 按住网格划过来连续选中图片, so that 批量操作不必逐张点击。

#### Acceptance Criteria

1. WHEN 用户在图片墙格子上按下并移动超过系统触控阈值（约 8–16dp），系统 SHALL 进入划拉选中手势。
2. WHILE 划拉手势进行中，指尖当前命中的格子若尚未选中，系统 SHALL 将其加入 `selected`。
3. WHEN 划拉命中的格子已在 `selected` 中，系统 SHALL 保持其选中状态。
4. WHEN 划拉结束（抬起或手势取消），系统 SHALL 退出划拉手势并保留当前 `selected`。
5. WHEN 用户仅点击未拖动，系统 SHALL 走既有单击 toggle 行为。

### Requirement 2 · 与既有选中/操作条一致

**User Story:** AS 用户, I want 划拉结果与点选共用同一套选中与批量操作, so that 学习成本低且不会两套状态。

#### Acceptance Criteria

1. WHEN 划拉使 `selected` 非空，系统 SHALL 展示既有批量操作条（与点选相同）。
2. WHEN 用户在操作条执行私密库/推送 STB/整理/删除，系统 SHALL 使用含划拉项在内的 `selected` 全集。
3. WHEN 用户点「取消」，系统 SHALL 清空 `selected` 并退出 `selectionMode`（含划拉产生项）。
4. WHILE 划拉进行中，系统 SHALL 仅更新本地 `selected`，不发起列表刷新或分页重载。

### Requirement 3 · 手势与滚动不互相破坏

**User Story:** AS 用户, I want 划拉选图时列表仍可滚动浏览, so that 长列表不会被卡死在选中态。

#### Acceptance Criteria

1. WHEN 划拉手势发生在网格区域内，系统 SHALL 优先处理选中命中，避免与纵向滚动冲突导致误滚。
2. WHEN 用户需要滚动列表，系统 SHALL 通过列表边缘、筛选条下方空白区、双指手势滚动网格。
3. WHEN 划拉跨过未加载的分页区域，系统 SHALL 只选中当前已渲染且命中的格子，不自动触发加载更多。

### Requirement 4 · 作用范围

**User Story:** AS 用户, I want 划拉多选出现在我常用批量处理的列表上, so that 操作路径一致。

#### Acceptance Criteria

1. WHEN 划拉在图片墙启用，系统 SHALL 仅在 `ImageWallScreen`（网格 3 列与瀑布流 2 列）启用划拉多选。
2. WHEN 用户在整理页 `TidyScreen`，系统 SHALL 维持既有单击批量选中行为，划拉功能保持关闭。
3. WHEN 用户使用瀑布流布局，系统 SHALL 与网格同样支持划拉命中选中，共用同一 `selected` 模型。

## Non-Goals（初稿）

- 不改服务端接口与批量 API 契约。
- 不新增「反选/矩形框选」独立模式（可后续迭代）。
- 不改长按动作菜单语义。
