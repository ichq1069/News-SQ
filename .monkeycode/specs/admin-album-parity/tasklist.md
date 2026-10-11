# Admin Album Parity — 任务清单

Feature: admin-album-parity
需求: requirements.md（R1-R8） | 设计: design.md
更新: 2026-10-11

## 服务端

- [x] `server/src/routes/admin.js`：POST /albums 列表 `.populate('coverImage', 'thumb url')`
- [x] `server/src/routes/admin.js`：PUT /albums/:id 接受 `allowTouristUpload`（boolean 校验，非法 400）
- [x] `server/src/routes/images.js`：`uploadImageToStorage` 增加 `opts.trustAlbum`（zip 队列直通 albumId）
- [x] `server/src/routes/images.js`：`handleZipSubmit` 登录用户目标相册 fail-fast 校验（403 目标相册不存在 / 仅可导入到本人相册）
- [x] `server/src/services/zipImportQueue.js`：调用传 `{ trustAlbum: true }`

## 前端 — 列表与编辑弹窗（R1/R2/R3/R4/R7）

- [x] `AlbumRow` 类型扩展（allowTouristUpload/viewCount/followerCount/coverImage/coverFallback）
- [x] 新增列：封面缩略图、游客上传开/关、浏览量、关注数；`scroll-x` 1500
- [x] 操作列：分享（非私域，`copyText + encodeAlbumId + site.url`）、上传到此相册（`/?album=<id>`）、编辑、网页导入、删除；`minWidth` 300
- [x] 编辑弹窗：游客上传 NSwitch、密码行 + 「清除密码」（留空不动 / 清除发 null / 输入发新值）、手动封面预览 + 移除封面（PUT coverImage:null）
- [x] payload：编辑时附带 `allowTouristUpload`

## 前端 — 压缩包导入（R5/R6）

- [x] `home/index.vue`：zip 按钮 `@click.stop`（修复冒泡触发媒体选择器）
- [x] 列表工具栏「导入压缩包」入口（目标相册默认空 = 独立图片）
- [x] 相册图片页签工具栏入口（默认带入 `selectedAlbumId`）
- [x] 导入弹窗：NSelect 目标相册（可清空）、`.zip` 后缀校验、进度卡（NTag/NProgress/分类计数/错误列表）、1.5s 轮询、409 恢复、`adminZipImportToken` sessionStorage 恢复
- [x] 终态后刷新列表与当前相册图片

## 前端 — 菜单扁平化（R8）

- [x] `store/modules/route/shared.ts`：`FLATTEN_MENU_PARENTS=['admin']` 渲染层铺平（生成文件不改）
- [x] `global-menu/context/index.ts`：founder 门控扩展 `key === 'admin' || key.startsWith('admin_')`

## 验证

- [x] `pnpm typecheck` 通过（TSC_EXIT=0，多轮，含 zip 输入修复后复检）
- [x] eslint 改动文件：无新增错误（albums 剩 3 个、home 剩 9 个均为改动前既有）
- [x] API 冒烟 11/11（列表新字段、PUT allowTouristUpload 切换/持久化/400、coverImage:null、zip 接口）
- [x] zip 越权导入 E2E 5/5（403 目标相册不存在、admin 导入他人相册 202→done、导入后图片出现在他人相册列表）
- [x] UI 冒烟 18/18（菜单扁平、列表新列、分享单击复制、编辑弹窗含封面/受限字段、双入口导入、home zip 单一 filechooser、console 零错误）
- [ ] 提交（docs(spec) 与 feat(projects) 分离，排除 version.js/.buildver/view-next/node-compile-cache）

## 备注

- 分享复制首击不生效（ClipboardJS 在点击回调内构造错过当前派发）已实证并将 `copyText`/`copyImages` 改为 `navigator.clipboard` 直写 + textarea/execCommand 兜底，UI 冒烟 `share-copy-click1` 首击即弹 toast
- home zip 点击修复为两层：按钮 `@click.stop` 拦真实点击，zip 输入 `<input @click.stop>` 拦 `input.click()` 合成事件冒泡回 dropzone（实证修复前媒体选择器被打开）
- 「上传到此相册」对他人相册：home 仅在相册属于本人时预选（单图上传服务端仅限本人相册，属既有约束），其余场景静默落首页
