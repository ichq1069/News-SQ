# Requirements Document

## Introduction

本功能为图床管理端（stb）新增四项能力：Notion 画廊视图、AI 智能体管理、浏览器抓图、链接批量导入。面向管理员与授权用户，扩展图片管理与内容采集的自动化程度。

## Glossary

- **System**: 图床管理端（stb）前端与服务端整体
- **Admin**: 管理员角色
- **Agent**: AI 智能体配置实体，含名称、技能列表、API 配置、启用状态
- **Skill**: Agent 可执行的能力项（如图片审核、标签生成、描述翻译等）
- **Browser Intake**: 通过服务端无头浏览器加载指定 URL，截图或提取图片列表
- **Parse Route**: 现有 `/api/parse` 与 `/api/parse/store` 链接解析与转存路由
- **Batch Import Task**: 后台批量导入任务，按链接列表逐条解析并转存

## Requirements

### Requirement 1: Notion 画廊视图 + AI 浏览对话

**User Story:** AS 管理员, I want 在管理端以画廊视图查看 Notion 数据库图片，并通过 AI 浏览器对话直接与 Notion 交互, so that 用自然语言即可检索、浏览、管理 Notion 内容。

#### Acceptance Criteria

1. WHEN 管理员在图片中心切换到「Notion 画廊」视图, the System SHALL 从 Notion 数据库拉取图片属性并以网格画廊展示（封面 + 名称 + 标签 + 链接）
2. WHEN 画廊视图加载时 Notion 凭据缺失或不可达, the System SHALL 显示明确的配置引导而非空白页
3. WHILE 画廊展示中, the System SHALL 支持按名称/标签筛选与分页（每页 30 张，最多 500 张）
4. IF 单张图片在 Notion 中已被删除, the System SHALL 标记该行同步状态为 failed 并在列表中保留占位
5. WHEN 管理员在画廊页打开 AI 浏览对话面板, the System SHALL 展示聊天输入框与历史消息列表
6. WHEN 管理员发送自然语言指令（如"列出所有标签含摄影的图片"、"把第3张图片的备注改为XXX"）, the System SHALL 由 AI Agent 解析意图 → 调用 Notion API 或浏览器工具 → 执行并返回结果
7. WHILE AI 对话进行中, the System SHALL 显示 Agent 思考步骤与工具调用过程
8. IF AI Agent 无法理解指令, the System SHALL 反问澄清而非静默失败

### Requirement 2: AI 智能体模型与 CRUD

**User Story:** AS 管理员, I want 创建、编辑、启用/禁用 AI 智能体（含名称、技能列表、API 配置）, so that 系统可按需调用不同 AI 能力。

#### Acceptance Criteria

1. WHEN 管理员打开 AI 智能体管理页, the System SHALL 展示已配置的 Agent 列表（名称、技能数、启用状态、创建时间）
2. WHEN 管理员新建 Agent, the System SHALL 校验名称必填且唯一、技能列表非空、API 配置完整后持久化
3. WHEN 管理员编辑 Agent, the System SHALL 更新除创建时间外的全部可编辑字段
4. WHEN 管理员切换 Agent 启用状态, the System SHALL 即时生效且不影响历史调用记录
5. IF 管理员删除 Agent, the System SHALL 删除该 Agent 配置且不可恢复（软删除保留 30 天）

### Requirement 3: AI 智能体 CRUD 接口

**User Story:** AS 系统, I want 提供 Agent 的 RESTful CRUD 接口, so that 管理页与未来自动化流程均可调用。

#### Acceptance Criteria

1. WHEN 系统收到 `GET /api/admin/agents`, the System SHALL 返回 Agent 列表（支持分页与关键词搜索）
2. WHEN 系统收到 `GET /api/admin/agents/:id`, the System SHALL 返回单个 Agent 详情，不存在返回 404
3. WHEN 系统收到 `POST /api/admin/agents`, the System SHALL 校验入参并创建 Agent，重复名称返回 409
4. WHEN 系统收到 `PUT /api/admin/agents/:id`, the System SHALL 更新 Agent 字段
5. WHEN 系统收到 `DELETE /api/admin/agents/:id`, the System SHALL 软删除 Agent（标记 deletedAt）
6. IF 请求缺少管理员鉴权, the System SHALL 返回 401

### Requirement 4: AI 智能体后台管理页

**User Story:** AS 管理员, I want 在后台管理 AI 智能体, so that 可视化管理 Agent 配置。

#### Acceptance Criteria

1. WHEN 管理员访问 `/admin/agents`, the System SHALL 展示 Agent 列表页（表格 + 新建按钮 + 搜索 + 分页）
2. WHEN 管理员点击新建, the System SHALL 展示表单弹窗（名称、技能多选、API 配置、启用开关）
3. WHEN 管理员点击编辑, the System SHALL 回填当前 Agent 数据到表单弹窗
4. WHEN 管理员点击删除, the System SHALL 二次确认后执行软删除
5. WHILE 管理员在列表页, the System SHALL 展示每个 Agent 的技能数量与启用状态标签

### Requirement 5: 浏览器抓图路由

**User Story:** AS 管理员, I want 通过指定 URL 让服务端浏览器加载页面并截图或提取图片列表, so that 可采集 JS 渲染后的图片内容。

#### Acceptance Criteria

1. WHEN 管理员调用 `POST /api/parse/browser`, the System SHALL 使用无头浏览器（Playwright）加载目标 URL 并返回截图与图片列表
2. WHEN 目标 URL 加载失败或超时, the System SHALL 返回明确错误码与原因（超时/被拦截/域名不可达）
3. WHILE 浏览器抓图执行中, the System SHALL 设置 30 秒超时且不阻塞其他请求
4. IF 目标页面需要登录, the System SHALL 返回 401 并提示需配置登录态 Cookie
5. WHEN 请求未附带管理员鉴权, the System SHALL 返回 401

### Requirement 6: 链接批量导入任务

**User Story:** AS 管理员, I want 在后台提交一批链接进行解析与转存, so that 可批量将外部内容导入本地图库。

#### Acceptance Criteria

1. WHEN 管理员提交链接列表到 `POST /api/admin/import-batch`, the System SHALL 创建导入任务并逐条调用 parse + parse/store
2. WHEN 导入任务执行中, the System SHALL 记录每条链接的解析状态（待解析/解析中/已解析/转存中/成功/失败）
3. IF 单条链接解析失败, the System SHALL 继续处理余下链接并在任务结束时汇总失败原因
4. WHILE 导入任务进行中, the System SHALL 支持管理员查看实时进度（已处理/总数/成功/失败）
5. WHEN 导入任务完成, the System SHALL 通知管理员（站内消息 + 列表标记完成）
6. IF 管理员重复提交相同链接列表, the System SHALL 检测去重后仅解析未存在的链接

## Non-Functional Requirements

- **NFR-1**: 浏览器抓图与导入任务不得阻塞主服务响应，超时分别设 30s 与 300s
- **NFR-2**: Agent API 与导入接口均需管理员鉴权
- **NFR-3**: 所有 AI 相关凭据（API Key）在数据库中加密存储，日志不输出