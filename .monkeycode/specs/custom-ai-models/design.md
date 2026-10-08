# 自定义 AI 模型配置

Feature Name: custom-ai-models
Updated: 2026-10-08

## Description

在 AI 智能体页面内新增「模型配置」页签，管理员以「接口地址 + API Key」维护模型凭据（OpenAI 兼容 / 自定义 endpoint 两类协议），支持按协议规则推导 `/models` 地址在线拉取模型 ID、保存前连通性测试；智能体对话时优先使用所选模型配置，未选则沿用手填参数。API Key 加密落库、脱敏回显，界面全中文。

## Architecture

```mermaid
graph TD
    subgraph 前端
        T1["Agents.vue 页签一：智能体列表"]
        T2["ModelConfigManager 页签二：模型配置管理"]
        F1["智能体表单：模型配置下拉"]
        F2["模型配置表单：获取模型列表/测试连接"]
    end
    subgraph 服务端
        R1["/api/admin/model-configs CRUD"]
        R2["/api/admin/model-configs/fetch-models"]
        R3["/api/admin/model-configs/test"]
        R4["/api/admin/agents/:id/chat 解析模型来源"]
        M1["ModelConfig 模型 AES 加密密钥"]
    end
    T2 --> R1
    F2 --> R2
    F2 --> R3
    F1 --> R1
    R1 --> M1
    R4 -->|"modelConfigId 优先"| M1
    R4 -->|"否则手填"| AG[Agent.apiConfig]
    R2 --> LLM["GET {推导地址}"]
    R3 --> LLM2["POST chat/completions 最小请求"]
```

## Components and Interfaces

### 服务端

**`server/src/models/ModelConfig.js`（新增）**

- 字段：`name`（唯一）、`endpoint`、`protocol`（`openai` | `custom`）、`modelId`、`apiKeyEnc`（AES-256-GCM 密文，密钥 `AGENT_KEY_SECRET || JWT_SECRET`，与 Agent 同源）、`deletedAt`、timestamps
- 复用抽出的 `server/src/utils/crypto.js`：`encryptSecret(plain)` / `decryptSecret(cipher)`，`Agent.js` 同步改为引用该工具（行为不变）
- 方法：`maskKey()` 返回首尾 2 字符脱敏（如 `sk***z1`，长度 ≤6 时返回 `******`）

**`server/src/routes/admin.js`（新增路由，全部 `auth + checkRole(['admin'])`）**

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/model-configs` | 列表，返回 `apiKeyMasked`，不含明文 |
| POST | `/model-configs` | 创建，重名 409「名称已存在」 |
| PUT | `/model-configs/:id` | 更新；`apiKey` 为空时保留原密钥 |
| DELETE | `/model-configs/:id` | 软删除 |
| POST | `/model-configs/fetch-models` | `{endpoint, protocol, apiKey, id?}` 拉取模型列表 |
| POST | `/model-configs/test` | `{endpoint, protocol, apiKey, modelId, id?}` 最小对话测试 |

**地址推导（纯函数，导出便于测试）**

- `resolveModelsUrl(endpoint, protocol)`：
  - `openai`：去掉末段 `chat/completions`（若存在）后去尾部 `/`，拼 `models`；`http://x/v1/chat/completions` → `http://x/v1/models`，`http://x/v1` → `http://x/v1/models`
  - `custom`：去掉最后一个路径段后拼 `models`；`http://x/api/chat` → `http://x/api/models`
- `resolveChatUrl(endpoint)`：去尾部 `/`；已以 `/chat/completions` 结尾则原样返回，否则拼 `chat/completions`（对话与测试共用）

**`fetch-models` 行为**

1. 密钥来源：请求体 `apiKey` 非空用之；为空且传了 `id` 则解库取已存密钥（编辑态未改密钥可用拉取）
2. `GET resolveModelsUrl(...)`，`Authorization: Bearer {key}`，15s 超时
3. 解析：响应为数组取 `id`/`name` 字段，或 `{data:[...]}` 同规则；解析不出返回 400「模型列表格式无法识别」
4. 失败映射：超时→「请求超时」；401/403→「鉴权失败，请检查 API Key」；网络错→「接口地址无法访问」；其余→原文中文提示

**`test` 行为**：`POST resolveChatUrl(endpoint)`，body `{model, messages:[{role:'user',content:'ping'}], max_tokens:1}`；成功返回 `{ok:true, model}`，失败按上表中文原因返回 400。

**对话解析（`agents/:id/chat` 改造）**

```
若 agent.modelConfigId 非空：
    配置已删 → SSE result「所选模型配置已失效，请重新选择」
    否则 cfg = { endpoint: resolveChatUrl(config.endpoint), apiKey: 解密, model: config.modelId }
否则：cfg = agent.getApiConfig() 原逻辑（endpoint 走 resolveChatUrl 归一）
```

### 前端

**`view/src/components/ModelConfigManager.vue`（新增）**

- 列表（中文列：名称/接口地址/协议/模型 ID/更新时间/操作）+ 新建/编辑弹窗 + 删除二次确认
- 表单：名称、接口地址（URL 校验）、API Key（编辑态占位「已保存，留空保持不变」）、协议（`a-radio-group`：OpenAI 兼容接口 / 自定义 endpoint）、模型 ID
- 「获取模型列表」：校验地址后调 fetch-models，成功渲染 `a-select` 选项（全中文空态/错误消息）
- 「测试连接」：调 test 接口，`a-message` 中文反馈
- 文案、占位、校验提示全部中文

**`view/src/views/admin/Agents.vue`（改造）**

- 页面主体包 `a-tabs`：页签一「智能体」（现有内容原样迁入），页签二「模型配置」（挂 `ModelConfigManager`）
- 智能体表单新增「模型配置」`a-select`（选项显示 `名称（modelId）`，`allow-clear`），占位「选择后优先生效，留空使用手填参数」
- 提交体新增 `modelConfigId`（可空）

## Data Models

```mermaid
erDiagram
    ModelConfig {
        string name "唯一，软删除过滤"
        string endpoint "接口地址 URL"
        string protocol "openai | custom"
        string modelId "模型标识"
        string apiKeyEnc "AES-256-GCM 密文"
        date deletedAt "软删除"
    }
    Agent {
        string modelConfigId "引用 ModelConfig，可空"
        object apiConfig "手填参数，兜底"
    }
    Agent }o--|| ModelConfig : "可选引用"
```

## Correctness Properties

1. 任何接口响应不包含 `apiKeyEnc` 解密后的明文，仅 `apiKeyMasked`
2. 智能体对话的凭据来源唯一：有 `modelConfigId` 走配置（含失效短路），否则走 `apiConfig`
3. `PUT` 传空 `apiKey` 后库内密文与更新前一致
4. `resolveModelsUrl` / `resolveChatUrl` 对同输入返回确定结果（纯函数）
5. 软删除的配置不出现在下拉与列表，但 `chat` 对失效引用返回明确中文错误

## Error Handling

| 场景 | 处理 |
|------|------|
| 重名创建 | 400/409「名称已存在」 |
| 拉取超时/网络错 | 400 中文提示，前端保留已填模型 ID |
| 拉取 401/403 | 400「鉴权失败，请检查 API Key」 |
| 响应结构无法解析 | 400「模型列表格式无法识别」 |
| 测试失败 | 400 + 原因（网络不可达/鉴权失败/模型不存在/超时） |
| 对话引用已删配置 | SSE `result`：「所选模型配置已失效，请重新选择」 |
| URL 非法 | 400「接口地址格式错误」 |

## Test Strategy

- 单元级：`resolveModelsUrl`/`resolveChatUrl` 各协议样例断言；`maskKey` 边界
- 集成（内存/临时 mongod + 本地 mock LLM 提供 `GET /models`、`POST /chat/completions`）：
  1. 模型配置 CRUD + 重名 409 + 软删后列表消失
  2. 列表响应无明文密钥、含 `apiKeyMasked`
  3. fetch-models 两种协议推导与解析、401 中文映射
  4. PUT 空密钥保持原值
  5. test 成功/失败中文反馈
  6. chat SSE：选配置走配置、配置删除后返回失效提示、未选手填兜底
- 构建：`view` vite build 通过；部署后线上冒烟（列表/拉取/测试/SSE）

## References

- [requirements.md](./requirements.md)
- [server/src/models/Agent.js](../../../../server/src/models/Agent.js) 现有加密与 apiConfig 模式
- [server/src/routes/admin.js](../../../../server/src/routes/admin.js) Agent CRUD 与 chat SSE
- [view/src/views/admin/Agents.vue](../../../../view/src/views/admin/Agents.vue) 现有表单
