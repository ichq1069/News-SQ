# 按存储组分配的多存储源

Feature Name: per-user-multi-storage
Updated: 2026-10-04

## Description

在保留现有各存储后端实现的前提下，把站点级单一 `storage.type` 扩展为「多个命名存储源 + 存储组绑定」。管理员维护存储源列表并指定站点默认源；再建存储组，把用户加入存储组。新上传按用户存储组解析目标源，图片记录写入 `storageSourceId`，删除走该记录对应的源。存储组只影响上传路由，`role` 字段与鉴权逻辑保持原样。

## Architecture

```mermaid
flowchart TD
    A["Upload Request"] --> B["Resolve Storage Source"]
    B --> C{"User logged in?"}
    C -->|Yes| D["Load user.storageGroupId"]
    D --> E{"Group enabled and source enabled?"}
    E -->|Yes| F["Group Storage Source"]
    E -->|No| G["Default Storage Source"]
    C -->|No| G
    F --> H["Existing upload adapters"]
    G --> H
    H --> I["Save Image with storageSourceId and type"]
    J["Delete Request"] --> K["Read Image.storageSourceId or Image.type"]
    K --> L["Existing delete adapters"]
    M["checkRole middleware"] --> N["Read Role only"]
    N --> O["Authorization result"]
```

解析优先级：用户所属启用存储组的源 > 站点默认源。游客、未分组用户、组被停用的用户都走默认源。`checkRole` 只读 `role`，存储组字段不进入鉴权链路。

## Components and Interfaces

### 存储源管理（配置页）

- `server/src/models/Config.js`：在 `storage` 下新增 `sources[]` 与 `defaultSourceId`。保留原 `storage.type` 及厂商字段，启动时迁移为一条默认源。
- `view/src/views/admin/Config.vue`：存储设置从单选类型改为源列表。支持新增、编辑、启用/停用、指定默认源，各类型表单复用现有字段。
- `PUT /api/admin/config`：校验至少存在一个启用源，且 `defaultSourceId` 指向启用源。

### 存储组管理（独立菜单页）

- 新模型 `server/src/models/StorageGroup.js`：`{ name, storageSourceId, enabled, timestamps }`，`name` 唯一，`storageSourceId` 有索引。一个存储组绑定一个启用中的存储源；与 `User.role`、`User` 权限字段完全分离。
- 新路由 `server/src/routes/storageGroups.js`：`POST /api/admin/storage-groups`、`PATCH /api/admin/storage-groups/:id`、`DELETE /api/admin/storage-groups/:id`，挂 `auth + checkRole(['admin'])`，并在 `server/src/app.js` 注册到 `/api/admin`。
- 新页面 `view/src/views/admin/StorageGroups.vue`：存储组列表（名称、绑定源、启用状态）与新建/编辑/删除弹窗，存储源下拉选项来自管理端配置接口的 `storage.sources`。
- 在 `view/src/router/index.js` 的 `admin` children 下注册 `path: 'storagegroups'`，命名风格与现有 `invitecodes` 一致。
- 在 `view/src/App.vue:141` 的 `adminMenus` 中加入 `{ name: 'storagegroups', title: '存储组管理' }`，位置放在「邀请码管理」与「系统配置」之间。

### 用户归属

- `server/src/models/User.js`：新增可选字段 `storageGroupId`。`role` 及 oauth/status/founder 字段不变。
- `POST /api/admin/users/create` 与 `PATCH /api/admin/users/:id`：接受 `storageGroupId`，与 `role` 分开处理；空值表示不分组、走默认源。
- `view/src/views/admin/Users.vue`：创建/编辑弹窗在「权限」下拉之外增加「存储组」下拉，两处 v-model 互相独立。
- 普通用户接口不暴露存储组设置能力。

### 上传与删除

- `server/src/routes/images.js`：抽取 `resolveStorageSource(user, config)`：`user.storageGroupId` → StorageGroup（enabled）→ 源（enabled）→ 否则 `config.storage.defaultSourceId`；用解析结果替代当前全局 `storage.type` 分支。
- `server/src/utils/oss.js`：上传/删除函数改为接收单条源配置，避免读全局唯一 `storage`。
- `server/src/utils/deleteImage.js`：优先用图片上的 `storageSourceId` 取源配置；缺失时回退 `image.type` 与遗留全局配置。

### 鉴权不受影响

- `server/src/middleware/auth.js`、`server/src/middleware/checkRole.js`：零改动。
- `POST /api/auth/config` 对非管理员继续只返回站点公开配置，不暴露存储凭证与存储组数据。

## Data Models

### Config.storage 增量

```text
storage.sources[]:
  id          String   源标识，创建时生成
  name        String   展示名，站点内唯一
  type        String   local | oss | cos | r2 | s3 | qiniu | upyun | sftp | ftp | webdav | telegram | github
  enabled     Boolean  默认 true
  local/oss/cos/...    与现有厂商字段结构相同

storage.defaultSourceId  String  指向 sources[].id
```

启动迁移：若 `sources` 为空且存在遗留 `storage.type`，写入一条名为「默认存储」的源，复制当前厂商字段，`defaultSourceId` 指向该源，`storage.type` 同步为该源 type 以兼容旧读取路径。

### StorageGroup（新集合）

```text
name             String   组名，唯一
storageSourceId  String   绑定的 sources[].id，必须为启用源
enabled          Boolean  默认 true
timestamps
```

### User 增量

```text
storageGroupId  String | null  所属存储组，空则使用站点默认源
role            不变           user | admin，仍只用于鉴权
```

### Image 增量

```text
storageSourceId  String | null  上传时使用的源 id；旧数据可为空
type             继续写入实际存储类型，供旧删除逻辑回退
```

## Correctness Properties

- 任意时刻启用的默认存储源数量为 1。
- 新上传写入的 `storageSourceId` 等于解析结果的源 id。
- 删除使用图片记录上的源，与当前用户所在存储组无关。
- 读取 `role` 的鉴权路径不引用 `storageGroupId`、`storageSourceId`。
- 修改 `storageGroupId` 不改变 `role`；修改 `role` 不改变 `storageGroupId`。
- 存储组被停用、或绑定源被停用/删除后，组内用户后续上传改走默认源。

## Error Handling

- 保存存储源时类型凭证不完整：拒绝保存并返回缺失字段。
- 删除默认源或停用默认源且未改绑：拒绝操作。
- 保存存储组时绑定源不存在或未启用：拒绝保存。
- 用户绑定的存储组不存在或被停用：上传时静默回退默认源。
- 目标源上传失败：返回错误，不写入 Image 记录，清理本次临时文件。
- 删除时源配置已不存在：按 `image.type` 与遗留字段尝试删除；仍失败则返回错误并保留数据库记录。

## Test Strategy

- 迁移：仅有旧 `storage.type=oss` 的配置启动后生成一条默认源，新上传走 OSS。
- 分组：组 A 绑 Telegram、用户甲在组 A、用户乙未分组；甲新图进 Telegram，乙与游客进默认源。
- 改组：把甲改到组 B 后，甲的旧图删除仍走原源，新图走新源。
- 停用：停用组 A 后，甲下一次上传走默认源。
- 权限隔离：甲从存储组 A 换到组 B 后，`checkRole(['admin'])` 对甲的结果保持不变；`user` 角色访问 `/api/admin/*` 仍返回 403。
- 角色变更：管理员改甲的 `role` 后，甲的 `storageGroupId` 与上传路由保持不变。

## References

- 当前工作区 `/server/src/models/Config.js` 中 `storage.type` 单源结构
- 当前工作区 `/server/src/routes/images.js` 中按 `storage.type` 上传分支
- 当前工作区 `/server/src/utils/deleteImage.js` 中按 `image.type` 删除
- 当前工作区 `/server/src/middleware/checkRole.js` 仅读 `role` 的鉴权实现
- 当前工作区 `/view/src/views/admin/Config.vue` 存储设置单选 UI
- 当前工作区 `/view/src/views/admin/Users.vue` 用户创建/编辑弹窗
