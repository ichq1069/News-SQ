# 相册管理页与上传增强

Feature Name: album-management
Updated: 2026-10-07

## Description

修复上传 accept 视频 MIME 错拼（`image/mp4`）导致微信只能选图片的问题；新增前台相册管理页（`/my/albums/:id/manage`，权限/人员/图片/封面一站式增删改查）与相册页直达上传（`/?album=<id>` 预选）；分享链接两路由纳入沉浸布局（隐藏全局头部左上菜单与右上头像）。

## Architecture

```mermaid
flowchart LR
  subgraph My 相册列表
    B1["管理按钮"] --> R["/my/albums/:id/manage"]
    B2["上传按钮"] --> H["/?album=id 上传页"]
  end
  subgraph 管理页 AlbumManage
    R --> P1["基本信息 PATCH /albums/:id"]
    R --> P2["封面 PATCH coverImage"]
    R --> P3["白名单/审批 DELETE whitelist · PATCH access-requests"]
    R --> P4["图片 my albumId= · album/batch · delete/batch · public"]
    R --> B2
  end
  subgraph 分享页
    S["/user/:uid/album/:aid · /a/:code"] --> A["App.vue isStandalone 隐藏头部菜单与头像"]
  end
```

## Components and Interfaces

### 1. Home.vue — accept MIME 修复与相册预选

- `formats` 计算属性（约 L569）改为分类映射：
  - 视频扩展集合 `['mp4','mov','webm','avi','mkv','m4v']` → `video/<ext>`
  - 其余 → `image/<ext>`
  - `allowedFormats` 为空时回退 `'image/*,video/*'`
- `onMounted` 读取 `route.query.album`：`await fetchMyAlbums()` 后若 id 命中 `myAlbums` 则 `uploadAlbumId = id`，未命中则忽略（IF 无效不预选）；`token` 变化的既有重置逻辑保持

### 2. AlbumManage.vue — 相册管理页（新）

- 路由：`{ path: '/my/albums/:id/manage', name: 'AlbumManage', component: AlbumManage }`（`/my` 体系，登录守卫沿用现有路由守卫）
- 载入：`GET /api/auth/albums/:id`（本人+populate whitelist/coverImage，已 `-accessPassword`）；404 → 提示「相册不存在或无权访问」+ 返回 `/my`
- 区块：
  1. **基本信息**：名称、权限 select（公开/私有/私域）、私域密码（留空=不改，清除按钮=置 null）→ `PATCH /api/auth/albums/:id`
  2. **封面**：当前预览、「从图片选择」弹出相册图片网格（点击即 `PATCH {coverImage: id}`）、「移除封面」（`PATCH {coverImage: null}`）
  3. **人员**（permission=restricted 时展开）：
     - 白名单：列表（GET 响应 `album.whitelist`）+ 移除 `DELETE /api/auth/albums/:id/whitelist/:userId`
     - 访问申请：`GET /api/auth/albums/:id/access-requests?status=pending` + 通过/驳回 `PATCH /api/auth/access-requests/:id {action:'approve'|'reject'}`
  4. **图片**：`POST /api/auth/my {albumId: <id>, page, limit}` 分页网格 + 多选
     - 移出相册 `PATCH /api/auth/images/album/batch {albumId: null}`
     - 删除 `POST /api/auth/images/delete/batch`（带确认）
     - 公开/私密切换 `PATCH /api/auth/images/:id/public`
     - 单张设为封面 `PATCH /api/auth/albums/:id {coverImage}`
     - 操作后刷新列表与相册信息
  5. **上传**：`router.push({ path: '/', query: { album: id } })`
- 无新增后端接口，全部复用既有端点

### 3. My.vue — 相册卡片新增直达入口

- 卡片 actions 现为 分享/编辑/删除，插入「管理」按钮：`router.push('/my/albums/' + album._id + '/manage')`
- 「上传」入口：相册选中后的 `heading-actions` 增加「上传到此相册」（跳 `/?album=<id>`）；相册卡片不加上传按钮避免 actions 过密
- 既有编辑弹窗、管理模式保持原状（管理页为全量入口，弹窗为轻量路径）

### 4. App.vue — 分享链接沉浸

- `isStandalone` 扩展：`route.path.startsWith('/user/') || route.path.startsWith('/a/')`（分享长链+短链均隐藏 hamburger、侧边菜单，content 用 standalone 布局）
- 右上头像下拉：`v-if="userStore.token && !isStandalone"`（分享页隐藏，token 不受影响，本人编辑能力保留）
- 分享页路由名判定 `isSharePage`（footer 隐藏）与本次 `isStandalone` 各司其职，互不替代

## Data Models

- 无 schema 变更；全部复用 `Album`（name/permission/accessPassword/coverImage/whitelist）、`AlbumAccessRequest`、`Image` 既有字段

## Correctness Properties

1. accept 字符串中视频扩展只以 `video/*` MIME 出现，图片扩展只以 `image/*` MIME 出现
2. `/?album=<id>` 非本人相册或不存在时上传页正常打开且目标相册为空
3. 管理页对非本人 GET 返回 404，页面提示后回退 `/my`；页内所有写操作均走既有本人归属校验端点
4. 分享长链与短链下全局 hamburger/头像均不渲染，且 `/a/` 外的普通页面（如 `/my`）头部行为不变
5. 私域密码留空提交不改密码、点清除提交后密码失效（沿用后端 `accessPassword` 空/字符串语义）

## Error Handling

| 场景 | 处理 |
|------|------|
| 管理页 GET 404 | message「相册不存在或无权访问」+ 跳回 /my |
| 各 PATCH/DELETE 失败 | message 展示后端 error，表单/列表保持可重试 |
| query.album 无效 | 静默忽略，上传页正常打开 |
| 删除图片 | a-popconfirm 确认后执行，防误删 |

## Test Strategy

- 本地：`pnpm build`；curl 复测 `GET /albums/:id`（本人 200/他人 404）、`my albumId` 过滤、whitelist/审批端点
- 线上：部署后 bundle 关键字（`isStandalone` 新逻辑、`albums/:id/manage` 路由、accept `video/`）；`/?album=<id>` 与分享长链/短链 HTML/接口 200；头像与 hamburger 在分享页隐藏（bundle + 人工）
- 回归：Home 上传（图片+视频）、My 相册编辑弹窗、管理图片、分享页本人手记编辑

## References

- [^1]: `.monkeycode/specs/album-management/requirements.md`
- [^2]: `view/src/views/Home.vue#L569` — formats MIME 错拼根因
- [^3]: `server/src/routes/auth.js#L90,L552,L571,L641,L692,L715,L843` — 既有相册/人员/图片端点
- [^4]: `view/src/App.vue#L137` — isStandalone 现判定
