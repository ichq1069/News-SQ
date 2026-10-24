# 微信公众号管理模块 Requirements

## Introduction

将现有公众号账号与草稿能力升级为独立管理模块，覆盖账号绑定、草稿、图库、关键词与消息。草稿编辑支持从平台图库和 STB 相册自由选图。

## Glossary

- **公众号模块**：以 `/wechat/*` 为入口的独立工作区，含五个一级菜单。
- **平台图库**：来自小红书、抖音、微博、Instagram、X 等已采集笔记的图片素材。
- **STB 相册**：STB 图床中的相册及其图片。
- **素材**：已上传到微信素材库的图片，具有 `media_id` 或微信 URL。
- **关键词规则**：收到文本消息时按关键词匹配并被动回复的规则。

## Requirements

### Requirement 1：独立模块入口

**User Story:** AS 运营人员, I want 从平台选择页直接进入公众号模块, so that 账号、草稿、图库、关键词与消息集中管理。

#### Acceptance Criteria

1. WHEN 用户已登录并打开平台选择页, the system SHALL 显示「微信公众号」模块卡片。
2. WHEN 用户点击「微信公众号」卡片, the system SHALL 进入 `/wechat/drafts` 并显示公众号专属侧边栏。
3. The 公众号侧边栏 SHALL 包含「账号绑定」「公众号草稿」「公众号图库」「关键词回复」「消息中心」五个入口。

### Requirement 2：账号绑定与回调配置

**User Story:** AS 管理员, I want 绑定公众号并配置消息回调, so that 系统可以调用微信接口并接收粉丝消息。

#### Acceptance Criteria

1. WHEN 用户提交 AppID 与 AppSecret, the system SHALL 保存账号并支持连通性测试。
2. WHEN 用户保存回调 Token, the system SHALL 返回该账号的回调 URL `/api/wechat/callback/{account_id}`。
3. IF 微信服务器校验签名失败, the system SHALL 返回 403。
4. WHEN 微信服务器推送文本、图片或事件消息, the system SHALL 持久化消息记录。

### Requirement 3：草稿选图

**User Story:** AS 编辑, I want 从平台图库或 STB 相册选择图片, so that 公众号草稿可以复用已有素材。

#### Acceptance Criteria

1. WHEN 用户为图文选择封面, the system SHALL 支持从微信图库、平台图库和 STB 相册选择，并将图片上传为微信图片素材。
2. WHEN 用户为小多图选择图片, the system SHALL 支持多选，最多 20 张。
3. WHEN 用户为图文正文插入图片, the system SHALL 将所选图片上传为正文图片并插入 `<img>` 标签。
4. WHILE 浏览平台图库, the system SHALL 支持按平台筛选和关键词搜索。
5. WHILE 浏览 STB 相册, the system SHALL 支持先选相册再选图片。

### Requirement 4：公众号图库

**User Story:** AS 编辑, I want 管理已上传到微信的图片素材, so that 可以复用或清理素材。

#### Acceptance Criteria

1. WHEN 用户打开公众号图库, the system SHALL 按账号分页展示素材缩略图、类型与上传时间。
2. WHEN 用户上传图片, the system SHALL 上传到对应公众号素材库并刷新列表。
3. IF 素材被草稿引用, the system SHALL 阻止删除并提示引用数量。

### Requirement 5：关键词回复

**User Story:** AS 运营人员, I want 配置关键词自动回复, so that 粉丝咨询可以得到即时响应。

#### Acceptance Criteria

1. WHEN 用户创建关键词规则, the system SHALL 保存关键词、匹配方式、回复内容和启用状态。
2. WHEN 收到文本消息, the system SHALL 按精确匹配优先、包含匹配次之的顺序选择已启用规则。
3. WHEN 命中规则, the system SHALL 返回被动文本回复并记录命中次数。
4. IF 未命中规则, the system SHALL 记录消息且不返回业务回复。

### Requirement 6：消息中心

**User Story:** AS 客服, I want 查看粉丝消息并回复, so that 可以处理用户咨询。

#### Acceptance Criteria

1. WHEN 用户打开消息中心, the system SHALL 按账号、消息类型和关键词分页展示消息。
2. WHEN 用户发送文本回复, the system SHALL 调用微信客服消息接口并记录出站消息。
3. IF 微信接口返回错误, the system SHALL 展示错误信息并保留消息记录。
