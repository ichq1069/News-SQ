# Requirements Document

## Introduction

本特性围绕 XHS 内容库与作者资产的四项体验优化：内容库多视图分页统一策略、博主库与名人堂融合、名人堂卡片信息增强、作者主页笔记选择性抓取与用户笔记列表实时更新。

## Glossary

- **内容库**: `/platforms/xhs/library` 页面，展示已入库笔记，支持卡片（card）、表格（table）、图片库（gallery）三种视图
- **统一分页状态**: 三种视图共享的 `page`（当前页）与 `pageSize`（每页数量）
- **融合页**: 博主库与名人堂合并后的作者资产页面，保留 `/platforms/xhs/user-hall` 入口，内含作者卡片、主页笔记快照等视图
- **作者卡片（名人堂）**: 按 `author_name` 聚合的作者卡片，数据源为 `notes` 表聚合与 `tracked_users`
- **主页笔记快照（博主库）**: `blogger_notes` 表中的主页笔记采集快照，支持复制到内容库
- **笔记数**: 作者主页可见的笔记总数（抓取探知，未知时展示占位）
- **已收录数**: 作者笔记已写入内容库的数量
- **主页笔记列表**: 通过作者主页链接分页浏览到的笔记列表（不入库），用户勾选后执行抓取
- **选择性抓取**: 仅将用户勾选的主页笔记写入内容库
- **实时更新**: 用户笔记列表在后台数据变化后按周期自动刷新，无需手动操作

## Requirements

### Requirement 1: 内容库多视图统一分页

**User Story:** AS 内容库用户, I want 卡片、表格、图片库共用同一套页码与每页数量, so that 三种视图的数据位置与规模保持一致，切换视图无需重新定位。

#### Acceptance Criteria

1. WHEN 用户在任一视图调整页码或每页数量时, THEN 系统 SHALL 将同一参数应用于全部三种视图
2. WHEN 用户从表格视图切换到图片库视图时, THEN 系统 SHALL 展示与表格视图相同的页码与每页数量对应的数据
3. WHEN 系统加载页面时, THEN 三种视图 SHALL 默认从第 1 页、每页 24 条开始
4. WHEN 三种视图提供每页数量选项时, THEN 各视图 SHALL 提供一致的数量选项集合（12/24/48/100）
5. WHEN 筛选条件变化时, THEN 系统 SHALL 重置统一页码为第 1 页

### Requirement 2: 博主库与名人堂融合为一页

**User Story:** AS 内容运营者, I want 博主库与名人堂合并为统一的融合页, so that 我在一个入口内完成作者查看、主页笔记快照浏览、采集与入库操作。

#### Acceptance Criteria

1. WHEN 用户访问 `/platforms/xhs/user-hall` 时, THEN 系统 SHALL 展示融合页，内含作者卡片视图与主页笔记快照视图的切换入口
2. WHEN 用户访问原 `/platforms/xhs/blogger` 路由时, THEN 系统 SHALL 导航至融合页并直接定位到主页笔记快照视图
3. WHEN 用户在作者卡片视图选中某作者时, THEN 系统 SHALL 支持按该作者过滤主页笔记快照列表
4. WHEN 主页笔记快照存在时, THEN 系统 SHALL 展示该笔记是否已在内容库中的状态标签
5. WHEN 用户在融合页执行抓取或入库操作成功后, THEN 系统 SHALL 刷新受影响视图的数据
6. WHILE 融合页展示时, THEN 原名人堂的一键抓取与博客库的采集表单能力 SHALL 在融合页中可用

### Requirement 3: 名人堂作者卡片信息增强

**User Story:** AS 内容运营者, I want 作者卡片展示头像、昵称、笔记数与已收录数, so that 我能快速判断作者价值与收录进度。

#### Acceptance Criteria

1. WHEN 作者存在头像地址时, THEN 卡片 SHALL 在昵称旁展示该头像图片
2. WHEN 作者缺少头像地址时, THEN 卡片 SHALL 展示以昵称首字符生成的占位头像
3. WHEN 卡片渲染时, THEN 卡片 SHALL 同时展示作者昵称、笔记数与已收录数
4. WHEN 作者主页笔记总数可从历史抓取数据获得时, THEN 系统 SHALL 将笔记数随作者列表接口返回
5. IF 作者主页笔记总数不可获得, THEN 卡片 SHALL 展示笔记数占位符而非错误值
6. IF 已收录数小于笔记数, THEN 卡片 SHALL 按「已收录数/笔记数」格式展示收录进度

### Requirement 4: 作者主页笔记选择性抓取

**User Story:** AS 内容运营者, I want 在主页笔记列表中勾选目标笔记再执行抓取, so that 我只把需要的笔记写入内容库。

#### Acceptance Criteria

1. WHEN 用户打开主页笔记列表时, THEN 系统 SHALL 为每条笔记提供复选框
2. WHEN 用户勾选任意笔记时, THEN 系统 SHALL 展示已选数量并启用「抓取所选」操作
3. WHEN 用户点击「抓取所选」时, THEN 系统 SHALL 仅将勾选的笔记写入内容库
4. WHEN 用户点击「全选本页」时, THEN 系统 SHALL 选中当前列表全部笔记
5. IF 单次勾选数量超过 200, THEN 系统 SHALL 拒绝执行并提示数量上限
6. WHEN 抓取所选执行完成时, THEN 系统 SHALL 展示成功与跳过（已入库）计数
7. WHEN 所选笔记已存在于内容库时, THEN 系统 SHALL 跳过该笔记并计入跳过计数

### Requirement 5: 用户笔记列表实时更新

**User Story:** AS 内容运营者, I want 作者笔记列表在后台入库后自动更新, so that 我无需手动刷新即可看到最新收录结果。

#### Acceptance Criteria

1. WHILE 用户处于作者笔记列表页面时, THEN 系统 SHALL 按 15 秒周期重新拉取列表数据
2. WHEN 后台抓取任务新增该作者的笔记时, THEN 列表 SHALL 在下一个刷新周期展示新增笔记
3. WHEN 用户离开该页面时, THEN 系统 SHALL 停止周期性拉取
4. WHEN 浏览器标签页处于后台隐藏状态时, THEN 系统 SHALL 暂停周期性拉取并在重新可见时立即拉取一次
5. WHEN 列表自动刷新触发时, THEN 系统 SHALL 保持用户当前的页码与筛选条件
6. IF 自动刷新请求失败, THEN 系统 SHALL 保持当前列表数据并等待下一周期
