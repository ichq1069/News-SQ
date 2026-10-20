# STB 相册与存储组

STB 用「相册」组织图片的展示与权限，用「存储组」把用户绑定到特定存储源。两者共同决定一张图存在哪里、谁能看。

## 什么是相册与存储组？

- **相册（Album）**：图片的集合，带可见范围（公开/私有/受限）、访问密码、白名单、关注关系与游客上传开关
- **存储组（StorageGroup）**：管理员创建的一组用户与某个存储源的绑定；用户未绑定或组被停用时回落站点默认存储源

## 代码位置

| 方面 | 位置 |
|------|------|
| 相册模型 | `server/src/models/Album.js` |
| 图片模型 | `server/src/models/Image.js` |
| 存储组模型 | `server/src/models/StorageGroup.js` |
| 存储解析 | `server/src/utils/storage.js:resolveStorage` |
| 相册接口 | `server/src/routes/auth.js`（登录用户）、`routes/public.js`（公开访问） |
| 存储组管理 | `server/src/routes/storageGroups.js` |
| 前端页面 | `view/src/views/`（相册、我的、管理端） |

## 结构

```js
// Album
{
  name: String,
  user: ObjectId,                 // 归属用户
  permission: 'public' | 'private' | 'restricted',
  accessPassword: String | null,  // restricted 相册的 bcrypt 密码
  whitelist: [ObjectId],          // 私域白名单用户
  followerCount: Number,
  viewCount: Number,
  coverImage: ObjectId,
  allowTouristUpload: Boolean
}
```

```js
// StorageGroup
{
  name: String,          // 站点内唯一
  storageSourceId: String,
  enabled: Boolean       // 停用后组内用户回落默认源
}
```

### 关键字段

| 字段 | 类型 | 描述 | 约束 |
|------|------|------|------|
| `permission` | `enum` | 相册可见范围 | `public`、`private`、`restricted` |
| `accessPassword` | `string` | 受限相册密码 | bcrypt 哈希，仅 `restricted` 可设 |
| `whitelist` | `ObjectId[]` | 私域白名单 | 引用 `User` |
| `storageSourceId` | `string` | 绑定的存储源 ID | 必须存在于 `config.storage.sources` |
| `enabled` | `boolean` | 存储组是否生效 | `false` 时回落默认源 |

## 不变量

1. **组名唯一**：`StorageGroup.name` 唯一索引；创建/改名时先查重
2. **存储源有效**：`resolveStorage` 只在 `StorageGroup.enabled === true` 且对应存储源 `enabled === true` 时采用组绑定
3. **回落链路**：组未绑定 → 站点 `defaultSourceId` → 第一个启用源 → 遗留全局配置
4. **删除组解绑用户**：删除存储组时把 `User.storageGroupId` 置空，避免悬挂引用
5. **单组单源**：一个用户最多属于一个存储组，一个组只绑定一个存储源

## 生命周期

```mermaid
stateDiagram-v2
    [*] --> Public: 创建默认公开
    Public --> Private: 设为私有
    Private --> Restricted: 设置密码/白名单
    Restricted --> Public: 取消限制
    Public --> [*]: 删除
    Private --> [*]: 删除
    Restricted --> [*]: 删除
```

| 状态 | 描述 | 允许的转换 |
|------|------|-----------|
| `public` | 任何人可浏览 | → private、restricted、删除 |
| `private` | 仅所有者与白名单 | → public、restricted、删除 |
| `restricted` | 需密码或申请通过 | → public、private、删除 |

## 关系

```mermaid
erDiagram
    USER ||--o{ ALBUM : owns
    USER }o--o| STORAGE_GROUP : "bound to"
    STORAGE_GROUP ||--|| STORAGE_SOURCE : "maps to"
    ALBUM ||--o{ IMAGE : contains
    ALBUM ||--o{ ALBUM_ACCESS_REQUEST : receives
    ALBUM ||--o{ TOURIST_UPLOAD_AUDIT : audits
    USER ||--o{ ALBUM_FOLLOW : follows
```

## 图片与存储源的关系

`Image.storageSourceId` 记录上传时实际使用的存储源。读取时 `resolveStorageForImage` 优先按该字段找到源，找不到再按当前用户/默认源解析，保证历史图片在存储配置变化后仍可生成正确链接。
