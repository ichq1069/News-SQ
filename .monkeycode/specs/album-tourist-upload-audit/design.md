# 相册游客上传开关与后台审核机制

Feature Name: album-tourist-upload-audit
Updated: 2026-10-08

## Description

为相册增加游客上传的**按相册开关**与**后台审核机制**。相册主可独立决定是否允许游客上传；游客上传时须提供邮箱，图片进入待审核队列，由相册主/管理员审核，审核结果通过邮箱通知上传者；上传者日后以同一邮箱注册登录时，历史游客图片自动关联到其账户。

## Architecture

```mermaid
graph TD
    A["游客上传图片(带 albumId + email)"] --> B["POST /api/tourist/upload"]
    B --> C["校验 album.allowTouristUpload"]
    C -->|"false"| D["403 拒绝"]
    C -->|"true"| E["创建 Image(status=pending, uploaderEmail=email, user=null)"]
    E --> F["进入待审核队列"]
    F --> G["审核人查看待审列表"]
    G --> H["通过 / 拒绝"]
    H --> I["Image.status -> approved/rejected"]
    I --> J["发送邮箱通知给 uploaderEmail"]
    K["用户注册/登录(邮箱=X)"] --> L["查询 uploaderEmail=X 且 user=null 的图片"]
    L --> M["设置 image.user = 用户 _id"]
```

## Components and Interfaces

### 1. 数据模型

#### Album（修改）
- 新增字段 `allowTouristUpload: Boolean, default false`
- 索引：`{ album: 1, allowTouristUpload: 1 }`（游客上传时按相册+开关快速过滤）

#### Image（修改）
- 新增字段：
  - `status`: enum `['pending', 'approved', 'rejected']`, default `'approved'`（普通用户上传保持 approved，不影响既有逻辑）
  - `uploaderEmail`: String, default null（仅游客上传时有值）
- 复用现有 `user` 字段（nullable）作为关联后的账户引用；游客上传时 `user = null`
- 索引：`{ status: 1, album: 1 }`（审核队列查询）、`{ uploaderEmail: 1, user: 1 }`（身份关联查询）

#### TouristUploadAudit（新增模型）
审核留痕，字段：
- `image`: ObjectId ref Image
- `album`: ObjectId ref Album
- `reviewer`: ObjectId ref User（审核人）
- `action`: enum `['approve', 'reject']`
- `reason`: String（拒绝原因，可选）
- `createdAt`: Date

### 2. 后端接口

#### 游客上传（修改 `images.js` `POST /api/tourist/upload`）
- 参数：`image`（文件）、`albumId`、`email`（必填）
- 逻辑：
  1. 校验 `albumId` 对应相册存在且 `allowTouristUpload === true`，否则 403
  2. 校验 `email` 格式，非法则 400
  3. 通过 `checkIpWhitelist` / `checkDailyLimit`
  4. 上传存储，创建 Image 时设置 `status='pending'`、`uploaderEmail=email`、`user=null`、`album=albumId`
  5. 返回 201（图片处于待审状态，前端据此提示）

#### 相册设置开关（修改 `auth.js` `PATCH /albums/:id`）
- `allowedUpdates` 增加 `'allowTouristUpload'`
- 仅相册主（`Album.findOne({ _id, user: userId })`）可修改

#### 审核接口（新增，置于 `auth.js`）
- `GET /api/albums/:id/tourist-uploads?status=pending` — 列出待审图片
  - 相册主可见自己相册；管理员可见全部
- `POST /api/albums/:id/tourist-uploads/:imageId/approve` — 通过
- `POST /api/albums/:id/tourist-uploads/:imageId/reject` — 拒绝（可选 `reason`）
  - 幂等：图片已非 pending 时返回 409，防止重复审核
  - 通过后 `image.status='approved'`、图片公开展示；拒绝后 `status='rejected'`、保留不可见
  - 每次动作写一条 `TouristUploadAudit` 记录
  - 通过/拒绝后调用 mailer 向 `uploaderEmail` 发送通知

#### 身份关联（修改 `auth.js` `POST /register` 与 `POST /login`）
- 用户注册成功后 / 登录成功后，执行幂等关联：
  ```js
  await Image.updateMany(
    { uploaderEmail: user.email, user: null },
    { $set: { user: user._id } }
  )
  ```
- 仅关联 `user` 为 null 的图片，避免覆盖已关联的记录

### 3. 前端

#### 相册设置页（AlbumManage）
- 增加「允许游客上传」开关（`a-switch`），对应 `allowTouristUpload`
- 开关状态随 `PATCH /albums/:id` 保存

#### 游客上传表单（Home）
- 当 `album.allowTouristUpload === true` 且用户未登录时，显示游客上传入口
- 表单增加**邮箱输入框**（必填，带格式校验），随上传请求提交

#### 审核队列（AlbumManage 新增标签页/区块）
- 列出 `status=pending` 的图片，每张展示缩略图、文件名、上传时间、上传者邮箱
- 提供「通过」「拒绝」按钮；拒绝时弹出原因输入框
- 审核后列表刷新，状态更新

## Data Models

| 模型 | 变更 | 说明 |
|------|------|------|
| Album | 新增 `allowTouristUpload` | 相册级游客上传开关 |
| Image | 新增 `status`, `uploaderEmail` | 审核状态与游客邮箱 |
| TouristUploadAudit | 新增 | 审核留痕 |

## Correctness Properties

- **开关一致性**：`album.allowTouristUpload === false` 时，任何游客上传请求返回 403，无论参数如何
- **邮箱必填**：游客上传缺少合法邮箱 → 400，不创建图片
- **审核幂等**：同一图片只能从 pending 变为 approved/rejected 一次，重复请求返回 409
- **权限隔离**：非相册主且非管理员无法访问审核接口 → 403
- **关联幂等**：身份关联只处理 `user: null` 的图片，重复登录不重复覆盖
- **通知降级**：邮件发送失败不阻塞审核结果生效，仅记日志

## Error Handling

| 场景 | 处理 |
|------|------|
| 游客上传到关闭开关的相册 | 403 + 前端提示「该相册不允许游客上传」 |
| 邮箱格式非法 | 400 + 前端校验提示 |
| 审核接口无权 | 403 |
| 重复审核 | 409 + 提示「该图片已被处理」 |
| 邮件发送失败 | 记录日志，审核结果仍生效 |
| 图片不存在/已删除 | 404 |

## Test Strategy

- **单元测试**：`allowTouristUpload` 开关校验、邮箱格式校验、审核幂等、身份关联幂等
- **集成测试**（复用 `access_exp_test.js` 模式）：
  1. 创建相册（`allowTouristUpload=true`）
  2. 游客上传（带 albumId + email）→ 201，图片 status=pending
  3. 游客上传到 `allowTouristUpload=false` 的相册 → 403
  4. 相册主列出待审 → 包含该图片
  5. 相册主通过 → status=approved，图片可见；拒绝 → status=rejected，不可见
  6. 重复审核 → 409
  7. 非相册主/非管理员访问审核接口 → 403
  8. 邮箱注册新用户 → 历史游客图片 user 被关联
  9. 邮件通知：mock smtp 收到通过/拒绝通知
- **回归**：既有游客上传（不带 albumId）行为不变，普通用户上传 status 默认 approved 不变

## References

- [access-experience spec](./2026-10-07-access-experience/requirements.md) — 登录回跳、审核自动关注等已上线能力
- [AlbumAccessRequest 模型](../server/src/models/AlbumAccessRequest.js) — 已有的 pending/approved/rejected 审核模式参考
- [mailer.js](../server/src/utils/mailer.js) — 邮件通知能力（sendAlbumNotify、albumRequestMail）
- [Image 模型](../server/src/models/Image.js) — `user`/`album`/`isPublic` 字段
- [Album 模型](../server/src/models/Album.js) — `permission`/`accessPassword`/`followerCount`