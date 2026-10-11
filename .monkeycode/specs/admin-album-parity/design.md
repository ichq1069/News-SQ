# Admin Album Parity

Feature Name: admin-album-parity
Updated: 2026-10-11

## Description

补齐后台相册管理与前台/旧版本的能力差距（需求见同目录 requirements.md，共 8 项）：列表分享与「上传到此相册」、编辑弹窗对齐前台（游客上传开关、密码保持/清除、移除封面）、列表新增封面/开关/浏览量/关注数列、修复前台压缩包点击误触媒体选择器、后台双入口压缩包导入（目标相册可空）、左侧菜单去掉「后台管理」一级分组。

## Architecture

```mermaid
graph TD
  subgraph 前端
    A["admin/albums/index.vue<br/>列表列扩展 + 分享/上传入口<br/>编辑弹窗对齐 + 压缩包导入弹窗"]
    H["home/index.vue<br/>zip 按钮与 zip 输入均 @click.stop"]
    S["store/modules/route/shared.ts<br/>菜单透明展开 FLATTEN_PARENTS"]
    C["global-menu/context/index.ts<br/>founder 门控按 admin_ 前缀"]
  end
  subgraph 服务端
    J["routes/admin.js<br/>PUT /albums/:id 支持 allowTouristUpload<br/>POST /albums populate coverImage"]
    Z["routes/images.js<br/>POST /upload/zip + GET /upload/zip/:token（复用，无改动）"]
  end
  A --> J
  A --> Z
  A -- 复制链接 --> U["stores/formatDate.ts copyText<br/>stores/url.ts encodeAlbumId"]
  S --> M["NMenu 扁平一级菜单"]
  C --> M
```

## Components and Interfaces

### 1. 后台相册列表列与操作（R1/R3/R4/R7）

- 新增列：封面（`coverImage.thumb || coverFallback.thumb`，`resolveImageUrl` 渲染缩略图）、游客上传（NTag 开/关）、浏览量（`viewCount`）、关注数（`followerCount`）
- 操作列（`minWidth: 300`）：分享（`permission !== 'private'` 时显示，`copyText(event, site.url + '/a/' + encodeAlbumId(id))`）、上传到此相册（`router.push({ path:'/', query:{ album: row._id } })`，home 已支持 `route.query.album` 预选）、编辑、网页导入、删除

### 2. 编辑弹窗对齐前台（R2/R3）

- `albumForm` 增加 `allowTouristUpload: boolean`
- 游客上传 NSwitch（始终显示）
- 访问密码区（permission==='restricted' 时显示）：输入框 + 「清除密码」按钮（输入非空时可用）；保存规则：输入非空→发送新密码；点击清除→发送 `accessPassword:null`；未触碰→不发送该字段
- 手动封面（`record.coverImage` 存在）时显示封面预览与「移除封面」→ PUT `coverImage:null`
- 保存 payload 增加 `allowTouristUpload`；权限降级私有的服务端清理逻辑保持既有

### 3. 压缩包导入（R5/R6）

- **前台修复（UI 冒烟实证两层冒泡）**：home/index.vue 中 zip 输入框位于 dropzone（`@click="openFilePicker"`）内部，`zipFileRef.click()` 的**合成点击事件**会冒泡回 dropzone 再次打开媒体选择器——按钮上的 `@click.stop` 只拦住真实点击，拦不住合成事件。修复：按钮 `@click.stop`（真实点击）+ zip 输入 `<input @click.stop>`（合成事件），两层都截断；冒烟实证修复后仅触发 `.zip` 单一 filechooser
- **后台双入口**：列表页签工具栏「导入压缩包」按钮；相册图片页签工具栏同名按钮（默认带入当前 `selectedAlbumId`）
- **导入弹窗**：NSelect 目标相册（clearable，空=独立图片，对齐前台）+「选择文件」按钮（hidden input `accept=".zip"`）+ 进度卡（状态 NTag、NProgress 百分比、分类计数、失败原因与错误列表）
- **流程**：后缀校验 → `POST /api/upload/zip`（FormData `zip`、可选 `albumId`）→ 202 拿 token → `GET /api/upload/zip/:token` 每 1.5s 轮询 → 终态展示汇总并停轮询；409 `duplicateActive` 恢复既有任务；sessionStorage 键 `adminZipImportToken` 支持刷新恢复
- **目标相册归属（实施中发现并修复）**：`uploadImageToStorage` 对登录用户强制 `albumId` 归属本人，zip 队列 `pseudoReq` 走该路径时**后台导入他人相册会被静默丢弃**（图片落为独立图片）。修复：`uploadImageToStorage` 增加可选参数 `opts.trustAlbum` 直通 `albumId`；`handleZipSubmit` 对登录用户提交时 fail-fast 校验（相册存在 + `本人相册 || founder || role==='admin'`，否则 403）；`zipImportQueue` 调用时传 `{ trustAlbum: true }`（归属已在提交时校验）

### 4. 左侧菜单扁平化（R8）

- **路由结构不动**（`router/elegant/*` 为 elegant-router 生成文件，直接改会被下次 `pnpm dev` 重生成覆盖）：保留 `admin` 父级（`/admin` → 自动 redirect 首子级，防裸路径 404）
- `store/modules/route/shared.ts` 的 `getGlobalMenusByAuthRoutes` 增加透明父级展开：`FLATTEN_MENU_PARENTS = new Set(['admin'])`，命中时直接返回子级菜单数组（子项成为一级菜单，label/icon/order 沿用原二级 meta，`admin_albums` 角标判断与守卫 `path.startsWith('/admin')` 不受影响）
- `global-menu/context/index.ts` founder 门控：`case 'admin'` 扩展为 `key === 'admin' || key.startsWith('admin_')`（保持「后台菜单仅 founder 在混合菜单可见」的既有语义）
- 顶部水平/混合菜单共用 `visibleMenus`/`routeStore.menus`，扁平化后自动生效；locale 键 `admin: '后台管理'` 保留无害

### 5. 服务端改动（R2/R3/R6）

- `PUT /api/admin/albums/:id`：接受 `allowTouristUpload`（boolean 校验，非法 400）
- `POST /api/admin/albums`（列表）：`.populate('coverImage', 'thumb url')`，供列表封面列与编辑弹窗「移除封面」判断；`attachCoverFallback` 对已设手动封面的相册跳过回退（既有逻辑）
- `routes/images.js`：
  - `uploadImageToStorage(file, req, isuser, opts = {})`：`opts.trustAlbum` 时跳过登录用户的相册归属检查（仅 zip 队列在提交校验后传入）
  - `handleZipSubmit`：登录用户带 `albumId` 时校验相册存在与归属/特权（`founder || role==='admin'` 可导入他人相册），失败 403 并清理临时文件
- `services/zipImportQueue.js`：调用 `uploadImageToStorage` 时传 `{ trustAlbum: true }`

## Data Models

无新增集合/字段。使用既有 `Album` 字段：`allowTouristUpload`、`viewCount`、`followerCount`、`coverImage`、`coverFallback`（读时回填）、`permission`、`accessPassword`；`ZipImportJob` 既有。

## Correctness Properties

1. 裸访问 `/admin` 仍重定向至仪表盘（父路由保留）
2. 菜单扁平化仅影响渲染层：路由 name/path 不变 → 守卫（`/admin` 前缀鉴权）、`admin_albums` 角标、notice 跳转、`?tab=review` 深链行为保持
3. 编辑弹窗「未触碰密码」时请求不携带 `accessPassword` 字段 → 原密码不被意外清空
4. 压缩包提交无 `albumId` → 服务端既有分支入库为独立图片；409 恢复轮询不重复提交
5. `flattened menu` 中每个子项 key 与原路由 name 一致 → 搜索菜单、面包屑（父级面包屑消失，属预期 UI 变化）、选中态路径计算正常

## Error Handling

- 压缩包：非 .zip 后缀本地拒绝；服务端 400/403/409/413 按前台同款文案提示；轮询 404/403 不中断等待终态
- 分享复制失败：走 `copyText` 新实现的降级链（`navigator.clipboard.writeText` → textarea/execCommand，均失败才报错）。实施中实证原 ClipboardJS 实现于点击回调内构造绑定、首次点击错过事件派发不弹 toast，`copyText`/`copyImages` 已改为直接写入，UI 冒烟 `share-copy-click1` 首击即生效
- PUT 非法 `allowTouristUpload` 类型 → 400 中文提示

## Test Strategy

1. typecheck + eslint（改动文件无新增错误）
2. API 冒烟（admin token）：PUT 改 `allowTouristUpload` 生效、列表回 `coverImage/allowTouristUpload/viewCount/followerCount`
3. UI 冒烟（Playwright）：
   - 后台菜单一级直达（无「后台管理」分组），角标仍在相册管理，`/admin` 落仪表盘
   - 列表：封面缩略图列、分享复制（读剪贴板/成功提示）、上传到此相册跳转
   - 编辑弹窗：开关/密码保持与清除/移除封面
   - 导入压缩包：两处入口、选相册与不选相册提交、进度卡渲染
   - 前台 home：点击导入压缩包 → Playwright `filechooser` 事件对应 input 的 `accept === '.zip'`，且未触发图片 input
4. 部署后按既有链路验证（bundle 版本串、新端点 401）

## References

- [^1]: 当前工作区 `.monkeycode/specs/admin-album-parity/requirements.md`
- [^2]: `view/src/router/elegant/routes.ts`（elegant-router 生成文件，禁手改）
- [^3]: `view/src/router/routes/index.ts#L86-L150`（createStaticRoutes 组装与 FRONT 过滤）
- [^4]: `server/src/routes/images.js#L1063`（/upload/zip 登录入口，albumId 可选）
- [^5]: `view/src/views/my/index.vue#L582`（前台分享实现参考）
