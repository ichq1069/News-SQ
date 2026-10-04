# Requirements Document

## Introduction

当前系统在站点配置中只维护一份存储配置，全站上传共用同一个 `storage.type`。本需求将存储配置扩展为可同时启用的多个存储源，并通过存储组把用户与存储源关联，使图片按用户组分流到不同后端。存储组是独立于现有权限角色的维度，只决定上传目标。

已确认决策：

- 存储源由管理员在系统配置中维护；存储组管理放在独立的后台菜单页；用户归属哪个存储组由管理员在用户管理中指定，界面入口与「权限」字段分开。
- 一个存储组绑定一个启用中的存储源；绑定源停用或删除后，该组用户回落站点默认源。
- 游客上传以及未加入存储组的用户，使用站点默认存储源。
- 更换存储组只影响之后的新上传；历史图片保留在原存储，删除时按图片记录上的源处理。
- 存储组不参与权限判定，用户的 `role` 与管理后台访问规则保持不变。

## Glossary

- **System**: Stb 图床，包含 `view` 前端与 `server` 后端。
- **Storage Source**: 一套可独立启用的存储后端配置，包含类型（local、oss、cos、s3、r2、qiniu、upyun、sftp、ftp、webdav、telegram、github）及对应凭证。
- **Storage Group**: 一组用户的上传目标配置，包含名称、启用状态，并关联一个已启用的存储源。存储组与权限角色相互独立。
- **Default Storage Source**: 站点级默认存储源，游客上传与未加入启用存储组的用户使用。
- **Role**: 用户权限角色，取值 `user` 或 `admin`，决定接口鉴权结果。
- **Administrator**: `Role` 为 `admin` 的用户。
- **Registered User**: 已登录且 `Role` 为 `user` 或 `admin` 的账号。
- **Guest Uploader**: 未登录、在站点允许游客上传时发起上传的访问者。

## Requirements

### Requirement 1: 多存储源配置

**User Story:** AS Administrator, I want to configure multiple named Storage Sources in site settings, so that the System can keep several backends ready at the same time.

#### Acceptance Criteria

1. WHILE the Administrator is on the site storage settings page, the System SHALL list all configured Storage Sources with name, type, and enabled status.
2. WHEN the Administrator submits a new Storage Source with a unique name, a supported type, and complete credentials for that type, the System SHALL persist the Storage Source.
3. WHEN the Administrator edits an existing Storage Source, the System SHALL persist the updated name, type, credentials, and enabled status.
4. IF a Storage Source is marked as the Default Storage Source, the System SHALL keep exactly one Default Storage Source.
5. IF the Administrator attempts to save a Storage Source whose type credentials are incomplete, the System SHALL reject the save and display the missing fields.

### Requirement 2: 存储组管理

**User Story:** AS Administrator, I want to define named Storage Groups bound to Storage Sources, so that uploads can be routed by group.

#### Acceptance Criteria

1. WHILE the Administrator is on the Storage Group management page, the System SHALL list all Storage Groups with name, bound Storage Source, and enabled status.
2. WHEN the Administrator creates or edits a Storage Group with a unique name and an enabled Storage Source, the System SHALL persist the Storage Group.
3. IF the Administrator attempts to save a Storage Group bound to a disabled or missing Storage Source, the System SHALL reject the save.
4. WHEN the Administrator disables a Storage Group, the System SHALL route that group's subsequent uploads to the Default Storage Source.

### Requirement 3: 用户归属存储组

**User Story:** AS Administrator, I want to assign each user to a Storage Group, so that that user's uploads go to the group's backend.

#### Acceptance Criteria

1. WHEN the Administrator creates or edits a user, the System SHALL allow selecting one enabled Storage Group for that user, independent of the Role field.
2. WHILE a user belongs to an enabled Storage Group, the System SHALL use the group's Storage Source for that user's new uploads.
3. IF a user has no Storage Group or the group is disabled, the System SHALL use the Default Storage Source for that user's new uploads.
4. WHEN the Administrator changes a user's Storage Group, the System SHALL apply the new routing only to subsequent uploads.
5. WHEN the Administrator changes a user's Storage Group, the System SHALL keep the user's Role unchanged.

### Requirement 4: 存储组与权限隔离

**User Story:** AS Administrator, I want Storage Groups to stay separate from Roles, so that routing users to a different backend does not change who can access admin features.

#### Acceptance Criteria

1. THE System SHALL evaluate authorization for every endpoint using Role as the only input.
2. WHEN an Administrator changes a user's Role, the System SHALL keep the user's Storage Group unchanged.
3. WHILE a user's Storage Group changes, the System SHALL keep the permission outcome for all admin endpoints unchanged.

### Requirement 5: 游客与默认存储

**User Story:** AS Guest Uploader, I want my uploads to go to a predictable backend, so that guest files remain available after upload.

#### Acceptance Criteria

1. WHEN a Guest Uploader uploads an image, the System SHALL store the image using the Default Storage Source.
2. WHILE site anonymous upload is enabled, the System SHALL complete guest uploads without requiring a Storage Group.

### Requirement 6: 上传与删除路由

**User Story:** AS Registered User, I want uploaded images to be stored on the resolved Storage Source and deleted from that same source, so that files stay consistent.

#### Acceptance Criteria

1. WHEN a user or Guest Uploader uploads an image, the System SHALL record the Storage Source identifier on the image record.
2. WHEN a user or Administrator deletes an image, the System SHALL remove the file from the Storage Source recorded on that image.
3. IF the upload to the resolved Storage Source fails, the System SHALL return an error to the client and leave no orphan image record for that request.
4. WHEN listing or serving an image, the System SHALL use the URL produced by the Storage Source recorded on that image.

### Requirement 7: 兼容现有单存储配置

**User Story:** AS Administrator, I want existing single-storage configuration to keep working after upgrade, so that current deployments continue to accept uploads.

#### Acceptance Criteria

1. WHEN the System starts with a legacy `storage.type` configuration and no Storage Source list, the System SHALL migrate that configuration into one Storage Source and mark it as the Default Storage Source.
2. WHILE only the migrated Default Storage Source exists, the System SHALL store new uploads using that Storage Source.
