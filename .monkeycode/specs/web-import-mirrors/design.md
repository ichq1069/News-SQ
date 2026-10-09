# 网页导入多副本与容灾显示 设计

## 数据模型（Image 新增可选字段，default null，旧数据不失效）

| 字段 | 含义 |
|------|------|
| `sourcePageUrl` | 来源网页地址 |
| `sourcePageTitle` | 来源网页标题 |
| `originAlt` | 图片标题（来源页 alt 文本） |
| `r2Url` / `r2Key` | R2 镜像地址与对象 key（key=本地相对路径，与 uploadToR2 的 key 规则一致） |
| `telegramUrl` / `telegramFileId` | Telegram 镜像直链与消息 id（删除用） |

`originUrl`（原始图片地址）、`url`/`type`/`filePath`（主存储）沿用现有语义。

## 后端

1. **`pushImageMirrors(image, storage, user)`**（images.js 导出，仅 store-urls 调用）
   - R2：`storage.r2` 凭据齐全且主存储非 r2 → `uploadToR2(localRelPath)`；主存储=r2 → `r2Url=image.url`（key 由主 filePath 管理，镜像 key 置空避免双删）。
   - Telegram：`storage.telegram` 有 botToken+chatId 且主存储非 telegram → `uploadToTelegram(localRelPath, filename, user)` 取 `{url,fileId}`；主存储=telegram → `telegramUrl=image.url`（fileId 由主 filePath 管理）。
   - 单侧失败 `console.warn` 后字段置 null，不抛错。
   - `localRelPath = uploads${storage.local.path}${image.filename}`（processed 文件本地保留已确认）。
2. **store-urls 扩展**：body 增加 `pageTitle`；`imageUrls` 元素兼容 `string | {url, alt}`；保存来源三字段 + `resolveStorage` 后调用镜像写入再 save。
3. **deleteImage.js**：主删除成功后 best-effort 删除 `r2Key`（deleteFromR2）与 `telegramFileId`（deleteFromTelegram，主存储 telegram 时字段为空不双删），失败仅 warn。
4. **push-notion-batch**：先查 `NotionSync {status:'synced', pageId:{$ne:''}}` 得 synced 集，`targets = images - synced`；`retryOnlyFailed` 时再取 failed 交集；响应加 `skipped`。

## 前端

1. **`stores/imageFallback.js`**：
   - `buildImageChain(item, siteUrl)` → `[originUrl, telegramUrl, r2Url, url]` 去重并 resolve 后的地址链。
   - `storageBadges(item)` → 主存储徽标（local=本地、telegram=Tele…）+ 镜像副本徽标 + 网页来源徽标。
2. **回退显示**：`img @error` 逐级切换到下一地址（管理列表预览、MediaCell、灯箱、详情大图）。
3. **管理列表**：预览列接入地址链；新增存储标记列用 `storageBadges`。
4. **ImageInfoModal**：展示来源网址、网页标题、图片标题与各级地址。
5. **AlbumWebImport**：导入 body 携带 `pageTitle`，`imageUrls` 传 `{url, alt}`；单批 10→5（双写后单请求变长）。
6. **Images.vue 批量推送**：`axios.post(url, body, { timeout: 300000 })`。

## 测试

- 无 R2/Tele 配置：导入成功、镜像字段为 null、来源三字段正确（集成用例）。
- 有 Telegram/R2 配置时镜像字段非空、删除图片后镜像清理 best-effort（配置不可达时验证 warn 不阻断）。
- Notion：`NOTION_API_BASE` 指向本地 mock，验证 batch 第二次 `skipped` 等于首次成功数、synced 不再请求。
- 旧记录（无新字段）显示与删除回归。
