# 双端 APP 运维增强 设计

## 1. 登录 422 修复

- 根因：Android `LoginRequest.username` → JSON `username`；后端 `AppLoginPayload` 仅接受 `qq`
- 方案：
  - 后端：`qq` 接受别名 `username`（pydantic `validation_alias` 或自定义 model_validator）
  - Android：`@SerializedName("qq")` 或字段改名 `qq`，双保险
- 测试：`username`/`qq` 两种 body 均不再 422

## 2. 用户端自动升级

- 移植 `:app` 的 `AppUpdater` → `:user` `com.shequn.gallery`
- 版本源：`https://xhs-down.wo58.cn/dl/gallery-version.json`
- 包名校验 `com.shequn.gallery`；manifest 增加 `REQUEST_INSTALL_PACKAGES` + FileProvider
- 用户端 `versionCode` 从 1 提升到 2（否则永远无法比出新版本）
- UI：登录页/相册页挂载 `GalleryUpdateDialog`，启动自动 check + 设置手动检查

## 3. SQ 后台 APP 管理

- 后端 API（管理员）：
  - `GET /api/admin/app-releases` 返回两份发布元数据
  - `PUT /api/admin/app-releases/{channel}`（`user`|`admin`）写回 `/www/wwwroot/xhs-down.wo58.cn/dl/{gallery-version,version}.json`
- 字段：versionName、versionCode、url、md5/notes、force、publishedAt
- 前端：`app-manage` 菜单页，两卡片表单 + 保存；统计仍用现有 `app-stats`

## 4. 存储清理（生产）

- journal vacuum 至 200M
- `/tmp` 明确垃圾（pdfchk、大 PDF/zip 临时件）
- `docker builder prune -f`、`apt-get clean`
- `dl/` 旧 APK：保留最近 3 个 quicksave + 最近 2 个 gallery + version json；其余归档删除需用户可见清单后执行

## 5. 发布链

- 管理端：`publish-apk.sh` 不变
- 用户端：新增 `publish-gallery.sh`，写 gallery-version.json，versionCode 递增
