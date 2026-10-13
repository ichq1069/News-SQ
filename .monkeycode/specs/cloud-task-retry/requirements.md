# Requirements Document

## Introduction

本文档定义云端导入任务的失败补录重试能力：管理员在后台导入任务列表或浏览器导入页对失败的云端任务手动触发一次补录复查，立即把云端已补成功的条目直存进相册，并刷新自动补录窗口，免于等待 60 秒调度轮询或依赖浏览器页面在场。

本需求建立在 `cloud-import-persistence` 规格之上：任务失败时的 `meta.recheckOnTick`/`meta.recheckUntil` 自动复查机制保持不变，本需求为其提供人工触发入口与窗口续期。

## Glossary

- **云端导入任务**：导入任务的一种，type 为 `cloud`，来源为 r2-down 云端批次，条目带 `originUrl`（原图地址）与 `cloudQuery` 信息。
- **补录复查**：对任务内标记为云端失败的条目，按 `originUrl` 逐个查询云端状态，对已成功的条目直存链接入库，并修正任务进度。
- **补录窗口**：任务元数据中的 `recheckUntil` 时间戳，窗口内调度器按轮询自动复查失败条目。
- **补录重试**：管理员对失败的云端任务手动触发一次补录复查的操作。
- **任务执行中**：任务当前正由调度器或补录复查触发执行（内存 inFlight 去重集合中存在该任务）。

## Requirements

### Requirement 1 失败任务的补录重试入口

**User Story:** AS 相册管理员, I want 在导入任务列表或浏览器导入页对失败的云端任务点击「补录重试」, so that 云端补成功的图片立即入库，无须等待下一轮自动复查。

#### Acceptance Criteria

1. WHEN 管理员在后台导入任务列表查看 type 为 `cloud` 且 `status` 为 `failed` 的任务，系统 SHALL 在该任务的操作区显示「补录重试」按钮。
2. WHEN 管理员在浏览器导入页查看自己 type 为 `cloud` 且 `status` 为 `failed` 的任务，系统 SHALL 在该任务的恢复区显示「补录重试」按钮。
3. WHEN 任务不满足补录条件（type 非 `cloud`，或 `status` 非 `failed`，或任务缺少云端批次或条目来源地址），系统 SHALL 隐藏「补录重试」按钮。
4. WHEN 管理员点击「补录重试」，系统 SHALL 调用补录重试接口并等待结果后更新该任务的显示。

### Requirement 2 补录重试执行

**User Story:** AS 相册管理员, I want 点击补录重试后系统立即复查云端失败条目, so that 已补成功的图片进入相册并反映在任务进度中。

#### Acceptance Criteria

1. WHEN 补录重试接口收到合法请求，系统 SHALL 立即对该任务执行一次补录复查。
2. WHEN 补录复查执行，系统 SHALL 按失败条目的原图地址查询云端状态，对已成功的条目直存链接入库。
3. WHEN 补录复查后任务内全部条目均为成功，系统 SHALL 将任务状态置为 `completed`。
4. WHEN 补录复查后仍存在失败条目，系统 SHALL 保持任务状态为 `failed` 并更新已修复条目的统计。

### Requirement 3 补录窗口续期

**User Story:** AS 相册管理员, I want 补录重试时刷新补录窗口, so that 自动复查在重试后继续兜底，覆盖云端尚未恢复的剩余失败条目。

#### Acceptance Criteria

1. WHEN 补录重试执行，系统 SHALL 将任务的补录窗口刷新为自当次执行时刻起的 7 天。
2. WHILE 任务补录窗口过期后，管理员执行补录重试，系统 SHALL 同样刷新窗口并继续按轮询复查剩余失败条目。

### Requirement 4 补录重试的鉴权与冲突防护

**User Story:** AS 系统, I want 补录重试仅限管理员且防重复触发, so that 普通用户无法操作且任务执行状态不被并发写入破坏。

#### Acceptance Criteria

1. IF 请求未携带有效管理员登录凭证，补录重试接口 SHALL 返回未授权。
2. IF 任务当前正处于执行中，补录重试接口 SHALL 拒绝触发并返回提示。
3. IF 任务不存在，补录重试接口 SHALL 返回未找到。
4. IF 任务不满足补录条件（type 非 `cloud`，或 `status` 非 `failed`），补录重试接口 SHALL 返回错误提示。
