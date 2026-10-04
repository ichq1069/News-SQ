# Task List: per-user-multi-storage

依据 `design.md`，按后端 → 前端 → 验证 → 部署顺序执行。

## 后端

- [x] 1. Config.js：`storage.sources[]` + `storage.defaultSourceId`，`Config.initialize()` 启动迁移（旧 `storage.type` → 一条默认源）
- [x] 2. StorageGroup 模型 + `routes/storageGroups.js`（POST/PATCH/DELETE，admin）+ `app.js` 注册
- [x] 3. User 模型加 `storageGroupId`；`POST /users`、`POST /users/create`、`PATCH /users/:id` 支持该字段（与 `role` 分开）
- [x] 4. 上传链路：`resolveStorageSource(user, config)`；`images.js` 按解析源走分支；`oss.js` 改为接收单条源配置
- [x] 5. 删除链路：`deleteImage.js` 优先按 `image.storageSourceId` 取源，回退 `image.type`

## 前端

- [x] 6. Config.vue 存储设置：源列表（新增/编辑/启停/设默认），类型表单复用
- [x] 7. `views/admin/StorageGroups.vue` 独立页 + `router/index.js` 注册 + `App.vue` adminMenus 菜单项
- [x] 8. Users.vue 创建/编辑弹窗增加「存储组」下拉（与「权限」独立）

## 验证与部署

- [x] 9. 本地验证：`pnpm build`、关键接口冒烟（迁移、分组路由、权限隔离）
- [x] 10. 部署到 161.97.156.14（rsync + docker compose up -d --build）并线上验证
