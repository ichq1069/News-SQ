# Requirements Document

## Introduction

对齐后台相册管理与前台/旧版本的相册能力：后台相册列表提供分享与「上传到此相册」入口、编辑弹窗补齐前台管理项（游客上传开关、密码保持/清除、封面管理）、列表增强全用户相册信息（封面、开关、统计列）、修复前台「导入压缩包」误触发媒体选择器的问题、后台相册管理新增压缩包导入（两处入口）、后台左侧菜单去掉「后台管理」一级分组并将菜单项提升为一级。

## Glossary

- **管理员**: 持有 admin 角色的已登录用户
- **分享链接**: `${site.url}/a/<encodeAlbumId(albumId)>` 形式的相册访问短链
- **压缩包导入**: 将本地 .zip 文件提交至 `/api/upload/zip` 后台异步解析入库的任务
- **封面回退**: 相册无手动封面时按日期倒序取首张图片作为展示封面
- **独立图片**: 未归属任何相册的图片（压缩包导入可不选目标相册时产生）
- **文件选择器**: 浏览器/系统的通用文件打开对话框（可选择任意后缀文件）
- **媒体选择器**: 移动端或浏览器对 `accept` 为图片/视频的输入所打开的相册/视频专用选择界面

## Requirements

### Requirement 1: 后台相册分享

**User Story:** AS 管理员, I want 在后台相册列表一键复制分享链接, so that 无需进入前台即可对外分享相册。

#### Acceptance Criteria

1. WHEN 管理员对权限为「公开」或「私域」的相册点击操作列的「分享」, THE 系统 SHALL 将该相册的分享链接写入剪贴板并显示成功提示
2. WHEN 相册权限为「私有」, THE 系统 SHALL 在操作列隐藏「分享」按钮
3. WHEN 相册列表渲染, THE 系统 SHALL 保持「编辑」「网页导入」「删除」既有操作可用

### Requirement 2: 后台编辑弹窗对齐前台基本信息

**User Story:** AS 管理员, I want 在后台编辑相册的名称、权限、访问密码与游客上传开关, so that 后台与前台「相册管理」页具备同等编辑能力。

#### Acceptance Criteria

1. WHEN 管理员打开编辑弹窗, THE 弹窗 SHALL 提供相册名称、权限、访问密码、游客上传开关四个编辑项
2. WHEN 管理员保存编辑, THE 系统 SHALL 持久化名称、权限与游客上传开关
3. WHEN 权限为「私域」且管理员留空访问密码输入框, THE 系统 SHALL 保持原访问密码不变
4. WHEN 管理员点击「清除密码」, THE 系统 SHALL 将该相册访问密码置空
5. WHEN 权限由其他值变更为「私有」并保存, THE 系统 SHALL 清空关注数并驳回该相册待审批的访问申请
6. WHEN 管理员打开新建弹窗, THE 弹窗 SHALL 维持用户选择、名称、权限的既有行为

### Requirement 3: 封面管理入后台

**User Story:** AS 管理员, I want 在后台查看与移除相册封面, so that 封面维护无需切换到前台。

#### Acceptance Criteria

1. WHEN 相册列表渲染, THE 列表 SHALL 展示封面缩略图列（手动封面优先，缺失时展示封面回退图）
2. WHEN 管理员在编辑弹窗对已设手动封面的相册点击「移除封面」, THE 系统 SHALL 清除手动封面并回退为首图展示
3. WHEN 管理员在图片页签将图片设为封面, THE 系统 SHALL 更新该相册手动封面（既有能力保持）

### Requirement 4: 全用户相册信息视图

**User Story:** AS 管理员, I want 在后台一屏掌握所有用户的相册信息与统计, so that 无需逐个用户进入前台即可完成巡检。

#### Acceptance Criteria

1. WHILE 管理员位于相册列表页, THE 列表 SHALL 展示全部用户（而非仅当前管理员）的相册
2. WHEN 相册列表渲染, THE 每行 SHALL 展示相册名称、所属用户、权限、封面缩略图、图片数量、游客上传开关状态、浏览量、关注数、创建时间、最后修改时间
3. WHEN 管理员输入用户名或相册名并检索, THE 列表 SHALL 按条件过滤并保持分页

### Requirement 5: 前台「导入压缩包」文件选择修复

**User Story:** AS 前台用户, I want 点击「导入压缩包」打开通用文件选择器, so that 能选中 .zip 而非只能选图片或视频。

#### Acceptance Criteria

1. WHEN 用户点击「导入压缩包」按钮, THE 系统 SHALL 仅打开 accept=.zip 的通用文件选择器
2. WHEN 压缩包文件选择器被触发, THE 系统 SHALL 不同时触发图片/视频的媒体选择器
3. WHEN 用户选择后缀为 .zip 以外的文件, THE 系统 SHALL 拒绝提交并提示「请选择 .zip 压缩包」

### Requirement 6: 后台相册管理导入压缩包

**User Story:** AS 管理员, I want 在后台相册列表页与相册图片页签导入压缩包, so that 批量入库无需回到前台首页。

#### Acceptance Criteria

1. WHEN 管理员在相册列表页签顶部或「相册图片」页签点击「导入压缩包」, THE 系统 SHALL 打开导入弹窗并支持选择目标相册
2. WHEN 管理员在相册图片页签发起导入, THE 系统 SHALL 默认将当前所选相册作为目标相册
3. WHEN 管理员未选择目标相册, THE 系统 SHALL 允许提交并将图片导入为独立图片
4. WHILE 导入任务进行中, THE 系统 SHALL 展示任务状态、已处理/总数与百分比进度
5. WHEN 导入任务到达终态, THE 系统 SHALL 展示成功导入、MD5 秒传、感知去重、跳过、失败的分类计数
6. IF 存在进行中的导入任务, THE 系统 SHALL 恢复该任务的进度展示
7. WHEN 提交的文件后缀为 .zip 以外的类型, THE 系统 SHALL 拒绝提交并提示错误

### Requirement 7: 后台相册「上传到此相册」入口

**User Story:** AS 管理员, I want 从后台相册列表直接进入前台上传页并选中该相册, so that 上传图片时无需在前台重新定位相册。

#### Acceptance Criteria

1. WHEN 管理员点击操作列的「上传到此相册」, THE 系统 SHALL 打开前台上传页并携带该相册标识使其自动选中目标相册

### Requirement 8: 后台左侧菜单层级提升

**User Story:** AS 管理员, I want 后台菜单项直接作为一级菜单展示, so that 减少一级「后台管理」分组的点击层级。

#### Acceptance Criteria

1. WHEN 管理员进入后台, THE 左侧导航 SHALL 将原「后台管理」分组下的菜单项直接提升为一级菜单
2. WHEN 菜单渲染, THE 系统 SHALL 不再展示「后台管理」一级分组容器
3. WHEN 菜单项被点击, THE 各菜单 SHALL 保持既有路由跳转与「相册管理」待审角标展示
