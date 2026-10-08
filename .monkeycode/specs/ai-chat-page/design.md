# 设计：使用 AI 智能体页面（AI 对话）

## 架构总览

复用现有 `POST /api/admin/agents/:id/chat` SSE 对话路由，新增按「用户 + 智能体」维度的对话历史存储与两个历史接口，前端新增独立页面。

## 后端

### 数据模型 `server/src/models/ChatHistory.js`

```js
{
  user: ObjectId ref User,          // 索引 { user+agent unique }
  agent: ObjectId ref Agent,
  messages: [{
    role: 'user' | 'assistant',
    content: String,                // 用户消息或 assistant 最终 result
    tool: String,                   // assistant 可选：本轮触发的技能名
    createdAt: Date
  }],
  updatedAt: Date
}
```

- 单文档最多 200 条消息，超出裁剪最旧记录。
- upsert 文档：`{ user, agent }` 唯一键。

### 接口（admin.js，沿用 auth + checkRole(['admin'])）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/admin/ai-chat/history?agentId=` | 返回 `{ messages }`（升序） |
| DELETE | `/api/admin/ai-chat/history?agentId=` | 删除该用户+智能体历史，返回 `{ ok: true }` |

### 对话落库

在 `POST /agents/:id/chat` 中包装 `res.end`：事件流结束时，若本轮产生 result，追加 `{role:'user', content}` 与 `{role:'assistant', content: result, tool}` 并 upsert；fire-and-forget，落库失败不影响对话。捕获方式：`send` 内记录最近一次 result 与 tool 名称。

## 前端

### 路由与菜单

- `router/index.js`：`/admin` children 增加 `{ path: 'ai-chat', name: 'AdminAiChat', component: AdminAiChat }`（静态 import，与 agents 一致）。
- `App.vue` `adminMenus`：`{ name: 'ai-chat', title: 'AI 对话' }`（置于「AI 智能体」之后）。

### 页面 `view/src/views/admin/AiChat.vue`

- **智能体选择**：`GET /api/admin/agents?limit=50` 过滤 `enabled`，`a-select` 下拉；切换即加载历史。
- **消息区**：user 气泡居右、assistant 居左（多行 markdown 以纯文本换行渲染）；assistant 带技能标签；支持历史消息与 SSE 实时消息同一渲染结构；自动滚动到底部。
- **SSE 发送**：`fetch` + ReadableStream 解析（复制 NotionGallery 的解析逻辑），事件：`thinking`（暂态思考条）、`tool_call`（技能标签）、`result`（最终回答）；`[DONE]` 结束后把本轮问答写入前端 messages（后端已同步落库）。
- **技能快捷指令**：按选中智能体 skills 映射模板（`notion_query`→「列出 Notion 画廊图片」、`browser_navigate`→「打开 https://example.com 抓取页面图片」、其余技能→对应一句话指令），点击填入输入框并聚焦。
- **清空历史**：`a-popconfirm` 确认后 `DELETE` 接口，成功清空本地消息。
- **空态/进行中**：无启用智能体显示空态 + 跳转智能体页；`sending` 时禁用输入与按钮。

## 与现有代码关系

- Notion 画廊对话（NotionGallery.vue）保持独立，不受影响；落库逻辑对两者均生效（同一 SSE 路由）。
- 权限模型不变：仅 admin/founder 可用。
