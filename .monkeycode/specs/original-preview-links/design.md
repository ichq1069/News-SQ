# 大图原图过渡与多存储链接复制导出

Feature Name: original-preview-links
Updated: 2026-10-10

## Description

在既有的「webp 主文件 + keepOriginal 原图副本」方案上调整读取与取用方式：

1. **读侧**：webp 主文件与缩略图承担列表、瀑布流、卡片预览；大图查看（灯箱、后台预览、详情预览）优先加载原格式副本 `originalUrl`，失败沿容灾链回退。
2. **取用侧**：后台图片管理为每张图的非空存储副本（主文件、原图、R2、Telegram）提供独立复制入口，并支持链接清单（CSV）与图片文件包（zip）两种批量导出。

## Architecture

```mermaid
graph TB
    subgraph 存储层
        A["上传/网页导入"] --> B["主文件 .webp"]
        A --> C["原图副本 (keepOriginal)"]
        A --> D["R2/Telegram 镜像"]
    end
    subgraph 读侧
        E["列表/卡片/缩略"] -->|thumb/url| B
        F["大图查看"] --> G["buildImageChain"]
        G --> H["originalUrl 链首 → originUrl → telegramUrl → r2Url → url"]
        H -->|逐级回退| C
        H -->|链尾| B
    end
    subgraph 后台取用
        I["复制下拉"] --> J["各副本独立复制"]
        K["导出链接清单"] --> L["POST /api/admin/images/export-links → CSV"]
        M["导出文件包"] --> N["POST /api/admin/images/export-zip → 流式 zip"]
        L & N --> O["复用 buildImageConditions 筛选"]
    end
```

## Components and Interfaces

### 1. 回退链单点改造（读侧核心）

- `src/stores/imageFallback.ts` `buildImageChain(item, siteUrl)`：
  - 候选序列由 `[originUrl, telegramUrl, r2Url, url]` 改为 `[originalUrl, originUrl, telegramUrl, r2Url, url]`
  - 去重逻辑保持不变
- 生效范围（全部消费方自动继承，零额外改动）：
  - 分享页灯箱 `GalleryLightbox`（`album-detail` 组装 `chain`）
  - 后台图片管理预览 `previewChain`（`admin/images` 的 `preview.src` 与 `fallback`）
  - 卡片加载失败回退 `advanceImageFallback`
- 正确性依据：列表/卡片成功路径只加载 `thumb`/`url`，不触碰回退链，满足「缩略用主文件」的语义；链仅在大图加载或加载失败时参与

### 2. 详情弹窗主预览

- `src/components/ImageInfoModal.vue` 主预览使用 `bigChain[0]`（即 `buildImageChain` 结果），随单点改造自动生效，无需改动
- 「原图保留」信息行保持现状

### 3. 后台多副本复制

- `src/views/admin/images/index.vue` 行操作「复制」按钮改为 `NDropdown`：
  - 选项按非空动态生成：主文件、原图副本、R2 副本、Telegram 直链
  - 每项复制**绝对 URL**（相对路径经 `resolveImageUrl(site.url, path)`）
  - 复用 ClipboardJS 模式，成功/失败 toast
- My 页与图库的单链接复制保持现状（需求范围限后台图片管理）

### 4. 导出接口（后端 `routes/admin.js`，均 `auth + checkRole(['admin'])`）

#### `POST /api/admin/images/export-links`

- 请求：与现有 `POST /api/admin/images` 相同的筛选字段 + 可选 `imageIds`（选中导出）
- 行为：复用 `buildImageConditions` 构造查询；`imageIds` 非空时按 id 集合过滤；游标遍历全量匹配（不受分页限制）
- 响应：`text/csv; charset=utf-8`（带 UTF-8 BOM），列：`名称,文件名,主文件链接,原图链接,R2链接,Telegram链接,存储类型,大小,创建时间`
- 相对路径列以 `site.url` 拼为绝对链接；`site.url` 缺失时输出相对路径并在响应头附 `X-Export-Warning`

#### `POST /api/admin/images/export-zip`

- 请求：筛选字段 + 可选 `imageIds`；硬上限 `ZIP_EXPORT_LIMIT = 300` 张，超出返回 400 与提示文案
- 行为：Express 流式响应挂 `archiver`（zip）；逐张取图——`local` 源直接读 `filePath`，远端源按 `url`/副本地址下载（超时与失败跳过）；文件名冲突追加序号
- 响应头 `Content-Disposition: attachment; filename=images-export-<ts>.zip`；单张失败计数写入 `X-Export-Skipped` 响应头

### 5. 依赖

- `server` 新增 `archiver`：按既定规则在 `/tmp` 安装后 `cp -r` 进 `server/node_modules`（避免 workspace install 触发 husky 失败），并写入 `server/package.json` dependencies

## Data Models

无集合与字段变更。涉及的既有字段：

| 字段 | 用途 |
|------|------|
| `url` / `filename` | 主文件（webp 预览/链尾回退） |
| `originalUrl` / `originalFilename` | 原图副本（大图链首、导出列） |
| `r2Url` / `telegramUrl` | 镜像副本（回退链、导出列） |
| `thumb` | 缩略图（列表预览） |
| `originUrl` / `sourcePageUrl` | 来源页地址（回退链第 2 位、导出辅助） |

CSV 列定义固定为九列，首行表头；字段为空输出空串。

## Correctness Properties

1. **链首即原图**：`buildImageChain` 对存在 `originalUrl` 的图片，链首元素解析后等于原图绝对地址
2. **预览不回退到大图**：列表/卡片成功路径不发起 `originalUrl` 请求（仅失败时进入回退链）
3. **副本缺省即隐藏**：复制下拉与 CSV 列仅对非空副本提供内容；全空副本行导出空串
4. **上限保护**：zip 导出请求超过 300 张时拒绝并提示改用链接清单
5. **权限**：三个导出/复制数据源接口均要求 admin；My 页不新增导出入口
6. **幂等读取**：所有改动均为读侧与导出侧，对上传/导入写路径零修改

## Error Handling

| 场景 | 处理 |
|------|------|
| 原图副本加载失败 | 灯箱/预览沿链切换到下一地址（既有 `onFullError` 逻辑），链尽显示失败态 |
| CSV 导出查询为空 | 返回仅表头的 CSV，前端提示「无可导出行」 |
| zip 中单张下载失败 | 跳过并累计，`X-Export-Skipped` 回传数量，完成提示失败数 |
| zip 生成中断 | 客户端中断时销毁 archiver 流与上游请求 |
| `site.url` 未配置 | CSV 输出相对路径 + 响应头警告；前端 toast 提示补全网站 URL |
| Clipboard 不可用 | toast 复制失败（沿用既有 `copyImages` 错误分支文案） |

## Test Strategy

1. **灯箱原图加载**：造带 `originalUrl` 的图片，分享页灯箱打开，DevTools/network 断言首个大图请求为原图地址；删除原图文件后重开，断言回退到后续链地址
2. **后台预览**：`/admin/images` 行预览放大请求同为原图地址
3. **复制**：下拉四项（按非空动态）逐一复制，剪贴板内容等于各副本绝对地址；空副本行无对应项
4. **CSV 导出**：按筛选与按选中两种方式下载，校验表头、行数=匹配数、URL 为绝对地址、BOM 存在
5. **zip 导出**：300 张内下载解压成功且文件数正确；301 张请求返回 400；构造一张坏 URL 验证跳过计数
6. **回归**：vue-tsc 零错误；E2E 既有 20 项不回退；上传/网页导入流程不受影响（写路径未动）

## References

[^1]: `view/src/stores/imageFallback.ts#L15-L28` — buildImageChain 候选序列
[^2]: `view/src/components/GalleryLightbox.vue#L119-L145` — 链回退与加载态
[^3]: `view/src/views/admin/images/index.vue#L316-L429` — previewChain 与行预览
[^4]: `server/src/routes/admin.js#L304-L312` — 图片列表筛选复用点
[^5]: `.monkeycode/specs/media-import-enhancements/requirements.md` — webp 主文件 + 原图副本既有语义
