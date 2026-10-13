# XHS Import Design

Feature Name: xhs-import
Updated: 2026-10-13

## Description

STB 通过调用部署在服务器上的 XHS_ALL_IN_ONE（内置 Spider_XHS SDK）HTTP 接口，实现小红书笔记/用户主页图片导入相册。默认直链入库（清洗时间戳/签名参数），可切换备用存储源下载。主页导入支持分批（cursor 分页）与增量（基于已导入笔记 ID 集合过滤）。

## Architecture

```mermaid
graph TD
    A["STB 前端<br/>admin/XhsImport.vue"] -->|"POST /api/parse/xhs-import/*"| B["STB 后端<br/>routes/parse.js + service/xhsClient.js"]
    B -->|"JWT + 内网 HTTP"| C["XHS_ALL_IN_ONE<br/>FastAPI :8000"]
    C --> D["Spider_XHS SDK<br/>apis/xhs_pc_apis.py"]
    D --> E["小红书 Web API"]

    B -->|"直链模式"| F["Image 存储<br/>url=清洗后CDN链接"]
    B -->|"备用存储模式"| G["storage.sources[]<br/>下载→上传 R2/OSS 等"]

    H["XhsImportRecord<br/>userUrl→importedNoteIds"] -.->|"增量过滤"| B
```

XHS_ALL_IN_ONE 以 docker compose 部署于服务器内网，STB 后端持有服务账号 JWT 调用其接口；前端不直连 XHS 服务。

## XHS 侧扩展（1 个新端点）

现状：`POST /xhs/crawl/user-notes` 调用 `get_user_all_notes` 一次性 while-True 拉全量，无分页参数，不满足分批需求。

扩展：在 `backend/app/api/platforms/xhs/crawl.py` 新增分页端点（不动 `apis/` 层）：

```
POST /api/platforms/xhs/crawl/user-notes-page
Body: { account_id, user_url, cursor?: string, page_size?: int=30 }
Resp: { items: NormalizedNote[], next_cursor: string, has_more: bool }
```

实现：解析 user_url 提取 user_id/xsec_token（复用 `get_user_all_notes` 内的解析逻辑），调用底层 `get_user_note_info(user_id, cursor, ...)` 单页接口，对 items 走 `_normalize_search_item` 归一化后返回。**不落库、不下载素材**（与 pc.py `/notes/detail` 语义一致，纯 URL 返回）。

`NormalizdNote` 形状（与 pc.py `_normalize_search_item` 一致）：

```json
{
  "note_id": "...",
  "note_url": "https://www.xiaohongshu.com/explore/...",
  "title": "...",
  "content": "...",
  "author_name": "...",
  "cover_url": "https://sns-img.xhscdn.com/...",
  "image_urls": ["https://sns-img.xhscdn.com/...", "..."],
  "tags": ["..."],
  "likes": 123,
  "type": "normal",
  "timestamp": 1690000000
}
```

单篇笔记详情复用现有 `POST /api/platforms/xhs/notes/detail`（pc.py:347，返回同形状 normalized dict，零修改）。

## Components and Interfaces

### STB 后端

- `server/src/services/xhsClient.js`：封装 XHS HTTP 调用（JWT 获取/缓存刷新、超时 10s、限速队列 ≥3s/请求）；方法 `resolveNote(url)`、`resolveUserPage(userUrl, cursor)`；配置读 `XHS_API_BASE`、`XHS_SERVICE_TOKEN`（服务账号 JWT，由部署时登录获取写入 env，过期由 STB 用 `XHS_SERVICE_USERNAME/PASSWORD` 自动刷新）
- `server/src/utils/xhsUrl.js`：`sanitizeImageUrl(url)` — 解析 URL，剥离查询串中 `sign|token|timestamp|expires|auth|key|sig` 类参数，保留路径与 `!` 图片处理后缀，重建 URL
- `server/src/routes/parse.js` 新增（均 `auth + checkRole(['admin'])`）：
  - `GET  /xhs-import/config` → `{ configured, storageSources[] }`（校验 env + 列出可选备用存储源）
  - `POST /xhs-import/resolve` → body `{ kind: 'note'|'user', url, cursor? }`；note 调 resolveNote；user 调 resolveUserPage；响应 `{ notes: NormalizedNote[], next_cursor, has_more }`（图片 URL 已 sanitize）
  - `POST /xhs-import/commit` → body `{ kind, url, notes: [{note_id,note_url,title,author_name,image_urls[],tags[]}], albumId?|albumName?, mode: 'select'|'all', storageMode: 'link'|'backup', backupSourceId? }`；执行入库，响应 `{ created, skipped, failed, albumId, albumName }`
- `server/src/models/XhsImportRecord.js`：`{ userUrl(唯一索引), userId, authorName, importedNoteIds: [String], lastImportedAt }`；增量导入时读取过滤，commit 成功后合并更新
- 入库复用 `storeCloudLink` 语义：`md5/sha1=createHash(cleanedUrl)`、width/height=0、`source:'xhs'`；备用存储模式走现有 storage source 上传路径（`resolveStorageSource` + upload），Image 写 `storageSourceId`
- Image 模型新增可选字段 `source: String`（'xhs' 等，空=旧数据），列表/详情展示来源标识

### STB 前端

- `view/src/views/admin/XhsImport.vue`：输入区（URL + 类型自动识别：含 `/user/profile/` → user，含 `/explore/` → note）；解析按钮 → 预览区（笔记卡片 + 图片网格 checkbox）；用户模式下"加载下一页"（携带 next_cursor）与"增量导入"开关；底部操作栏：相册选择（下拉已有相册 + "新建相册"输入名）、存储模式（直链/备用存储 + 源下拉）、导入按钮（选择性=仅勾选，全部=当前已加载全部）；完成后 toast 统计 + 相册跳转链接
- 路由 `/admin/xhsimport`，App.vue adminMenus 加「小红书导入」

## Data Models

```js
// XhsImportRecord
{ userUrl: String unique, userId: String, authorName: String,
  importedNoteIds: [String], lastImportedAt: Date }

// Image 增量
source: String  // 'xhs' | undefined(旧数据)
// 备用存储入库时
storageSourceId: String  // 指向 Config.storage.sources[].id
```

## Correctness Properties

- sanitize 后相同 URL 的图片二次导入时 md5 查重命中跳过，不产生重复 Image
- 增量导入的返回集与 `importedNoteIds` 无交集；commit 后 `importedNoteIds` 单调递增
- 直链模式 Image 不产生本地文件、不调用存储上传；备用存储模式每张图恰好一次上传且 `storageSourceId` 非空
- 相册名自动创建遇重名复用现有相册（不新建重复）
- 非 admin 调用任意 `/xhs-import/*` 返回 401/403

## Error Handling

| 场景 | 处理 |
|------|------|
| XHS_API_BASE 未配置 | GET config 返回 configured:false，前端隐藏表单 |
| XHS JWT 失效 | xhsClient 自动用用户名密码刷新一次；仍失败返回 502 + 明确提示 |
| Cookie 过期（XHS 业务错误） | 透传"XHS Cookie 已过期"提示 |
| 风控限流（429/失败） | 返回"请求过于频繁"，前端建议稍后重试 |
| 部分笔记解析失败 | commit 跳过失败项继续，统计中报告 failed |
| 备用存储上传失败 | 该项计入 failed，不阻断其余项 |

## Test Strategy

- 单测：`sanitizeImageUrl`（时间戳/sign 剥离、!后缀保留、无参数 URL 不变）
- E2E（本地云 mock 模拟 XHS 服务，fixture 提供 normalized notes）：
  - note URL resolve → 预览 → 选择性导入 → Image 生成（url=清洗后链接，source=xhs）
  - user URL resolve 分页（cursor 传递，第二页 items 追加）
  - 增量导入：首次导入后 commit 更新 record；二次增量仅新笔记
  - 全量导入 + md5 查重跳过
  - 备用存储模式：mock storage 上传被调用、storageSourceId 写入
  - 权限：非 admin 401
- 线上冒烟：部署 XHS_ALL_IN_ONE 后真实笔记 URL resolve（人工验证一轮）

## References

[^1]: cv-cat/XHS_ALL_IN_ONE https://github.com/cv-cat/XHS_ALL_IN_ONE（MIT）
[^2]: 当前工作区 `/tmp/opencode/XHS_ALL_IN_ONE/backend/app/api/platforms/xhs/pc.py:220-278` `_normalize_search_item`/`_normalize_detail_payload`
[^3]: 当前工作区 `/tmp/opencode/XHS_ALL_IN_ONE/apis/xhs_pc_apis.py:321-350` `get_user_all_notes`（内部 cursor 循环，本次扩展绕过）
[^4]: 当前工作区 `/tmp/opencode/XHS_ALL_IN_ONE/backend/app/adapters/xhs/pc_api_adapter.py` 适配层
[^5]: 当前工作区 `/workspace/.monkeycode/specs/per-user-multi-storage/design.md` 存储源复用
[^6]: 当前工作区 `/workspace/server/src/routes/parse.js:1366` cloud-import 路由先例
