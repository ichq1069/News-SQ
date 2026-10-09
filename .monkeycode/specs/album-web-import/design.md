# 相册网页导入 — 技术设计

Feature Name: album-web-import
Updated: 2026-10-09

## 描述

相册管理增加两条链路：①行内「网页导入」——输入 URL 抓取图片，缩略图网格勾选后下载转存入库挂到该相册；②顶部「网页创建相册」——在现有新建弹窗中一键以网页标题填充相册名，创建成功后自动进入该相册的选图导入。

## 架构

```mermaid
sequenceDiagram
    participant U as 管理员
    participant F as AlbumWebImport.vue
    participant P as POST /api/parse/browser
    participant S as POST /api/parse/store-urls
    participant ST as 存储/数据库
    U->>F: 输入 URL 并抓取
    F->>P: fetch(url)
    P-->>F: {title, screenshot, images[]}
    F->>U: 缩略图网格（默认全选）
    U->>F: 勾选后确认导入
    loop 每批 10 张
        F->>S: fetch {url, imageUrls[], albumId}
        S->>ST: 下载→md5 查重→转存→建 Image
        S-->>F: {succeeded, skipped, failed}
    end
    F->>U: 进度与结果明细
```

## 组件与接口

### 后端

| 接口 | 归属 | 说明 |
|------|------|------|
| `POST /api/parse/browser` | 已有 | 抓取页面，返回 `{title, screenshot, images[]}`，admin |
| `POST /api/parse/store-urls` | 新增 | 批量下载转存所选图片，admin；入参 `{url, imageUrls, albumId, isPublic}`，单批上限 30 张 |

`store-urls` 流程（parse.js，复用 storeImageMedia 同款工具链）：
1. 校验 URL 格式、数组非空、批次 ≤30；`albumId` 校验 `Album.findOne({_id, user: req.user._id})`
2. 逐张 `downloadMedia(imageUrl, tmp, { referer: url })` → `calculateMD5`
3. `Image.findOne({md5})` 命中 → 记入 `skipped`（原记录不动）
4. 未命中 → `uploadImageToStorage` 转存，`source='parse'`、`platform='web_import'`、`originUrl=imageUrl`、`album=albumId`、`isPublic`
5. 单张异常记入 `failed`（含原因），继续处理；返回 `{succeeded, skipped, failed}`

建相册复用现有 `POST /api/admin/albums/new`（含 userId/permission 表单逻辑），不新增接口；同名校验由前端调列表接口按名称搜索，存在则阻止创建。

### 前端

- `view/src/components/AlbumWebImport.vue`（新）：
  - Props：`open`（v-model）、`albumId`、`albumName`
  - 步骤1 URL 输入 + 抓取（fetch，原生无 10s 超时限制）；步骤2 标题/截图（可折叠）+ 缩略图网格（checkbox overlay、默认全选、全选/反选/清空、尺寸标注、error 占位）；步骤3 导入进度（分批 10 张串行，进度=已处理/总数）；步骤4 结果明细（成功/已存在跳过/失败及原因）
- `view/src/views/admin/Albums.vue`：
  - 操作列加「网页导入」→ 打开导入组件
  - 顶部加「网页创建相册」→ 打开现有新建弹窗并显示「从网页获取名称」行（URL+抓取按钮，抓取成功把 title 填入名称输入框，title 为空取域名）；创建前按名称查重；成功后自动打开该相册导入组件

## 数据模型

无新集合。`Image` 复用既有字段：`source='parse'`、`platform='web_import'`、`originUrl`、`album`、`isPublic`。

## 正确性属性

- 仅 admin 可调两接口；目标相册必须属于当前管理员
- md5 相同的图片记录数保持 1（跳过不重建、不改相册归属）
- 单张失败中断批次外的其余图片处理；返回明细逐项可追溯
- 抓取返回的图片链接仅作展示与下载源，浏览器预览为跨站热链，不产生库记录

## 错误处理

| 场景 | 处理 |
|------|------|
| URL 空/非 http(s) | 400 + 前端即时校验提示 |
| 抓取失败/超时 | 显示后端 message（如"页面访问超时"） |
| 相册不存在/不属本人 | 400 |
| 单张下载失败/超限 | failed 明细含原因，批次继续 |
| 全部失败 | 前端结果面板全红并展示原因 |
| 同名相册 | 前端查重提示，阻止创建 |

## 测试策略

集成测试（/tmp/mongo-test/test.mjs）扩展：
1. 本地起静态图片服务（sharp 生成 JPEG），`store-urls` 正常存入 2 张 → 记录含 album/`platform=web_import`/`originUrl`
2. 重复导入同 2 张 → skipped=2 且库内记录数不变
3. 混合 1 张有效 + 1 张 404 URL → succeeded=1、failed=1
4. 无效 albumId → 400；缺 token → 401；超上限 31 张 → 400

手工验收：相册列表行内导入全流程（抓取/全选/反选/导入/明细）；网页创建相册（标题填充、同名阻止、创建后自动进导入）。

## References

- server/src/routes/parse.js:437 `/store`（下载转存链路参照）、:654 `/browser`（抓图接口）
- server/src/services/browser.js fetchPage 两步加载与图片提取
- view/src/views/admin/Albums.vue（入口与创建弹窗）
