# Requirements Document

## Introduction

本需求覆盖后台管理体验与 AI 能力的一批增强，共 6 项：后台顶栏登录态显示修复、导入任务条数与明细、相册用户默认全量列表、审核角标与通知、相册内图片增删改查、AI 对话的数据库查询/设置入口/图片视觉解析。

## Glossary

- **后台顶栏**: Soybean Admin 布局（`base-layout`）顶部的全局头部区域，含用户头像菜单。
- **导入任务**: `ImportTask` 模型对应的链接导入、网页导入、链接收集任务。
- **导入条数**: 单个导入任务中导入成功的图片数量与失败数量。
- **白名单成员**: `Album.whitelist` 中的用户，即相册的授权访问者。
- **待审事项**: 游客上传（status=pending）与访问申请（status=pending）两类审核对象的合称。
- **角标**: 后台侧边栏菜单项上展示的待审数量标记。
- **站内通知**: 存储于服务端、供管理员在后台查看与已读的消息记录。
- **视觉解析**: 由多模态模型对图片内容进行识别、描述与信息提取的能力。
- **只读数据库查询**: AI 对话中对业务数据执行的限定只读范围的统计与检索。

## Requirements

### Requirement 1 后台顶栏登录态显示

**User Story:** AS 管理员, I want 后台顶栏在登录后显示我的账号状态, so that 我能确认登录有效并访问个人菜单。

#### Acceptance Criteria

1. WHILE 管理员已登录且刷新页面或直达后台路由, THE 顶栏 SHALL 显示用户头像与用户名及下拉菜单。
2. IF 本地无有效登录令牌, THE 顶栏 SHALL 显示「登录 / 注册」按钮。
3. WHEN 管理员点击「登录 / 注册」, THE 系统 SHALL 跳转登录页并在登录成功后进入后台。
4. WHEN 登录令牌失效或被登出, THE 顶栏 SHALL 切换回「登录 / 注册」状态。

### Requirement 2 导入任务条数与明细

**User Story:** AS 管理员, I want 导入任务列表展示每个任务的导入条数并可查看逐条明细, so that 我能快速评估导入结果。

#### Acceptance Criteria

1. WHILE 导入任务列表展示, THE 列表 SHALL 为每个任务展示导入条数（成功数与失败数）。
2. WHEN 管理员点击某任务的详情操作, THE 系统 SHALL 展示该任务的逐条结果，包含链接、状态与错误信息。
3. WHILE 任务处于进行中状态, THE 导入条数 SHALL 随任务进度刷新。
4. IF 任务不存在逐条结果数据, THE 详情区域 SHALL 显示空状态提示。

### Requirement 3 相册用户默认全量列表

**User Story:** AS 管理员, I want 相册用户页签默认展示全部相册的白名单成员, so that 我无需先选择相册即可总览授权情况。

#### Acceptance Criteria

1. WHEN 管理员进入相册用户页签, THE 系统 SHALL 默认展示全部相册的白名单成员列表并包含所属相册信息。
2. WHEN 管理员选择具体相册, THE 列表 SHALL 过滤为该相册的白名单成员。
3. WHEN 管理员加入或移除白名单成员, THE 列表 SHALL 立即反映变更结果。
4. WHILE 全量列表数据量超出单屏容量, THE 系统 SHALL 提供分页或搜索定位能力。

### Requirement 4 审核角标与通知

**User Story:** AS 管理员, I want 存在待审事项时侧边栏出现数量角标并收到站内通知, so that 我不会遗漏审核。

#### Acceptance Criteria

1. WHILE 存在待审游客上传或待审访问申请, THE 后台侧边栏相册管理菜单项 SHALL 展示待审总数角标。
2. IF 待审事项数量为零, THE 角标 SHALL 隐藏。
3. WHEN 待审数量发生变化, THE 角标 SHALL 在设定的时间间隔内完成更新。
4. WHEN 新待审事项产生, THE 系统 SHALL 生成一条站内通知供管理员查看。
5. WHEN 新待审事项产生, THE 系统 SHALL 通过 SMTP 向指定收件人发送审核提醒邮件。
6. WHEN 管理员点击角标或站内通知, THE 系统 SHALL 跳转至相册管理审核页签并定位对应列表。
7. WHEN 管理员将站内通知标记为已读, THE 系统 SHALL 更新通知状态并同步未读计数。
8. IF SMTP 未配置或邮件发送失败, THE 系统 SHALL 保证站内通知与角标正常生效并记录失败日志。

### Requirement 5 相册内图片增删改查

**User Story:** AS 管理员, I want 在相册管理内直接完成相册图片的查看与维护, so that 我无需切换页面即可管理相册内容。

#### Acceptance Criteria

1. WHEN 管理员选择相册并进入相册图片区域, THE 系统 SHALL 展示该相册的图片列表，包含缩略图、名称、公开状态与时间信息。
2. WHEN 管理员执行单图删除, THE 系统 SHALL 要求二次确认并从列表移除该图片。
3. WHEN 管理员执行编辑备注或标签, THE 系统 SHALL 持久化变更并刷新列表展示。
4. WHEN 管理员执行移出相册或移动到其他相册, THE 系统 SHALL 更新目标相册归属并刷新列表。
5. WHEN 管理员执行设为封面, THE 系统 SHALL 将该图片设为相册封面并同步封面标识。
6. WHEN 管理员切换图片公开状态, THE 系统 SHALL 更新该图片的公开属性。
7. WHEN 管理员多选图片, THE 系统 SHALL 支持批量删除、批量移动、批量移出与批量公开设置。
8. WHILE 相册内没有图片, THE 系统 SHALL 显示空状态提示。

### Requirement 6 AI 对话能力增强

本需求含三个子能力：数据库信息查询、设置页入口、图片视觉解析。

**User Story:** AS 管理员, I want 在 AI 对话中查询业务数据、跳转设置页并解析图片内容, so that 我用一个对话入口完成运营信息获取与配置导航。

#### Acceptance Criteria

1. WHEN 管理员在对话中发起数据查询, THE 系统 SHALL 在只读边界内按集合与条件执行查询并返回结果，同时展示执行过程。
2. IF 查询请求超出只读数据范围或触及未授权集合, THE 系统 SHALL 返回拒绝提示。
3. IF 查询条件包含写操作语义, THE 系统 SHALL 返回不支持提示。
3. WHEN 对话结果或快捷指令包含设置页跳转意图, THE 前端 SHALL 跳转到对应后台设置页面。
4. WHILE 对话页展示中, THE 页面 SHALL 提供指向后台各设置功能页的快捷入口。
5. WHEN 管理员在对话中提供图片（上传本地文件、粘贴图片链接或从图库选择图片）, THE 系统 SHALL 调用多模态模型返回该图片的视觉解析结果。
6. IF 图片无法访问或解析失败, THE 系统 SHALL 返回明确的错误提示。
