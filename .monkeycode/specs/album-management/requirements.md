# Requirements Document

## Introduction

三个问题：一是上传页 accept 把 `mp4/mov` 错拼为 `image/mp4`（无效 MIME），微信等移动端文件选择器按 accept 过滤后只能选到图片；二是相册管理员要从相册页直达上传与相册管理（权限、人员、图片、封面），避免绕行后台；三是经分享链接进入的访客页面应沉浸展示，隐藏全局头部的左上角菜单与右上角头像图标。

## Glossary

- **相册管理员**: 相册所有者本人（`album.user` 与登录用户一致）
- **相册管理页**: 相册管理员对相册权限、访问人员、图片、封面进行增删改查的独立页面
- **链接访客**: 经分享长链 `/user/:userId/album/:albumId` 或短链 `/a/:code` 进入的访问者
- **直达上传**: 从相册页发起上传并自动预选目标相册的入口

## Requirements

### Requirement 1：上传格式与相册直达上传

**User Story:** AS 移动端用户，I want 文件选择器同时列出图片与视频，so that 我在微信里也能上传视频；AS 相册管理员，I want 从相册页直接发起上传且自动存入该相册，so that 上传后无需在后台或手动移动图片。

#### Acceptance Criteria

1. WHILE 配置允许格式含视频扩展，THE 上传组件的 accept SHALL 将视频扩展映射为 `video/*` 对应 MIME、图片扩展映射为 `image/*` 对应 MIME。
2. WHEN 配置允许格式为空，THE 上传组件 accept SHALL 回退为同时接受图片与视频。
3. WHEN 相册管理员在相册页点击上传入口，THE 系统 SHALL 跳转上传页并将该相册预选为存入目标。
4. WHEN 上传页地址携带相册参数且该相册属于当前用户，THE 上传页 SHALL 预选该相册；IF 相册参数无效，THE 上传页 SHALL 正常打开且不预选。

### Requirement 2：相册管理页

**User Story:** AS 相册管理员，I want 从相册列表一键进入相册管理页，so that 我能在一个页面完成权限、人员、图片、封面的增删改查。

#### Acceptance Criteria

1. WHEN 相册管理员在相册列表点击「管理」，THE 系统 SHALL 进入该相册的管理页。
2. WHILE 处于管理页，THE 页面 SHALL 提供相册名称、权限（公开/私有/私域）与私域访问密码的查看与修改。
3. WHEN 相册为私域，THE 页面 SHALL 展示白名单成员列表并支持移除，SHALL 展示待审批访问申请并支持通过或驳回。
4. WHEN 点击封面设置，THE 系统 SHALL 支持从相册图片中选择封面与移除当前封面。
5. THE 页面 SHALL 展示相册内图片并支持批量操作：移出相册、删除、公开状态切换与逐张设为封面。
6. WHEN 点击页内上传入口，THE 系统 SHALL 跳转上传页并预选该相册。
7. IF 访问者非相册管理员，THE 系统 SHALL 拒绝进入管理页并提示无权操作。

### Requirement 3：分享链接沉浸展示

**User Story:** AS 链接访客，I want 通过分享链接进入时不出现站点导航图标，so that 浏览体验聚焦相册内容。

#### Acceptance Criteria

1. WHILE 访问者经分享长链或短链进入，THE 全局头部 SHALL 隐藏左上角菜单按钮与右上角用户头像入口。
2. WHILE 访问者经分享链接进入，THE 页面内容区 SHALL 采用无侧边菜单的独立布局。
3. WHEN 已登录相册管理员经分享链接打开本人相册，THE 手记编辑等本人能力 SHALL 保持可用。
