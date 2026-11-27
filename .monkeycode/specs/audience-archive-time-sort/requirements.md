# Requirements Document

Feature: audience-archive-time-sort  
Updated: 2026-11-27  
Status: 已实现（默认 最近活跃 · 降序；可切换 建档时间 升/降序）

## Introduction

观众档案列表目前固定按最近活跃时间降序展示。运营需要按时间维度灵活排序，便于回看老用户或新进用户。

## Glossary

- **观众档案列表**: 微信后台 `/wechat/users` 用户表与 `/wechat/audience` 统一档案搜索。
- **最近活跃**: `last_seen_at`（统一档案取用户与订阅/小程序登录时间最大值；微信用户列表取分组内最近活跃）。
- **建档时间**: 统一档案 `UnifiedUser.created_at`；微信用户列表分组 `first_seen_at`。

## Confirmed Decisions

| 议题 | 结论 |
|------|------|
| 排序字段 | `last_seen`（最近活跃）/ `first_seen`（建档/首次出现） |
| 默认 | `last_seen` + `desc` |
| UI | 筛选区 Segmented：按最近活跃 / 按建档时间；降序 / 升序 |
| 作用范围 | 观众档案主列表 + 档案搜索结果（同参数） |
| 档案记录表 | 维持既有时间倒序，不在本需求改动 |

## Requirements

### Requirement 1: 排序参数

**User Story:** AS 后台运营, I want 按最近活跃或建档时间升/降序查看观众档案, so that 可按运营场景切换排序。

#### Acceptance Criteria

1. WHEN `GET /wechat/users` 携带 `sort=last_seen|first_seen` 与 `order=asc|desc`，THE system SHALL 按指定字段排序后分页
2. WHEN 未传 `sort`/`order`，THE system SHALL 默认 `sort=last_seen` 且 `order=desc`
3. WHEN `GET /wechat/audience` 携带相同参数，THE system SHALL 按 `UnifiedUser.last_seen_at` 或 `UnifiedUser.created_at` 排序
4. WHEN `sort`/`order` 取值非法，THE system SHALL 返回 400

### Requirement 2: 前端切换排序

**User Story:** AS 后台运营, I want 在观众档案筛选区切换时间排序, so that 无需改接口即可换序。

#### Acceptance Criteria

1. WHEN 用户在筛选区选择「按最近活跃 / 按建档时间」，THE system SHALL 以 `sort` 重新加载第 1 页
2. WHEN 用户选择「降序 / 升序」，THE system SHALL 以 `order` 重新加载第 1 页
3. WHEN 排序变化时，THE system SHALL 保留当前关键词/渠道/绑定筛选
4. WHEN 列表展示时，THE system SHALL 同时展示「最近活跃」与「建档时间」列

### Requirement 3: 兼容

**User Story:** AS 系统, I want 存量调用不被破坏, so that 旧前端/旧客户端仍可用。

#### Acceptance Criteria

1. WHEN 调用方不传排序参数，THE system SHALL 保持原默认「最近活跃降序」
2. WHEN 档案搜索 `q` 与排序同时存在，THE system SHALL 先过滤后排序
