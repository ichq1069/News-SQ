# Requirements Document

## Introduction

将 Notion 接入为图床的存储源类型之一：图片文件经 Notion File Upload API 写入 Notion 工作区并附到数据库行，经图床统一的稳定 URL 对外提供访问。因 Notion 托管文件的读取链接为带过期时间的临时签名 URL，系统需通过中转层维持对外链接稳定。

## Glossary

- **Notion Storage Source**: 存储源列表中类型为 `notion` 的存储源
- **File Upload**: Notion `POST /v1/file_uploads` 创建的上传对象，含 upload_url 与 complete_url
- **Stable URL**: 图床对外承诺长期有效的图片访问地址
- **Resolver Layer**: 将 Stable URL 解析为当前有效 Notion 临时 URL 的后端中转
- **Sync Page**: 存放图片文件与元数据的 Notion 数据库行

## Requirements

### Requirement 1: Notion 存储源配置

**User Story:** AS 管理员, I want 在存储源列表新增 Notion 类型并填入凭据, so that 可以把 Notion 作为图片存放位置。

#### Acceptance Criteria

1. WHEN 管理员新建存储源并选择类型 `notion`, the System SHALL 要求填写 Integration Token、Database ID 与可选的代理设置
2. WHEN 管理员对 Notion 存储源执行连接测试, the System SHALL 校验凭据与数据库可达性并返回结果
3. IF Token 或 Database ID 无效, the System SHALL 拒绝将该源设为默认存储源

### Requirement 2: 上传写入 Notion

**User Story:** AS 系统, I want 图片上传到 Notion 源时自动完成 File Upload 全流程, so that 文件实际落盘 Notion 工作区。

#### Acceptance Criteria

1. WHEN 上传目标为 Notion 源, the System SHALL 依次执行创建 File Upload、上传文件内容、完成上传、附到 Sync Page 四步
2. IF 任一步骤失败, the System SHALL 返回明确失败原因且不产生孤儿图片记录
3. WHEN 文件超出 Notion 单文件大小限制, the System SHALL 在上传前拒绝并提示限制值
4. WHEN Notion API 返回 429, the System SHALL 退避重试后仍失败才报错

### Requirement 3: 稳定链接访问

**User Story:** AS 图片使用者, I want 分享出去的链接长期可访问, so that 不因 Notion 临时 URL 过期而失效。

#### Acceptance Criteria

1. WHEN 客户端访问 Notion 源图片的 Stable URL, the System SHALL 由 Resolver Layer 返回当前有效的图片内容或跳转
2. WHEN Notion 临时 URL 过期, the System SHALL 自动获取新 URL 继续提供访问
3. WHILE Resolver 命中有效缓存, the System SHALL 直接复用缓存而不请求 Notion API

### Requirement 4: 删除与一致性

**User Story:** AS 管理员, I want 删除图片时同步清理 Notion 文件, so that 工作区无残留。

#### Acceptance Criteria

1. WHEN 删除 Notion 源图片, the System SHALL 将对应 Notion 文件移入回收站并删除 Sync Page 附件
2. IF Notion 清理失败, the System SHALL 记录失败原因并保留本地记录供重试

### Requirement 5: 与 Notion 元数据同步的关系

**User Story:** AS 管理员, I want 存储与元数据同步共用一份 Notion 配置, so that 不必维护两套凭据。

#### Acceptance Criteria

1. WHEN Notion 源被使用, the System SHALL 复用已配置的 Integration Token 与 Database ID
2. WHEN 图片写入 Notion 源, the System SHALL 同时生成元数据 Sync Page（与推送同步共用映射记录）
