# Requirements Document

## Introduction

Telegram 与一刻相册当前寄生在小红书模块内：Telegram 同步页路由与菜单位于 xhs 侧边栏，一刻相册配置与徽标同样依附 xhs 内容库，且两者均缺少独立的内容管理能力。本特性将二者拆分为两个独立模块，各自拥有路由、侧边栏与内容管理页面。

## Glossary

- **Telegram 模块**：以 `/telegram` 为根路径的独立前端模块，含内容库、配置与同步历史。
- **一刻模块**：以 `/yike` 为根路径的独立前端模块，含同步条目清单、概览与配置。
- **Telegram 内容**：`notes.platform = "telegram"` 的笔记及其图片资产（群消息入库产物）。
- **同步条目**：`yike_sync_items` 表记录，含状态（pending/synced/failed）、源类型、fsid。
- **回读**：通过 `/api/media/yike-original` 从一刻相册取回原图字节。

## Requirements

### Requirement 1: Telegram 独立模块入口

**User Story:** AS 运营人员, I want Telegram 功能以独立模块呈现, so that Telegram 管理与小红书模块互不混杂。

#### Acceptance Criteria

1. WHEN 用户打开平台选择页, THE 系统 SHALL 展示指向 Telegram 模块根路径的入口卡片。
2. WHEN 用户访问 `/telegram` 路径, THE 系统 SHALL 渲染带独立侧边栏的 Telegram 模块布局。
3. THE xhs 模块侧边栏 SHALL 仅列出小红书模块自身的功能入口。

### Requirement 2: Telegram 内容库

**User Story:** AS 运营人员, I want 一个专门页面管理群入库媒体并可切换查看 TG 链接解析的笔记, so that Telegram 来源内容可独立检索与批量处理。

#### Acceptance Criteria

1. WHEN 用户打开 Telegram 内容库页面, THE 系统 SHALL 分页展示 `platform="telegram"` 的笔记及其图片资产。
2. WHILE 用户输入关键词, THE 系统 SHALL 按标题与内容过滤结果。
3. WHEN 用户选中多条内容, THE 系统 SHALL 提供批量删除与导出直链操作。
4. WHEN 用户切换到「链接解析」视图, THE 系统 SHALL 展示 `source="telegram_link"` 的笔记（TG 群链接经解析入库的各平台笔记）。
5. WHEN 用户打开链接解析视图, THE 系统 SHALL 提供平台标签展示以便区分解析来源平台。

### Requirement 3: Telegram 配置与同步历史迁移

**User Story:** AS 运营人员, I want Telegram 配置、手动同步与同步历史迁入独立模块, so that 全部 Telegram 操作集中一处。

#### Acceptance Criteria

1. WHEN 用户在 Telegram 模块内打开配置页, THE 系统 SHALL 提供与现有 telegram-sync 页等价的开关、群入库与 Bot 配置能力。
2. WHEN 用户在 Telegram 模块内打开同步历史页, THE 系统 SHALL 展示批次列表、详情、重试失败与取消能力。
3. WHEN 迁移完成后, THE 旧地址 `/platforms/xhs/telegram-sync` SHALL 将用户引导至 Telegram 模块对应页面。

### Requirement 4: 一刻独立模块入口

**User Story:** AS 运营人员, I want 一刻相册以独立模块呈现, so that 备份管理与小红书模块互不混杂。

#### Acceptance Criteria

1. WHEN 用户打开平台选择页, THE 系统 SHALL 展示指向一刻模块根路径的入口卡片。
2. WHEN 用户访问 `/yike` 路径, THE 系统 SHALL 渲染带独立侧边栏的一刻模块布局。
3. THE xhs 模块侧边栏 SHALL 仅列出小红书模块自身的功能入口。

### Requirement 5: 一刻同步条目清单

**User Story:** AS 运营人员, I want 浏览每条已同步到一刻的记录, so that 我能核对备份覆盖范围并处理失败项。

#### Acceptance Criteria

1. WHEN 用户打开条目清单页, THE 系统 SHALL 分页展示同步条目，字段含状态、源类型、源地址、fsid、错误信息与更新时间。
2. WHILE 用户选择状态筛选（待同步/已同步/失败）, THE 系统 SHALL 仅展示匹配状态的条目。
3. WHEN 用户点击已同步条目的取原图操作, THE 系统 SHALL 通过回读端点打开原图。
4. WHEN 用户点击批量重试失败, THE 系统 SHALL 触发对失败条目的重新同步并回显结果。

### Requirement 6: 一刻概览与触发

**User Story:** AS 运营人员, I want 在模块内查看备份计数并触发同步, so that 无需进入设置页即可掌握同步进度。

#### Acceptance Criteria

1. WHEN 用户打开一刻概览, THE 系统 SHALL 展示已同步、待同步、失败计数与上次同步时间。
2. WHEN 用户点击立即同步, THE 系统 SHALL 触发同步任务并回显执行结果。

### Requirement 7: 一刻配置迁移

**User Story:** AS 运营人员, I want 一刻配置页迁入独立模块, so that 配置与内容管理位于同一模块。

#### Acceptance Criteria

1. WHEN 用户在一刻模块内打开配置页, THE 系统 SHALL 提供与现有 `/settings/yike-sync` 等价的配置能力。
2. WHEN 迁移完成后, THE 旧地址 `/settings/yike-sync` SHALL 将用户引导至一刻模块配置页。

### Requirement 8: 导航收口

**User Story:** AS 运营人员, I want 平台选择页成为两个新模块的统一入口, so that 模块入口清晰可发现。

#### Acceptance Criteria

1. WHEN 用户打开平台选择页, THE 页面 SHALL 同时展示 Telegram 模块与一刻模块入口卡片。
2. WHEN 用户在各平台模块侧边栏查看菜单, THE Telegram 与一刻入口 SHALL 出现在各自独立模块而非平台模块。
