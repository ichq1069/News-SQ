# Requirements Document

## Introduction

本文档定义 XHS 平台八项增强需求：库页筛选升级、图片直链导出、下载队列可视化、图片工坊素材来源扩展、用户主页抓取、采集用户列表（名人堂）、R2 云存储视频支持、关键词定期采集。

## Glossary

- **内容库**: XHS 前端「内容库」页（library-page），展示已保存笔记。
- **图片库视图**: 内容库的 gallery 视图（GalleryView），以图片网格展示笔记素材。
- **下载队列**: 保存笔记后 `_run_note_jobs` 后台执行的素材下载与评论抓取任务集合。
- **云存储标注**: NoteAsset/Note 的 `cloud_marked_at` 字段，表示素材已转存 R2。
- **STB 推送标注**: Note 的 `stb_pushed_at` 字段，表示笔记已推送 STB 相册。
- **图片工坊**: XHS 前端 image-studio 页，对图片做 AI 处理。
- **采集用户列表**: 新增页面，聚合展示某小红书用户（作者）在本系统内的全部数据统计。
- **名人堂**: 以卡片墙形式展示用户头像、昵称、指标的展示风格。
- **R2 Downloader**: r2-down 云下载 Worker，将 URL 资源转存 R2 并返回直链。
- **关键词采集**: 按关键词周期性搜索笔记并保存到内容库的自动化任务。

## Requirements

### Requirement 1: 内容库云存储与 STB 推送筛选升级为下拉

**User Story:** AS XHS 运营用户, I want 云存储与已推 STB 筛选改为三态下拉, so that 可以明确筛选「是/否/全部」而不只是布尔勾选。

#### Acceptance Criteria

1. WHEN 用户打开内容库筛选栏, THE 系统 SHALL 以 Select 下拉展示「云存储」与「已推 STB」两个筛选项。
2. WHEN 用户选择下拉值「是」, THE 系统 SHALL 按 `cloud_marked=true` 或 `stb_pushed=true` 过滤笔记。
3. WHEN 用户选择下拉值「否」, THE 系统 SHALL 按对应 `false` 条件过滤笔记。
4. WHEN 用户选择下拉值「全部」或清空, THE 系统 SHALL 不附加该字段过滤条件。

### Requirement 2: 图片库视图导出图片直链

**User Story:** AS XHS 运营用户, I want 在图片库视图一键导出所选或全部图片的直链地址, so that 可以直接把图片 URL 用于外部工具。

#### Acceptance Criteria

1. WHILE 用户处于图片库视图, THE 系统 SHALL 提供「导出直链」操作按钮。
2. WHEN 用户已勾选部分图片并触发导出, THE 系统 SHALL 仅导出所选图片的直链。
3. WHEN 用户未勾选任何图片并触发导出, THE 系统 SHALL 导出当前页全部图片的直链。
4. WHEN 导出执行时, THE 系统 SHALL 生成每行一条 URL 的文本文件并触发浏览器下载。
5. WHEN 图片存在本地素材路径时, THE 系统 SHALL 导出可访问的绝对地址（基于 XHS_MEDIA_BASE 或公网 media base）。

### Requirement 3: 下载队列查看页

**User Story:** AS XHS 运营用户, I want 查看保存笔记后的后台下载队列状态, so that 能确认素材下载与评论抓取是否完成或失败。

#### Acceptance Criteria

1. WHEN 笔记保存触发后台下载任务, THE 系统 SHALL 将任务记录持久化，包含笔记 ID、素材数、已下载数、失败数、评论抓取状态与任务状态。
2. WHEN 用户访问下载队列页面, THE 系统 SHALL 按时间倒序展示队列任务及其进度状态。
3. WHEN 队列任务包含失败素材, THE 系统 SHALL 展示失败原因摘要。
4. WHEN 用户对失败任务触发重试, THE 系统 SHALL 重新入队下载未完成的素材。
5. IF 队列任务全部完成, THE 系统 SHALL 将任务状态标记为已完成。

### Requirement 4: 图片工坊支持从内容库选图

**User Story:** AS XHS 运营用户, I want 在图片工坊中从内容库已保存素材里选择图片作为处理输入, so that 无需重新上传即可处理已采集图片。

#### Acceptance Criteria

1. WHEN 用户在图片工坊触发「从内容库选择」, THE 系统 SHALL 弹窗分页展示内容库笔记的图片素材。
2. WHEN 用户选中一张图片并确认, THE 系统 SHALL 将该图片地址作为图片工坊当前处理输入。
3. WHEN 所选图片为云存储直链, THE 系统 SHALL 直接使用该直链加载预览。
4. WHEN 内容库无图片素材, THE 系统 SHALL 提示暂无可选图片。

### Requirement 5: 数据抓取支持用户主页发布记录

**User Story:** AS XHS 运营用户, I want 在数据抓取页按用户主页链接抓取该用户全部发布笔记, so that 可以批量采集指定达人的内容。

#### Acceptance Criteria

1. WHEN 用户在数据抓取页选择「用户主页」抓取方式, THE 系统 SHALL 要求输入小红书用户主页链接。
2. WHEN 用户提交用户主页抓取, THE 系统 SHALL 调用既有 user-notes 分页接口循环抓取发布笔记直至无更多页或达到页数上限。
3. WHEN 抓取执行中, THE 系统 SHALL 以流式进度反馈已抓取笔记数。
4. WHEN 某页抓取失败, THE 系统 SHALL 记录失败信息并按既有失败标注规则展示。
5. WHEN 抓取完成, THE 系统 SHALL 复用既有结果表格与 Excel 导出能力。

### Requirement 6: 采集用户列表（名人堂）

**User Story:** AS XHS 运营用户, I want 一个按作者聚合的采集用户列表页, so that 快速查看每个已采集小红书用户的笔记数、互动总量等统计。

#### Acceptance Criteria

1. WHEN 用户访问采集用户列表页, THE 系统 SHALL 按作者（author_name / user_id）聚合内容库笔记。
2. WHEN 聚合计算时, THE 系统 SHALL 输出每个用户的笔记数、图片数、点赞数、收藏数、评论数与最近采集时间。
3. WHEN 页面渲染时, THE 系统 SHALL 以名人堂卡片墙形式展示用户头像、昵称与核心指标。
4. WHEN 用户点击某张卡片, THE 系统 SHALL 跳转内容库并按该作者过滤展示其笔记。
5. WHEN 支持排序时, THE 系统 SHALL 允许按笔记数或互动总量排序。

### Requirement 7: R2 云存储支持视频

**User Story:** AS XHS 运营用户, I want 笔记视频素材也进入 R2 云存储流程, so that 视频不再仅存本地且可获得稳定直链。

#### Acceptance Criteria

1. WHEN 保存笔记包含视频素材, THE 系统 SHALL 下载视频到本地媒体目录。
2. WHEN 本地视频下载成功且 r2-down 已配置, THE 系统 SHALL 将视频以公网可访问 URL 提交 r2-down 批次。
3. WHEN r2-down 轮询确认视频转存完成, THE 系统 SHALL 将 NoteAsset.url 替换为 R2 直链并删除本地视频文件。
4. WHEN 视频转存失败, THE 系统 SHALL 保留本地文件并将批次状态标记为 partial/failed。
5. WHEN 序列化笔记时, THE 系统 SHALL 为视频资产输出与图片一致的云存储标注字段。

### Requirement 8: 关键词定期采集

**User Story:** AS XHS 运营用户, I want 为若干关键词配置定期采集任务, so that 系统按周期自动搜索关键词并把新笔记保存到内容库。

#### Acceptance Criteria

1. WHEN 用户创建关键词采集任务, THE 系统 SHALL 要求指定 PC 账号、关键词列表、采集间隔与每轮最大笔记数。
2. WHEN 到达设定间隔, THE 系统 SHALL 依次对每个关键词执行搜索采集并保存未保存过的新笔记。
3. WHEN 某轮采集完成, THE 系统 SHALL 记录本轮新增/跳过/失败数量与执行时间。
4. WHEN 关键词搜索失败, THE 系统 SHALL 记录错误并不阻断其余关键词执行。
5. WHEN 用户查看任务历史, THE 系统 SHALL 展示最近执行结果摘要。

### Requirement 9: XHS 推送记录与 STB 接收记录

**User Story:** AS 运营用户, I want XHS 推送与 STB 接收均有持久化记录, so that 出现图片缺失或重复时可以核查链路。

#### Acceptance Criteria

1. WHEN XHS 向 STB 推送笔记成功, THE XHS 系统 SHALL 写入推送记录（目标地址、笔记 ID 列表、新增/跳过/失败计数、时间）。
2. WHEN STB 接收 XHS 推送, THE STB 系统 SHALL 写入接收记录（来源笔记 ID 列表、相册 ID、新增/跳过/失败计数、请求 IP、时间）。
3. WHEN 接收的图片 URL 已指向 STB 自身文件域名, THE STB 系统 SHALL 直接以链接形式入库，重新下载与二次上传。
4. WHEN 用户查询记录, THE 双系统 SHALL 提供按时间倒序的记录列表接口。

### Requirement 10: 内容库筛选与导出确认项

**User Story:** AS XHS 运营用户, I want 图片库直链导出支持 txt 与 csv 两种格式, so that 可以适配不同下游工具。

#### Acceptance Criteria

1. WHEN 用户触发导出直链, THE 系统 SHALL 提供 txt（每行一条 URL）与 csv（url,note_id,title 列）两种格式选择。
2. WHEN 采集用户列表统计时, THE 系统 SHALL 覆盖数据库中全部已保存笔记并自动追踪新作者。
