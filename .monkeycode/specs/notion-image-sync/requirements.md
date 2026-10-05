# Requirements Document

## Introduction

将图片中心的图片数据同步写入 Notion 数据库：管理员按指引手动创建目标数据库并在管理端完成配置后，系统在图片上传成功时自动推送，同时在管理端提供单条与批量手动推送。重复推送更新既有 Notion 行，失败项可在管理端重试。

## Glossary

- **System**: 图床管理端（stb）前端与服务端整体
- **Integration Token**: Notion Internal Integration 的密钥
- **Target Database**: 用户手动创建的 Notion 数据库，每张图片对应一行
- **Property Template**: 管理端提供的属性列清单，用户按清单建库
- **Image Payload**: 图片记录映射出的 Notion properties 数据集
- **Sync Record**: 服务端保存的"图片 → Notion page"映射
- **Manual Push**: 管理员在管理端对单张或批量图片触发的推送
- **Auto Push**: 图片上传成功后系统自动执行的推送

## Requirements

### Requirement 1: 建库指引与凭据配置

**User Story:** AS 管理员, I want 按管理端指引在 Notion 手动建库并填入 Token 与 Database ID, so that 系统具备写入目标。

#### Acceptance Criteria

1. WHEN 管理员打开 Notion 设置面板, the System SHALL 展示完整属性列清单（名称/链接/标签/相册/存储类型/大小/上传时间/上传者/备注/MD5 及类型要求）且提供一键复制
2. WHEN 管理员保存 Token 与 Database ID, the System SHALL 调用 Notion API 校验凭据与数据库可达性后持久化，校验通过显示成功、失败显示具体原因
3. WHILE 凭据缺失或校验未通过, the System SHALL 禁用自动同步且推送接口返回明确错误

### Requirement 2: 上传自动同步

**User Story:** AS 系统, I want 新图片上传成功后自动推送, so that 无需人工即可保持 Notion 数据同步。

#### Acceptance Criteria

1. WHEN 一张图片完成入库且自动同步已启用, the System SHALL 在后台执行 Auto Push 且上传响应不等待推送结果
2. WHEN 秒传命中既有记录, the System SHALL 跳过 Auto Push（该记录已同步过或由其首次入库时负责）
3. IF Auto Push 失败, the System SHALL 记录失败原因与图片 id 并支持在管理端批量重试

### Requirement 3: 单条手动推送

**User Story:** AS 管理员, I want 对单张图片手动触发推送, so that 可以随时补推或更新。

#### Acceptance Criteria

1. WHEN 管理员对单张图片触发推送, the System SHALL 写入 Target Database 并返回成功
2. WHEN 该图片已存在 Sync Record, the System SHALL 更新既有 Notion page 的 properties
3. IF 推送失败, the System SHALL 展示失败原因且该图片同步状态保持未同步

### Requirement 4: 批量手动推送与失败重试

**User Story:** AS 管理员, I want 按当前筛选结果批量推送并重试失败项, so that 存量图片可以快速补齐。

#### Acceptance Criteria

1. WHEN 管理员触发批量推送, the System SHALL 对当前筛选结果逐条推送并汇总成功与失败数量
2. IF 批量推送中单条失败, the System SHALL 继续处理余下图片并结束时列出失败项
3. WHEN 批量推送进行中, the System SHALL 显示进度且阻止重复提交
4. WHEN 管理员触发失败重试, the System SHALL 仅推送此前失败且未同步的图片

### Requirement 5: Image Payload 字段映射

**User Story:** AS 内容运营, I want Notion 行是可筛选的结构化字段, so that 可按标签、相册、类型等维度筛选。

#### Acceptance Criteria

1. WHEN 图片被推送, the System SHALL 写入：文件名（title）、图片链接（url）、标签（multi_select）、相册名（select）、存储类型（select）、大小 MB（number）、上传时间（date，北京时间 +08:00）、上传者（select）、备注（rich_text）、MD5（rich_text）
2. IF 可选字段为空, the System SHALL 跳过对应 property 而非写入空值
3. WHEN 标签超出 Notion 限制, the System SHALL 截断至合法长度与数量后写入

### Requirement 6: 配置与推送的操作权限

**User Story:** AS 系统, I want 推送由系统自动执行且管理端入口仅管理员可用, so that 权限边界与现有管理端一致。

#### Acceptance Criteria

1. WHILE 自动同步已启用且凭据有效, the System SHALL 无需人工干预执行 Auto Push
2. WHEN 非管理员身份请求推送或 Notion 配置接口, the System SHALL 拒绝该请求
