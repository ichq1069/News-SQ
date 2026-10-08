# Requirements Document

## Introduction

管理员在后台维护自定义 AI 模型配置：以「接口地址（URL）+ API Key」为凭据管理 OpenAI 兼容或自定义 endpoint 的模型，模型 ID 可通过凭据在线拉取获取，无需手工记忆；智能体对话时优先引用已配置的模型。入口位于 AI 智能体页面内，界面文案全部使用中文。

## Glossary

- **模型配置**: 后台保存的一条 AI 模型接入凭据与参数，包含名称、接口地址、API Key、协议类型与模型 ID
- **OpenAI 兼容接口**: 遵循 `POST /chat/completions` 与 `GET /models` 约定的 LLM 服务（OpenAI、DeepSeek、Moonshot 等）
- **自定义 endpoint**: 用户自有、路径不遵循 OpenAI 约定的 LLM 服务地址
- **模型列表拉取**: 系统使用接口地址与 API Key 请求可用模型列表供管理员选择
- **智能体**: 已有的后台 AI 智能体实体，对话时选用一条模型配置

## Requirements

### Requirement 1: 模型配置管理

**User Story:** AS 管理员, I want 在智能体页面内维护模型配置, so that 多个模型凭据可集中管理并复用

#### Acceptance Criteria

1. WHEN 管理员打开 AI 智能体页面, THE `系统` SHALL 展示「智能体」「模型配置」两个页签（全中文）
2. WHEN 管理员切换到「模型配置」页签, THE `系统` SHALL 以中文列表展示已配置的模型（名称、接口地址、协议类型、模型 ID、更新时间）
3. WHEN 管理员新建或编辑模型配置, THE `系统` SHALL 提供中文表单：名称、接口地址（URL）、API Key、协议类型（OpenAI 兼容接口 / 自定义 endpoint）、模型 ID
4. WHEN 管理员提交的名称与已有配置重名, THE `系统` SHALL 拒绝保存并提示「名称已存在」
5. WHEN 管理员删除模型配置, THE `系统` SHALL 二次确认后标记删除，引用该配置的智能体 SHALL 收到「模型配置已失效」提示
6. WHEN 非管理员访问模型配置接口, THE `系统` SHALL 返回 401 或 403

### Requirement 2: 模型列表拉取

**User Story:** AS 管理员, I want 通过 URL 和密钥一键获取模型列表, so that 模型 ID 无需手工查询填写

#### Acceptance Criteria

1. WHEN 管理员在表单中填入接口地址与 API Key 并点击「获取模型列表」, THE `系统` SHALL 请求推导出的模型列表地址并以中文提示返回结果
2. WHEN 协议类型为「OpenAI 兼容接口」, THE `系统` SHALL 将接口地址末段为 `chat/completions` 的部分去除后拼接 `models` 得到列表地址（如 `http://x/v1/chat/completions` → `http://x/v1/models`，`http://x/v1` → `http://x/v1/models`）
3. WHEN 协议类型为「自定义 endpoint」, THE `系统` SHALL 去掉接口地址最后一个路径段后拼接 `models` 得到列表地址（如 `http://x/api/chat` → `http://x/api/models`）
4. WHEN 列表接口返回数组或 `{ data: [...] }` 结构, THE `系统` SHALL 解析出模型 ID 列表并以下拉选项展示，管理员选中后填入模型 ID 字段
5. IF 拉取失败（网络错误、401、超时、结构无法解析）, THEN THE `系统` SHALL 以中文提示具体失败原因且不改变已填写的模型 ID

### Requirement 3: 智能体引用模型配置

**User Story:** AS 管理员, I want 智能体选用已配置的模型, so that 对话能力无需在每个智能体重复填写凭据

#### Acceptance Criteria

1. WHEN 管理员编辑智能体, THE `系统` SHALL 提供「模型配置」下拉框列出未删除的模型配置（全中文标签）
2. WHEN 智能体选择了模型配置, THE `系统` SHALL 在对话时优先使用该配置的接口地址、API Key 与模型 ID 调用大模型
3. WHEN 智能体未选择模型配置, THE `系统` SHALL 沿用智能体表单中手填的接口地址、API Key 与模型 ID
4. WHEN 智能体引用的模型配置已被删除, THE `系统` SHALL 在对话请求时返回中文错误「所选模型配置已失效，请重新选择」

### Requirement 4: 连通性测试

**User Story:** AS 管理员, I want 保存前测试模型配置, so that 凭据错误可及时发现

#### Acceptance Criteria

1. WHEN 管理员点击「测试连接」, THE `系统` SHALL 使用当前表单的接口地址、API Key 与模型 ID 发起一次最小对话请求
2. IF 测试成功, THEN THE `系统` SHALL 提示「连接成功」及返回的模型标识
3. IF 测试失败, THEN THE `系统` SHALL 以中文提示失败原因（网络不可达、鉴权失败、模型不存在、超时）

### Requirement 5: 凭据安全

**User Story:** AS 管理员, I want API Key 受到保护, so that 凭据在界面与接口中不泄露

#### Acceptance Criteria

1. WHEN 管理员查询模型配置列表, THE `系统` SHALL 返回脱敏的 API Key（仅展示首尾字符）
2. WHEN 管理员编辑已有配置且不修改 API Key, THE `系统` SHALL 保留原密钥不变
3. WHEN API Key 在服务端存储, THE `系统` SHALL 以加密形式落库

### Requirement 6: 中文界面

**User Story:** AS 管理员, I want 配置界面全部使用中文, so that 操作无理解障碍

#### Acceptance Criteria

1. WHEN 管理员使用模型配置与智能体的模型相关功能, THE `系统` SHALL 展示中文的菜单、标签、占位符、按钮、消息提示与校验文案
