# 后台管理体验与 AI 能力增强设计

Feature Name: admin-console-enhancements
Updated: 2026-10-11

## Description

针对 6 项需求的技术设计：后台顶栏登录态修复、导入任务条数与明细、相册用户全量列表、审核角标+站内通知+邮件、相册图片完整管理、AI 对话（受限集合查询、设置页入口、图片视觉解析）。决策已确认：通知=角标+站内通知+邮件；相册图片=完整管理；数据库查询=受限任意集合只读查询。

## Architecture

```mermaid
graph TD
    subgraph 后端
        T1[游客上传创建点] --> N[Notification 模型]
        T2[访问申请创建点] --> N
        N --> M[mailer.js SMTP 异步发送]
        RS[GET /api/admin/review-summary] --> P1[游客上传 pending 数]
        RS --> P2[访问申请 pending 数]
        RS --> U[未读通知数]
    end
    subgraph 后台前端
        ST[review store 30s 轮询] --> RS
        ST --> B[侧边栏相册管理 NBadge]
        ST --> BEL[顶栏铃铛 + 通知抽屉]
        BEL -->|点击| NAV[跳转 /admin/albums?tab=review]
    end
    subgraph AI 对话
        CH[ai-chat SSE] --> I1{意图}
        I1 -->|数据查询| S1[阶段1: 模型输出查询 JSON]
        S1 --> V[校验器: 集合白名单/字段/操作符/limit]
        V --> DB[(mongoose count/find 只读)]
        DB --> S2[阶段2: 模型生成自然语言回答]
        I1 -->|打开设置| EV[事件 type:navigate]
        EV --> FR[前端 router.push 白名单路径]
        I1 -->|带图消息| MM[多模态 messages image_url]
        MM --> LLM[OpenAI 兼容端点]
    end
```

## Components and Interfaces

### C1 后台顶栏登录态（需求 1）

根因：`store/modules/auth` 的 `token` 仅存内存，`initUserInfo()`（`store/modules/auth/index.ts:193`）全仓无调用；守卫与请求头用的是持久化的 `stores/user.ts`（key=`stb`），二者不同步，`user-avatar.vue:69` 以 `authStore.isLogin` 判定。

方案：
1. 应用启动（`router/guard/route.ts` 初始化段或 `main.ts`）调用 `authStore.initUserInfo()`，回填 Soybean 侧 token。
2. 登出统一入口同时清理 `authStore` 与 `userStore`（含 `localStg` 的 `SOY_token` 与 `stb` persist），保证按钮与守卫状态一致。
3. 不改 `user-avatar.vue` 判定逻辑（保持 Soybean 模式），以启动回填作为单一修复点。

### C2 导入任务条数与明细（需求 2）

1. `server/src/routes/admin.js:1849` 列表 select 增加 `meta`（新增数）。
2. `view/src/views/admin/logs/index.vue` `taskColumns`（:256）增加「导入条数」列：`成功 succeeded / 失败 failed`，任务进行中显示 `processed / total`；操作列文案改「详情」。
3. 详情弹窗（:83-125）增头部汇总区：新增数（meta.newCount）、成功、失败；逐条 results 表（链接/状态/错误）已有，保留 1.5s 轮询。

### C3 相册用户全量列表（需求 3）

新接口 `GET /api/admin/whitelist-members?page&limit&albumId&keyword`（`admin.js`）：

- 无 `albumId`：`Album.aggregate` → `$match {whitelist.0: {$exists:true}}` → `$unwind $whitelist` → `$lookup users` → `$group {_id: user, albums: {$push}}`，按 username 排序分页。
- 有 `albumId`：直接 match 该相册 unwind，不再 group。
- 返回 `{members: [{user:{_id,username,avatar}, albums:[{_id,name}], albumCount}], total}`。

前端 `view/src/views/admin/albums/index.vue` 相册用户页签：
- 默认（未选相册）调用全量模式，新增「所属相册」NTag 列与用户名搜索框；
- 选择相册后切换为过滤模式（复用现有选相册组件状态）；
- 加入/移除沿用现有接口（:414/:434），完成后刷新当前模式列表。

### C4 角标、站内通知与邮件（需求 4）

**数据模型** `server/src/models/Notification.js`：

```js
{
  type: { type: String, enum: ['tourist_upload', 'access_request'], required: true },
  title: String, body: String,
  link: { path: String, query: Object },   // /admin/albums?tab=review
  readBy: [{ type: ObjectId, ref: 'User' }],
  createdAt / updatedAt                     // mongoose timestamps
}
```

**产生点**：游客上传创建与访问申请创建的路由成功分支中 fire-and-forget 调用 `createReviewNotification(type, album, applicant)`：先落 Notification，再异步邮件（`utils/mailer.js`），失败仅记日志。

**邮件收件人**：`Config.notify.reviewEmails`（逗号分隔，新配置字段，配置页归入「SMTP 设置」组输入）；字段为空时回退为所有 `role=admin` 且有邮箱的用户。

**接口**（均 admin）：
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/admin/review-summary | `{touristPending, accessPending, pendingTotal, unread}` |
| GET | /api/admin/notifications?page&limit | 通知分页 `{items,total,unread}` |
| PATCH | /api/admin/notifications/:id/read | 单条已读 |
| POST | /api/admin/notifications/read-all | 全部已读 |

**前端**：
1. `store/modules/review.ts`（pinia）：状态 `{touristPending, accessPending, unread}`；`base-layout` 挂载时启动 30s 轮询（focus 时立即刷新），卸载清除。
2. 侧边栏角标：`store/modules/route/shared.ts:169 getGlobalMenuByBaseRoute` 对相册管理路由 label 包 `NBadge`（count=pendingTotal，0 隐藏）；pinia 响应式使 `menus` computed 自动重算。
3. 顶栏铃铛：`global-header` 增 `notice` 组件（NBadge 包图标 + 抽屉列表），点击条目 → 标记已读 → `router.push(link)`；支持「全部已读」。
4. 相册管理页支持 `?tab=review`：`albums/index.vue` 挂载时读取 query 激活对应页签（同时反写 query 保持可分享）。

### C5 相册图片完整管理（需求 5）

`view/src/views/admin/albums/index.vue` 新增第 4 页签「相册图片」，与相册用户页签共用 `selectedAlbumId`：

- **列表**：复用 `POST /api/admin/images`（`admin.js:309`）传相册过滤参数，列：多选、缩略图、名称/备注、公开状态、创建时间、操作。
- **单图操作**：
  - 编辑（备注/标签）→ `PATCH /api/admin/images/:id`（`admin.js:732`，allowedUpdates 已含 remarks/tags）
  - 删除 → `DELETE /api/admin/images/:id`（`admin.js:774`），前端二次确认
  - 设为封面 → `PUT /api/admin/albums/:id`（`admin.js:1153`，coverImage 字段）
  - 移出相册 / 移动到相册 / 公开 / 私密 → 新批量接口
- **批量操作**：新接口 `POST /api/admin/images/batch`，body `{action: 'move'|'remove-album'|'public'|'private'|'delete', ids: [], targetAlbumId?}`：
  - `move` 校验目标相册存在后 `$set album`；`remove-album` 置 null；
  - `public/private` 置 `isPublic`；`delete` 物理删除（沿用单图删除逻辑），返回 `{affected}`；
  - 全部 `checkRole(['admin'])`，避开 auth 系列接口的属主校验。
- 操作完成后刷新列表与相册行图片计数；空相册显示 NEmpty。

### C6 AI 对话能力（需求 6）

**a) 受限任意集合查询（技能 `db_query`）**

1. `Agent.js:22-26` skills 枚举增 `db_query`；`ai-chat/index.vue:144` 快捷指令增「查询数据库」。
2. 两阶段协议（沿用现有 `fetch(cfg.endpoint)` 顺序调用模式）：
   - 阶段 1：意图命中后向 messages 追加指令，要求模型仅输出 JSON `{collection, action: 'count'|'find', filter, limit, fields}`；解析前剥离代码围栏，解析失败重试一次，再失败回 SSE `error` 事件。
   - 校验器（纯函数，独立单测）：
     - `collection` ∈ 白名单（users, images, albums, albumaccessrequests, albumfollows, importtasks, uploadlogs, linkentries, zipimportjobs, agententries…，凭据类 VerificationCode/ModelConfig 不开放）；
     - `filter` 键 ∈ 该集合字段映射表，操作符仅允许 `$eq $ne $gt $gte $lt $lte $in $nin $and $or`，值仅标量或标量数组（拒绝 `$where/$function/$regex` 外的一切）；
     - `limit ≤ 50`；`fields` 为投影白名单，`password`、验证码、token 类字段强制剔除。
   - 执行 `countDocuments` 或 `find().select().limit().lean()`。
   - 阶段 2：结果注入上下文，第二次模型调用生成自然语言回答；过程中发送 `tool_call` SSE 事件（前端已有分支 `ai-chat/index.vue:281-289`）。
3. IF 集合不在白名单或条件非法，回 refusal 文案，不触达数据库。

**b) 设置页入口**

1. 新 SSE 事件 `{type:'navigate', path}`：服务端意图识别「打开/进入 XX」，`path` 必须 ∈ 前端路由白名单（/admin/config、/admin/agents、/admin/albums、/admin/images、/admin/logs、/admin/users 等）；前端 `ai-chat/index.vue` 事件分发处增分支执行 `router.push`。
2. `SKILL_SHORTCUTS` 增「打开系统配置/打开模型配置/打开相册管理/打开日志」。
3. 配置页支持 `?group=<key>`：挂载时定位并展开对应分组（`config/index.vue` activeKey 逻辑）。

**c) 图片视觉解析（三种来源）**

1. 对话输入区支持三种图片来源：
   - **本地上传**：附件按钮选图 ≤10MB，走现有上传接口获得站内 URL；
   - **图片链接**：输入框粘贴 http(s) 图片 URL，自动识别进 `images[]`；
   - **图库选择**：「从图库」按钮弹层复用 `POST /api/admin/images` 最近图片列表，选中后取其 url 纳入 `images[]`。
2. 发送请求 `POST /agents/:id/chat` body 增 `images: string[]`；服务端组多模态 messages：站内相对路径转 `data:image/...;base64` data URL（读 uploads 目录，超限拒绝），外链原样传递；`content: [{type:'text'}, {type:'image_url', image_url:{url}}...]`（模型默认 `gpt-4o`，`Agent.js:31`）。
3. 提供方不支持视觉或解析失败 → SSE `error` 事件返回明确提示；解析结果按正常消息入 ChatHistory。

## Data Models

- **Notification**（新增）：见 C4。
- **Config**（扩展）：`notify: { reviewEmails: String }`。
- **Agent.skills**（扩展）：`db_query`。
- **Chat 请求体**（扩展）：`images: string[]`（可选）。

## Correctness Properties

1. `review-summary.pendingTotal = touristPending + accessPending`，与两个审核列表 `status=pending` 的 total 同源一致。
2. `unread` = 当前管理员不在 `readBy` 中的通知数；标记已读后立即递减。
3. 邮件发送为尽力而为：Notification 落库成功即视为通知产生，邮件失败不影响接口响应与站内可见性。
4. `db_query` 不可达写操作：执行层只暴露 count/find 两条路径，操作符与字段在校验层双重白名单。
5. 导入条数列取值与详情汇总取值同源于 `progress/meta`，不出现两处口径。
6. 顶栏登录态与守卫/请求头同源于同一 token；登出后三处同步失效。
7. `navigate` 仅允许白名单路径，杜绝任意跳转。

## Error Handling

| 场景 | 处理 |
|---|---|
| SMTP 未配置/发送异常 | 记录日志，站内通知与角标不受影响（需求 4 AC8） |
| 模型阶段 1 输出非 JSON | 重试 1 次；仍失败发 SSE `error` 提示换个问法 |
| 非法集合/字段/操作符 | 返回固定拒绝文案，不触库 |
| 图片 >10MB 或上传失败 | 前端阻止发送并提示 |
| 多模态调用失败 | SSE `error` 展示提供方信息，回退纯文本重试一次 |
| 批量操作目标相册不存在 | 400 + 中文提示 |
| review-summary 轮询失败 | 角标保持上次值，下一轮重试 |

## Test Strategy

1. **单测**：db_query 校验器（合法/非法集合、操作符注入、limit、敏感字段剔除）；Notification 未读计数逻辑。
2. **接口测试**：whitelist-members 全量/过滤/分页/搜索；review-summary 与两审核列表 total 一致性；notifications 读写流；admin images batch 五种 action；导入任务列表含 meta。
3. **邮件**：本地 mock SMTP 捕获，断言收件人回退策略与失败降级。
4. **Playwright E2E**：
   - 刷新后台后顶栏显示用户名而非「登录 / 注册」，登出后还原；
   - 导入任务列表出现条数列，点详情见逐条结果；
   - 相册用户页签默认出全量列表，相册过滤/搜索/移除生效；
   - 造一条待审 → 侧边栏角标 +1、铃铛出现未读、点击跳审核页签、已读后计数递减；
   - 相册图片页签完成单图编辑/删除/设封面与批量移动/公开，列表即时刷新；
   - AI 对话：查询指令返回统计并展示 tool_call、打开设置跳转正确、上传图片返回视觉解析。
5. **回归**：前台上传、游客上传审核、访问申请审批既有流程不受影响。

## References

[^1]: view/src/layouts/modules/global-header/components/user-avatar.vue#L69 - 登录按钮渲染条件
[^2]: view/src/store/modules/auth/index.ts#L193 - initUserInfo（未被调用）
[^3]: server/src/routes/admin.js#L1849 - 导入任务列表 select
[^4]: view/src/views/admin/logs/index.vue#L256 - 导入任务列定义
[^5]: server/src/routes/admin.js#L309 - POST /api/admin/images 相册图片列表
[^6]: server/src/routes/admin.js#L732 - 后台图片编辑；#L774 删除；#L1153 相册更新
[^7]: view/src/store/modules/route/shared.ts#L169 - 菜单 label 构建点
[^8]: server/src/utils/mailer.js - SMTP 发送工具
[^9]: server/src/routes/admin.js#L1444 - 对话 SSE 与工具事件分支
[^10]: view/src/views/admin/ai-chat/index.vue#L144 - 快捷指令；#L281 SSE 事件分发
[^11]: server/src/models/Agent.js#L22 - 技能枚举；#L31 默认模型
[^12]: view/src/views/admin/albums/index.vue#L54 - 三页签结构
