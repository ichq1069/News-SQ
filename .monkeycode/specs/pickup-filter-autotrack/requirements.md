# Requirements Document

## Introduction

本需求针对 XHS 融合页「作者资产中心」的主页抓取（pickup）视图与名人堂追踪能力进行增强：
已入库笔记从抓取列表隐藏、游标无限加载、单条笔记忽略、名人堂作者追踪自动抓取入库，并消除左侧导航中名人堂与博主库的重复入口。

## Glossary

- **pickup 视图**：作者资产中心第三视图（`?tab=pickup`），基于 `POST /api/xhs/crawl/user-notes-page` 浏览作者主页笔记并勾选入库。
- **已入库笔记**：当前用户内容库中 `notes.note_id` 已存在的笔记。
- **忽略笔记**：用户在 pickup 列表中主动标记的笔记，标记后在该用户的抓取列表中不再展示。
- **追踪作者**：用户在名人堂卡片上开启自动追踪的 `tracked_users` 记录；系统按周期检查其主页更新并自动将新笔记入库。
- **自动抓取周期**：后台任务检查追踪作者主页笔记的时间间隔。

## Requirements

### Requirement 1 - 抓取列表隐藏已入库笔记

**User Story:** AS 内容运营，I want 主页抓取列表自动隐藏已入库的笔记，so that 我只看到尚未入库的新笔记，勾选效率更高。

#### Acceptance Criteria

1. WHEN 用户在 pickup 视图加载或翻页主页笔记， THE 系统 SHALL 在响应中过滤当前用户已入库的 note_id，使已入库笔记不出现在列表中。
2. WHEN 某页全部笔记均已入库， THE 系统 SHALL 仍返回分页游标信息（`next_cursor`/`has_more`），使用户可继续加载下一页。
3. WHEN 抓取列表被过滤后返回空页且 `has_more` 为真， THE 系统 SHALL 自动继续拉取下一页直至出现非空页或 `has_more` 为假（单次加载最多追加 5 页）。

### Requirement 2 - 无限滚动加载

**User Story:** AS 内容运营，I want 滚动到底自动加载更多主页笔记，so that 无需反复点击按钮即可连续浏览与勾选。

#### Acceptance Criteria

1. WHEN 用户滚动 pickup 列表至底部且 `has_more` 为真， THE 系统 SHALL 自动以 `next_cursor` 请求下一页并追加到现有列表。
2. WHILE 加载进行中， THE 系统 SHALL 防止并发重复请求同一页。
3. WHEN `has_more` 为假， THE 系统 SHALL 展示列表结束标识且停止自动加载。
4. WHEN 用户切换作者或重置查询， THE 系统 SHALL 清空已加载列表与游标并从第一页重新开始。

### Requirement 3 - 单条笔记忽略

**User Story:** AS 内容运营，I want 忽略不想入库的单条笔记，so that 该笔记永久从我的抓取列表消失，不干扰后续勾选。

#### Acceptance Criteria

1. WHEN 用户对某条笔记点击「忽略」， THE 系统 SHALL 将该笔记的 note_id 记录为当前用户的忽略项，且该笔记从当前列表消失。
2. WHEN 用户加载或翻页主页笔记， THE 系统 SHALL 过滤当前用户已忽略的 note_id。
3. WHEN 用户在忽略管理列表中取消某条忽略， THE 系统 SHALL 删除该忽略记录，此后该笔记重新出现在抓取列表。
4. IF 忽略记录已存在重复提交， THE 系统 SHALL 保持幂等，仅保留一条忽略记录。

### Requirement 4 - 名人堂作者自动追踪抓取

**User Story:** AS 内容运营，I want 在名人堂卡片上开启某作者的自动追踪，so that 该作者主页有新笔记时系统自动抓取入库，无需手动定期查看。

#### Acceptance Criteria

1. WHEN 用户在名人堂作者卡片开启「自动追踪」， THE 系统 SHALL 将该 tracked_users 记录标记为追踪状态。
2. WHEN 自动抓取周期（每小时）到达且作者处于追踪状态， THE 系统 SHALL 抓取该作者主页笔记第一页，将未入库且未忽略的新笔记自动保存入库。
3. WHEN 自动抓取完成， THE 系统 SHALL 更新该作者的 `home_total` 与最近自动抓取时间。
4. IF 自动抓取因 Cookie 失效或接口失败， THE 系统 SHALL 记录失败原因供卡片展示，且在下一周期重试，追踪状态保持不变。
5. WHEN 用户关闭某作者的「自动追踪」， THE 系统 SHALL 停止后续自动抓取，已入库笔记保持不变。

### Requirement 5 - 导航入口去重

**User Story:** AS 用户，I want 左侧导航只保留一个作者相关入口，so that 不再面对两个指向同一页面的重复菜单。

#### Acceptance Criteria

1. WHEN 用户查看左侧导航， THE 系统 SHALL 仅展示「名人堂」一个作者相关菜单项，「博主库」菜单项不再出现。
2. WHEN 用户点击「名人堂」， THE 系统 SHALL 进入作者资产中心（融合页）默认作者卡片视图。
3. WHEN 用户访问旧路径 `/platforms/xhs/blogger`， THE 系统 SHALL 重定向至作者资产中心并定位主页笔记快照视图。
