# 网页导入图片本地/云端统一导入流程 实施任务清单

> 依据 `design.md`，2026-10-12。

## 任务

- [x] 1. 后端：`server/src/routes/parse.js` 新增 `POST /api/parse/google-photos`（移植 worker.js 四函数：isGooglePhotosShare / extractGoogleImageUrls / extractPageTitle / expandGooglePhotosAlbum，auth + admin），`node --check` 通过
- [x] 2. 前端：`AlbumWebImport.vue` 地址类型路由（谷歌分享链接→新端点，普通网页→/browser 不变）、底部双入口「本地导入 N 张 / 云端导入 N 张」、`cloudPrefill` 写入并切换模式、模式切换保留本地状态、`busy` 禁用模式切换
- [x] 3. 前端：`CloudWebImport.vue` 新增 `prefillUrls` prop（挂载填充 textarea）与 `busy` emit，提交层零改动
- [x] 4. 验证：`vue-tsc` EXIT=0；curl 实测谷歌端点（4 例通过）；Playwright E2E 18/18 PASS

## 验证通过记录

（2026-10-12）

1. **语法/类型**：`node --check server/src/routes/parse.js` 通过；`npx vue-tsc --noEmit --skipLibCheck` EXIT=0
2. **谷歌端点 curl**：无 token 401；普通网页地址 400「不是谷歌相册分享链接」；缺 url 400；无效短链真实 fetch 谷歌返回 404 → 502 中文错误「谷歌相册页面打开失败: HTTP 404」
3. **E2E（e2e_unify.js，playwright chromium）18/18 PASS**：对话框打开、双入口数量与禁用态、fixture 抓取 3 图、清空/全选/取消勾选数量联动、云端导入填充行数=勾选数、密钥提示+配置行、切回本地网格与勾选保留、谷歌链接命中 `/api/parse/google-photos`、解析失败回无选图态、全程无 JS 错误
4. **网络前提**：沙箱与线上服务器到 photos.google.com 均可达（302 公开介绍页，无同意墙）
5. **谷歌正例**（用户提供的 `photos.google.com/share/AF1QipO9...` 链接）：curl 解析 2.9s 返回标题 + 图片直链数组；前端全链路 E2E 5/5 PASS —— 解析 127 张进勾选界面、双入口计数一致（本地导入 127 张）、标题提取、命中 `/api/parse/google-photos`、无 JS 错误

## 偏差记录

- E2E 初始断言调整：双入口位于 `step==='select' && pageInfo` 块内，首次抓取前不渲染（符合需求 2.1「勾选完成后提供入口」）
- antd 两字按钮渲染插空格（全 选/清 空），E2E 选择器已适配
