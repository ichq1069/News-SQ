# Requirements Document — 前端 UI 重写（Soybean Admin 底座）

## Introduction

在保留既有 Express/MongoDB 后端与全部 API 契约、数据库数据不变的前提下，用 Soybean Admin（Vue 3 + TypeScript + Naive UI + UnoCSS + Vite）作为新前端底座，重写除分享页之外的全部页面（后台管理、登录注册、前台浏览与个人页），统一视觉与交互体系。

## Glossary

- **新前端**: 基于 Soybean Admin 底座重建的 `view/` 应用
- **旧前端**: 当前线上 `view/` 应用（Vue 3 + Ant Design Vue 4 + Element Plus 混用）
- **分享页**: `UserPublicAlbumDetail.vue` 及其路由 `/a/:code`、`/user/:userId/album/:albumId`
- **API 契约**: 既有 `/api/*` 端点的路径、请求体、响应结构与鉴权方式
- **功能等价**: 每个页面在新前端上可完成与旧前端相同的用户操作并得到相同的业务结果

## Requirements

### Requirement 1: 新前端底座

**User Story:** AS 项目维护者, I want 采用 Soybean Admin 作为新前端工程底座, so that 布局、路由、主题与组件体系统一且有成熟社区维护。

#### Acceptance Criteria

1. WHEN 执行构建, THE 新前端 SHALL 产出静态资源到 `server/public` 并使现有部署链路可直接使用
2. WHEN 管理员浏览后台, THE 新前端 SHALL 提供 Soybean 风格的侧边导航、顶栏、标签页与暗色模式切换
3. WHEN 开发者新增页面, THE 新前端 SHALL 通过约定的路由与菜单注册方式使页面出现在导航中
4. WHERE 旧前端组件库为 Ant Design Vue 与 Element Plus, THE 新前端 SHALL 统一采用 Naive UI 呈现交互组件

### Requirement 2: 后台管理页面功能等价迁移

**User Story:** AS 管理员, I want 全部后台页面在新前端上功能与旧版一致, so that 迁移后日常管理操作照常进行。

#### Acceptance Criteria

1. WHEN 管理员打开仪表盘、用户、图片、相册、存储组、配置、日志、链接库、邀请码、智能体、AI 对话任一页面, THE 新前端 SHALL 调用与旧前端相同的 API 端点并展示等价的数据
2. WHEN 管理员在新前端执行增删改查、批量操作、导入、任务取消、定时计划管理等操作, THE 系统 SHALL 产生与旧前端相同的后端数据变更
3. WHEN 管理员在新前端查看任务日志, THE 页面 SHALL 展示创建时间、更新时间、进度与逐条结果
4. WHEN 后端接口返回错误, THE 新前端 SHALL 展示与错误信息对应的中文提示

### Requirement 3: 前台与个人页面功能等价迁移

**User Story:** AS 注册用户, I want 登录注册、首页、图库、动态、我的、设置、文档、相册管理、用户主页页面在新前端上照常使用, so that 日常浏览与相册维护不受迁移影响。

#### Acceptance Criteria

1. WHEN 用户访问登录、注册、找回密码页面, THE 新前端 SHALL 完成与旧前端相同的认证流程并遵守相同的回跳参数 `redirect`
2. WHEN 用户访问首页、图库、动态、我的、用户主页页面, THE 新前端 SHALL 以等价的信息架构展示相册与图片数据
3. WHEN 用户编辑资料、修改密码、管理相册、操作图片, THE 新前端 SHALL 调用与旧前端相同的 API 并产生相同结果
4. WHEN 未登录用户访问需登录页面, THE 路由守卫 SHALL 将其重定向至登录页并携带回跳地址
5. WHERE 前台页面采用统一设计语言, THE 新前端 SHALL 使用 Naive UI 与 UnoCSS 构建与后台一致的视觉体系

### Requirement 4: 分享页保持现状

**User Story:** AS 被分享者, I want 分享链接页面维持现有实现, so that 对外传播的页面在迁移期间零风险。

#### Acceptance Criteria

1. WHEN 用户访问 `/a/:code` 或 `/user/:userId/album/:albumId`, THE 系统 SHALL 渲染现有 `UserPublicAlbumDetail.vue` 组件及其依赖组件
2. WHEN 迁移完成, THE 分享页的 URL、样式与交互行为 SHALL 与迁移前一致
3. WHERE 用户主页 `/user/:userId` 属于重写范围, THE 新前端 SHALL 以统一设计语言实现 `UserPage` 页面

### Requirement 5: API 与数据契约不变

**User Story:** AS 后端维护者, I want 新前端完全复用既有 API 与数据, so that 后端与数据库在迁移期间零改动。

#### Acceptance Criteria

1. WHEN 新前端发起请求, THE 请求 SHALL 通过现有 axios 实例携带 `Authorization: Bearer <token>` 头并遵循现有 baseURL 与代理规则
2. WHERE 后端端点与响应结构保持原样, THE 新前端 SHALL 按既有响应字段渲染数据
3. WHEN 迁移完成, THE 数据库内容与后端代码 SHALL 与迁移前一致

### Requirement 6: 鉴权与权限行为不变

**User Story:** AS 管理员, I want 新前端维持既有的登录态与后台访问控制, so that 权限边界与迁移前一致。

#### Acceptance Criteria

1. WHEN 登录态存在, THE 新前端 SHALL 将 token 存储于现有 localStorage 键 `stb` 并由既有会话结构解析
2. WHEN 非管理员用户访问 `/admin` 路由, THE 路由守卫 SHALL 拒绝访问并跳转登录
3. WHEN 登录态失效, THE axios 拦截器 SHALL 执行与旧前端一致的清理与跳转行为

### Requirement 7: 构建、版本与部署链路不变

**User Story:** AS 运维者, I want 新前端沿用现有构建与部署链路, so that 发布流程与版本核验方式照常工作。

#### Acceptance Criteria

1. WHEN 执行 `vite build`, THE 产物 SHALL 输出至 `server/public` 并包含 `APP_VERSION` 版本串
2. WHEN 部署脚本运行, THE 现有 `remote-deploy.sh` SHALL 无需修改即可完成发布
3. WHEN 部署完成, THE 线上页面 SHALL 通过既有 nginx 反向代理正常访问
