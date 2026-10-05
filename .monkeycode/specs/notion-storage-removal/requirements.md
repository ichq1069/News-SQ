# Requirements Document

## Introduction

移除图床的 Notion 文件存储能力：删除存储源类型 `notion` 的 File Upload 存文件流程与 `/api/notion-files` 稳定链接中转层。已存入 Notion 的存量图片记录直接下线，不再提供访问。既有的 Notion 元数据同步（notion-image-sync：把图片元数据行推送到 Notion 数据库）完整保留。

## Glossary

- **Notion Storage Source**: 存储源列表中类型为 `notion` 的存储源，图片文件经 Notion File Upload 写入工作区
- **Resolver**: `/api/notion-files/:path` 稳定链接中转层，将对外链接解析为 Notion 临时签名 URL
- **Metadata Sync**: 既有功能 notion-image-sync，将图片元数据行推送到 Notion 数据库
- **Sync Page**: Metadata Sync 在 Notion 数据库中生成的图片元数据行
- **Local Fallback**: 存量 notion 存储源在移除后承载上传时回落到的本地存储

## Requirements

### Requirement 1: 存储类型枚举移除

**User Story:** AS 管理员, I want 存储源类型列表不再包含 notion, so that 新建存储源时不会进入已废弃的 Notion 文件存储流程。

#### Acceptance Criteria

1. WHEN 管理员新建或编辑存储源, the System SHALL 仅提供 local、oss、cos、r2、s3、qiniu、upyun、sftp、ftp、webdav、telegram、github 类型选项
2. WHEN 管理员加载存储源配置页面, the System SHALL 从类型枚举、默认配置模板与表单渲染中移除 notion 项
3. WHEN 存储源配置数据写入数据库, the System SHALL 以移除 notion 后的枚举校验 `storage.type`

### Requirement 2: 存量 notion 存储源处置

**User Story:** AS 管理员, I want 配置里遗留的 notion 存储源有明确的下线状态, so that 不会误将其用于新上传。

#### Acceptance Criteria

1. WHEN 存储源列表包含 `type === 'notion'` 的遗留源, the System SHALL 将其标记为已废弃状态并展示下线提示
2. WHEN 管理员选择默认存储源, the System SHALL 将已废弃的 notion 源排除在可选项之外
3. WHEN 上传目标命中已废弃的 notion 源, the System SHALL 自动改用本地存储完成上传并在响应中返回存储类型已回退的提示
4. IF 管理员删除已废弃的 notion 源, the System SHALL 正常执行删除流程

### Requirement 3: 上传链路移除

**User Story:** AS 系统, I want 上传流程与 Notion File Upload 完全解耦, so that 代码库中不存在失效的文件上传分支。

#### Acceptance Criteria

1. WHEN 图片上传流程执行, the System SHALL 跳过 File Upload 创建、内容上传、完成上传与 Notion 文件附加四步
2. WHEN 图片上传完成, the System SHALL 不再写入 NotionStoredFile 映射记录
3. WHEN 系统启动, the System SHALL 加载不含 `uploadFileToNotion`、`getNotionFileTarget`、`invalidateNotionFileCache` 的服务模块

### Requirement 4: Resolver 下线

**User Story:** AS 链接访问者, I want Notion 中转链接明确返回不存在, so that 下线后的路径不再消耗 Notion API 配额。

#### Acceptance Criteria

1. WHEN 客户端访问 `/api/notion-files/*`, the System SHALL 返回 404 状态码与错误信息
2. WHEN 系统运行, the System SHALL 停止 Notion 临时 URL 的获取、缓存与刷新逻辑
3. WHEN 存量 notion 图片记录被查询, the System SHALL 按普通失效记录处理且无需迁移

### Requirement 5: 元数据同步保留

**User Story:** AS 管理员, I want 图片元数据继续同步到 Notion 数据库, so that 既有的图片数据表浏览方式不受影响。

#### Acceptance Criteria

1. WHEN notion-image-sync 已配置且图片上传成功, the System SHALL 继续将元数据行推送到 Notion 数据库
2. WHEN 管理员使用同步相关功能（自动建列、回填、单条/批量同步）, the System SHALL 保持既有行为
3. WHERE NotionSync 记录存在, the System SHALL 继续维护其增量同步状态

### Requirement 6: 前端界面清理

**User Story:** AS 管理员, I want 存储源配置页与图片管理页清除 Notion 文件存储相关的文案与表单, so that 界面反映移除后的功能范围。

#### Acceptance Criteria

1. WHEN 管理员打开存储源配置页, the System SHALL 不再渲染 notion 类型的凭据表单、连接测试提示与 File Upload 说明
2. WHEN 管理员查看图片管理页, the System SHALL 以移除后的存储类型集合展示图片来源
3. WHEN 前端加载存储类型相关常量, the System SHALL 提供不含 notion 的类型清单
