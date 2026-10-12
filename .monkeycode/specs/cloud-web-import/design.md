# 云端网页导入 技术设计

Feature Name: cloud-web-import
Updated: 2026-10-11

## Description

在后台相册「网页导入」对话框中新增「本地 / 云端」双模式：本地模式保持现有无头浏览器抓取 + 转存流程零改动；云端模式由浏览器原生 fetch 直连 `r2-down.wo58.cn`（Cloudflare Worker，R2 + D1）完成解析、提交与状态轮询，云端把文件字节存入其 R2 后，本地仅写入图片记录并引用云端返回的 `r2_url`（D-1 已确认方案 B），自有存储零副本。

前置条件 P-1：云端服务 CORS。2026-10-11 用户在 Cloudflare 规则配置 ACAO 静态 `*`（方案 A），所有响应带 `access-control-allow-origin: *`；但 `OPTIONS` 仍返回 404（带 ACAO 也不满足预检的 2xx 要求）。原规格误判 `application/json` 为简单请求（它会触发预检），2026-10-12 浏览器实测证实预检失败会迫使解析走降级、提交直接被拦；随后改为 `text/plain` 简单请求（云端 Worker `request.json()` 不校验 Content-Type，实测 parse/submit 均可用），预检彻底不再发生，浏览器直连真实云端打通。

## Architecture

```mermaid
sequenceDiagram
    participant B as 浏览器（云端模式组件）
    participant C as r2-down.wo58.cn（Worker）
    participant S as 自有后端 stb-app（25519）

    B->>C: POST parse（?secret=，原生 fetch）
    alt 云端解析成功
        C-->>B: 图片直链列表
    else 云端非鉴权失败（403/空列表/网络）且密钥有效
        B->>S: POST /api/parse/browser（本地无头浏览器降级）
        S-->>B: 图片列表（可过目标站质询）
    end
    B->>B: 选图（勾选）
    B->>C: POST submit（创建下载任务，响应含每张 r2_url）
    C-->>B: batch_id + results[].r2_url
    B->>C: POST process（触发立即处理，fire-and-forget）
    loop 每 2 秒，上限 150 次
        B->>C: GET status?batch_id=&secret=
        C-->>B: completed/pending/failed 计数
    end
    Note over B,C: pending 归零后文件字节已在云端 R2
    B->>S: POST /api/parse/cloud-import（r2_url + originUrl 清单）
    S->>C: 逐张探测下载（仅读取，计算 md5/sha1/尺寸，不落自有存储）
    S-->>B: taskId
    loop 每 1 秒（既有 import-batch 轮询）
        B->>S: GET /api/admin/import-batch/:taskId
        S-->>B: 进度与逐张结果
    end
    S->>S: 写入 Image 记录（url=r2_url，type=cloud，字节零副本）
```

链路隔离原则：云端请求与自有后端请求分属两个域，凭证不同（`?secret=` 查询参数 vs Bearer 头）、实现不同（原生 fetch vs `stores/axios`）、超时策略不同（云端独立超时 vs axios 10 秒）。密钥只出现在发往 `r2-down.wo58.cn` 的 URL 中。

## Components and Interfaces

### 1. 模式切换（最小侵入 `view/src/components/AlbumWebImport.vue`）

- 对话框头部新增 NRadioGroup「导入模式：本地 / 云端」，默认本地。
- 本地流程模板区域以 `v-show="mode === 'local'"` 包裹，内部既有逻辑、请求、事件零改动。
- 云端子组件以 `v-if="mode === 'cloud'"` 挂载，切换即卸载（轮询随卸载停止）。
- 现有 413 错误处理（该文件既有改动）保持原样。

### 2. `view/src/components/CloudWebImport.vue`（新建）

Props：`albumId: string`、`albumName: string`；Emits：`imported`（与本地组件同语义，驱动列表刷新）。

状态机：`idle → parsing → selected → submitting → polling → done | error`。

关键实现：

- **解析降级（D-2）**：`runParse` 先调云端 `/api/parse`；`CloudApiError.kind` 为 `api`/`network` 或云端返回空列表时，自动降级 `POST /api/parse/browser`（自有后端无头浏览器，能过目标站 Managed Challenge）并提示「云端解析受限，改用本地浏览器解析（约需 20-30 秒）」；`kind === 'auth'`（401/未配置）不降级，直接提示密钥问题。目标依据：2026-10-11 实测 `igay69.com` 开 Cloudflare 强制质询（`cf-mitigated: challenge`），云端 parse 十余次复测全 403 而本地浏览器 120 张全抓到；该站图片直链 CDN 无质询，云端 submit 下载实测成功落 R2。
- **密钥**：localStorage 键 `stb_cloud_import_secret`；空密钥时禁用解析/提交并提示配置。
- **cloudFetch(path, init)**：封装 `fetch('https://r2-down.wo58.cn/api/' + path)`，全端点统一注入 `?secret=` 查询参数（与云端首页 API 文档一致，POST 亦然）；请求体携带 `Content-Type: text/plain;charset=UTF-8`——CORS 简单请求头，不触发 OPTIONS 预检（云端 Worker 以 `request.json()` 解析、不校验 Content-Type，2026-10-12 实测 parse/submit 均可用；`application/json` 会触发预检且云端 OPTIONS 404 不通过）。独立 `AbortSignal.timeout` 超时（解析 30 秒、提交 120 秒——真实云端 submit 首轮可能同步等待下载，实测最高 62 秒、热态 2.5 秒、状态轮询 30 秒、process 10 秒）。
- **轮询**：`setInterval(2000)` + 计数器；`pending` 归零（`completed + failed === total`）、401、计数达 150、组件卸载（`onBeforeUnmount`）四种情况停止；对话框关闭由父级 `destroy-on-close` 卸载兜底。
- **两阶段进度**：阶段一云端下载轮询 `/api/status`；阶段二自有后端入库轮询既有 `/api/admin/import-batch/:taskId`（与本地模式同接口）。
- **入库出口**：云端 `pending` 归零后调用 `POST /api/parse/cloud-import`，逐张传 `{url: r2_url, originUrl: original_url, alt}`。

### 2.1 服务端 `POST /api/parse/cloud-import`（`server/src/routes/parse.js` 新增）

- 请求体沿用 `/web-import` 形态：`{url, imageUrls: [{url, originUrl, alt}], albumId, isPublic, pageTitle}`，校验（来源地址、1000 张上限、相册归属、IP 黑名单、默认私有）同构。
- 创建 `ImportTask`（`type: 'cloud'`，需在 `models/ImportTask.js` 枚举中新增），后台 `runCloudImportTask` 逐张执行 `importCloudImage`：
  1. 批内去重（r2_url、originUrl）→ `originUrl` 库内查重 → 下载到临时文件（`downloadMedia`，上限 `config.upload.maxSize`）→ `calculateMD5/calculateSHA1` 内容查重（重复跳过）→ `sharp` 读取宽高与格式 → `fs.unlink` 清理临时文件；
  2. 创建 `Image` 记录（**不经 `uploadImageToStorage`，零自有存储副本**）：`url=r2_url`、`originUrl`、`source:'parse'`、`platform:'cloud_import'`、`sourcePageUrl/Title/originAlt`、`type:'cloud'`、`md5/sha1/width/height/size` 来自探测、`filePath=r2_url`、`album/user/isPublic`、`status:'approved'`（管理员直导）；
  3. 逐张持久化进度、支持取消（与 `runWebImportTask` 同结构）。
- `utils/deleteImage.js` 的 `deleteStorageFile` 新增 `case 'cloud'`（无本地文件可删，无操作直落记录删除分支），保证此类图片的删除链路可用。

### 3. 云端接口（既有 9 端点，规格不变）

| 端点 | 用途 | 鉴权 |
|------|------|------|
| parse | 解析网页图片列表 | POST，`?secret=` |
| submit | 创建处理任务 | POST，`?secret=` |
| status / batches / query / hash | 任务与结果查询 | GET，`?secret=` |
| process / process-pending | 触发/处理待办 | POST，`?secret=` |
| health | 健康检查 | GET（已验证 200：R2/D1 均 ok） |

方法与字段以云端既有 API 规格为准，本设计不改变其语义；前端只消费上述用途对应的端点。

### 4. CORS 要求（P-1，云端侧行动项）

已解决（2026-10-11/12），两层措施：

- **ACAO（已配置）**：Cloudflare 规则对所有响应注入 `Access-Control-Allow-Origin: *`（方案 A，静态值、含真实域名 `https://stb.wo58.cn` 与本地源）。
- **预检规避（前端策略）**：`Content-Type: application/json` 属非简单请求、会触发 OPTIONS 预检，而云端 `OPTIONS` 返回 404（不满足 2xx 要求）；前端改用 `text/plain;charset=UTF-8`（简单请求头）后预检不再发生，GET/POST 仅需 ACAO 即可直连。云端侧补 `OPTIONS 204` 不再是阻塞项（可选优化）。

## Data Models

- **localStorage `stb_cloud_import_secret`**: 纯字符串密钥（仅浏览器，不入自有后端）；`stb_cloud_import_base` 服务地址（默认 `https://r2-down.wo58.cn`，可改指向便于自托管与 mock 联调）。
- **轮询任务态（组件内存）**: `{batchId, phase, pollCount, error?: {kind: 'auth'|'network'|'api'|'timeout', message}}`。
- **本地库**: 零 schema 变更——云端记录复用既有字段：`type:'cloud'` 标记存储类型、`source:'parse'` + `platform:'cloud_import'` 标记来源、`url=r2_url`、`originUrl=original_url`、`sourcePageUrl/Title` 记录来源页；`md5/sha1` 为云端文件内容哈希（下载探测时计算），与上传/网页导入记录天然同域去重。

## Correctness Properties

1. **密钥作用域**：`?secret=` 仅拼在目标域 `r2-down.wo58.cn` 的 URL 中；自有后端请求（axios 实例）的方法、URL 与请求头集合与改动前一致。
2. **本地模式零回归**：AlbumWebImport 本地代码路径（`/api/parse/check-imported`、`/api/parse/browser`、`/api/parse/web-import`）行为与改动前一致。
3. **轮询有界**：`2s × 150 ≈ 5 分钟` 上限；`pending` 归零、401、卸载三路停止，页面卸载后零残留 timer。
4. **状态机单向**：`phase` 仅按定义迁移（input → cloud → import → done），错误态可回到重新输入（保留输入与勾选），提交中禁用重复提交。
5. **零自有存储副本**：云端路径的 `Image` 记录不调用 `uploadImageToStorage`、不推镜像；`type:'cloud'` 在删除链路中无操作放行，记录可正常删除。
6. **CORS 后置**：P-1 未就绪期间错误提示落到网络类文案；联调与 E2E 以本地 mock 云端（含 CORS 头）为准。

## Error Handling

| 场景 | 判定 | 用户提示 | 后续动作 |
|------|------|----------|----------|
| 密钥未配置 | localStorage 空 | 请先配置云端密钥 | 打开密钥输入 |
| 密钥无效 | HTTP 401 | 云端密钥无效或未配置 | 停轮询，重新输入密钥 |
| 参数/业务错误 | HTTP 400/422 | 展示云端 error 文案 | 保留输入可重试 |
| 跨域/网络 | fetch TypeError | 无法连接云端服务（检查网络或云端跨域配置） | 保留输入可重试 |
| 轮询超时 | 150 次未终态 | 云端处理超时，稍后可在云端查询任务 | 停轮询 |
| 云端任务失败 | 终态 failed | 展示任务失败原因 | 允许重新提交 |
| 关闭对话框 | 组件卸载 | —（无感） | 清理 timer |

## Test Strategy

1. **静态检查**：`cd view && pnpm typecheck`（TSC_EXIT=0）；改动文件 eslint 无新增错误。
2. **API 验证**：以本地 mock 云端的 `/files/*.png` 为 r2_url 调 `POST /api/parse/cloud-import`，断言记录字段（url/originUrl/type=cloud/md5/尺寸）与去重跳过。
3. **E2E（本地 mock 云端）**：在本地起 9 端点 + CORS 头的 mock 云端（默认密钥、2 秒自动推进 pending→completed），Playwright 覆盖：模式切换、密钥保存与 401 映射、解析→勾选→提交→云端轮询→入库轮询→成功汇总、轮询上限停止、关闭弹窗停表、本地模式回归（既有流程冒烟）。
4. **安全断言**：录制请求断言发往自有后端域名的 URL 与请求头均不含密钥、localStorage 外密钥无副本。
5. **真实云端联调**：P-1 CORS 就绪后以真实密钥走一遍 parse→submit→status→入库手工冒烟。

## References

[^1]: (view/src/components/AlbumWebImport.vue#L276) 本地解析 `POST /api/parse/browser`
[^2]: (view/src/components/AlbumWebImport.vue#L369) 既有转存 `POST /api/parse/web-import`
[^3]: (view/src/views/admin/albums/index.vue#L477) 网页导入对话框挂载点
[^4]: (server/src/routes/parse.js#L836) `POST /web-import`（admin）
[^5]: (server/src/routes/parse.js#L1142) `POST /browser`（admin）
[^6]: (2026-10-11 curl) `r2-down.wo58.cn/api/health` 200 healthy；`OPTIONS /api/parse` 404 无 CORS 头
[^7]: (.monkeycode/specs/cloud-web-import/requirements.md) 需求 R1-R7 与决策 D-1
