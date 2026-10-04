# Requirements Document — 相册私域与圈子化

Feature: album-privacy-circles
Date: 2026-10-04

## Introduction

增强相册能力：权限升级为公开/私有/私域三档，私域支持密码访问与成员白名单；相册列表升级为圈子式 UI（关注、图片数量、最近更新时间、多维排序）；编辑相册弹窗内提供相册图片多选管理。

## Glossary

- **相册**: 用户创建的图片集合，属于唯一创建者
- **私域相册**: 权限为 restricted 的相册，内容访问需要密码或白名单授权
- **圈子式列表**: 以卡片展示相册封面、图片数量、最近更新时间、关注数的列表形态
- **关注**: 登录用户对公开或私域相册建立的订阅关系
- **白名单**: 私域相册创建者授权访问的用户列表
- **会话授权**: 密码校验通过后写入浏览器会话的私域访问凭证

## Requirements

### Requirement 1 — 相册权限三档

**User Story:** AS 相册创建者, I want 在公开/私有/私域三档中选择权限, so that 我能控制相册的可见与访问范围。

#### Acceptance Criteria

1. WHEN 用户创建或编辑相册, the system SHALL 提供 public（公开）、private（私有）、restricted（私域）三个权限选项
2. WHEN 用户将相册权限保存为 restricted, the system SHALL 持久化该权限并使相册进入私域访问控制
3. WHEN 权限为 private 的相册出现在他人列表, the system SHALL 从他人列表中排除该相册
4. WHEN 权限为 restricted 的相册出现在公开列表, the system SHALL 展示相册卡片但对内容实施私域授权校验

### Requirement 2 — 私域密码访问

**User Story:** AS 访客, I want 通过相册密码申请查看私域相册, so that 我无需注册账号也能获授权浏览。

#### Acceptance Criteria

1. WHEN 未获授权访客打开私域相册分享页, the system SHALL 展示密码输入表单与申请入口
2. WHEN 访客提交的密码与相册设置的访问密码一致, the system SHALL 签发该浏览器会话的访问凭证并展示相册内容
3. IF 访客连续提交错误密码 5 次, the system SHALL 拒绝该来源 10 分钟后再接受提交
4. WHEN 相册创建者未设置访问密码, the system SHALL 隐藏密码表单并保留申请与白名单途径

### Requirement 3 — 私域白名单与申请审批

**User Story:** AS 相册创建者, I want 白名单直通与申请审批两种授权途径, so that 成员既能被主动邀请也能主动申请。

#### Acceptance Criteria

1. WHEN 相册创建者在私域相册管理中提交已有注册用户名, the system SHALL 将该用户加入白名单并立即生效
2. WHEN 白名单用户打开该私域相册, the system SHALL 直接展示相册内容
3. WHEN 登录用户在私域相册页提交访问申请, the system SHALL 生成待审批申请并通知相册创建者
4. WHEN 相册创建者通过某条申请, the system SHALL 将申请人加入白名单并记录审批结果
5. WHEN 相册创建者驳回某条申请, the system SHALL 记录驳回结果且申请人的访问权限保持未授权
6. WHEN 相册创建者从白名单移除用户, the system SHALL 终止该用户对相册的后续访问

### Requirement 4 — 编辑相册弹窗内图片管理

**User Story:** AS 相册创建者, I want 在编辑相册弹窗内直接多选管理相册图片, so that 我调整相册时无需切换视图。

#### Acceptance Criteria

1. WHEN 用户打开编辑相册弹窗, the system SHALL 提供进入相册图片管理的入口
2. WHEN 用户在弹窗内进入图片管理, the system SHALL 展示该相册全部图片并支持多选
3. WHEN 用户对多选图片执行移出相册、移动到其他相册、设置公开、设置私密、删除操作, the system SHALL 将操作应用到全部所选图片并刷新展示
4. IF 批量操作部分失败, the system SHALL 展示成功与失败数量

### Requirement 5 — 圈子式相册列表

**User Story:** AS 用户, I want 相册列表以圈子卡片展示关键信息, so that 我能快速了解每个相册的规模与活跃度。

#### Acceptance Criteria

1. WHILE 用户浏览相册列表, the system SHALL 在每张卡片展示封面、相册名、图片数量、最近更新时间、关注数
2. WHEN 相册内图片发生增删或权限变更, the system SHALL 更新该相册的最近更新时间
3. WHEN 用户提供排序选择, the system SHALL 支持按最近更新时间、图片数量、关注数量、创建时间排序

### Requirement 6 — 相册关注

**User Story:** AS 登录用户, I want 关注感兴趣的相册, so that 相册更新时我能回访查看。

#### Acceptance Criteria

1. WHEN 登录用户对公开或私域相册执行关注, the system SHALL 记录关注关系并累加关注数
2. WHEN 已关注相册的用户再次执行关注操作, the system SHALL 解除该关注关系并递减关注数
3. WHEN 用户打开关注列表, the system SHALL 按最近更新时间展示所关注相册
4. WHEN 相册权限变更为 private, the system SHALL 将该相册从非创建者的关注列表中移除

### Requirement 7 — 关注动态 feed

**User Story:** AS 关注者, I want 一个动态页展示所关注相册的最新图片, so that 我集中查看圈子更新。

#### Acceptance Criteria

1. WHEN 用户打开动态页, the system SHALL 按时间倒序展示所关注相册新增的图片流水
2. WHEN 动态条目超过单页容量, the system SHALL 提供分页或滚动加载
3. WHEN 用户未关注任何相册, the system SHALL 展示空态与相册推荐入口
4. WHEN 所关注相册变更为 private 且用户非创建者, the system SHALL 从动态流中排除该相册条目
