# Requirements Document

## Introduction

本文档定义图片中心四方面改进需求：图片广场单图布局、图片标签能力、全站北京时间显示、图片管理多级筛选与搜索。改进面向游客、注册用户与管理员三类角色。

## Glossary

- **广场**: Gallery 页面的"单图"视图，展示全站公开图片
- **标签**: 附加在图片记录上的短文本字符串数组，用于分类与检索
- **北京时间**: UTC+8 时区时间，格式 YYYY-MM-DD HH:mm:ss
- **多级筛选**: 多个条件以 AND 关系组合的结构化过滤

## Requirements

### Requirement 1: 广场单图布局

**User Story:** AS 访客, I want 广场单图以紧凑布局浏览, so that 我可以快速浏览大量图片。

#### Acceptance Criteria

1. WHEN 访客进入广场单图视图, THE 系统 SHALL 默认以瀑布流展示图片
2. WHEN 访客切换布局模式, THE 系统 SHALL 支持瀑布流、网格、列表三种模式并记住本次会话选择
3. WHEN 图片数据为空且无搜索条件, THE 系统 SHALL 展示空状态引导文案

### Requirement 2: 图片标签能力

**User Story:** AS 注册用户, I want 上传时为图片添加标签并在管理中维护标签, so that 我可以按分类检索图片。

#### Acceptance Criteria

1. WHEN 用户在上传区添加标签并提交, THE 系统 SHALL 将标签随图片记录保存
2. WHEN 标签与已有标签文本相同, THE 系统 SHALL 复用该标签词表条目
3. WHEN 管理员编辑图片, THE 编辑弹窗 SHALL 提供标签编辑控件并保存到图片记录
4. WHEN 广场按标签搜索, THE 系统 SHALL 返回全部标签包含所选标签的图片
5. IF 单张图片标签数量超过 20, THE 系统 SHALL 拒绝保存并提示上限

### Requirement 3: 北京时间显示

**User Story:** AS 所有用户, I want 全站时间统一显示为北京时间, so that 我对时间的理解一致。

#### Acceptance Criteria

1. WHEN 页面展示任意时间戳, THE 系统 SHALL 以北京时间格式 YYYY-MM-DD HH:mm:ss 显示
2. WHEN 部署时生成版本号时间戳, THE 系统 SHALL 以北京时间生成
3. WHILE 用户浏览器时区非 Asia/Shanghai, THE 显示结果 SHALL 仍为北京时间

### Requirement 4: 图片管理多级筛选与搜索

**User Story:** AS 管理员, I want 组合多个条件筛选图片, so that 我可以快速定位目标图片。

#### Acceptance Criteria

1. WHEN 管理员选择存储类型, THE 系统 SHALL 仅返回该存储类型的图片
2. WHEN 管理员选择标签, THE 系统 SHALL 仅返回包含该标签的图片
3. WHEN 管理员选择相册, THE 系统 SHALL 仅返回该相册下的图片
4. WHEN 管理员指定上传者用户名, THE 系统 SHALL 仅返回该用户上传的图片
5. WHEN 管理员指定日期范围, THE 系统 SHALL 仅返回该范围内上传的图片
6. WHEN 多个条件同时存在, THE 系统 SHALL 以 AND 关系组合全部条件
7. WHEN 关键词与结构化条件并存, THE 系统 SHALL 以 AND 关系组合
