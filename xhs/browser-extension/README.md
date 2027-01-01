# STB 图床助手（浏览器插件）

Chrome / Edge 的 Manifest V3 扩展：右键收藏网页图片到 STB 图床，或在弹窗里扫描当前页批量上传。

## 安装

1. 打开 `chrome://extensions`（Edge 为 `edge://extensions`）
2. 开启右上角「开发者模式」
3. 点击「加载已解压的扩展程序」，选择本目录 `stb/xhs/browser-extension`

## 配置

1. 在 STB 管理后台「开放 API」页面新建一个 Key（`stb_` 开头，只显示一次），建议权限：`images:read`、`images:write`、`albums:read`
2. 点击扩展图标 → 「设置」（或右键扩展 → 选项）
3. 填写 API Key，API 地址保持默认 `https://xhs-down.wo58.cn/api/openapi/v1`
4. 点「保存并测试」，能看到名称/权限/配额即成功

## 使用

- **右键收藏**：在任意网页的图片上右键 → 「收藏图片到 STB」；成功后会自动复制图床链接并弹通知。
- **批量上传**：点击扩展图标 → 选择目标相册（可选）→ 「扫描当前页图片」→ 勾选后「上传所选」。
- 默认上传到「图床」（不推送到相册）；选择相册后可勾选「推入相册时自动审核」。

## 实现说明

- 图片先由浏览器抓取字节，再 multipart 上传到 `POST /api/openapi/v1/images`（不依赖服务端域名白名单，任意网站图片可用）；浏览器抓取失败时自动回退到 `POST /api/openapi/v1/images/from-url`（仅白名单域名）。
- 右键菜单项：`收藏图片到 STB`（图片右键）、`收藏链接图片到 STB`（链接右键）。
- Key 存在 `chrome.storage.local`，不上传到除 STB API 以外的任何地方。

## 权限说明

| 权限 | 用途 |
|---|---|
| `storage` | 保存 API Key、API 地址、默认相册、最近一次收藏结果 |
| `contextMenus` | 右键菜单「收藏图片到 STB」 |
| `activeTab` + `scripting` | 弹窗扫描当前页图片、收藏后复制链接到剪贴板 |
| `notifications` | 右键收藏成功/失败通知 |
| `host_permissions: <all_urls>` | 抓取任意网页图片字节并上传 |
