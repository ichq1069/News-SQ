# 相册私域与圈子化设计

Feature: album-privacy-circles
Updated: 2026-10-04

## Description

在现有相册能力上扩展：权限三档（public/private/restricted）、私域三途径授权（密码会话、白名单、相册主审批）、圈子式列表（图片数/更新时间/关注数/排序）、相册关注与动态 feed、编辑弹窗内嵌图片多选管理。

现状基础：`server/src/models/Album.js` 仅 name/user/permission(public|private)/coverImage；图片列表批量端点已具备（`auth.js` public/batch、delete/batch、album/batch）；「管理图片」多选逻辑已在 `view/src/views/My.vue` 相册视图实现，需复用到编辑弹窗。

## Architecture

```mermaid
graph TD
    subgraph Backend
        PUB["public.js 分享与公开列表"] --> ALB["Album 权限校验器"]
        AUT["auth.js 关注/白名单/审批"] --> ALB
        ALB --> AM["Album 模型扩展"]
        AUT --> FM["AlbumFollow"]
        AUT --> RM["AlbumAccessRequest"]
        IMG["images.js 图片增删"] --> TOUCH["touch album.updatedAt"]
    end
    subgraph Frontend
        MY["My.vue 编辑弹窗+图片管理子弹窗"] --> AUT
        SQUARE["相册广场页 圈子卡片"] --> PUB
        FEED["动态 feed 页"] --> AUT
        SHARE["分享页密码/申请入口"] --> PUB
    end
```

## Components and Interfaces

### 后端接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/public/albums/:id/unlock | 提交相册密码，成功签发相册访问 JWT |
| POST | /api/public/albums/:id/access-request | 登录用户提交私域访问申请 |
| POST | /api/public/albums | 公开相册列表，支持 sort=updatedAt\|imageCount\|followerCount\|createdAt |
| POST | /api/auth/albums/:id/whitelist | 添加白名单用户名（相册主） |
| DELETE | /api/auth/albums/:id/whitelist/:userId | 移除白名单 |
| GET | /api/auth/albums/:id/access-requests | 申请列表（相册主） |
| PATCH | /api/auth/access-requests/:id | 审批 { action: approve\|reject } |
| POST | /api/auth/albums/:id/follow | 关注/取关切换 |
| POST | /api/auth/follow/feed | 动态 feed 分页（关注相册的新图流水） |
| GET | /api/auth/follow/albums | 我的关注相册列表 |

### 关键行为

- **私域校验顺序**：相册主直通 → 白名单（登录）→ 会话凭证（密码签发的 JWT，随请求携带）→ 未通过返回 401 + reason（password_required / login_required / request_pending）
- **图片数聚合**：公开列表与卡片用 `$lookup` 聚合 `Image.countDocuments` 同款 pipeline（复用 public.js 现有 imgDocs 聚合），sort 字段别名 imageCount/followerCount
- **touch 语义**：图片创建/移出/删除/相册变更时 `$set: { updatedAt: new Date() }` 到所属相册，包在现有写操作后异步执行（失败不阻塞主流程）
- **权限降级**：PATCH 相册 permission 改为 private 时，删除其他用户的 follow 关系并逐相册 $inc followerCount 负值，同时把 pending 申请标记 rejected

### 前端组件

| 组件 | 位置 | 说明 |
|------|------|------|
| 图片管理子弹窗 | My.vue 编辑相册弹窗「管理图片」按钮 | 弹出 80% 宽弹窗：相册图片网格多选 + 移出/移动/公开/私密/删除，复用现有批量函数 |
| 圈子卡片 | 新「相册广场」路由 | 封面、名称、图片数、最近更新、关注数、关注按钮、排序器 |
| 动态页 | 新「动态」路由/Tab | 关注相册新图流水，滚动分页，空态给广场入口 |
| 私域分享页 | 分享路由 | 密码表单 + 「申请访问」按钮 + 审批状态提示 |
| 申请审批 | My.vue 相册管理 | restricted 相册卡片展开待审批列表，通过/驳回 |

## Data Models

```javascript
// Album 扩展字段
permission: { type: String, enum: ['public','private','restricted'], default: 'public' }
accessPassword: { type: String, default: null }   // bcrypt hash，仅 restricted 可设
whitelist: [{ type: ObjectId, ref: 'User' }]
followerCount: { type: Number, default: 0 }
// timestamps: true 已有 createdAt/updatedAt，updatedAt 承担「最近更新」

// AlbumFollow
{ user: ObjectId, album: ObjectId, createdAt }  // unique(user, album), index(album)

// AlbumAccessRequest
{ album: ObjectId, user: ObjectId,
  status: 'pending'|'approved'|'rejected',
  createdAt, decidedAt }  // index(album, status)

// 相册访问凭证：JWT { albumId, sub: 'album-access' } 有效期 30 天，
// 由 unlock 接口 Set-Cookie（httpOnly）返回，public 校验时验签
```

## Correctness Properties

1. 同一 (user, album) 只存在一条 follow；followerCount 与 follow 实际条数一致（操作在同一事务性写序列内 $inc）
2. restricted 相册内容端点对未授权来源返回 401，对相册主/白名单/有效凭证返回 200；private 相册对非主返回 404
3. 白名单用户的取关/移除立即生效于下一个请求
4. 排序各维度稳定：同值按 createdAt 降序二次排序
5. 批量图片操作后，卡片 imageCount 与实际条数一致

## Error Handling

| 场景 | 处理 |
|------|------|
| 密码连错 5 次 | 按 IP+相册限速 10 分钟（内存计数器，重启清零），返回 429 |
| 添加白名单用户不存在 | 400 明确提示 |
| 对非 restricted 相册调用 unlock | 400 |
| touch updatedAt 失败 | 记录日志，不影响主操作 |
| 重复审批同一申请 | 幂等：已终态申请返回当前状态 |
| 关注 private 相册 | 400，提示仅公开/私域可关注 |

## Test Strategy

- 单元：密码校验签发、follow 切换计数、权限校验器三途径矩阵（主/白名单/凭证/游客 × 三权限）
- 接口：unlock 连错限速、申请-审批-白名单闭环、feed 排除降级相册、sort 四维度
- 前端：编辑弹窗→图片管理子弹窗批量操作刷数、广场卡片排序切换、动态页空态
- 回归：public.js 分享页对 public 相册行为保持（11 图场景）

## References

- server/src/models/Album.js#L15 — permission enum 现状
- server/src/routes/auth.js#L485-L544 — 相册 CRUD
- server/src/routes/public.js#L47-L88 — 公开列表与图片聚合
- view/src/views/My.vue#L145 — 编辑相册弹窗
