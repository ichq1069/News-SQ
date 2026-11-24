# Requirements Document

## Introduction

中间库（STB 中间库）把推送到「公共分享」的图片先暂存，再按每日定时、随机数量补入相册。本功能增加**未来 7 天补录规划**：管理员可在 SQ 后台或 App 提前查看每天计划补入的内容；系统可将未排期 pending 条目自动落库排期到未来 7 天；支持在计划内更换条目。

## Glossary

- **System**: XHS 内容中台（backend + SQ 后台前端 + App 管理端）
- **中间库**: `stb_intermediate_images` 中 `status=pending` 等待补入公共分享的素材池
- **补录**: 将中间库待补入内容推送到 STB 公共分享相册的过程（现有 `publish_due` / 定时任务）
- **补录规划**: 对未来 7 天（含今天）每天计划补入的中间库条目集合；规划通过写入 `scheduled_day` 落库生效
- **规划日**: 规划中的日期键，格式 `YYYY-MM-DD`（上海时区），范围为今天起共 7 天
- **已排期条目**: `scheduled_day` 非空的 pending 条目
- **未排期条目**: `scheduled_day` 为空的 pending 条目
- **自动规划**: 将未排期 pending 条目分配并写入未来 7 天的 `scheduled_day`
- **计划内换条目**: 用另一条 pending 中间库条目顶替某规划日中的原计划条目；被换出条目回到未排期或改到其他规划日
- **每日目标条数**: 自动规划时单日尽量分配的条数，取自中间库设置 `batch_size`

## Requirements

### Requirement 1: 查看未来 7 天补录规划

**User Story:** AS 管理员，I want 在后台与 App 按天查看未来 7 天中间库计划补入的内容，so that 我能在正式补入前预览每日排期。

#### Acceptance Criteria

1. WHEN 管理员打开中间库规划视图，THE System SHALL 返回从今天起连续 7 天（上海时区）的规划日列表，每天含日期、标签与计划条目数。
2. WHEN 管理员切换某一规划日，THE System SHALL 展示该日计划补入的中间库条目，至少包含缩略图、标题/笔记标识、媒体类型、条目 ID 与排期日期。
3. WHEN 某规划日存在 `scheduled_day` 等于该日且 `status=pending` 的条目，THE System SHALL 将这些条目归入该日计划。
4. WHEN 某规划日无任何计划条目，THE System SHALL 展示空态并显示该日计划数为 0。
5. WHEN 管理员请求规划数据，THE System SHALL 在单次响应中返回 7 天分组数据，避免按天多次请求。
6. WHILE 规划接口请求进行中，THE System SHALL 保持既有中间库列表与设置接口可用。

### Requirement 2: 自动规划未来 7 天并落库

**User Story:** AS 管理员，I want 一键或每日自动把未排期的中间库内容排到未来 7 天并写入排期，so that 我无需手工逐条排期也能形成真实生效的补录计划。

#### Acceptance Criteria

1. WHEN 管理员触发自动规划，THE System SHALL 只选取 `status=pending` 且 `scheduled_day` 为空的中间库条目作为分配对象。
2. WHEN 自动规划执行，THE System SHALL 将选中条目的 `scheduled_day` 写入今天起未来 7 天窗口内的日期，使后续补入按该排期执行。
3. WHEN 自动规划分配条目，THE System SHALL 使单日计划条数尽量接近设置中的 `batch_size`，按日期从早到晚填充。
4. WHEN 自动规划分配条目，THE System SHALL 尽量保持同一 `note_id` 的图片落在同一规划日。
5. WHEN 已存在 `scheduled_day` 的 pending 条目，THE System SHALL 保留其原排期，自动规划不改写。
6. WHEN `scheduled_day` 在未来 7 天窗口之外的 pending 条目，THE System SHALL 不纳入本次自动规划改写范围。
7. WHEN 自动规划执行完成，THE System SHALL 返回本次分配条数、跳过条数、失败条数与各日计划数摘要。
8. WHEN 每日定时补入任务启动前，若未来 7 天窗口存在空位且未排期 pending 池非空，THE System SHALL 先执行一次自动规划，再执行既有补入。
9. WHEN 管理员关闭设置中的每日自动规划开关，THE System SHALL 跳过补入前的自动规划，仅保留手动触发。
10. IF 自动规划时不存在未排期 pending 条目，THEN THE System SHALL 返回成功且分配条数为 0，保持既有排期不变。
11. IF 自动规划过程中单条写入失败，THEN THE System SHALL 继续处理其余条目，并在摘要中记录失败条数。

### Requirement 3: 计划内换条目与排期调整

**User Story:** AS 管理员，I want 在规划视图中用另一张待补入图片顶替某天计划，或改期/移出，so that 我可以在补入前修正不合适的素材。

#### Acceptance Criteria

1. WHEN 管理员对某规划日中的条目执行换图，THE System SHALL 用另一条 `status=pending` 且 `scheduled_day` 为空的中间库条目顶替原条目。
2. WHEN 换图成功，THE System SHALL 将顶替条目的 `scheduled_day` 设为该规划日，并将被换出条目恢复为未排期 pending（`scheduled_day` 为空）。
3. WHEN 换图候选列表加载，THE System SHALL 仅展示未排期 pending 条目，不展示其他规划日条目。
4. WHEN 管理员把条目改到另一规划日，THE System SHALL 更新该条目 `scheduled_day` 为目标日，且目标日必须在今天起 7 天窗口内。
5. WHEN 管理员把条目从规划中移除，THE System SHALL 清空其 `scheduled_day` 并保持 `status=pending`。
6. WHEN 换图、改期或移出成功，THE System SHALL 返回受影响条目与更新后的相关规划日摘要，供前端刷新视图。
7. IF 顶替条目不存在、非 pending、已排期或与原条目相同，THEN THE System SHALL 拒绝操作并返回明确错误，不修改任何排期。
8. IF 目标规划日超出未来 7 天窗口，THEN THE System SHALL 拒绝操作并返回明确错误。
9. IF 对已补入（published）或失败（failed）条目执行换图、改期或移出，THEN THE System SHALL 拒绝操作并返回明确错误。

### Requirement 4: 后台与 App 双端入口

**User Story:** AS 管理员，I want 在 SQ 后台与 App 都能查看并调整未来 7 天补录规划，so that 我在电脑或手机上都能完成预览与换图。

#### Acceptance Criteria

1. WHEN 管理员打开 SQ 后台中间库页面，THE System SHALL 提供进入「未来 7 天规划」的入口。
2. WHEN 管理员打开 App 管理端中间库页，THE System SHALL 提供进入「未来 7 天规划」的入口。
3. WHEN 双端请求规划数据，THE System SHALL 使用同一套后端规划查询与调整接口，返回结构一致。
4. WHEN 双端执行自动规划、换图、改期或移出规划，THE System SHALL 使用同一套后端写接口并返回一致结果语义。
5. WHEN App 端展示规划，THE System SHALL 支持按天切换浏览与条目缩略图预览。
6. WHEN 后台端展示规划，THE System SHALL 支持按天分组列表或网格展示，并展示每日计划数。

### Requirement 5: 与既有补入行为兼容

**User Story:** AS 系统维护者，I want 规划能力与既有定时补入兼容，so that 已上线的每日随机补入与手动补入不被破坏。

#### Acceptance Criteria

1. WHEN 定时补入执行时，THE System SHALL 继续纳入 `scheduled_day` 为空或 `scheduled_day <= 今天` 的 pending 条目。
2. WHEN 条目已被规划到未来某日，THE System SHALL 在该日到来前不将其选入补入批次。
3. WHEN 某日补入执行时，THE System SHALL 优先选取 `scheduled_day == 今天` 的条目，再按既有规则处理无排期条目。
4. WHEN 规划功能不可用或接口异常，THE System SHALL 保持既有中间库列表、设置、立即补入、删除与失败重试能力可用。
5. WHEN 自动规划与手动补入并发执行，THE System SHALL 避免把同一条目同时标记为已补入和仍待规划。

### Requirement 6: 权限与可见范围

**User Story:** AS 管理员，I want 仅具备中间库管理权限的账号能查看与调整补录规划，so that 普通用户无法改写公共分享排期。

#### Acceptance Criteria

1. WHEN 未授权请求访问规划查询或调整接口，THE System SHALL 拒绝请求并返回鉴权错误。
2. WHEN 已授权管理员访问规划接口，THE System SHALL 允许查询、自动规划、换图、改期与移出规划操作。
3. WHILE 普通终端用户访问公共分享相册，THE System SHALL 不暴露中间库规划管理接口。
