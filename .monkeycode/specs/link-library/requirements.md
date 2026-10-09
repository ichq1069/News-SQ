# Requirements Document

## Introduction

链接库功能允许管理员把指定站点的列表页（如分类页、翻页归档页）批量抓取为条目链接清单并持久化保存，之后从链接库逐条打开详情页，复用现有网页导入链路把图片导入相册。同时放开网页导入链路上的三处数量限制，使大批量导入不再被 100/30 张截断。

## Glossary

- **链接库**: 持久化保存的条目链接集合，每条记录包含详情页 URL、标题、来源列表页、导入状态
- **收集任务**: 后台执行的列表页遍历抓取任务，按页码范围逐页提取条目链接
- **列表页**: 含多个条目卡片与分页导航的归档页面（如 `/category/magazine/`、`/category/magazine/page/2/`）
- **条目链接**: 列表页上指向单篇详情页的站内链接（如 `https://igay69.com/blue-men-495/`）
- **网页导入**: 现有的"抓取页面图片 → 勾选 → 后台任务转存入相册"链路
- **已导入标记**: 条目详情页 URL 已作为图片来源（`sourcePageUrl`）存在图片记录时的链接库状态

## Requirements

### Requirement 1: 链接收集任务

**User Story:** AS 管理员, I want 输入列表页地址与页码范围批量抓取条目链接, so that 我不必逐页手动抓取即可建立整站条目清单。

#### Acceptance Criteria

1. WHEN 管理员提交列表页 URL、起始页码与结束页码, THE 系统 SHALL 创建收集任务并返回任务标识
2. WHILE 收集任务执行中, THE 系统 SHALL 按页码顺序逐页抓取并把新增条目链接持久化到链接库
3. WHEN 抓取某页返回 404 或访问失败, THE 系统 SHALL 记录该页错误并停止后续页码的抓取
4. WHEN 管理员取消运行中的收集任务, THE 系统 SHALL 在当前页处理结束后停止抓取并保留已入库条目
5. WHEN 页码范围超过 100 页, THE 系统 SHALL 受理该请求
6. WHEN 收集任务结束, THE 系统 SHALL 在任务记录中保存总页数、成功页数、新增条目数与失败页数

### Requirement 2: 条目链接提取与去重

**User Story:** AS 管理员, I want 系统自动识别列表页中的文章条目链接并过滤导航与分页链接, so that 链接库里只有可导入的详情页地址。

#### Acceptance Criteria

1. WHEN 抓取列表页 HTML, THE 系统 SHALL 提取指向同域名详情页的条目链接并同时记录条目标题
2. WHEN 提取结果包含分页链接、分类链接、标签链接或站外链接, THE 系统 SHALL 过滤该类链接
3. WHEN 同一 URL 已存在于链接库, THE 系统 SHALL 跳过该条目且链接库中该 URL 保持唯一
4. WHEN 管理员在收集请求中提供 CSS 选择器, THE 系统 SHALL 在该选择器范围内提取链接
5. WHEN 管理员未提供 CSS 选择器, THE 系统 SHALL 使用自动启发式从主内容区域提取条目链接
6. WHEN 单页提取的链接数超过 200 条, THE 系统 SHALL 仅保留前 200 条

### Requirement 3: 链接库浏览与筛选

**User Story:** AS 管理员, I want 分页浏览链接库并按导入状态筛选, so that 我能快速找到尚未导入的条目。

#### Acceptance Criteria

1. WHEN 管理员打开链接库列表, THE 系统 SHALL 按创建时间倒序分页返回条目及总数
2. WHEN 管理员按状态筛选, THE 系统 SHALL 返回"未导入"或"已导入"的对应子集
3. WHEN 管理员输入搜索词, THE 系统 SHALL 按条目标题与 URL 进行不区分大小写的包含匹配
4. WHILE 条目数超过单页容量, THE 系统 SHALL 支持页码切换与每页数量调整

### Requirement 4: 从链接库打开导入

**User Story:** AS 管理员, I want 从链接库点击一条直接进入网页导入界面, so that 我可以逐条把详情页图片导入相册。

#### Acceptance Criteria

1. WHEN 管理员点击条目的导入操作, THE 系统 SHALL 打开网页导入界面并预填该条目的详情页 URL 作为来源地址
2. WHEN 网页导入界面打开, THE 系统 SHALL 抓取该详情页图片供勾选
3. WHEN 来源为链接库条目的导入任务完成, THE 系统 SHALL 按详情页 URL 把该条目状态更新为"已导入"并记录导入时间
4. WHEN 条目已处于"已导入"状态, THE 系统 SHALL 允许再次打开导入（重复图片由既有去重拦截）
5. WHEN 条目被删除, THE 系统 SHALL 从链接库移除该记录且保留已导入的图片

### Requirement 5: 收集任务的进度呈现

**User Story:** AS 管理员, I want 在任务列表中查看收集任务进度, so that 我能掌握遍历到第几页以及新增了多少条目。

#### Acceptance Criteria

1. WHILE 收集任务执行中, THE 系统 SHALL 把当前页码、总页数与累计新增条目数写入任务记录
2. WHEN 管理员打开任务详情, THE 系统 SHALL 展示逐页抓取结果（成功页、失败页与错误原因）
3. WHEN 收集任务完成或失败, THE 系统 SHALL 把任务终态设置为对应状态

### Requirement 6: 导入数量限制放开

**User Story:** AS 管理员, I want 网页导入不再被 100 张截断, so that 一次可以选择详情页的全部图片导入。

#### Acceptance Criteria

1. WHEN 管理员提交超过 100 张图片的网页导入请求, THE 系统 SHALL 受理该请求并创建后台任务
2. WHEN 管理员提交超过 30 张图片的同步链接导入请求, THE 系统 SHALL 受理该请求
3. WHEN 单页抓取返回图片清单, THE 系统 SHALL 最多返回 1000 条图片记录
4. WHEN 导入任务逐张处理图片, THE 系统 SHALL 保持逐张进度持久化与取消能力

### Requirement 7: 链接导入自动创建私密相册

**User Story:** AS 管理员, I want 从链接库导入时可以不选相册, so that 每次导入按条目标题自动落一个私密相册, 省去手工建相册。

#### Acceptance Criteria

1. WHEN 管理员打开链接条目的相册选择弹窗且不选择任何相册, THE 系统 SHALL 允许点击确认
2. WHEN 确认时未选择相册, THE 系统 SHALL 调用相册创建接口以条目标题（标题为空时用时间戳回退名）创建 `private` 权限的新相册
3. WHEN 自动创建成功, THE 系统 SHALL 用新相册打开网页导入弹窗并提示已创建的相册名
4. WHEN 自动创建失败, THE 系统 SHALL 展示错误信息并停留在相册选择弹窗

### Requirement 8: 链接收集定时任务

**User Story:** AS 管理员, I want 为收集页配置定时计划, so that 源站不定期更新时自动刷取新条目, 无需人工重复提交。

#### Acceptance Criteria

1. WHEN 管理员提交列表页地址与间隔, THE 系统 SHALL 创建启用状态的定时计划
2. WHEN 计划到达执行间隔, THE 系统 SHALL 自动创建一次收集任务并记录 `lastRunAt` 与 `lastTaskId`
3. WHEN 上一次收集任务仍处于 pending/running, THE 系统 SHALL 跳过本轮触发
4. WHEN 管理员暂停计划, THE 系统 SHALL 不再自动触发, 仍允许手动立即运行
5. WHEN 管理员删除计划, THE 系统 SHALL 停止后续自动触发, 已收集链接与历史任务保留
6. WHEN 站点内容按倒序排列（最新内容恒在第一页）且某页无任何新增条目, THE 系统 SHALL 在早停开关开启时提前结束该收集任务并标记 `stoppedEarly`
7. WHEN 管理员手动收集时关闭早停, THE 系统 SHALL 按页码范围抓取全部页直至完成或失败
8. WHEN 管理员点击计划的查看/编辑, THE 系统 SHALL 展示计划全部配置与上次运行时间、上次任务状态, 并允许修改地址、页码、页码模板、选择器、间隔、早停与启用状态
9. WHEN 导入任务列表展示任务, THE 系统 SHALL 同时提供创建时间与更新时间（终态任务的更新时间即结束时间）
