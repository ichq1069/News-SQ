# Design Document: Notion 存储源

## 架构

```mermaid
graph TD
    U["上传请求"] --> P["pushFileToStorage case 'notion'"]
    P --> FU["POST /v1/file_uploads 创建上传"]
    FU --> PUT["PUT upload_url 写入字节"]
    PUT --> CP["POST complete_url 完成"]
    CP --> PG["POST /pages 创建存储页 (title=filePath, files=文件)"]
    PG --> SF["NotionStoredFile.upsert (filePath unique)"]
    SF --> R["返回 url=/api/notion-files/PATH"]
    R --> IMG["Image.save (type='notion')"]
    IMG --> LINK["按 filePath 关联 NotionSync.pageId"]
    LINK --> AP["autoPush 元数据到同页 (既有流程)"]

    V["浏览器访问 url"] --> RES["GET /api/notion-files/PATH (public)"]
    RES --> C{"内存缓存有效?"}
    C -- 命中 --> R302["302 临时URL"]
    C -- 未命中 --> GP["GET /v1/pages/pageId 取 files[].url"]
    GP --> SET["写缓存 (expiry-60s)"]
    SET --> R302
```

## 组件与职责

### 1. `services/notion.js` 扩展

- `uploadFileToNotion(filePath, filename, contentType, bufferOrPath)`: 四步 File Upload 流程 + 创建存储页 + upsert `NotionStoredFile`，返回 `pageId/fileUploadId`
- `resolveNotionFileUrl(pageId)`: `GET /v1/pages/{pageId}` 读取 `文件` files 属性首个 `type:'file'` 项，返回 `{url, expiry}`
- `deleteNotionPage(pageId)`: `DELETE /v1/pages/{pageId}` 归档进回收站
- `queryNotionDatabase(cursor)`: `POST /v1/databases/{id}/query` 分页，供回填
- URL 缓存: 模块级 `Map<filePath, {url, expiresAt}>`，TTL 取 `expiry_time - 60s`（下限 60s），内存级即可（单实例部署）

### 2. `routes/images.js`

- `pushFileToStorage` 新增 `case 'notion'`: 读取本地 processedPath 字节 → `uploadFileToNotion` → 返回 `{url: '/api/notion-files/'+encodeURIComponent(存储路径), filePath}`
- `uploadImageToStorage` 在 `image.save()` 后: type==='notion' 时按 `filePath` 查 `NotionStoredFile` → `NotionSync.upsert({image, pageId})`，使后续 autoPush 元数据复用存储页（`PATCH /pages` 按列合并，不传 files 列则文件保留）

### 3. `routes/public.js` 新增 302 Resolver

`GET /api/notion-files/*`（无需登录）:
1. decode 存储路径 → 查 `NotionStoredFile`（无记录 404）
2. 缓存有效 → 302
3. 失效 → `resolveNotionFileUrl(pageId)` 刷新缓存 → 302；Notion 报错透传 502

### 4. `utils/deleteImage.js`

`case 'notion'`: `deleteNotionPage(pageId)` + 删除 `NotionStoredFile` 与该图 `NotionSync`；远端失败记入抛错（既有 catch 链），本地 thumb 与 Image 记录由既有公共尾部处理

### 5. 回填 `POST /api/admin/notion/backfill`（admin）

- 参数 `{limit}`（默认 50 文件/次，最大 200），返回 `{done, scanned, created, skipped, failed[], cursor}`
- 流程: query 数据库分页 → 遍历 pages 的 `文件` files 属性 `type:'file'` 项 → 下载字节（限 50MB，超限跳过记 failed）→ 算 md5 查 `Image` 已存在则 skip → sharp 探测宽高 + 生成本地缩略图 → 创建 Image（`type:'notion'`, `user:null`, `ip:'backfill'`, `source:'upload'`, storageSourceId=Notion 源 id）+ `NotionStoredFile`（`notionFileKey = pageId:文件名` 幂等键）
- 串行执行，429 退避复用 `notionFetch`

### 6. 配置与前端

- `STORAGE_REQUIRED.notion = []`（凭据复用全局 Notion 配置，来源 `Config.notion`）
- Config.vue 存储源类型下拉新增 `notion`；选中时显示「使用全局 Notion 集成配置」提示
- Config.vue Notion 面板新增「回填存量文件」按钮，展示分批结果统计，连续调用直至 `done`

## 数据模型

```js
// 新增 model: NotionStoredFile
{
  filePath: String, required, unique   // 存储路径 /20261005/xxx.png（resolver 键）
  pageId: String, required             // Notion 存储页 id
  fileUploadId: String                 // File Upload 对象 id（回填可空）
  filename: String                     // 展示文件名
  notionFileKey: String                // 回填幂等键 pageId:文件名（可空）
  image: ObjectId ref Image            // 关联图片（保存后回填）
}
```

`Config.notion` / `NotionSync` / `Image` 复用既有结构；`Image.storageSourceId` 标记所属 Notion 源。

## 正确性

- URL 稳定性: 对外仅暴露 `/api/notion-files/...`，临时签名 URL 只存在于服务端缓存与 302 Location
- 幂等: `NotionStoredFile.filePath` unique；回填按 `notionFileKey` 与 md5 双重查重；autoPush PATCH 不含 files 列不覆盖文件
- 过期自愈: 缓存过期即重取；Notion 404（页被删）返回 410 并清缓存与记录
- 并发: 多 worker 同 filePath 首传由 unique 约束兜底（冲突时以既有记录为准）

## 错误处理

| 场景 | 行为 |
| --- | --- |
| File Upload 任一步失败 | 抛错中断上传，不产生 Image 记录（既有 try 链） |
| Notion 429 | 退避 1s 重试一次，仍失败抛错 |
| 凭据/库无效 | 连接测试失败禁用该源；上传时报明确错误 |
| resolver 无记录 / 页已删 | 404 / 410 |
| 回填单文件失败 | 记入 `failed[]`（上限 20），继续处理后续文件 |
| 删除远端失败 | 抛错保留重试（deleteImage 既有 catch） |

## 测试策略

1. mock_notion.js 扩展: file_uploads（PUT 收字节、complete）、pages 带 files 属性与 `expiry_time`、`GET /files/:id` 出字节、`/databases/:id/query` 分页回放、计数器（页读取次数）
2. 本地集成: 配置 Notion 存储源为默认 → 上传 → 断言 url 为 `/api/notion-files/...` → curl -I 得 302 → Location 可拉回原图 → 二次访问不重查 Notion（计数不变）→ 缓存过期后刷新
3. autoPush 联动: 上传后 `NotionSync.pageId` 等于存储页、元数据列已 PATCH
4. 回填: 预置带 files 的页 → backfill 首次 created>0、二次 skipped、limit 分批 done=false→true
5. 删除: 删图后 mock 收到 DELETE pages/:id、本地记录与 thumb 清理
6. 回归: local/telegram 源上传、批量筛选、facets 接口不受影响
