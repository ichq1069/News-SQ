# Requirements Document

## Introduction

本文档定义 XHS 项目「采集入库工作流」改造需求，覆盖：关键词采集热词卡数据质量、笔记发现/名人堂/博主库/内容库数据流向、博主库无头浏览器自主抓取、下载队列重试、内容库图片库多选与手动云存储、后台操作日志、关键词采集与笔记发现页面合并、过期笔记图片自动刷新。

## Glossary

- **System**: XHS 后端与前端整体
- **笔记发现**: 关键词/URL 搜索笔记并预览的页面
- **名人堂**: 按作者聚合展示已入库笔记与作者的页面
- **博主库**: 以作者（博主）为主体的库，保存作者主页采集的全部博文，博文默认不进入内容库
- **内容库**: 已保存笔记与素材的库（卡片/表格/图片库视图）
- **热词卡**: 搜索响应中 `model_type` 为 `hot_query` 或 `rec_query` 的推荐词条对象，非笔记
- **下载队列**: 素材下载任务列表（DownloadJob）
- **图片库视图**: 内容库中以图片网格为主的展示模式
- **云存储**: 将本地素材标记并上传到云端存储（cloud_mark）
- **操作日志**: 管理员可查询的系统操作流水（api_logs 等）
- **无头浏览器抓取**: 由服务端 headless browser 驱动的博主页抓取通道，与 Cookie API 抓取并列
- **过期图片**: 图床签名失效导致加载失败（如 HTTP 403）的笔记图片 URL

## Requirements

### Requirement 1 — 热词卡不入库

**User Story:** AS 运营用户, I want 关键词采集与保存流程不把热词卡当笔记, so that 内容库与名人堂中只出现真实笔记。

#### Acceptance Criteria

1. WHEN 关键词搜索响应包含 `model_type` 为 `hot_query` 或 `rec_query` 的条目, the System SHALL 跳过该条目且不写入 Note 表。
2. WHEN 批量保存接口收到 `raw.model_type` 为 `hot_query` 或 `rec_query` 的 payload, the System SHALL 拒绝该条目并返回可读错误，其余合法条目继续保存。
3. WHEN 内容库或名人堂查询结果中存在历史热词卡数据, the System SHALL 支持按 `raw_json.model_type` 标识为无效数据并从默认列表排除。

### Requirement 2 — 发现、名人堂、博主库、内容库数据流向

**User Story:** AS 内容运营, I want 笔记发现保存进内容库、发现里的博主保存进名人堂、名人堂作者主页采集进博主库且默认不进内容库、博主库可再选入内容库, so that 笔记与作者两条线清晰、入库可控。

#### Acceptance Criteria

1. WHEN 用户在笔记发现点击保存笔记, the System SHALL 将该笔记写入内容库并触发素材下载任务。
2. WHEN 用户在笔记发现将作者加入名人堂, the System SHALL 写入作者追踪记录，不自动抓取该作者全部博文。
3. WHEN 用户在名人堂打开某作者主页并触发全量采集, the System SHALL 将该作者博文写入博主库，且默认不写入内容库。
4. WHEN 博主库中用户勾选若干博文并执行「加入内容库」, the System SHALL 将所选博文写入内容库并生成下载任务，未勾选博文保持仅在博主库。
5. IF 某博文已在内容库, THEN 系统再次执行「加入内容库」SHALL 去重并提示已存在。

### Requirement 3 — 博主库自主抓取通道

**User Story:** AS 管理员, I want 后台可配置博主库使用无头浏览器自行抓取博主页, so that 降低 Cookie API 直连频率、降低账号被封风险。

#### Acceptance Criteria

1. WHEN 管理员在后台将博主页抓取方式配置为无头浏览器, the System SHALL 后续博主库采集使用无头浏览器通道执行。
2. WHEN 管理员将抓取方式配置为 API/Cookie, the System SHALL 后续博主库采集使用现有 API 通道执行。
3. WHEN 无头浏览器抓取失败, the System SHALL 记录失败原因并允许按任务重试，且不中断同批其他作者任务。
4. WHILE 无头浏览器通道启用, the System SHALL 按后台配置的并发上限与请求间隔执行抓取。

### Requirement 4 — 下载队列重试

**User Story:** AS 内容运营, I want 下载队列中失败与排队中的任务都能重试，且可同时发起多个重试, so that 不会因单个任务卡住整批恢复。

#### Acceptance Criteria

1. WHEN 下载任务状态为失败（failed/partial）, the System SHALL 允许用户触发重试并重新排队。
2. WHEN 下载任务状态为排队中（pending）, the System SHALL 允许用户再次触发重试请求，系统 SHALL 将该任务保持或重新进入调度队列并返回成功。
3. WHEN 用户连续对多个任务触发重试, the System SHALL 并行受理全部重试请求，后一次重试 SHALL 因前一次重试失败或阻塞。
4. WHEN 多个重试任务同时处于 pending, the System SHALL 按队列调度规则并行或顺序消费，任务状态在 1 个调度周期内进入 running 或保持 pending 且 progress 可见。

### Requirement 5 — 图片库视图多选与手动云存储

**User Story:** AS 内容运营, I want 图片库模式下点击图片为多选、一键选中/取消该笔记全部图片，且未云存储素材可手动触发云存储, so that 批量处理图片更高效。

#### Acceptance Criteria

1. WHEN 内容库处于图片库视图且多选已开启, WHEN 用户点击某张图片, the System SHALL 切换该图片的选中状态且不打开大图预览。
2. WHEN 用户点击属于某笔记的任一图片（多选语义下）, the System SHALL 将该笔记下全部图片切换为与被点击图片一致的选中状态（全选或全不选）。
3. WHEN 用户再次点击已全部选中的笔记图片, the System SHALL 取消该笔记全部图片的选中。
4. WHEN 用户对未云存储的已选素材触发云存储, the System SHALL 提交云标记任务并刷新素材云存储状态。
5. IF 多选关闭, THEN 点击图片 SHALL 恢复打开大图预览的既有行为。

### Requirement 6 — 后台操作日志

**User Story:** AS 管理员, I want 系统记录每次操作日志并自动清理，so that 可溯源最近操作且磁盘占用可控。

#### Acceptance Criteria

1. WHEN 用户或系统执行关键操作（登录、保存笔记、抓取、下载重试、云存储、配置变更）, the System SHALL 写入一条操作日志，包含时间、操作者、动作、对象与结果。
2. WHEN 日志写入后超过保留期 1 天, the System SHALL 清理该条日志。
3. WHEN 日志总占用超过 100MB, the System SHALL 从最早记录开始删除，直至总量不超过 100MB。
4. WHEN 管理员打开后台日志页, the System SHALL 按时间倒序展示当前保留窗口内的日志并支持按操作者/动作筛选。

### Requirement 7 — 关键词采集与笔记发现合并

**User Story:** AS 内容运营, I want 关键词采集与笔记发现合并到同一入口, so that 搜索、预览、入库与定时采集在一个界面完成。

#### Acceptance Criteria

1. WHEN 用户进入合并后的发现页, the System SHALL 同时提供单次搜索与关键词采集任务的创建、启停与运行状态展示。
2. WHEN 用户在合并页保存搜索结果, the System SHALL 行为与 Requirement 2 的发现保存一致。
3. WHEN 原关键词采集入口被合并, the System SHALL 保留原菜单书签或重定向到合并页。

### Requirement 8 — 过期笔记图片自动刷新

**User Story:** AS 内容运营, I want 过期图片再次加载时自动重新获取，so that 图片库与详情不再出现失效图。

#### Acceptance Criteria

1. WHEN 笔记图片加载返回失败且原因指向签名过期或 403, the System SHALL 触发重新获取该图片最新访问地址并更新 NoteAsset.url。
2. WHEN 刷新成功, the System SHALL 使用新地址重新加载图片并保留本地已有副本（如有）。
3. WHEN 刷新失败, the System SHALL 标记该素材需人工处理并展示重试入口，失败不阻塞同笔记其他图片加载。

### Requirement 9 — 浏览器转存到 R2 云存储

**User Story:** AS 内容运营, I want 参考 STB 的本地浏览器转存：用浏览器（用户浏览器或服务端无头浏览器）下载素材再上传到 R2，so that 云端 r2-down 直下失败/403 时仍能完成云存储。

#### Acceptance Criteria

1. WHEN 用户对未云存储素材触发「浏览器转存」, the System SHALL 使用浏览器通道下载该素材字节流并上传至 R2 云存储，成功后标记 `cloud_marked_at`。
2. WHEN 用户浏览器因跨域无法直取素材, the System SHALL 回退由服务端无头浏览器（Playwright）通道下载并上传 R2。
3. WHEN 云端直下（现有 r2-down 任务）失败或素材无本地副本且签名校验 403, the System SHALL 可通过浏览器转存完成同一素材的云标记，且不重复占用云端下载队列。
4. WHEN 浏览器转存成功写入 R2, the System SHALL 更新素材本地路径（如有）与云存储地址/状态，图片库展示云端地址或本地代理地址。
5. WHEN 转存失败, the System SHALL 返回失败原因并允许重试，不损坏既有未云存状态。
