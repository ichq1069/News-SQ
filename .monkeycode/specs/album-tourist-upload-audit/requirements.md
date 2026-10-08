# Requirements Document

## Introduction

当前游客上传为站点全局开关（`Config.site.anonymousUpload`），游客上传时**无法指定相册**、**不记录邮箱**、图片直接进入公开池，相册主无法管控游客上传到自己相册的内容。

本功能为相册增加**游客上传开关**与**后台审核机制**：相册可独立决定是否允许游客上传；游客上传时需提供邮箱，图片进入待审核状态，由相册主/管理员审核；审核结果通过邮箱通知上传者；上传者日后以同一邮箱注册登录时，历史游客图片自动关联到其账户。

## Glossary

- **游客 (Tourist)**：未登录（无 session/token）的访问者
- **相册主 (Album Owner)**：相册的创建者（`album.user`）
- **管理员 (Admin)**：`role === 'admin'` 的用户
- **审核人 (Reviewer)**：相册主或管理员
- **游客上传 (Tourist Upload)**：游客向相册上传图片的行为
- **待审核 (Pending)**：游客上传的图片尚未被审核的状态
- **审核通过 (Approved)**：审核人批准图片，图片公开展示
- **审核拒绝 (Rejected)**：审核人拒绝图片，图片不展示

## Requirements

### FR-1：相册级游客上传开关

**User Story:** AS 相册主, I want 在相册设置中开启/关闭「允许游客上传」, so that 我可以自主决定是否接受游客向我的相册上传图片。

#### Acceptance Criteria

1. WHEN 相册被创建, the album SHALL have `allowTouristUpload` 默认为 `false`
2. WHEN `allowTouristUpload` 为 `true`, 游客 SHALL 可以向该相册上传图片
3. WHEN `allowTouristUpload` 为 `false`, 游客向该相册上传时 the system SHALL 返回 403 拒绝
4. WHEN 相册主修改 `allowTouristUpload`, the change SHALL 立即生效无需重启
5. WHERE 相册主查看相册设置, the system SHALL 显示「允许游客上传」开关

### FR-2：游客上传需提供邮箱

**User Story:** AS 游客, I want 上传时填写我的邮箱, so that 审核结果可以通知我，且日后登录时能关联我之前上传的图片。

#### Acceptance Criteria

1. WHEN 游客上传图片到相册, the request SHALL 包含上传者邮箱字段
2. IF 邮箱字段为空或格式非法, the system SHALL 返回 400 拒绝上传
3. WHERE 游客上传表单被展示, the system SHALL 显示邮箱输入框（必填）
4. THE 邮箱 SHALL 与上传的图片一起持久化存储

### FR-3：游客上传图片进入待审核状态

**User Story:** AS 相册主, I want 游客上传的图片先进入待审核队列, so that 我可以审查后再决定是否公开展示。

#### Acceptance Criteria

1. WHEN 游客上传图片成功, the image SHALL 被创建且状态为 `pending`
2. WHILE 图片状态为 `pending`, the image SHALL 不对公众展示（分享页/广场不可见）
3. WHERE 审核队列被查询, the system SHALL 返回所有状态为 `pending` 的游客上传图片
4. THE 图片 SHALL 记录上传者邮箱、上传时间、所属相册

### FR-4：审核机制

**User Story:** AS 审核人, I want 在后台审核待审图片，点击通过或拒绝, so that 我可以管控相册内容。

#### Acceptance Criteria

1. WHEN 审核人查看待审图片, the system SHALL 提供「通过」和「拒绝」操作
2. WHEN 审核人点击通过, the image 状态 SHALL 变为 `approved`，图片立即公开展示
3. WHEN 审核人点击拒绝, the image 状态 SHALL 变为 `rejected`，图片不展示
4. WHEN 审核人拒绝, the reviewer SHALL 可选填写拒绝原因
5. THE 审核动作 SHALL 记录审核人、审核时间、审核结果、拒绝原因（若有）
6. IF 图片已被他人审核, the system SHALL 拒绝重复审核（同一图片只能审核一次）
7. WHERE 审核人是相册主, the system SHALL 允许审核；WHERE 审核人是管理员, the system SHALL 允许审核任何相册的待审图片；WHERE 审核人既非相册主也非管理员, the system SHALL 返回 403

### FR-5：审核结果邮箱通知

**User Story:** AS 游客, I want 上传后收到审核结果的通知邮件, so that 我知道我的图片是否通过。

#### Acceptance Criteria

1. WHEN 图片审核通过, the system SHALL 向上传者邮箱发送通过通知邮件
2. WHEN 图片审核拒绝, the system SHALL 向上传者邮箱发送拒绝通知邮件（包含拒绝原因，若有）
3. THE 邮件 SHALL 包含相册名称、图片名称、审核结果
4. IF 邮件发送失败, the system SHALL 记录日志但不阻塞审核流程

### FR-6：登录后关联历史游客图片

**User Story:** AS 曾以游客身份上传图片的用户, I want 用同一邮箱注册登录后，我之前的游客图片自动关联到我的账户, so that 我的上传记录不会丢失。

#### Acceptance Criteria

1. WHEN 用户以邮箱注册/登录, the system SHALL 查询该邮箱是否存在待审核或已审核的游客上传图片
2. WHERE 存在历史游客图片, the system SHALL 将这些图片的上传者关联到该用户账户
3. THE 关联操作 SHALL 在用户首次登录时执行，且为幂等操作（重复登录不重复关联）
4. WHERE 图片已被关联到其他账户, the system SHALL 不重复关联

## Non-Functional Requirements

- **安全**：游客上传仍需通过 IP 白名单与每日限额（`checkIpWhitelist`/`checkDailyLimit`）
- **性能**：审核队列查询应有索引支持，避免全表扫描
- **可审计**：所有审核动作留痕，可追溯