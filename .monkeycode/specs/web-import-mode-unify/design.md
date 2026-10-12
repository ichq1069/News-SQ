# 网页导入图片本地/云端统一导入流程 技术设计

Feature: web-import-mode-unify
Updated: 2026-10-12

## Description

统一 AlbumWebImport 的本地/云端导入体验：抓取与勾选只有一套流程；勾选完成后提供「本地导入 / 云端导入」双入口，云端导入把勾选的图片地址自动填充到 CloudWebImport 的链接表单；本地模式支持谷歌相册分享链接，解析参考 `update/worker.js` 的纯 HTTP 方案在本站后端实现，无云端密钥依赖。

网络前提已实测：本环境与线上服务器到 `photos.google.com` 均 302 可达（落点为公开介绍页，无同意墙），`lh3.googleusercontent.com` 正常响应。

## Architecture

```mermaid
graph TD
    A["链接库/相册页打开导入"] --> B["AlbumWebImport 统一对话框"]
    B --> C{"地址类型"}
    C -->|"谷歌分享链接"| D["POST /api/parse/google-photos"]
    C -->|"普通网页"| E["POST /api/parse/browser 无头浏览器"]
    D --> F["图片网格勾选<br/>全选/反选/已导入标记/公开开关"]
    E --> F
    F --> G["本地导入<br/>POST /api/parse/web-import"]
    F --> H["云端导入<br/>勾选地址每行一条填充"]
    H --> I["CloudWebImport 链接表单<br/>textarea 直链"]
    I --> J["cloudFetch /api/submit<br/>云端下载到 R2"]
    J --> K["写入相册 本站仅存链接"]
    G --> L["后端下载转存本站存储"]
```

## Components and Interfaces

### 1. 后端：`server/src/routes/parse.js` 新增谷歌相册解析端点

`POST /api/parse/google-photos`，`auth + checkRole(['admin'])`，从 `update/worker.js` 移植以下函数（纯 fetch + 正则，无 Workers 专属 API）：

- `isGooglePhotosShare(url)`（worker.js:117-127）：`photos.app.goo.gl` / `goo.gl` / `photos.google.com/share/*`
- `extractGoogleImageUrls(html)`（worker.js:220-231）：正则 `lh[0-9].googleusercontent.com/pw/{id}`，按 id 去重，重建为 `https://lh3.googleusercontent.com/pw/{id}=d`
- `extractPageTitle(html)`（worker.js:233-241）：`<title>` 清洗
- `expandGooglePhotosAlbum(shareUrl)`（worker.js:244-258）：`fetch(shareUrl, { redirect: 'follow', UA: Chrome, Accept: text/html, timeout: 30000 })`

请求与响应：

```json
// 请求
{ "url": "https://photos.app.goo.gl/xxxx" }
// 响应 200
{ "title": "相册标题", "images": [ { "src": "https://lh3.googleusercontent.com/pw/xxx=d" } ] }
// 响应 4xx/5xx
{ "error": "未从谷歌相册解析到图片，请确认链接可公开访问" }
```

响应形状对齐 `/api/parse/browser` 的 `{ title, images[] }` 子集，前端同一套 `markImported` 去重与勾选渲染直接复用。

### 2. 前端：`view/src/components/AlbumWebImport.vue`

- `isGoogleShare(url)` 前端判定（与后端同一 host 规则），`fetchPage` 内路由：谷歌链接走 `/api/parse/google-photos`（带 `screenshot` 置空逻辑，无需截图），普通网页保持 `/api/parse/browser`
- 底部操作区拆双入口：`导入所选 N 张到本地`（现有 `startImport` 不变）+ `云端导入`（新按钮，`selectedCount === 0` 时双按钮禁用）
- 「云端导入」点击行为：`cloudPrefill = 勾选地址数组` → `mode = 'cloud'`；云端密钥未配置时追加 `message.warning('请先配置云端密钥')`（CloudWebImport 挂载时自身会展开配置行）
- 本地勾选状态靠现有 `v-show="mode === 'local'"` 保留，切回本地列表与勾选原样恢复

### 3. 前端：`view/src/components/CloudWebImport.vue`

- 新增 prop `prefillUrls: { type: Array, default: () => [] }`，挂载时若非空则 `input = prefillUrls.join('\n')`
- 提交路径零改动：`images` 为空时 `submitCloud` 自动走 `directUrls`（textarea 按行拆分，CloudWebImport.vue:202-208、541-548），填充的直链直接进入现有云端下载与写入相册流程
- 新增 `busy` emit（`submitting || phase !== 'idle'` 时 true），父组件用它禁用顶部模式切换，防止云端流程执行中切走导致轮询状态丢失

### 4. 云端手动粘贴入口

顶部模式切换与云端 textarea 手动粘贴、解析预览能力保持现状，仅新增 prefill 承接。

## Data Models

| 数据 | 形态 | 生命周期 |
|------|------|----------|
| `cloudPrefill` | `string[]` | 点击「云端导入」时写入，CloudWebImport 挂载消费后清空 |
| `images[i]` | `{ src, checked, loadError, imported, width, height }` | 对话框打开期间存活，跨模式切换保留 |
| `webImport.albumId/albumName` | 链接库前置选相册确定 | 对话框整个生命周期不变，双通道共用 |
| 云端密钥 | `localStorage stb_cloud_import_secret` | 维持现状 |

## Correctness Properties

1. 填充集合恒等于点击瞬间的勾选集合（含顺序，过滤空地址）。
2. 双通道写入的目标相册恒等于打开对话框前选定的 `albumId`。
3. 普通网页的抓取、本地导入、结果轮询路径行为与改造前逐字一致。
4. 谷歌解析结果与普通网页解析结果进入同一 `markImported` 去重与勾选渲染。
5. 云端流程执行中（`busy`）模式切换被禁用；空闲时切换保留本地状态。

## Error Handling

| 场景 | 处理 |
|------|------|
| 谷歌解析：HTTP 非 200 / 超时（30s） | 返回中文错误，`message.error` 展示，保持可重抓 |
| 谷歌解析：HTML 无图片直链 | 提示「未从谷歌相册解析到图片，请确认链接可公开访问」 |
| 云端导入但密钥未配置 | 提示配置云端密钥，CloudWebImport 展开配置行并中断 |
| 勾选数为 0 | 双入口禁用 |
| 本地下载谷歌直链失败（防盗链/网络） | 结果明细列出失败行，管理员可切云端导入重试（新流程天然提供出口） |
| 云端提交/轮询网络失败 | 现有 CloudApiError 处理不变 |

## Test Strategy

1. **端点实测**：`curl POST /api/parse/google-photos` 用真实谷歌分享链接验证（需用户提供测试链接，或从链接库历史条目取）；负例：普通网页地址、不可公开访问链接。
2. **类型检查**：`cd /workspace/view && npx vue-tsc --noEmit --skipLibCheck` EXIT=0。
3. **E2E（Playwright）**：链接库打开导入 → 谷歌链接抓取进勾选 → 云端导入填充断言（textarea 行数=勾选数）→ 切回本地列表保留 → 双按钮禁用态 → 普通网页抓取回归。
4. **本地导入回归**：普通网页 → 本地导入成功/跳过/失败明细正常。
5. **云端冒烟**：填充后提交，云端下载 + 写入相册完成（有密钥环境）。

## References

- `update/worker.js#L117-L133` 分享链接判定与图片直链判定
- `update/worker.js#L220-L258` 图片地址提取、标题提取、分享页展开
- `view/src/components/AlbumWebImport.vue` 统一对话框与本地导入
- `view/src/components/CloudWebImport.vue#L198-L208` 直链拆分、`#L541-L548` 提交通道
- `.monkeycode/specs/web-import-mode-unify/requirements.md` 需求文档
